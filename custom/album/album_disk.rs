//! Private, content-addressed files. No network URLs or credentials are stored.
use std::collections::{BTreeMap, HashSet};
use std::fs;
use std::io;
use std::path::PathBuf;
use std::time::SystemTime;

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

use super::private_file::replace_private;
use super::sealed::SealingKey;

pub(crate) const KEY_NAME: &str = "received-albums-v1";
const LIMIT: u64 = 500_000_000;
const INDEX: &str = "index";
const MAX_INDEX: u64 = 2_000_000;

#[derive(Serialize, Deserialize)]
struct Entry {
	blob: String,
	mime: String,
	total: u64,
	#[serde(default, skip_serializing_if = "is_false")]
	legacy: bool,
	// Only block zero holds the directory record. Version 21 had none.
	#[serde(default, skip_serializing_if = "Option::is_none")]
	saved: Option<SavedItem>,
}

#[derive(Clone, Serialize, Deserialize)]
pub(crate) struct SavedItem {
	pub profile: u64,
	pub owner: u64,
	pub album: u64,
	pub item: u64,
	pub key: String,
	pub video: bool,
	pub saved: u64,
}

pub(crate) fn block_id(key: &str, offset: u64) -> String {
	digest(format!("{key}:{offset}").as_bytes())
}

fn is_false(value: &bool) -> bool {
	!*value
}

fn valid_digest(value: &str) -> bool {
	value.len() == 64 && value.bytes().all(|c| c.is_ascii_hexdigit())
}

type Index = BTreeMap<String, Entry>;

pub(crate) struct Disk {
	root: PathBuf,
	index: Index,
	limit: u64,
}

pub(crate) fn digest(bytes: &[u8]) -> String {
	format!("{:x}", Sha256::digest(bytes))
}

impl Disk {
	pub(crate) fn connect(root: PathBuf) -> Option<Self> {
		Self::open(root, LIMIT).ok()
	}

	// Only version 21 used an album key. Read it solely for existing entries.
	fn legacy_key() -> Option<SealingKey> {
		let data = super::entry(KEY_NAME).ok()?.get_secret().ok()?;
		SealingKey::from_bytes(&data)
	}

	fn open(root: PathBuf, limit: u64) -> io::Result<Self> {
		fs::create_dir_all(&root)?;
		let path = root.join(INDEX);
		let mut index: Index = match fs::metadata(&path) {
			Ok(meta) if meta.len() <= MAX_INDEX => {
				let bytes = fs::read(path)?;
				if bytes.first() == Some(&1) {
					let decoded = Self::legacy_key()
						.and_then(|key| key.open(INDEX, &bytes))
						.ok_or_else(|| {
							io::Error::other("old album index unavailable")
						})?;
					let mut old: Index = serde_json::from_slice(&decoded)?;
					for entry in old.values_mut() {
						entry.legacy = true;
					}
					old
				} else {
					serde_json::from_slice(&bytes).unwrap_or_default()
				}
			}
			Ok(_) => Index::new(),
			Err(e) if e.kind() == io::ErrorKind::NotFound => Index::new(),
			Err(e) => return Err(e),
		};
		index.retain(|id, entry| {
			valid_digest(id)
				&& valid_digest(&entry.blob)
				&& entry.mime.len() <= 255
				&& (entry.mime.starts_with("image/")
					|| entry.mime.starts_with("video/"))
		});
		let mut disk = Self { root, index, limit };
		disk.reserve(0, "")?;
		Ok(disk)
	}

	pub(crate) fn read(
		&mut self,
		id: &str,
		label: Option<SavedItem>,
	) -> Option<(Vec<u8>, String, u64)> {
		let entry = self.index.get(id)?;
		let path = self.root.join(&entry.blob);
		let meta = fs::symlink_metadata(&path).ok()?;
		if !meta.is_file() || meta.len() > 16 * 1024 * 1024 + 64 {
			return None;
		}
		let raw = fs::read(&path).ok()?;
		let mime = entry.mime.clone();
		let total = entry.total;
		let data = if entry.legacy {
			let bytes = Self::legacy_key()?.open(&entry.blob, &raw)?;
			// Upgrade this previously encrypted block on its first use.
			let _ =
				self.write(id.to_owned(), &bytes, mime.clone(), total, label);
			bytes
		} else {
			if digest(&raw) != entry.blob {
				let _ = fs::remove_file(path);
				return None;
			}
			if let Ok(file) = fs::File::open(path) {
				let _ = file.set_modified(SystemTime::now());
			}
			raw
		};
		Some((data, mime, total))
	}

