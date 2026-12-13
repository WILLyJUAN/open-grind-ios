//! iOS ogmedia route for eligible received album items. Keep the existing
//! WKWebView stream and cancellation machinery, including seeks.
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Mutex, OnceLock};

use grindr::{Bytes, MediaFetcher};
use tauri::http::{header, Response, StatusCode};
use tauri::{AppHandle, Manager, Runtime};
use tokio::sync::{mpsc, oneshot};

use super::super::cache::CachedMedia;
use super::super::range::deliver_ranged;
use super::super::requested::Requested;
use super::super::response::{deliver, refused, Freshness, RANGE_WINDOW_BYTES};
use super::super::upstream::fetch;
use super::super::{cache_key, MediaProxy, Target};
use super::adapter::WebViewStream;
use super::answer::Placement;
use super::pump::{Chunks, Pump, IDLE};
use super::reply::{streamed, Streamed};
use super::{launch, register_stream, Fault};
use crate::api::session_recovery::profile_id_of;
use crate::state::AppState;
use crate::storage::album_disk::{block_id, digest, Disk, SavedItem, KEY_NAME};

static DISK: Mutex<Option<Disk>> = Mutex::new(None);
static ROOT: OnceLock<PathBuf> = OnceLock::new();
static GENERATION: AtomicU64 = AtomicU64::new(0);
const BLOCK: u64 = RANGE_WINDOW_BYTES;

pub(crate) fn init(dir: PathBuf) {
	let _ = ROOT.set(dir.join("received-albums-v1"));
}

pub(crate) async fn clear() {
	GENERATION.fetch_add(1, Ordering::SeqCst);
	let _ = tokio::task::spawn_blocking(|| {
		let Ok(mut disk) = DISK.lock() else { return };
		*disk = None;
		if let Ok(entry) = crate::storage::entry(KEY_NAME) {
			let _ = entry.delete_credential();
		}
		if let Some(root) = ROOT.get() {
			let _ = std::fs::remove_dir_all(root);
		}
	})
	.await;
}

async fn access<T: Send + 'static>(
	generation: u64,
	f: impl FnOnce(&mut Disk) -> Option<T> + Send + 'static,
) -> Option<T> {
	tokio::task::spawn_blocking(move || {
		let mut disk = DISK.lock().ok()?;
		if generation != GENERATION.load(Ordering::SeqCst) {
			return None;
		}
		if disk.is_none() {
			*disk = Disk::connect(ROOT.get()?.clone());
		}
		f(disk.as_mut()?)
	})
	.await
	.ok()
	.flatten()
}

fn account<R: Runtime>(app: &AppHandle<R>) -> Option<u64> {
	let state = app.state::<AppState>();
	let session = state.client().ok()?.session_receiver();
	let id = session.borrow().as_ref().and_then(profile_id_of);
	id
}

fn scope(query: &str) -> Option<([u64; 4], &str)> {
	let tag = query.split('&').find_map(|p| p.strip_prefix("album="))?;
	let mut ids = tag
		.split('.')
		.map(|s| s.parse::<u64>().ok().filter(|id| *id > 0));
	let me = ids.next()??;
	let owner = ids.next()??;
	let album = ids.next()??;
	let item = ids.next()??;
	(me != owner && ids.next().is_none())
		.then_some(([me, owner, album, item], tag))
}

struct Asset<R: Runtime> {
	app: AppHandle<R>,
	me: u64,
	generation: u64,
	key: String,
	// Absence of an origin is a strict local-only request, including seeks.
	remote: Option<(String, MediaFetcher, SavedItem)>,
}

struct Block {
	media: CachedMedia,
	total: u64,
}

fn range_total(value: &str, offset: u64, length: u64) -> Option<u64> {
	let (range, size) = value.strip_prefix("bytes ")?.split_once('/')?;
	let total: u64 = size.parse().ok()?;
	let end = offset.checked_add(length)?;
	if length == 0 || end != offset.checked_add(BLOCK)?.min(total) {
		return None;
	}
	(range == format!("{}-{}", offset, end - 1)).then_some(total)
}

impl<R: Runtime> Asset<R> {
	fn active(&self) -> bool {
		self.generation == GENERATION.load(Ordering::SeqCst)
			&& account(&self.app) == Some(self.me)
	}

