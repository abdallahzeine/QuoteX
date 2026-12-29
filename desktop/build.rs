fn main() {
    let attributes =
        tauri_build::Attributes::new().app_manifest(tauri_build::AppManifest::new().commands(&[
            "get_shell_status",
            "retry_backend",
            "open_log_folder",
            "set_unsaved_changes",
            "confirm_close_window",
            "save_pdf",
            "open_saved_pdf",
            "show_saved_pdf",
        ]));
    tauri_build::try_build(attributes).expect("failed to run tauri-build");
}
