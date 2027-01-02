use std::{
    collections::{BTreeMap, BTreeSet},
    fs, io,
    path::Path,
};

use crate::{
    model::Session,
    pattern::{FileNamePattern, SkipReason},
};

/// What the names in the notes folder say. Each visible file is in exactly one of the two.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Scan {
    pub sessions: BTreeSet<Session>,
    /// The other files by name.
    pub skipped: BTreeMap<String, SkipReason>,
}

/// Reads the names of the files directly in `folder`, without opening them.
///
/// # Errors
///
/// Fails if the folder can't be read.
pub fn scan_notes(folder: &Path, pattern: &FileNamePattern) -> io::Result<Scan> {
    let mut scan = Scan { sessions: BTreeSet::new(), skipped: BTreeMap::new() };
    for entry in fs::read_dir(folder)? {
        let entry = entry?;
        let file_name = entry.file_name().to_string_lossy().into_owned();
        if entry.file_type()?.is_dir() || file_name.starts_with('.') {
            continue;
        }
        match pattern.parse_session(&file_name) {
            Ok(session) => _ = scan.sessions.insert(session),
            Err(reason) => _ = scan.skipped.insert(file_name, reason),
        }
    }
    Ok(scan)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::pattern::DEFAULT_PATTERN;

    #[test]
    fn sorts_files_into_sessions_and_skipped() {
        let folder = tempfile::tempdir().unwrap();
        for file_name in ["K-5-14-09-26.md", "K-6-21-09-26.md", "K-7-31-09-26.md", "shopping.md", ".DS_Store"] {
            fs::write(folder.path().join(file_name), "").unwrap();
        }
        fs::create_dir(folder.path().join("K-8-28-09-26.md")).unwrap();

        let scan = scan_notes(folder.path(), &DEFAULT_PATTERN.to_owned().try_into().unwrap()).unwrap();

        let found: Vec<&str> = scan.sessions.iter().map(|session| session.file_name.as_str()).collect();
        assert_eq!(found, ["K-5-14-09-26.md", "K-6-21-09-26.md"]);
        let skipped = [("K-7-31-09-26.md", SkipReason::NoSuchDate), ("shopping.md", SkipReason::DoesNotFit)];
        assert_eq!(scan.skipped, skipped.map(|(file_name, reason)| (file_name.to_owned(), reason)).into());
    }

    #[test]
    fn fails_if_the_folder_is_missing() {
        let folder = tempfile::tempdir().unwrap();
        let pattern = DEFAULT_PATTERN.to_owned().try_into().unwrap();
        assert!(scan_notes(&folder.path().join("missing"), &pattern).is_err());
    }
}
