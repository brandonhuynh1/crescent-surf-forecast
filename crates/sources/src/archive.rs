//! Raw-file archive: saves downloaded bytes unchanged and records them in a manifest.
//!
//! Files land in `<root>/<source>/<station>/<sha256 prefix>_<name>`. The name
//! carries the content hash, so a re-run that downloads identical bytes finds
//! the entry in the manifest and writes nothing.

use std::collections::HashSet;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};

use anyhow::{Context, Result};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use time::format_description::well_known::Rfc3339;
use time::OffsetDateTime;

const MANIFEST: &str = "manifest.jsonl";

#[derive(Debug, Serialize, Deserialize)]
pub struct Entry {
    pub path: String,
    pub url: String,
    pub fetched_at: String,
    pub sha256: String,
}

#[derive(Debug, PartialEq, Eq)]
pub enum Outcome {
    Saved(PathBuf),
    Skipped,
}

pub struct Archive {
    root: PathBuf,
    known: HashSet<String>,
}

impl Archive {
    /// Opens the archive at `root`, loading any existing manifest.
    pub fn open(root: impl Into<PathBuf>) -> Result<Self> {
        let root = root.into();
        let manifest = root.join(MANIFEST);
        let mut known = HashSet::new();
        if manifest.exists() {
            let text = fs::read_to_string(&manifest)
                .with_context(|| format!("reading {}", manifest.display()))?;
            for line in text.lines().filter(|l| !l.trim().is_empty()) {
                let entry: Entry = serde_json::from_str(line)
                    .with_context(|| format!("parsing manifest line {line:?}"))?;
                known.insert(entry.path);
            }
        }
        Ok(Self { root, known })
    }

    /// Saves `bytes` unchanged unless the manifest already lists them.
    pub fn store(
        &mut self,
        source: &str,
        station: &str,
        name: &str,
        url: &str,
        bytes: &[u8],
    ) -> Result<Outcome> {
        let sha256 = hex(&Sha256::digest(bytes));
        let rel = format!("{source}/{station}/{}_{name}", &sha256[..12]);
        if self.known.contains(&rel) {
            return Ok(Outcome::Skipped);
        }
        let path = self.root.join(&rel);
        fs::create_dir_all(path.parent().expect("path has a parent"))?;
        fs::write(&path, bytes).with_context(|| format!("writing {}", path.display()))?;

        let entry = Entry {
            path: rel.clone(),
            url: url.to_string(),
            fetched_at: OffsetDateTime::now_utc().format(&Rfc3339)?,
            sha256,
        };
        let mut manifest = OpenOptions::new()
            .create(true)
            .append(true)
            .open(self.root.join(MANIFEST))?;
        writeln!(manifest, "{}", serde_json::to_string(&entry)?)?;
        self.known.insert(rel);
        Ok(Outcome::Saved(path))
    }

    pub fn root(&self) -> &Path {
        &self.root
    }
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn saves_bytes_unchanged_and_records_manifest() {
        let dir = tempfile::tempdir().unwrap();
        let mut a = Archive::open(dir.path()).unwrap();
        let body = b"#YY  MM\r\n2026 12\n";
        let out = a.store("ndbc", "46087", "46087.spec", "https://x/46087.spec", body);
        let Outcome::Saved(path) = out.unwrap() else {
            panic!("expected Saved");
        };
        assert_eq!(fs::read(&path).unwrap(), body);
        assert!(path.starts_with(dir.path().join("ndbc/46087")));

        let text = fs::read_to_string(dir.path().join(MANIFEST)).unwrap();
        let entry: Entry = serde_json::from_str(text.trim()).unwrap();
        assert_eq!(entry.url, "https://x/46087.spec");
        assert_eq!(entry.sha256.len(), 64);
        assert!(entry.fetched_at.ends_with('Z'));
    }

    #[test]
    fn rerun_skips_files_already_in_manifest() {
        let dir = tempfile::tempdir().unwrap();
        let args = ("ndbc", "46087", "46087.spec", "https://x/46087.spec");
        let store =
            |a: &mut Archive, body: &[u8]| a.store(args.0, args.1, args.2, args.3, body).unwrap();
        let mut a = Archive::open(dir.path()).unwrap();
        assert!(matches!(store(&mut a, b"one"), Outcome::Saved(_)));
        assert_eq!(store(&mut a, b"one"), Outcome::Skipped);

        let mut reopened = Archive::open(dir.path()).unwrap();
        assert_eq!(store(&mut reopened, b"one"), Outcome::Skipped);
        assert!(matches!(store(&mut reopened, b"two"), Outcome::Saved(_)));

        let text = fs::read_to_string(dir.path().join(MANIFEST)).unwrap();
        assert_eq!(text.lines().count(), 2);
    }
}