	async fn block(&self, offset: u64) -> Option<Block> {
		let id = block_id(&self.key, offset);
		let proxy = self.app.state::<MediaProxy>();
		let _flight = proxy.flights.acquire(&id).await;
		if !self.active() {
			return None;
		}
		let lookup = id.clone();
		let saved = self
			.remote
			.as_ref()
			.filter(|_| offset == 0)
			.map(|(_, _, item)| item.clone());
		let label = saved.clone();
		if let Some((bytes, mime, total)) =
			access(self.generation, move |d| d.read(&lookup, label)).await
		{
			return Some(Block {
				media: CachedMedia {
					content_type: Some(mime),
					body: Bytes::from(bytes),
				},
				total,
			});
		}
		let (url, fetcher, _) = self.remote.as_ref()?;
		let video = *fetcher == MediaFetcher::MediaPlayer;
		let range = video.then(|| {
			format!("bytes={offset}-{}", offset.saturating_add(BLOCK - 1))
		});
		let fetched = fetch(&self.app, url, *fetcher, range.as_deref())
			.await
			.ok()?;
		let mime = fetched.content_type?;
		let length = fetched.body.len() as u64;
		if length == 0
			|| !mime.starts_with(if video { "video/" } else { "image/" })
		{
			return None;
		}
		let total = match fetched.status {
			200 if offset == 0 && fetched.content_range.is_none() => length,
			206 if video => {
				range_total(fetched.content_range.as_deref()?, offset, length)?
			}
			_ => return None,
		};
		if !self.active() {
			return None;
		}
		let bytes = fetched.body.clone();
		let kind = mime.clone();
		access(self.generation, move |d| {
			d.write(id, &bytes, kind, total, saved).ok()
		})
		.await;
		Some(Block {
			media: CachedMedia {
				content_type: Some(mime),
				body: fetched.body,
			},
			total,
		})
	}
}

struct Reader<R: Runtime> {
	asset: Asset<R>,
	pending: Bytes,
	offset: u64,
	total: u64,
}

impl<R: Runtime> Chunks for Reader<R> {
	async fn next(&mut self) -> Result<Option<Bytes>, Fault> {
		if !self.asset.active() {
			return Err(Fault::Abandoned);
		}
		if self.pending.is_empty() {
			if self.offset >= self.total {
				return Ok(None);
			}
			let block = self
				.asset
				.block(self.offset)
				.await
				.filter(|b| b.total == self.total)
				.ok_or_else(|| {
					Fault::Upstream("album block unavailable".into())
				})?;
			if !self.asset.active() {
				return Err(Fault::Abandoned);
			}
			self.pending = block.media.body;
			self.offset += self.pending.len() as u64;
		}
		Ok(Some(
			self.pending.split_to(self.pending.len().min(256 * 1024)),
		))
	}
}

// None hands unsupported CDN replies and transport errors back to the
// regular proxy, preserving its normal failure reporting and URL renewal.
pub(crate) async fn serve<R: Runtime>(
	app: &AppHandle<R>,
	target: &Target,
	query: &str,
	range: Option<&str>,
	head: bool,
) -> Option<Response<Vec<u8>>> {
	let ([me, owner, album, item], tag) = scope(query)?;
	let generation = GENERATION.load(Ordering::SeqCst);
	let video = target.fetcher == MediaFetcher::MediaPlayer;
	let key =
		digest(format!("{tag}:{video}:{}", cache_key(&target.url)).as_bytes());
	let saved = SavedItem {
		profile: me,
		owner,
		album,
		item,
		key: key.clone(),
		video,
		saved: std::time::SystemTime::now()
			.duration_since(std::time::UNIX_EPOCH)
			.unwrap_or_default()
			.as_millis() as u64,
	};
	let asset = Asset {
		app: app.clone(),
		me,
		generation,
		key,
		remote: Some((target.url.clone(), target.fetcher, saved)),
	};
	respond_asset(app, asset, video, range, head).await
}

pub(crate) async fn catalog<R: Runtime>(
	app: &AppHandle<R>,
) -> Option<Vec<SavedItem>> {
	let me = account(app)?;
	let generation = GENERATION.load(Ordering::SeqCst);
	let items =
		access(generation, move |disk| Some(disk.catalog(me, BLOCK))).await?;
	(account(app) == Some(me)
		&& generation == GENERATION.load(Ordering::SeqCst))
	.then_some(items)
}

// The /saved- namespace has no URL decoder, signature renewal or network fallback.
pub(crate) async fn local<R: Runtime>(
	app: &AppHandle<R>,
	key: &str,
	range: Option<&str>,
	head: bool,
) -> Response<Vec<u8>> {
	let unavailable = || refused(StatusCode::NOT_FOUND);
	let Some(me) = account(app) else {
		return unavailable();
	};
	if key.len() != 64 || !key.bytes().all(|c| c.is_ascii_hexdigit()) {
		return unavailable();
	}
	let generation = GENERATION.load(Ordering::SeqCst);
	let lookup = key.to_owned();
	let Some(chunked) =
		access(generation, move |d| Some(d.complete(me, &lookup, BLOCK)?.1))
			.await
	else {
		return unavailable();
	};
	let asset = Asset {
		app: app.clone(),
		me,
		generation,
		key: key.to_owned(),
		remote: None,
	};
	respond_asset(app, asset, chunked, range, head)
		.await
		.unwrap_or_else(unavailable)
}

