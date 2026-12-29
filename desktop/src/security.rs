use std::path::Path;
use url::Url;

/// Return true if `url` is the desktop shell's own embedded loading/error UI.
pub fn is_shell_ui_url(url: &Url) -> bool {
    match url.scheme() {
        "tauri" => url.host_str() == Some("localhost"),
        "http" => url.host_str() == Some("tauri.localhost"),
        _ => false,
    }
}

/// Return true if `url` belongs strictly to our active backend on `127.0.0.1:<port>`.
pub fn is_active_backend_url(url: &Url, active_port: Option<u16>) -> bool {
    let Some(port) = active_port else {
        return false;
    };
    url.scheme() == "http"
        && url.host_str() == Some("127.0.0.1")
        && url.port_or_known_default() == Some(port)
}

/// Return true if `url` is a `blob:` URL created by our active backend origin
/// (used for hidden-iframe PDF printing).
pub fn is_backend_blob_url(url: &Url, active_port: Option<u16>) -> bool {
    let Some(port) = active_port else {
        return false;
    };
    if url.scheme() != "blob" {
        return false;
    }
    let expected_prefix = format!("http://127.0.0.1:{port}/");
    url.path().starts_with(&expected_prefix)
}

/// Return true if in-webview navigation to `url` should be permitted.
pub fn is_allowed_navigation(url: &Url, active_port: Option<u16>) -> bool {
    if is_shell_ui_url(url) {
        return true;
    }
    if is_active_backend_url(url, active_port) {
        return true;
    }
    if is_backend_blob_url(url, active_port) {
        return true;
    }
    url.as_str() == "about:blank"
}

/// Return true if `url` is a safe external web link (`http://` or `https://`)
/// outside our own backend that should be opened in the user's normal browser.
pub fn is_external_web_url(url: &Url, active_port: Option<u16>) -> bool {
    if is_shell_ui_url(url) || is_active_backend_url(url, active_port) {
        return false;
    }
    matches!(url.scheme(), "http" | "https") && url.host_str().is_some()
}

/// Open a verified `http://` or `https://` URL in the user's default browser.
pub fn open_external_url(url: &Url) -> Result<(), String> {
    if !matches!(url.scheme(), "http" | "https") {
        return Err("Only http and https links can be opened externally.".to_string());
    }
    #[cfg(windows)]
    {
        shell_open_wide(url.as_str())
    }
    #[cfg(not(windows))]
    {
        let _ = url;
        Err("Unsupported platform".to_string())
    }
}

/// Open an existing local directory (specifically the QuoteX log folder) in Explorer.
pub fn open_folder_in_explorer(dir: &Path) -> Result<(), String> {
    if !dir.is_dir() {
        std::fs::create_dir_all(dir).map_err(|e| format!("Could not create log folder: {e}"))?;
    }
    #[cfg(windows)]
    {
        shell_open_wide(&dir.to_string_lossy())
    }
    #[cfg(not(windows))]
    {
        let _ = dir;
        Err("Unsupported platform".to_string())
    }
}

/// Open a file with the program Windows uses for it.
pub fn open_file(path: &Path) -> Result<(), String> {
    #[cfg(windows)]
    {
        shell_open_wide(&path.to_string_lossy()).map_err(|_| {
            "Windows could not open the file. No program may be set up to open PDFs.".to_string()
        })
    }
    #[cfg(not(windows))]
    {
        let _ = path;
        Err("Unsupported platform".to_string())
    }
}

/// Open the file's folder in Explorer with the file selected.
pub fn show_in_folder(path: &Path) -> Result<(), String> {
    #[cfg(windows)]
    {
        use std::ffi::OsString;
        use std::os::windows::process::CommandExt;

        // Explorer wants exactly `/select,"path"`; a Windows path holds no quotes.
        let mut argument = OsString::from("/select,\"");
        argument.push(path);
        argument.push("\"");
        let windows = std::env::var_os("SystemRoot").unwrap_or_else(|| "C:\\Windows".into());
        std::process::Command::new(Path::new(&windows).join("explorer.exe"))
            .raw_arg(argument)
            .spawn()
            .map(|_| ())
            .map_err(|e| format!("Could not open the folder: {e}"))
    }
    #[cfg(not(windows))]
    {
        let _ = path;
        Err("Unsupported platform".to_string())
    }
}

#[cfg(windows)]
fn shell_open_wide(target: &str) -> Result<(), String> {
    use std::ffi::OsStr;
    use std::os::windows::ffi::OsStrExt;
    use std::ptr;
    use windows_sys::Win32::UI::Shell::ShellExecuteW;
    use windows_sys::Win32::UI::WindowsAndMessaging::SW_SHOWNORMAL;

    let verb: Vec<u16> = OsStr::new("open").encode_wide().chain(Some(0)).collect();
    let file: Vec<u16> = OsStr::new(target).encode_wide().chain(Some(0)).collect();

    let result = unsafe {
        ShellExecuteW(
            ptr::null_mut(),
            verb.as_ptr(),
            file.as_ptr(),
            ptr::null(),
            ptr::null(),
            SW_SHOWNORMAL,
        )
    };
    if (result as isize) <= 32 {
        Err(format!(
            "Windows ShellExecuteW failed (code {})",
            result as isize
        ))
    } else {
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn allows_only_shell_ui_active_backend_and_backend_blobs() {
        let port = Some(18473);
        assert!(is_allowed_navigation(
            &Url::parse("http://tauri.localhost/index.html").unwrap(),
            port
        ));
        assert!(is_allowed_navigation(
            &Url::parse("tauri://localhost/index.html").unwrap(),
            port
        ));
        assert!(is_allowed_navigation(
            &Url::parse("http://127.0.0.1:18473/quotes/5/").unwrap(),
            port
        ));
        assert!(is_allowed_navigation(
            &Url::parse("blob:http://127.0.0.1:18473/550e8400-e29b-41d4-a716-446655440000")
                .unwrap(),
            port
        ));
        assert!(is_allowed_navigation(
            &Url::parse("about:blank").unwrap(),
            port
        ));

        // Block other ports, external sites, file://, javascript:
        assert!(!is_allowed_navigation(
            &Url::parse("http://127.0.0.1:9999/").unwrap(),
            port
        ));
        assert!(!is_allowed_navigation(
            &Url::parse("https://example.com/").unwrap(),
            port
        ));
        assert!(!is_allowed_navigation(
            &Url::parse("file:///C:/Windows/win.ini").unwrap(),
            port
        ));
    }

    #[test]
    fn identifies_external_http_links_safely() {
        let port = Some(18473);
        assert!(is_external_web_url(
            &Url::parse("https://northwind.example").unwrap(),
            port
        ));
        assert!(!is_external_web_url(
            &Url::parse("http://127.0.0.1:18473/quotes/").unwrap(),
            port
        ));
        assert!(!is_external_web_url(
            &Url::parse("file:///C:/Windows/notepad.exe").unwrap(),
            port
        ));
        assert!(!is_external_web_url(
            &Url::parse("blob:http://127.0.0.1:18473/abc").unwrap(),
            port
        ));
    }
}
