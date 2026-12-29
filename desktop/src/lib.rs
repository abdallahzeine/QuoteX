pub mod backend;
pub mod job_object;
pub mod paths;
pub mod port;
pub mod save_pdf;
pub mod security;
pub mod webview_hardening;
pub mod window_state;

use crate::backend::{append_shell_log, BackendSupervisor, ShellStatus};
use crate::paths::resolve_data_dir;
use crate::save_pdf::SavedPdfs;
use crate::security::{
    is_active_backend_url, is_allowed_navigation, is_external_web_url, is_shell_ui_url, open_file,
    open_external_url, open_folder_in_explorer, show_in_folder,
};
use crate::window_state::{
    load_window_state, save_window_state, DEFAULT_HEIGHT, DEFAULT_WIDTH, MIN_HEIGHT, MIN_WIDTH,
};
use base64::Engine;
use std::path::PathBuf;
use std::sync::Arc;
use tauri::webview::NewWindowResponse;
use tauri::{
    AppHandle, Manager, RunEvent, State, WebviewUrl, WebviewWindow, WebviewWindowBuilder,
    WindowEvent,
};

struct AppState {
    supervisor: Arc<BackendSupervisor>,
    saved_pdfs: SavedPdfs,
}

fn ensure_shell_ui_caller(window: &WebviewWindow) -> Result<(), String> {
    let url = window.url().map_err(|e| e.to_string())?;
    if is_shell_ui_url(&url) {
        Ok(())
    } else {
        Err("Permission denied.".to_string())
    }
}

fn ensure_backend_caller(window: &WebviewWindow, state: &AppState) -> Result<(), String> {
    let url = window.url().map_err(|e| e.to_string())?;
    if is_active_backend_url(&url, state.supervisor.active_port()) {
        Ok(())
    } else {
        Err("Permission denied.".to_string())
    }
}

#[tauri::command]
fn get_shell_status(
    window: WebviewWindow,
    state: State<'_, AppState>,
) -> Result<ShellStatus, String> {
    ensure_shell_ui_caller(&window)?;
    Ok(state.supervisor.status())
}

#[tauri::command]
fn retry_backend(
    app: AppHandle,
    window: WebviewWindow,
    state: State<'_, AppState>,
) -> Result<(), String> {
    ensure_shell_ui_caller(&window)?;
    state.supervisor.start_async(app);
    Ok(())
}

#[tauri::command]
fn open_log_folder(window: WebviewWindow, state: State<'_, AppState>) -> Result<(), String> {
    ensure_shell_ui_caller(&window)?;
    open_folder_in_explorer(&state.supervisor.logs_dir())
}

#[tauri::command]
fn set_unsaved_changes(
    window: WebviewWindow,
    state: State<'_, AppState>,
    dirty: bool,
) -> Result<(), String> {
    ensure_backend_caller(&window, &state)?;
    state.supervisor.set_unsaved_changes(dirty);
    Ok(())
}

#[tauri::command]
fn confirm_close_window(window: WebviewWindow, state: State<'_, AppState>) -> Result<(), String> {
    ensure_backend_caller(&window, &state)?;
    state.supervisor.set_unsaved_changes(false);
    state.supervisor.set_force_close(true);
    window.close().map_err(|e| e.to_string())
}

#[derive(serde::Serialize)]
struct SavedPdf {
    /// What to pass to `open_saved_pdf` and `show_saved_pdf`.
    id: usize,
    path: PathBuf,
}

/// Where the PDF was saved; `None` if the user cancelled. Async, with the work on
/// a blocking thread, so the window keeps running while the dialog is open.
#[tauri::command]
async fn save_pdf(
    window: WebviewWindow,
    state: State<'_, AppState>,
    file_name: String,
    base64_data: String,
) -> Result<Option<SavedPdf>, String> {
    ensure_backend_caller(&window, &state)?;
    let bytes = base64::engine::general_purpose::STANDARD
        .decode(base64_data.as_bytes())
        .map_err(|_| "Invalid PDF data.".to_string())?;
    let data_dir = state.supervisor.data_dir().to_path_buf();
    let destination = tauri::async_runtime::spawn_blocking(move || {
        save_pdf::save(&window, &data_dir, &file_name, &bytes)
    })
    .await
    .map_err(|e| e.to_string())??;
    Ok(destination.map(|path| SavedPdf {
        id: state.saved_pdfs.add(path.clone()),
        path,
    }))
}