	pub(crate) fn video_mime(&self, first: &str) -> Option<String> {
		let entry = self.index.get(first)?;
		(entry.mime.starts_with("video/") && entry.saved.as_ref()?.video)
			.then(|| entry.mime.clone())
	}

	// Only complete media can be opened in the offline gallery.
	pub(crate) fn complete(
		&self,
		me: u64,
		key: &str,
		block: u64,
	) -> Option<(&SavedItem, bool)> {
		let first = self.index.get(&block_id(key, 0))?;
		let item = first.saved.as_ref()?;
		if item.profile != me
			|| item.key != key
			|| first.total == 0
			|| first.total > self.limit
		{
			return None;
		}
		let size = |entry: &Entry| {
			if entry.legacy {
				return None;
			}
			let meta =
				fs::symlink_metadata(self.root.join(&entry.blob)).ok()?;
			meta.is_file().then_some(meta.len())
		};
		// Some CDNs return 200 with the entire video even for a range request.
		if size(first)? == first.total {
			return Some((item, false));
		}
		if !item.video {
			return None;
		}
		let mut offset = 0;
		while offset < first.total {
			let entry = self.index.get(&block_id(key, offset))?;
			if entry.total != first.total
				|| entry.mime != first.mime
				|| size(entry)? != block.min(first.total - offset)
			{
				return None;
			}
			offset += block;
		}
		Some((item, true))
	}

	pub(crate) fn catalog(&self, me: u64, block: u64) -> Vec<SavedItem> {
		self.index
			.values()
			.filter_map(|e| e.saved.as_ref())
			.filter_map(|item| {
				self.complete(me, &item.key, block)
					.map(|(file, _)| file.clone())
			})
			.collect()
	}

	// Account for the existing index and atomic replacement files before writing.
	// A crash between blob and index commits only leaves unreferenced files.
	fn reserve(&mut self, extra: u64, keep: &str) -> io::Result<()> {
		let referenced: HashSet<_> =
			self.index.values().map(|e| &e.blob).collect();
		let mut used = extra;
		let mut files = Vec::new();
		for item in fs::read_dir(&self.root)? {
			let item = item?;
			let name = item.file_name().to_string_lossy().into_owned();
			if name != INDEX && name != keep && !referenced.contains(&name) {
				fs::remove_file(item.path())?;
				continue;
			}
			let meta = item.metadata()?;
			used += meta.len();
			if name != INDEX {
				files.push((meta.modified()?, name, meta.len()));
			}
		}
		let mut live: HashSet<_> =
			files.iter().map(|(_, name, _)| name.clone()).collect();
		files.sort_unstable();
		for (_, name, len) in files {
			if used <= self.limit && self.index.len() < 5000 {
				break;
			}
			if name == keep {
				continue;
			}
			fs::remove_file(self.root.join(&name))?;
			live.remove(&name);
			if self.index.len() >= 5000 {
				self.index.retain(|_, e| e.blob != name);
			}
			used -= len;
		}
		self.index.retain(|_, e| live.contains(&e.blob));
		if used > self.limit {
			return Err(io::Error::other("cache quota"));
		}
		Ok(())
	}

	pub(crate) fn write(
		&mut self,
		id: String,
		bytes: &[u8],
		mime: String,
		total: u64,
		saved: Option<SavedItem>,
	) -> io::Result<()> {
		if bytes.is_empty()
			|| bytes.len() as u64 > self.limit
			|| mime.len() > 255
		{
			return Err(io::Error::other("invalid album block"));
		}
		let blob = digest(bytes);
		let path = self.root.join(&blob);
		let exists = fs::symlink_metadata(&path).is_ok_and(|meta| {
			meta.is_file()
				&& meta.len() == bytes.len() as u64
				&& fs::read(&path).is_ok_and(|stored| stored == bytes)
		});
		let old_size = serde_json::to_vec(&self.index)?.len() as u64;
		let incoming = if exists { 0 } else { bytes.len() as u64 };
		self.reserve(incoming + old_size + 1024, &blob)?;
		if !exists {
			replace_private(&path, bytes)?;
		}
		let previous = self.index.insert(
			id.clone(),
			Entry {
				blob,
				mime,
				total,
				saved,
				legacy: false,
			},
		);
		if let Err(error) = self.commit(old_size) {
			// A failed index update must not appear as an offline success.
			self.index.remove(&id);
			if let Some(entry) = previous {
				self.index.insert(id, entry);
			}
			return Err(error);
		}
		Ok(())
	}

