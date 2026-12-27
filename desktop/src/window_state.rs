//! Remembers where the main window was, using Windows' own window placement:
//! it keeps the normal size while maximized, works in physical pixels at any
//! display scale, and moves a window back on screen if its monitor is gone.

use serde::{Deserialize, Serialize};
use std::fs;
use std::path::Path;

pub const DEFAULT_WIDTH: u32 = 1280;
pub const DEFAULT_HEIGHT: u32 = 820;
pub const MIN_WIDTH: u32 = 960;
pub const MIN_HEIGHT: u32 = 640;

/// The window's normal (not maximized) rectangle, and whether it is maximized.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct WindowState {
    pub left: i32,
    pub top: i32,
    pub right: i32,
    pub bottom: i32,
    pub maximized: bool,
}

pub fn load_window_state(data_dir: &Path) -> Option<WindowState> {
    let raw = fs::read_to_string(data_dir.join("window-state.json")).ok()?;
    let state: WindowState = serde_json::from_str(&raw).ok()?;
    (state.right > state.left && state.bottom > state.top).then_some(state)
}

pub fn save_window_state(data_dir: &Path, state: &WindowState) {
    if let Ok(json) = serde_json::to_string_pretty(state) {
        let _ = fs::write(data_dir.join("window-state.json"), json);
    }
}

#[cfg(windows)]
pub fn capture(window: &tauri::WebviewWindow) -> Option<WindowState> {
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        GetWindowPlacement, SW_SHOWMAXIMIZED, SW_SHOWMINIMIZED, WINDOWPLACEMENT,
        WPF_RESTORETOMAXIMIZED,
    };

    let hwnd = window.hwnd().ok()?;
    let mut placement: WINDOWPLACEMENT = unsafe { std::mem::zeroed() };
    placement.length = std::mem::size_of::<WINDOWPLACEMENT>() as u32;
    if unsafe { GetWindowPlacement(hwnd.0, &mut placement) } == 0 {
        return None;
    }
    let show = placement.showCmd as i32;
    let rect = placement.rcNormalPosition;
    Some(WindowState {
        left: rect.left,
        top: rect.top,
        right: rect.right,
        bottom: rect.bottom,
        maximized: show == SW_SHOWMAXIMIZED
            || (show == SW_SHOWMINIMIZED && placement.flags & WPF_RESTORETOMAXIMIZED != 0),
    })
}

#[cfg(windows)]
pub fn restore(window: &tauri::WebviewWindow, state: &WindowState) {
    use windows_sys::Win32::Foundation::RECT;
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        SetWindowPlacement, SW_SHOWMAXIMIZED, SW_SHOWNORMAL, WINDOWPLACEMENT,
    };

    let Ok(hwnd) = window.hwnd() else {
        return;
    };
    let mut placement: WINDOWPLACEMENT = unsafe { std::mem::zeroed() };
    placement.length = std::mem::size_of::<WINDOWPLACEMENT>() as u32;
    placement.showCmd = if state.maximized {
        SW_SHOWMAXIMIZED
    } else {
        SW_SHOWNORMAL
    } as u32;
    placement.rcNormalPosition = RECT {
        left: state.left,
        top: state.top,
        right: state.right,
        bottom: state.bottom,
    };
    unsafe { SetWindowPlacement(hwnd.0, &placement) };
}

#[cfg(not(windows))]
pub fn capture(_window: &tauri::WebviewWindow) -> Option<WindowState> {
    None
}

#[cfg(not(windows))]
pub fn restore(_window: &tauri::WebviewWindow, _state: &WindowState) {}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn roundtrips_window_state_file_and_ignores_an_empty_window() {
        let dir = std::env::temp_dir().join(format!("quotex-winstate-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();

        let mut state = WindowState {
            left: -1200,
            top: 80,
            right: 200,
            bottom: 980,
            maximized: true,
        };
        save_window_state(&dir, &state);
        assert_eq!(load_window_state(&dir), Some(state.clone()));

        state.right = state.left;
        save_window_state(&dir, &state);
        assert_eq!(load_window_state(&dir), None);

        let _ = fs::remove_dir_all(&dir);
    }
}