async fn respond_asset<R: Runtime>(
	app: &AppHandle<R>,
	asset: Asset<R>,
	chunked: bool,
	range: Option<&str>,
	head: bool,
) -> Option<Response<Vec<u8>>> {
	if !asset.active() {
		return Some(refused(StatusCode::FORBIDDEN));
	}
	let request = Requested::parse(range);
	let mut start = request.start();
	let mut offset = if chunked { start / BLOCK * BLOCK } else { 0 };
	let Block { mut media, total } = asset.block(offset).await?;
	if let Requested::Suffix(size) = request {
		start = total.saturating_sub(size);
		if start >= BLOCK && start < total && total > media.body.len() as u64 {
			offset = start / BLOCK * BLOCK;
			media = asset
				.block(offset)
				.await
				.filter(|b| b.total == total)?
				.media;
		}
	}
	if !asset.active() {
		return Some(refused(StatusCode::FORBIDDEN));
	}
	if total == media.body.len() as u64 && offset == 0 {
		return Some(deliver_ranged(
			&media,
			range,
			head,
			Freshness::Uncacheable,
		));
	}
	if start >= total {
		return Some(refused(StatusCode::RANGE_NOT_SATISFIABLE));
	}
	let skip = (start - offset) as usize;
	let end = offset + media.body.len() as u64;
	let partial = request != Requested::Whole;
	let status = if partial {
		StatusCode::PARTIAL_CONTENT
	} else {
		StatusCode::OK
	};
	let stop = match request {
		Requested::Closed { last, .. } => total.min(last.saturating_add(1)),
		_ => total,
	};
	if head || stop <= end || matches!(request, Requested::Closed { .. }) {
		// WKWebView can request a closed range across a block boundary.
		let stop = if head {
			stop
		} else {
			stop.min(start.saturating_add(BLOCK))
		};
		if !head && stop > end {
			let next = asset.block(end).await.filter(|b| b.total == total)?;
			if !asset.active() {
				return Some(refused(StatusCode::FORBIDDEN));
			}
			let mut data = media.body.slice(skip..).to_vec();
			data.extend_from_slice(
				next.media.body.get(..(stop - end) as usize)?,
			);
			media.body = Bytes::from(data);
		} else if !head {
			media.body = media.body.slice(skip..(stop - offset) as usize);
		}
		let mut response =
			deliver(&media, status, head, Freshness::Uncacheable);
		let headers = response.headers_mut();
		headers.insert(
			header::ACCEPT_RANGES,
			header::HeaderValue::from_static("bytes"),
		);
		headers.insert(header::CONTENT_LENGTH, (stop - start).into());
		if partial {
			headers.insert(
				header::CONTENT_RANGE,
				format!("bytes {}-{}/{}", start, stop - 1, total)
					.parse()
					.ok()?,
			);
		}
		return Some(response);
	}
	let placement = Placement {
		length: total,
		origin: start,
		drop: 0,
	};
	let (tx, rx) = mpsc::channel(8);
	let (cancel, cancelled) = oneshot::channel();
	let id = register_stream(Box::new(WebViewStream::streaming(
		rx, cancel, placement,
	)));
	let key = asset.key.clone();
	let source = Reader {
		asset,
		pending: media.body.slice(skip..),
		offset: end,
		total,
	};
	let pump = Pump {
		id,
		source,
		tx,
		cancel: cancelled,
		permit: None,
		tee: None,
		idle: IDLE,
	};
	launch(app, key, media.content_type.clone(), pump).await;
	Some(streamed(Streamed {
		id,
		status: status.as_u16(),
		content_type: media.content_type,
		content_range: partial
			.then(|| format!("bytes {}-{}/{}", start, total - 1, total)),
		length: Some(total - start),
	}))
}

#[cfg(test)]
mod tests {
	use super::*;

	#[test]
	fn tags_are_scoped_to_a_recipient_and_item() {
		assert_eq!(
			scope("album=1.2.3.4&retry=1"),
			Some(([1, 2, 3, 4], "1.2.3.4"))
		);
		for invalid in [
			"",
			"album=1.1.3.4",
			"album=1.2.3",
			"album=1.2.3.0",
			"album=../../x",
		] {
			assert_eq!(scope(invalid), None);
		}
	}

	#[test]
	fn rejects_incomplete_or_misaligned_video_blocks() {
		assert_eq!(
			range_total("bytes 0-2097151/2097155", 0, BLOCK),
			Some(BLOCK + 3)
		);
		assert_eq!(
			range_total("bytes 2097152-2097154/2097155", BLOCK, 3),
			Some(BLOCK + 3)
		);
		assert_eq!(range_total("bytes 0-1/10", 0, 2), None);
		assert_eq!(range_total("bytes 1-2/3", 0, 3), None);
		assert_eq!(range_total("bytes 0-1/2", 0, 1), None);
	}
}