	fn commit(&self, old_size: u64) -> io::Result<()> {
		let index = serde_json::to_vec(&self.index)?;
		if index.len() as u64 > MAX_INDEX
			|| index.len() as u64 > old_size + 1024
		{
			return Err(io::Error::other("album index too large"));
		}
		replace_private(&self.root.join(INDEX), &index)
	}
}

#[cfg(test)]
mod tests {
	use super::*;
	use crate::scratch_dir::ScratchDir;

	#[test]
	fn failed_index_commit_is_not_a_saved_file() {
		let root = ScratchDir::new();
		let mut disk = Disk::open(root.to_owned(), LIMIT).unwrap();
		fs::create_dir(root.join(INDEX)).unwrap();
		let id = digest(b"missing");
		assert!(disk
			.write(id.clone(), b"test", "image/jpeg".into(), 4, None)
			.is_err());
		assert!(disk.read(&id, None).is_none());
	}

	fn save(disk: &mut Disk, id: &str, data: &[u8]) {
		disk.write(
			digest(id.as_bytes()),
			data,
			"image/jpeg".into(),
			data.len() as u64,
			None,
		)
		.unwrap();
	}

	#[test]
	fn plaintext_restart_deduplication_and_corruption() {
		let root = ScratchDir::new();
		let mut disk = Disk::open(root.to_owned(), LIMIT).unwrap();
		let data = b"album photo private bytes";
		save(&mut disk, "a", data);
		save(&mut disk, "b", data);
		drop(disk);
		assert_eq!(fs::read_dir(&*root).unwrap().count(), 2);
		let path = root.join(digest(data));
		assert_eq!(fs::read(&path).unwrap(), data);
		let mut disk = Disk::open(root.to_owned(), LIMIT).unwrap();
		assert_eq!(disk.read(&digest(b"a"), None).unwrap().0, data);
		fs::write(&path, b"corrupted").unwrap();
		assert!(disk.read(&digest(b"b"), None).is_none());
		save(&mut disk, "b", data);
		assert_eq!(disk.read(&digest(b"b"), None).unwrap().0, data);
	}

	#[test]
	fn bounds_disk_space_and_evicts_least_recently_used() {
		let root = ScratchDir::new();
		let mut disk = Disk::open(root.to_owned(), 12000).unwrap();
		save(&mut disk, "a", &[1; 4500]);
		save(&mut disk, "b", &[2; 4500]);
		let old = root.join(&disk.index[&digest(b"b")].blob);
		fs::OpenOptions::new()
			.write(true)
			.open(old)
			.unwrap()
			.set_modified(SystemTime::UNIX_EPOCH)
			.unwrap();
		assert!(disk.read(&digest(b"a"), None).is_some());
		save(&mut disk, "c", &[3; 4500]);
		assert!(disk.read(&digest(b"b"), None).is_none());
		assert!(disk.read(&digest(b"a"), None).is_some());
		assert!(disk.read(&digest(b"c"), None).is_some());
		let used: u64 = fs::read_dir(&*root)
			.unwrap()
			.map(|e| e.unwrap().metadata().unwrap().len())
			.sum();
		assert!(used <= disk.limit);
		assert!(disk
			.write("x".into(), &[0; 13000], "video/mp4".into(), 13000, None)
			.is_err());
	}

	#[test]
	fn offline_catalog_requires_all_blocks_and_the_same_account() {
		let root = ScratchDir::new();

		let mut disk = Disk::open(root.to_owned(), LIMIT).unwrap();
		let key = digest(b"video");
		let record = SavedItem {
			profile: 1,
			owner: 2,
			album: 3,
			item: 4,
			video: true,
			saved: 5,
			key: key.clone(),
		};
		let first = block_id(&key, 0);
		let last = block_id(&key, 4);
		disk.write(first.clone(), b"abcd", "video/mp4".into(), 7, Some(record))
			.unwrap();
		assert!(disk.catalog(1, 4).is_empty());
		disk.write(last.clone(), b"efg", "video/mp4".into(), 7, None)
			.unwrap();
		drop(disk);
		let mut disk = Disk::open(root.to_owned(), LIMIT).unwrap();
		assert_eq!(disk.catalog(1, 4)[0].key, key);
		assert!(disk.complete(1, &key, 4).unwrap().1);
		assert!(disk.catalog(2, 4).is_empty());
		let file = disk.catalog(1, 4).pop().unwrap();
		fs::remove_file(root.join(&disk.index[&last].blob)).unwrap();
		assert!(disk.catalog(1, 4).is_empty());
		disk.write(first, b"abcdefg", "video/mp4".into(), 7, Some(file))
			.unwrap();
		assert!(!disk.complete(1, &key, 4).unwrap().1);
	}
}
