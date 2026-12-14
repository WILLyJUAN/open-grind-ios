// Advance one bounded range. The caller can check cancellation or account
// changes before continuing. A zero offset result is a verified disk commit,
// not merely the end of an HTTP response.
const CACHE_LIMIT: u64 = 500_000_000;

fn next_block(offset: u64, length: u64, total: u64) -> Result<u64, &'static str> {
	let end = offset.checked_add(length).ok_or("range")?;
	if total == 0 || total > CACHE_LIMIT || length == 0 || end > total
		|| offset % BLOCK != 0 || (end != total && length != BLOCK)
	{
		return Err("range");
	}
	Ok(if end == total { 0 } else { end })
}

pub(crate) async fn cache_block<R: Runtime>(
	app: &AppHandle<R>,
	target: &Target,
	query: &str,
	offset: u64,
) -> Result<u64, &'static str> {
	let saved = describe(target, query).ok_or("tag")?;
	let me = saved.profile;
	let generation = GENERATION.load(Ordering::SeqCst);
	if account(app) != Some(me) {
		return Err("account");
	}
	if offset % BLOCK != 0 || offset >= CACHE_LIMIT || (!saved.video && offset != 0) {
		return Err("range");
	}
	let asset = Asset {
		app: app.clone(),
		me,
		generation,
		key: saved.key.clone(),
		remote: Some((target.url.clone(), target.fetcher, saved)),
	};
	let block = asset.block(offset).await.ok_or("download")?;
	let next = next_block(offset, block.media.body.len() as u64, block.total)?;
	if !asset.active() {
		return Err("account");
	}
	// Never claim a successful write if UIKit evicted part of the file, the
	// index could not be committed, or the account changed while saving.
	if next == 0 {
		let key = asset.key.clone();
		access(generation, move |d| d.complete(me, &key, BLOCK).map(|_| ()))
			.await
			.ok_or("storage")?;
	}
	if !asset.active() {
		return Err("account");
	}
	Ok(next)
}

#[cfg(test)]
mod complete_blocks {
	use super::*;

	#[test]
	fn a_partial_download_is_not_a_success() {
		assert_eq!(next_block(0, BLOCK, BLOCK + 1), Ok(BLOCK));
		assert_eq!(next_block(BLOCK, 1, BLOCK + 1), Ok(0));
		assert_eq!(next_block(0, 77, 77), Ok(0));
		assert_eq!(next_block(0, BLOCK + 8, BLOCK + 8), Ok(0));
		assert_eq!(next_block(0, 0, 0), Err("range"));
		assert_eq!(next_block(0, 1, BLOCK + 1), Err("range"));
		assert_eq!(next_block(0, BLOCK, CACHE_LIMIT + 1), Err("range"));
		assert_eq!(next_block(1, BLOCK, BLOCK + 1), Err("range"));
		assert_eq!(next_block(u64::MAX, 1, 10), Err("range"));
	}
}
