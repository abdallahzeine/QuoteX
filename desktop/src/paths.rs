use std::env;
use std::path::PathBuf;

/// Extract an optional `--data-dir <path>` or `--data-dir=<path>` CLI flag.
pub fn parse_data_dir_arg<I, S>(args: I) -> Option<PathBuf>
where
    I: IntoIterator<Item = S>,
    S: AsRef<str>,
{
    let mut iter = args.into_iter().skip(1);
    while let Some(arg) = iter.next() {
        let s = arg.as_ref();
        if s == "--data-dir" {
            if let Some(val) = iter.next() {
                let trimmed = val.as_ref().trim();
                if !trimmed.is_empty() {
                    return Some(PathBuf::from(trimmed));
                }
            }
        } else if let Some(val) = s.strip_prefix("--data-dir=") {
            let trimmed = val.trim();
            if !trimmed.is_empty() {
                return Some(PathBuf::from(trimmed));
            }
        }
    }
    None
}

/// Resolve the user data directory using the same rules as `main/paths.py`.
///
/// Precedence:
/// 1. `--data-dir` CLI argument
/// 2. `QUOTEX_DATA_DIR` environment variable
/// 3. `%LOCALAPPDATA%\QuoteX\data`
/// 4. Safe fallback under `%USERPROFILE%\AppData\Local\QuoteX\data`
pub fn resolve_data_dir() -> PathBuf {
    if let Some(cli) = parse_data_dir_arg(env::args()) {
        return normalize_path(cli);
    }
    resolve_data_dir_from_env(|key| env::var(key).ok())
}

pub fn resolve_data_dir_from_env<F>(get_env: F) -> PathBuf
where
    F: Fn(&str) -> Option<String>,
{
    if let Some(override_dir) = get_env("QUOTEX_DATA_DIR") {
        let trimmed = override_dir.trim();
        if !trimmed.is_empty() {
            return normalize_path(PathBuf::from(trimmed));
        }
    }

    if let Some(local_app_data) = get_env("LOCALAPPDATA") {
        let trimmed = local_app_data.trim();
        if !trimmed.is_empty() {
            return normalize_path(PathBuf::from(trimmed).join("QuoteX").join("data"));
        }
    }

    if let Some(profile) = get_env("USERPROFILE") {
        let trimmed = profile.trim();
        if !trimmed.is_empty() {
            return normalize_path(
                PathBuf::from(trimmed)
                    .join("AppData")
                    .join("Local")
                    .join("QuoteX")
                    .join("data"),
            );
        }
    }

    normalize_path(PathBuf::from("QuoteX").join("data"))
}

fn normalize_path(path: PathBuf) -> PathBuf {
    if path.is_absolute() {
        path
    } else if let Ok(cwd) = env::current_dir() {
        cwd.join(path)
    } else {
        path
    }
}

/// The `QUOTEX_DOWNLOADS_DIR` test hook: PDFs are saved there without asking.
pub fn test_save_dir() -> Option<PathBuf> {
    let dir = env::var("QUOTEX_DOWNLOADS_DIR").ok()?;
    let trimmed = dir.trim();
    (!trimmed.is_empty()).then(|| normalize_path(PathBuf::from(trimmed)))
}

/// Resolve the user's Downloads folder.
pub fn resolve_downloads_dir() -> PathBuf {
    #[cfg(windows)]
    if let Some(dir) = windows_known_downloads_dir() {
        return dir;
    }

    if let Ok(profile) = env::var("USERPROFILE") {
        let trimmed = profile.trim();
        if !trimmed.is_empty() {
            return PathBuf::from(trimmed).join("Downloads");
        }
    }

    env::temp_dir()
}

