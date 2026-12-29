//! Saving a PDF where the user chooses, through Windows' own "Save as" window.

use crate::paths::{resolve_downloads_dir, sanitize_pdf_filename, test_save_dir};
use std::fs;
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use tauri::WebviewWindow;

/// Holds the folder of the last save, in the data folder.
const FOLDER_FILE: &str = "save-folder.json";

/// The PDFs saved since the app started. The page can only have these opened,
/// and names one by its number here, never by a path.
#[derive(Default)]
pub struct SavedPdfs(Mutex<Vec<PathBuf>>);

impl SavedPdfs {
    pub fn add(&self, path: PathBuf) -> usize {
        let mut paths = self.0.lock().unwrap_or_else(|poisoned| poisoned.into_inner());
        paths.push(path);
        paths.len() - 1
    }

    /// The file saved under `id`, if it is still there.
    pub fn get(&self, id: usize) -> Result<PathBuf, String> {
        let path = self
            .0
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
            .get(id)
            .cloned()
            .ok_or_else(|| "Permission denied.".to_string())?;
        if path.is_file() {
            Ok(path)
        } else {
            Err("That file is no longer there. It was moved, renamed or deleted.".to_string())
        }
    }
}

/// Ask where to save and write the PDF there. `None` means the user cancelled.
///
/// Blocks while the dialog is open, so keep it off the main thread.
pub fn save(
    window: &WebviewWindow,
    data_dir: &Path,
    raw_file_name: &str,
    bytes: &[u8],
) -> Result<Option<PathBuf>, String> {
    let file_name = sanitize_pdf_filename(raw_file_name);

    // Lets scripted checks save without a dialog.
    if let Some(folder) = test_save_dir() {
        let destination = folder.join(file_name);
        fs::create_dir_all(&folder).map_err(|e| save_error(&destination, &e, false))?;
        write_replacing(&destination, bytes)?;
        return Ok(Some(destination));
    }

    let folder = start_folder(data_dir, resolve_downloads_dir());
    let Some(destination) = choose_destination(&folder, &file_name, |folder, name| {
        ask_windows(window, folder, name)
    }) else {
        return Ok(None);
    };
    write_replacing(&destination, bytes)?;
    if let Some(folder) = destination.parent() {
        remember_folder(data_dir, folder);
    }
    Ok(Some(destination))
}

#[cfg(windows)]
fn ask_windows(window: &WebviewWindow, folder: &Path, file_name: &str) -> Option<PathBuf> {
    rfd::FileDialog::new()
        .set_parent(window)
        .add_filter("PDF", &["pdf"])
        .set_directory(folder)
        .set_file_name(file_name)
        .save_file()
}

#[cfg(not(windows))]
fn ask_windows(_window: &WebviewWindow, _folder: &Path, _file_name: &str) -> Option<PathBuf> {
    None
}

/// Where the dialog opens: the folder used last time, else Downloads.
fn start_folder(data_dir: &Path, downloads: PathBuf) -> PathBuf {
    fs::read_to_string(data_dir.join(FOLDER_FILE))
        .ok()
        .and_then(|raw| serde_json::from_str::<PathBuf>(&raw).ok())
        .filter(|folder| folder.is_dir())
        .unwrap_or(downloads)
}

fn remember_folder(data_dir: &Path, folder: &Path) {
    if let Ok(json) = serde_json::to_string(folder) {
        let _ = fs::write(data_dir.join(FOLDER_FILE), json);
    }
}

/// Ask until the answer is a `.pdf` that may be written.
///
/// Windows only asks "replace?" about the name it was given. So when adding the
/// missing `.pdf` lands on an existing file, ask again with that name filled in.
fn choose_destination(
    folder: &Path,
    file_name: &str,
    mut ask: impl FnMut(&Path, &str) -> Option<PathBuf>,
) -> Option<PathBuf> {
    let mut folder = folder.to_path_buf();
    let mut file_name = file_name.to_string();
    loop {
        let picked = ask(&folder, &file_name)?;
        if picked
            .extension()
            .is_some_and(|ext| ext.eq_ignore_ascii_case("pdf"))
        {
            return Some(picked);
        }
        let mut name = picked.file_name()?.to_os_string();
        name.push(".pdf");
        let with_ending = picked.with_file_name(&name);
        if !with_ending.exists() {
            return Some(with_ending);
        }
        folder = with_ending.parent()?.to_path_buf();
        file_name = name.to_string_lossy().into_owned();
    }
}

/// Write through a temporary file beside `destination`, so that a failed save
/// leaves whatever was there untouched.
fn write_replacing(destination: &Path, bytes: &[u8]) -> Result<(), String> {
    let existed = destination.exists();
    let temp = destination.with_file_name(format!(".quotex-save-{}.tmp", std::process::id()));
    fs::File::create(&temp)
        .and_then(|mut file| {
            file.write_all(bytes)?;
            file.sync_all()
        })
        .and_then(|()| fs::rename(&temp, destination))
        .map_err(|error| {
            let _ = fs::remove_file(&temp);
            save_error(destination, &error, existed)
        })
}

