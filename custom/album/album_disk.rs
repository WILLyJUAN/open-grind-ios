//! Serialized by the media proxy. The index and the payloads use distinct
//! authenticated names. Only opaque digests appear in the directory.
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
}

type Index = BTreeMap<String, Entry>;

pub(crate) struct Disk {
	root: PathBuf,
	key: SealingKey,
	index: Index,
	limit: u64,
}

pub(crate) fn digest(bytes: &[u8]) -> String {
	format!("{:x}", Sha256::digest(bytes))
}

impl Disk {
	pub(crate) fn connect(root: PathBuf) -> Option<Self> {
		if cfg!(demo) || super::init_keyring() != super::StorageBackend::Keyring
		{
			return None;
		}
		let entry = super::entry(KEY_NAME).ok()?;
		let key = match entry.get_secret() {
			Ok(bytes) => SealingKey::from_bytes(&bytes)?,
			Err(keyring_core::Error::NoEntry) => {
				let key = SealingKey::generate();
				entry.set_secret(key.as_bytes()).ok()?;
				key
			}
			Err(_) => return None,
		};
		Self::open(root, key, LIMIT).ok()
	}

	fn open(root: PathBuf, key: SealingKey, limit: u64) -> io::Result<Self> {
		fs::create_dir_all(&root)?;
		let path = root.join(INDEX);
		let index = match fs::metadata(&path) {
			Ok(meta) if meta.len() <= MAX_INDEX => key
				.open(INDEX, &fs::read(path)?)
				.and_then(|data| serde_json::from_slice(&data).ok())
				.unwrap_or_default(),
			Ok(_) => Index::new(),
			Err(e) if e.kind() == io::ErrorKind::NotFound => Index::new(),
			Err(e) => return Err(e),
		};
		let mut disk = Self {
			root,
			key,
			index,
			limit,
		};
		disk.reserve(0, "")?;
		Ok(disk)
	}

	pub(crate) fn read(&mut self, id: &str) -> Option<(Vec<u8>, String, u64)> {
		let entry = self.index.get(id)?;
		let path = self.root.join(&entry.blob);
		if fs::metadata(&path).ok()?.len() > 16 * 1024 * 1024 + 64 {
			let _ = fs::remove_file(&path);
			return None;
		}
		let data = fs::read(&path).ok()?;
		if let Some(bytes) = self.key.open(&entry.blob, &data) {
			if let Ok(file) = fs::File::open(path) {
				let _ = file.set_modified(SystemTime::now());
			}
			return Some((bytes, entry.mime.clone(), entry.total));
		}
		// A damaged object must not prevent a fresh download from replacing it.
		let _ = fs::remove_file(path);
		None
	}

	// Account for the existing index and atomic replacement files before writing.
	// A crash between blob and index commits only leaves unreachable ciphertext.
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
	) -> io::Result<()> {
		if bytes.is_empty()
			|| bytes.len() as u64 > self.limit
			|| mime.len() > 255
		{
			return Err(io::Error::other("invalid album block"));
		}
		let mut hash = Sha256::new();
		hash.update(Sha256::digest(self.key.as_bytes()));
		hash.update(bytes);
		let blob = format!("{:x}", hash.finalize());
		let path = self.root.join(&blob);
		let payload = if path.try_exists()?
			&& fs::read(&path)
				.ok()
				.and_then(|data| self.key.open(&blob, &data))
				.is_some()
		{
			None
		} else {
			Some(self.key.seal(&blob, bytes).map_err(io::Error::other)?)
		};
		let old_size = serde_json::to_vec(&self.index)?.len() as u64;
		let incoming = payload.as_ref().map_or(0, |data| data.len() as u64);
		self.reserve(incoming + old_size + 1024, &blob)?;
		if let Some(data) = payload {
			replace_private(&path, &data)?;
		}
		self.index.insert(id, Entry { blob, mime, total });
		let encoded = serde_json::to_vec(&self.index)?;
		let index = self.key.seal(INDEX, &encoded).map_err(io::Error::other)?;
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

	fn save(disk: &mut Disk, id: &str, data: &[u8]) {
		disk.write(
			digest(id.as_bytes()),
			data,
			"image/jpeg".into(),
			data.len() as u64,
		)
		.unwrap();
	}

	#[test]
	fn restart_deduplication_tamper_and_lost_key() {
		let root = ScratchDir::new();
		let key = SealingKey::generate();
		let mut disk = Disk::open(
			root.to_owned(),
			SealingKey::from_bytes(key.as_bytes()).unwrap(),
			LIMIT,
		)
		.unwrap();
		let data = b"album photo private bytes";
		save(&mut disk, "a", data);
		save(&mut disk, "b", data);
		drop(disk);
		assert_eq!(fs::read_dir(&*root).unwrap().count(), 2);
		for file in fs::read_dir(&*root).unwrap() {
			assert!(!fs::read(file.unwrap().path())
				.unwrap()
				.windows(data.len())
				.any(|w| w == data));
		}
		let mut disk = Disk::open(root.to_owned(), key, LIMIT).unwrap();
		assert_eq!(disk.read(&digest(b"a")).unwrap().0, data);
		let path = root.join(&disk.index[&digest(b"b")].blob);
		let mut broken = fs::read(&path).unwrap();
		broken[15] ^= 1;
		fs::write(path, broken).unwrap();
		assert!(disk.read(&digest(b"b")).is_none());
		save(&mut disk, "b", data);
		assert_eq!(disk.read(&digest(b"b")).unwrap().0, data);
		let mut disk =
			Disk::open(root.to_owned(), SealingKey::generate(), LIMIT).unwrap();
		assert!(disk.read(&digest(b"a")).is_none());
	}

	#[test]
	fn bounds_ciphertext_and_evicts_least_recently_used() {
		let root = ScratchDir::new();
		let mut disk =
			Disk::open(root.to_owned(), SealingKey::generate(), 12000).unwrap();
		save(&mut disk, "a", &[1; 4500]);
		save(&mut disk, "b", &[2; 4500]);
		let old = root.join(&disk.index[&digest(b"b")].blob);
		fs::OpenOptions::new()
			.write(true)
			.open(old)
			.unwrap()
			.set_modified(SystemTime::UNIX_EPOCH)
			.unwrap();
		assert!(disk.read(&digest(b"a")).is_some());
		save(&mut disk, "c", &[3; 4500]);
		assert!(disk.read(&digest(b"b")).is_none());
		assert!(disk.read(&digest(b"a")).is_some());
		assert!(disk.read(&digest(b"c")).is_some());
		let used: u64 = fs::read_dir(&*root)
			.unwrap()
			.map(|e| e.unwrap().metadata().unwrap().len())
			.sum();
		assert!(used <= disk.limit);
		assert!(disk
			.write("x".into(), &[0; 13000], "video/mp4".into(), 13000)
			.is_err());
	}
}
