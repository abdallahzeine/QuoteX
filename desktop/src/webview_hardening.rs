//! Windows WebView2 hardening for release builds:
//! - DevTools off
//! - Browser status bar off
//! - Browser accelerator keys (F5, Ctrl+R, F12, Alt+Left, etc.) off while
//!   preserving standard text-editing shortcuts (Ctrl+C/V/X/A/Z)
//! - Context menu filtered to keep ONLY text-editing actions (Cut, Copy, Paste,
//!   Select All, Undo, Redo) and remove Reload, Back, Forward, Inspect, Save As,
//!   View Source, etc.

use tauri::WebviewWindow;

/// Return true if a WebView2 built-in context menu item name should be kept.
pub fn is_allowed_context_menu_item(name: &str) -> bool {
    matches!(
        name.to_ascii_lowercase().as_str(),
        "cut" | "copy" | "paste" | "pasteandmatchstyle" | "selectall" | "undo" | "redo"
    )
}

#[cfg(windows)]
pub fn apply(window: &WebviewWindow) {
    #[cfg(not(debug_assertions))]
    use webview2_com::Microsoft::Web::WebView2::Win32::{ICoreWebView2Settings3, ICoreWebView2_11};
    #[cfg(not(debug_assertions))]
    use webview2_com::{take_pwstr, ContextMenuRequestedEventHandler};
    #[cfg(not(debug_assertions))]
    use windows_core::{Interface, PWSTR};

    let _ = window.with_webview(|webview| unsafe {
        let controller = webview.controller();
        let Ok(core) = controller.CoreWebView2() else {
            return;
        };

        if let Ok(settings) = core.Settings() {
            let _ = settings.SetIsStatusBarEnabled(false);

            #[cfg(not(debug_assertions))]
            {
                let _ = settings.SetAreDevToolsEnabled(false);
                if let Ok(settings3) = settings.cast::<ICoreWebView2Settings3>() {
                    let _ = settings3.SetAreBrowserAcceleratorKeysEnabled(false);
                }
            }
        }

        // Filter the native WebView2 context menu in release builds so users
        // keep Cut/Copy/Paste/Select All on text & inputs without seeing
        // Reload, Back, Forward, Inspect, or View Source.
        #[cfg(not(debug_assertions))]
        if let Ok(core11) = core.cast::<ICoreWebView2_11>() {
            let handler =
                ContextMenuRequestedEventHandler::create(Box::new(move |_sender, args| {
                    let Some(args) = args else {
                        return Ok(());
                    };
                    let Ok(items) = args.MenuItems() else {
                        return Ok(());
                    };
                    let mut count = 0u32;
                    if items.Count(&mut count).is_err() {
                        return Ok(());
                    }

                    for idx in (0..count).rev() {
                        let Ok(item) = items.GetValueAtIndex(idx) else {
                            continue;
                        };
                        let mut raw_name = PWSTR::null();
                        let keep = if item.Name(&mut raw_name).is_ok() {
                            let name = take_pwstr(raw_name);
                            is_allowed_context_menu_item(&name)
                        } else {
                            false
                        };
                        if !keep {
                            let _ = items.RemoveValueAtIndex(idx);
                        }
                    }

                    // Suppress the popup completely when nothing remains (e.g.
                    // right-clicking empty background with no selection).
                    let mut remaining = 0u32;
                    if items.Count(&mut remaining).is_ok() && remaining == 0 {
                        let _ = args.SetHandled(true);
                    }
                    Ok(())
                }));
            let mut token = 0i64;
            let _ = core11.add_ContextMenuRequested(&handler, &mut token);
        }
    });
}

#[cfg(not(windows))]
pub fn apply(_window: &WebviewWindow) {}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn keeps_editing_context_menu_items_and_drops_browser_navigation_items() {
        for allowed in [
            "cut",
            "copy",
            "paste",
            "pasteAndMatchStyle",
            "selectAll",
            "undo",
            "redo",
        ] {
            assert!(
                is_allowed_context_menu_item(allowed),
                "should allow {allowed}"
            );
        }
        for blocked in [
            "reload",
            "back",
            "forward",
            "inspectElement",
            "saveAs",
            "viewSource",
            "print",
            "share",
            "openLinkInNewWindow",
        ] {
            assert!(
                !is_allowed_context_menu_item(blocked),
                "should block {blocked}"
            );
        }
    }
}