#[tauri::command]
fn open_saved_pdf(
    window: WebviewWindow,
    state: State<'_, AppState>,
    id: usize,
) -> Result<(), String> {
    ensure_backend_caller(&window, &state)?;
    open_file(&state.saved_pdfs.get(id)?)
}

#[tauri::command]
fn show_saved_pdf(
    window: WebviewWindow,
    state: State<'_, AppState>,
    id: usize,
) -> Result<(), String> {
    ensure_backend_caller(&window, &state)?;
    show_in_folder(&state.saved_pdfs.get(id)?)
}

fn build_main_window(
    app: &AppHandle,
    supervisor: Arc<BackendSupervisor>,
) -> tauri::Result<WebviewWindow> {
    let data_dir = supervisor.data_dir().to_path_buf();
    let saved = load_window_state(&data_dir);

    let nav_sup = Arc::clone(&supervisor);
    let new_win_sup = Arc::clone(&supervisor);

    let builder = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
        .title("QuoteX")
        .inner_size(DEFAULT_WIDTH as f64, DEFAULT_HEIGHT as f64)
        .min_inner_size(MIN_WIDTH as f64, MIN_HEIGHT as f64)
        .resizable(true)
        .visible(false)
        .data_directory(data_dir.join("webview"))
        .devtools(cfg!(debug_assertions))
        .on_navigation(move |url| {
            let active_port = nav_sup.active_port();
            if is_allowed_navigation(url, active_port) {
                return true;
            }
            if is_external_web_url(url, active_port) {
                let _ = open_external_url(url);
            }
            false
        })
        .on_new_window(move |url, _features| {
            let active_port = new_win_sup.active_port();
            if is_external_web_url(&url, active_port) {
                let _ = open_external_url(&url);
            }
            NewWindowResponse::Deny
        });

    let window = builder.build()?;

    if let Some(ref state) = saved {
        window_state::restore(&window, state);
    }
    window.show()?;

    Ok(window)
}

pub fn run() {
    let data_dir = resolve_data_dir();
    let _ = std::fs::create_dir_all(&data_dir);
    let _ = std::fs::create_dir_all(data_dir.join("logs"));
    append_shell_log(
        &data_dir.join("logs"),
        &format!(
            "QuoteX {} starting (data_dir={})",
            env!("CARGO_PKG_VERSION"),
            data_dir.display()
        ),
    );

    let supervisor = Arc::new(BackendSupervisor::new(data_dir.clone()));
    let state = AppState {
        supervisor: Arc::clone(&supervisor),
        saved_pdfs: SavedPdfs::default(),
    };

    let app = tauri::Builder::default()
        .manage(state)
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.show();
                let _ = window.set_focus();
            }
        }))
        .invoke_handler(tauri::generate_handler![
            get_shell_status,
            retry_backend,
            open_log_folder,
            set_unsaved_changes,
            confirm_close_window,
            save_pdf,
            open_saved_pdf,
            show_saved_pdf,
        ])
        .setup(|app| {
            let state = app.state::<AppState>();
            let window = build_main_window(app.handle(), Arc::clone(&state.supervisor))?;
            webview_hardening::apply(&window);
            state.supervisor.start_async(app.handle().clone());
            Ok(())
        })
        .on_window_event(|window, event| {
            if window.label() != "main" {
                return;
            }
            let app = window.app_handle();
            let state = app.state::<AppState>();
            match event {
                WindowEvent::CloseRequested { api, .. } => {
                    if let Some(geometry) = app
                        .get_webview_window("main")
                        .and_then(|win| window_state::capture(&win))
                    {
                        save_window_state(state.supervisor.data_dir(), &geometry);
                    }
                    if state.supervisor.has_unsaved_changes()
                        && !state.supervisor.is_force_close()
                        && state.supervisor.is_ready()
                    {
                        api.prevent_close();
                        if let Some(win) = app.get_webview_window("main") {
                            let _ = win.eval(
                                "window.dispatchEvent(new CustomEvent('quotex:close-requested'));",
                            );
                        }
                        return;
                    }
                    state.supervisor.stop();
                }
                WindowEvent::Destroyed => {
                    state.supervisor.stop();
                }
                _ => {}
            }
        })
        .build(tauri::generate_context!())
        .expect("error while building QuoteX desktop shell");

    app.run(|app_handle, event| {
        if let RunEvent::Exit = event {
            let state = app_handle.state::<AppState>();
            state.supervisor.stop();
        }
    });
}
