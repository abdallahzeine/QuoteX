fn main() {
    let attributes =
        tauri_build::Attributes::new().app_manifest(tauri_build::AppManifest::new().commands(&[
            "get_shell_status",
            "retry_backend",
            "open_log_folder",
            "set_unsaved_changes",
            "confirm_close_window",
            "save_pdf_to_downloads",
        ]));
    tauri_build::try_build(attributes).expect("failed to run tauri-build");
}