#[cfg(windows)]
fn windows_known_downloads_dir() -> Option<PathBuf> {
    use std::ffi::OsString;
    use std::os::windows::ffi::OsStringExt;
    use std::ptr;
    use windows_sys::Win32::System::Com::CoTaskMemFree;
    use windows_sys::Win32::UI::Shell::{FOLDERID_Downloads, SHGetKnownFolderPath};

    unsafe {
        let mut raw_ptr: windows_sys::core::PWSTR = ptr::null_mut();
        let hr = SHGetKnownFolderPath(&FOLDERID_Downloads, 0, ptr::null_mut(), &mut raw_ptr);
        if hr != 0 || raw_ptr.is_null() {
            return None;
        }
        let mut len = 0usize;
        while *raw_ptr.add(len) != 0 {
            len += 1;
        }
        let slice = std::slice::from_raw_parts(raw_ptr, len);
        let path = PathBuf::from(OsString::from_wide(slice));
        CoTaskMemFree(raw_ptr as *const _);
        if path.as_os_str().is_empty() {
            None
        } else {
            Some(path)
        }
    }
}

const WINDOWS_RESERVED_NAMES: &[&str] = &[
    "CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8",
    "COM9", "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
];

/// Sanitize a user-facing PDF filename while preserving Arabic and other Unicode characters.
pub fn sanitize_pdf_filename(raw: &str) -> String {
    // Strip any directory component first.
    let base = raw.rsplit(['/', '\\']).next().unwrap_or("").trim();

    let mut cleaned: String = base
        .chars()
        .filter(|c| {
            !c.is_control() && !matches!(c, '<' | '>' | ':' | '"' | '/' | '\\' | '|' | '?' | '*')
        })
        .collect();

    cleaned = cleaned
        .trim_matches(|c: char| c.is_whitespace() || c == '.')
        .to_string();

    // Remove trailing .pdf (case-insensitive) to normalize stem cleanly.
    let lower = cleaned.to_ascii_lowercase();
    let stem = if lower.ends_with(".pdf") && cleaned.len() > 4 {
        cleaned[..cleaned.len() - 4]
            .trim_matches(|c: char| c.is_whitespace() || c == '.')
            .to_string()
    } else {
        cleaned
    };

    // Cap stem length by character count so paths stay well under MAX_PATH.
    let mut stem: String = stem.chars().take(140).collect();
    stem = stem
        .trim_matches(|c: char| c.is_whitespace() || c == '.')
        .to_string();

    if stem.is_empty() {
        stem = "document".to_string();
    } else if WINDOWS_RESERVED_NAMES
        .iter()
        .any(|reserved| stem.eq_ignore_ascii_case(reserved))
    {
        stem = format!("_{stem}");
    }

    format!("{stem}.pdf")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_data_dir_cli_variants() {
        assert_eq!(
            parse_data_dir_arg(["QuoteX.exe", "--data-dir", r"C:\tmp\qx"]),
            Some(PathBuf::from(r"C:\tmp\qx"))
        );
        assert_eq!(
            parse_data_dir_arg(["QuoteX.exe", r"--data-dir=C:\tmp\qx2"]),
            Some(PathBuf::from(r"C:\tmp\qx2"))
        );
        assert_eq!(parse_data_dir_arg(["QuoteX.exe"]), None);
    }

    #[test]
    fn resolves_data_dir_precedence() {
        let env_override = resolve_data_dir_from_env(|k| match k {
            "QUOTEX_DATA_DIR" => Some(r"C:\custom\data".into()),
            "LOCALAPPDATA" => Some(r"C:\Users\Alice\AppData\Local".into()),
            _ => None,
        });
        assert_eq!(env_override, PathBuf::from(r"C:\custom\data"));

        let default_local = resolve_data_dir_from_env(|k| match k {
            "LOCALAPPDATA" => Some(r"C:\Users\Alice\AppData\Local".into()),
            _ => None,
        });
        assert_eq!(
            default_local,
            PathBuf::from(r"C:\Users\Alice\AppData\Local\QuoteX\data")
        );
    }

    #[test]
    fn sanitizes_pdf_filenames_and_preserves_arabic() {
        assert_eq!(
            sanitize_pdf_filename("Quotation-Q-12-شركة النور.pdf"),
            "Quotation-Q-12-شركة النور.pdf"
        );
        assert_eq!(sanitize_pdf_filename(r"../../evil/CON.pdf"), "_CON.pdf");
        assert_eq!(sanitize_pdf_filename("Quote:1*2?3<4>.pdf"), "Quote1234.pdf");
        assert_eq!(sanitize_pdf_filename("   "), "document.pdf");
        assert_eq!(sanitize_pdf_filename("Report"), "Report.pdf");
    }
}