/// What went wrong, in words the person saving can act on.
fn save_error(destination: &Path, error: &io::Error, existed: bool) -> String {
    const SHARING_VIOLATION: i32 = 32;
    const LOCK_VIOLATION: i32 = 33;

    let name = destination
        .file_name()
        .unwrap_or(destination.as_os_str())
        .to_string_lossy();
    let reason = if error.kind() == io::ErrorKind::PermissionDenied
        || matches!(
            error.raw_os_error(),
            Some(SHARING_VIOLATION | LOCK_VIOLATION)
        ) {
        "the file is open in another program, or Windows does not allow saving in that folder"
            .to_string()
    } else if error.kind() == io::ErrorKind::StorageFull {
        "there is not enough space on the drive".to_string()
    } else {
        error.to_string()
    };
    let kept = if existed {
        " The old file is unchanged."
    } else {
        ""
    };
    format!("Could not save {name}: {reason}.{kept}")
}

#[cfg(test)]
mod tests {
    use super::*;

    /// An empty folder of this test's own.
    fn scratch(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("quotex-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    fn names_in(dir: &Path) -> Vec<String> {
        let mut names: Vec<String> = fs::read_dir(dir)
            .unwrap()
            .map(|entry| entry.unwrap().file_name().to_string_lossy().into_owned())
            .collect();
        names.sort();
        names
    }

    #[test]
    fn opens_in_the_folder_used_last_time_while_it_exists() {
        let data = scratch("folder");
        let downloads = data.join("Downloads");
        assert_eq!(start_folder(&data, downloads.clone()), downloads);

        let chosen = data.join("عروض");
        fs::create_dir(&chosen).unwrap();
        remember_folder(&data, &chosen);
        assert_eq!(start_folder(&data, downloads.clone()), chosen);

        fs::remove_dir(&chosen).unwrap();
        assert_eq!(start_folder(&data, downloads.clone()), downloads);

        let _ = fs::remove_dir_all(&data);
    }

    #[test]
    fn keeps_a_pdf_name_as_chosen_and_adds_a_missing_ending() {
        let dir = scratch("ending");
        let pick = |name: &str| {
            let picked = dir.join(name);
            choose_destination(&dir, "Quote.pdf", |_, _| Some(picked.clone()))
        };

        assert_eq!(pick("عرض سعر.PDF"), Some(dir.join("عرض سعر.PDF")));
        assert_eq!(pick("Quote"), Some(dir.join("Quote.pdf")));
        assert_eq!(pick("Quote.v2"), Some(dir.join("Quote.v2.pdf")));
        assert_eq!(choose_destination(&dir, "Quote.pdf", |_, _| None), None);

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn asks_again_rather_than_overwrite_a_file_the_user_was_not_asked_about() {
        let dir = scratch("overwrite");
        fs::write(dir.join("notes.txt.pdf"), b"keep").unwrap();

        let mut asked = Vec::new();
        let chosen = choose_destination(&dir, "Quote.pdf", |_, name| {
            asked.push(name.to_string());
            // First a name without the ending, then Windows' dialog again.
            (asked.len() == 1).then(|| dir.join("notes.txt"))
        });

        assert_eq!(chosen, None);
        assert_eq!(asked, ["Quote.pdf", "notes.txt.pdf"]);
        assert_eq!(fs::read(dir.join("notes.txt.pdf")).unwrap(), b"keep");

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn replaces_an_existing_file_and_leaves_no_temporary_one() {
        let dir = scratch("replace");
        let destination = dir.join("عرض سعر-1.pdf");

        write_replacing(&destination, b"first").unwrap();
        write_replacing(&destination, b"second").unwrap();

        assert_eq!(fs::read(&destination).unwrap(), b"second");
        assert_eq!(names_in(&dir), ["عرض سعر-1.pdf"]);

        let _ = fs::remove_dir_all(&dir);
    }

    #[cfg(windows)]
    #[test]
    fn keeps_the_old_file_when_another_program_holds_it() {
        use std::os::windows::fs::OpenOptionsExt;

        let dir = scratch("locked");
        let destination = dir.join("Quote.pdf");
        fs::write(&destination, b"old").unwrap();
        // Shared with nobody, as a PDF reader may hold it.
        let holder = fs::OpenOptions::new()
            .read(true)
            .share_mode(0)
            .open(&destination)
            .unwrap();

        let message = write_replacing(&destination, b"new").unwrap_err();
        drop(holder);

        assert!(message.contains("open in another program"), "{message}");
        assert!(message.ends_with("The old file is unchanged."), "{message}");
        assert_eq!(fs::read(&destination).unwrap(), b"old");
        assert_eq!(names_in(&dir), ["Quote.pdf"]);

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn opens_only_what_it_saved_and_only_while_it_is_there() {
        let dir = scratch("saved");
        let file = dir.join("عرض سعر.pdf");
        fs::write(&file, b"pdf").unwrap();
        let saved = SavedPdfs::default();

        assert_eq!(saved.get(0), Err("Permission denied.".to_string()));
        let id = saved.add(file.clone());
        assert_eq!(saved.get(id), Ok(file.clone()));
        assert!(saved.get(id + 1).is_err());

        fs::remove_file(&file).unwrap();
        assert!(saved.get(id).unwrap_err().contains("no longer there"));

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn says_why_a_save_failed() {
        let full = io::Error::from(io::ErrorKind::StorageFull);
        assert_eq!(
            save_error(Path::new("Quote.pdf"), &full, false),
            "Could not save Quote.pdf: there is not enough space on the drive."
        );
    }
}
