use crate::job_object::JobObject;
use crate::port::{check_health, generate_health_token, pick_port, preferred_port};
use serde::{Deserialize, Serialize};
use std::env;
use std::fs::{self, OpenOptions};
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};
use tauri::{AppHandle, Manager};

#[cfg(windows)]
use std::os::windows::io::AsRawHandle;
#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

const ERROR_MARKER: &str = "QUOTEX_ERROR_JSON:";
const STARTUP_TIMEOUT: Duration = Duration::from_secs(60);
const MAX_PORT_RETRIES: usize = 3;

#[derive(Debug, Clone, Serialize)]
#[serde(tag = "state", rename_all = "lowercase")]
pub enum ShellStatus {
    Starting { message: String },
    Ready { port: u16, url: String },
    Error { title: String, message: String },
}

#[derive(Debug, Clone, Deserialize)]
pub struct StructuredError {
    pub title: String,
    pub message: String,
}

pub fn parse_structured_error_line(line: &str) -> Option<StructuredError> {
    let trimmed = line.trim();
    let json_part = trimmed.strip_prefix(ERROR_MARKER)?;
    serde_json::from_str::<StructuredError>(json_part).ok()
}

struct BackendInner {
    status: ShellStatus,
    generation: u64,
    active_port: Option<u16>,
    job: Option<JobObject>,
    child_pid: Option<u32>,
    shutting_down: bool,
}

pub struct BackendSupervisor {
    data_dir: PathBuf,
    inner: Mutex<BackendInner>,
    unsaved_changes: AtomicBool,
    force_close: AtomicBool,
}

impl BackendSupervisor {
    pub fn new(data_dir: PathBuf) -> Self {
        Self {
            data_dir,
            inner: Mutex::new(BackendInner {
                status: ShellStatus::Starting {
                    message: "Starting QuoteX…".to_string(),
                },
                generation: 0,
                active_port: None,
                job: None,
                child_pid: None,
                shutting_down: false,
            }),
            unsaved_changes: AtomicBool::new(false),
            force_close: AtomicBool::new(false),
        }
    }

    pub fn data_dir(&self) -> &Path {
        &self.data_dir
    }

    pub fn logs_dir(&self) -> PathBuf {
        self.data_dir.join("logs")
    }

    pub fn status(&self) -> ShellStatus {
        self.inner
            .lock()
            .map(|g| g.status.clone())
            .unwrap_or_else(|_| ShellStatus::Error {
                title: "Internal error".to_string(),
                message: "Could not read application status.".to_string(),
            })
    }

    pub fn active_port(&self) -> Option<u16> {
        self.inner.lock().ok().and_then(|g| g.active_port)
    }

    pub fn is_ready(&self) -> bool {
        matches!(self.status(), ShellStatus::Ready { .. })
    }

    pub fn set_unsaved_changes(&self, dirty: bool) {
        self.unsaved_changes.store(dirty, Ordering::SeqCst);
    }

    pub fn has_unsaved_changes(&self) -> bool {
        self.unsaved_changes.load(Ordering::SeqCst)
    }

    pub fn set_force_close(&self, force: bool) {
        self.force_close.store(force, Ordering::SeqCst);
    }

    pub fn is_force_close(&self) -> bool {
        self.force_close.load(Ordering::SeqCst)
    }

    /// Stop any running backend immediately by closing its Job Object handle.
    pub fn stop(&self) {
        self.unsaved_changes.store(false, Ordering::SeqCst);
        if let Ok(mut guard) = self.inner.lock() {
            guard.shutting_down = true;
            guard.generation = guard.generation.wrapping_add(1);
            guard.active_port = None;
            guard.child_pid = None;
            // Dropping the JobObject kills Python and everything it spawned.
            guard.job.take();
        }
    }

    /// Start (or restart) the Python backend on a background supervisor thread.
    pub fn start_async(self: &Arc<Self>, app: AppHandle) {
        let generation = {
            let mut guard = self.inner.lock().expect("backend lock poisoned");
            guard.shutting_down = false;
            guard.generation = guard.generation.wrapping_add(1);
            guard.active_port = None;
            guard.child_pid = None;
            // Drop any previous JobObject before launching a new backend.
            guard.job.take();
            guard.status = ShellStatus::Starting {
                message: "Starting QuoteX…".to_string(),
            };
            guard.generation
        };
        self.unsaved_changes.store(false, Ordering::SeqCst);
        push_status_to_shell_ui(&app, &self.status());

        let supervisor = Arc::clone(self);
        thread::spawn(move || {
            supervisor.supervise_generation(app, generation);
        });
    }

    fn is_current_generation(&self, generation: u64) -> bool {
        self.inner
            .lock()
            .map(|g| g.generation == generation && !g.shutting_down)
            .unwrap_or(false)
    }

    fn set_error(&self, app: &AppHandle, generation: u64, title: String, message: String) {
        self.unsaved_changes.store(false, Ordering::SeqCst);
        let should_notify = {
            let mut guard = self.inner.lock().expect("backend lock poisoned");
            if guard.generation != generation || guard.shutting_down {
                false
            } else {
                guard.active_port = None;
                guard.child_pid = None;
                guard.job.take();
                guard.status = ShellStatus::Error { title, message };
                true
            }
        };

        if should_notify {
            let status = self.status();
            show_shell_error_page(app, &status);
        }
    }

    fn supervise_generation(&self, app: AppHandle, generation: u64) {
        let logs_dir = self.logs_dir();
        let _ = fs::create_dir_all(&self.data_dir);
        let _ = fs::create_dir_all(&logs_dir);

        let backend_exe = match resolve_backend_exe(&app) {
            Ok(p) => p,
            Err(msg) => {
                append_shell_log(&logs_dir, &format!("ERROR: {msg}"));
                self.set_error(&app, generation, "QuoteX backend missing".to_string(), msg);
                return;
            }
        };

        let initial_pref = preferred_port(&self.data_dir);

        for attempt in 0..MAX_PORT_RETRIES {
            if !self.is_current_generation(generation) {
                return;
            }

            let desired = if attempt == 0 { initial_pref } else { 0 };
            let port = match pick_port(desired) {
                Ok(p) => p,
                Err(err) => {
                    append_shell_log(&logs_dir, &format!("ERROR: {err}"));
                    self.set_error(
                        &app,
                        generation,
                        "Could not find a free local port".to_string(),
                        err,
                    );
                    return;
                }
            };

            let token = generate_health_token();
            append_shell_log(
                &logs_dir,
                &format!(
                    "Launching backend {} on 127.0.0.1:{} (data_dir={}, attempt={})",
                    backend_exe.display(),
                    port,
                    self.data_dir.display(),
                    attempt + 1
                ),
            );

            let job = match JobObject::new_kill_on_close() {
                Ok(j) => j,
                Err(err) => {
                    append_shell_log(&logs_dir, &format!("ERROR: {err}"));
                    self.set_error(
                        &app,
                        generation,
                        "QuoteX couldn't start".to_string(),
                        format!("Could not initialize process isolation: {err}"),
                    );
                    return;
                }
            };

            let mut cmd = Command::new(&backend_exe);
            cmd.env("QUOTEX_DATA_DIR", &self.data_dir)
                .env("QUOTEX_PORT", port.to_string())
                .env("QUOTEX_HEALTH_TOKEN", &token)
                .env("PYTHONUTF8", "1")
                .stdin(Stdio::null())
                .stdout(Stdio::piped())
                .stderr(Stdio::piped());

            #[cfg(windows)]
            cmd.creation_flags(CREATE_NO_WINDOW);

            let mut child = match cmd.spawn() {
                Ok(c) => c,
                Err(err) => {
                    append_shell_log(&logs_dir, &format!("ERROR spawning backend: {err}"));
                    self.set_error(
                        &app,
                        generation,
                        "QuoteX couldn't start".to_string(),
                        format!("Failed to start the QuoteX backend service: {err}"),
                    );
                    return;
                }
            };

            #[cfg(windows)]
            if let Err(err) = job.assign_process(child.as_raw_handle()) {
                let _ = child.kill();
                let _ = child.wait();
                append_shell_log(&logs_dir, &format!("ERROR assigning JobObject: {err}"));
                self.set_error(
                    &app,
                    generation,
                    "QuoteX couldn't start".to_string(),
                    format!("Could not attach backend to Job Object: {err}"),
                );
                return;
            }

            let structured_err = Arc::new(Mutex::new(None::<StructuredError>));
            let last_stderr = Arc::new(Mutex::new(Vec::<String>::new()));

            if let Some(stdout) = child.stdout.take() {
                spawn_log_reader(stdout, logs_dir.clone(), None, None);
            }
            if let Some(stderr) = child.stderr.take() {
                spawn_log_reader(
                    stderr,
                    logs_dir.clone(),
                    Some(Arc::clone(&structured_err)),
                    Some(Arc::clone(&last_stderr)),
                );
            }

            {
                let mut guard = self.inner.lock().expect("backend lock poisoned");
                if guard.generation != generation || guard.shutting_down {
                    drop(job);
                    let _ = child.kill();
                    let _ = child.wait();
                    return;
                }
                guard.active_port = Some(port);
                guard.child_pid = Some(child.id());
                guard.job = Some(job);
            }

            match self.wait_until_ready(&mut child, port, &token, generation) {
                WaitOutcome::Ready => {
                    let url = format!("http://127.0.0.1:{port}/");
                    append_shell_log(&logs_dir, &format!("Backend verified healthy at {url}"));
                    {
                        let mut guard = self.inner.lock().expect("backend lock poisoned");
                        if guard.generation != generation || guard.shutting_down {
                            return;
                        }
                        guard.status = ShellStatus::Ready {
                            port,
                            url: url.clone(),
                        };
                    }
                    navigate_to_backend(&app, &url);
                    self.monitor_running_child(
                        &app,
                        child,
                        generation,
                        &structured_err,
                        &last_stderr,
                    );
                    return;
                }
                WaitOutcome::Cancelled => {
                    let _ = child.kill();
                    let _ = child.wait();
                    return;
                }
                WaitOutcome::Exited(code) => {
                    // Brief pause so stderr reader thread finishes parsing QUOTEX_ERROR_JSON.
                    thread::sleep(Duration::from_millis(80));
                    let parsed = structured_err.lock().ok().and_then(|g| g.clone());
                    if let Some(err) = &parsed {
                        if err.title == "Port unavailable" && attempt + 1 < MAX_PORT_RETRIES {
                            append_shell_log(
                                &logs_dir,
                                &format!(
                                    "Port {port} raced during bind; retrying with a free port."
                                ),
                            );
                            continue;
                        }
                    }
                    let (title, message) = build_error_copy(
                        parsed,
                        &last_stderr,
                        &format!(
                            "The QuoteX service exited during startup (exit code {}). Open the log folder for details.",
                            code.map(|c| c.to_string()).unwrap_or_else(|| "unknown".into())
                        ),
                    );
                    append_shell_log(&logs_dir, &format!("Startup failed: {title} — {message}"));
                    self.set_error(&app, generation, title, message);
                    return;
                }
                WaitOutcome::TimedOut => {
                    let _ = child.kill();
                    let _ = child.wait();
                    let msg = "QuoteX took too long to start. Open the log folder for details, then try again.".to_string();
                    append_shell_log(&logs_dir, &format!("Startup timed out: {msg}"));
                    self.set_error(&app, generation, "QuoteX couldn't start".to_string(), msg);
                    return;
                }
            }
        }
    }

    fn wait_until_ready(
        &self,
        child: &mut Child,
        port: u16,
        token: &str,
        generation: u64,
    ) -> WaitOutcome {
        let deadline = Instant::now() + STARTUP_TIMEOUT;
        while Instant::now() < deadline {
            if !self.is_current_generation(generation) {
                return WaitOutcome::Cancelled;
            }
            if let Ok(Some(exit)) = child.try_wait() {
                return WaitOutcome::Exited(exit.code());
            }
            if check_health(port, token) {
                return WaitOutcome::Ready;
            }
            thread::sleep(Duration::from_millis(100));
        }
        WaitOutcome::TimedOut
    }

    fn monitor_running_child(
        &self,
        app: &AppHandle,
        mut child: Child,
        generation: u64,
        structured_err: &Arc<Mutex<Option<StructuredError>>>,
        last_stderr: &Arc<Mutex<Vec<String>>>,
    ) {
        loop {
            if !self.is_current_generation(generation) {
                let _ = child.kill();
                let _ = child.wait();
                return;
            }
            match child.try_wait() {
                Ok(Some(exit)) => {
                    if !self.is_current_generation(generation) {
                        return;
                    }
                    thread::sleep(Duration::from_millis(80));
                    let parsed = structured_err.lock().ok().and_then(|g| g.clone());
                    let fallback = format!(
                        "The QuoteX background service stopped unexpectedly (exit code {}). Click Try again to restart it.",
                        exit.code()
                            .map(|c| c.to_string())
                            .unwrap_or_else(|| "unknown".into())
                    );
                    let (title, message) = build_error_copy(parsed, last_stderr, &fallback);
                    append_shell_log(
                        &self.logs_dir(),
                        &format!("Backend exited unexpectedly: {title} — {message}"),
                    );
                    self.set_error(
                        app,
                        generation,
                        "QuoteX stopped unexpectedly".to_string(),
                        message,
                    );
                    return;
                }
                Ok(None) => thread::sleep(Duration::from_millis(250)),
                Err(_) => return,
            }
        }
    }
}

enum WaitOutcome {
    Ready,
    Exited(Option<i32>),
    TimedOut,
    Cancelled,
}

fn build_error_copy(
    parsed: Option<StructuredError>,
    last_stderr: &Arc<Mutex<Vec<String>>>,
    fallback: &str,
) -> (String, String) {
    if let Some(err) = parsed {
        return (err.title, err.message);
    }
    let tail = last_stderr
        .lock()
        .ok()
        .and_then(|lines| lines.last().cloned())
        .unwrap_or_default();
    if !tail.is_empty() && tail.len() < 300 {
        (
            "QuoteX couldn't start".to_string(),
            format!("{fallback}\n\nDetails: {tail}"),
        )
    } else {
        ("QuoteX couldn't start".to_string(), fallback.to_string())
    }
}

fn resolve_backend_exe(app: &AppHandle) -> Result<PathBuf, String> {
    if let Ok(override_exe) = env::var("QUOTEX_BACKEND_EXE") {
        let p = PathBuf::from(override_exe.trim());
        if p.is_file() {
            return Ok(p);
        }
    }

    if let Ok(res_dir) = app.path().resource_dir() {
        let candidate = res_dir.join("backend").join("QuoteXBackend.exe");
        if candidate.is_file() {
            return Ok(candidate);
        }
    }

    if let Ok(exe) = env::current_exe() {
        if let Some(dir) = exe.parent() {
            let candidate = dir.join("backend").join("QuoteXBackend.exe");
            if candidate.is_file() {
                return Ok(candidate);
            }
        }
    }

    Err(
        "Could not locate backend\\QuoteXBackend.exe next to QuoteX.exe. Reinstall QuoteX to repair the installation."
            .to_string(),
    )
}

fn spawn_log_reader<R: std::io::Read + Send + 'static>(
    reader: R,
    logs_dir: PathBuf,
    structured_err: Option<Arc<Mutex<Option<StructuredError>>>>,
    last_lines: Option<Arc<Mutex<Vec<String>>>>,
) {
    thread::spawn(move || {
        let log_path = logs_dir.join("backend.log");
        let mut file = OpenOptions::new()
            .create(true)
            .append(true)
            .open(log_path)
            .ok();
        let buf = BufReader::new(reader);
        for line in buf.lines().map_while(Result::ok) {
            if let Some(ref slot) = structured_err {
                if let Some(parsed) = parse_structured_error_line(&line) {
                    if let Ok(mut g) = slot.lock() {
                        *g = Some(parsed);
                    }
                    continue;
                }
            }
            if let Some(ref tail) = last_lines {
                let trimmed = line.trim();
                if !trimmed.is_empty() {
                    if let Ok(mut g) = tail.lock() {
                        if g.len() >= 10 {
                            g.remove(0);
                        }
                        g.push(trimmed.to_string());
                    }
                }
            }
            if let Some(ref mut f) = file {
                let _ = writeln!(f, "{line}");
            }
        }
    });
}

pub fn append_shell_log(logs_dir: &Path, message: &str) {
    let _ = fs::create_dir_all(logs_dir);
    let log_path = logs_dir.join("shell.log");
    if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(log_path) {
        let secs = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_secs())
            .unwrap_or(0);
        let _ = writeln!(f, "[{secs}] {message}");
    }
}

fn navigate_to_backend(app: &AppHandle, url_str: &str) {
    if let Some(window) = app.get_webview_window("main") {
        if let Ok(url) = url::Url::parse(url_str) {
            let _ = window.navigate(url);
        }
    }
}

fn push_status_to_shell_ui(app: &AppHandle, status: &ShellStatus) {
    if let Some(window) = app.get_webview_window("main") {
        if let Ok(current) = window.url() {
            if crate::security::is_shell_ui_url(&current) {
                if let Ok(json) = serde_json::to_string(status) {
                    let script = format!(
                        "if (window.__quotexUpdateStatus) {{ window.__quotexUpdateStatus({json}); }}"
                    );
                    let _ = window.eval(&script);
                }
            }
        }
    }
}

fn show_shell_error_page(app: &AppHandle, status: &ShellStatus) {
    if let Some(window) = app.get_webview_window("main") {
        let on_shell_ui = window
            .url()
            .map(|u| crate::security::is_shell_ui_url(&u))
            .unwrap_or(false);
        if on_shell_ui {
            push_status_to_shell_ui(app, status);
        } else if let Ok(shell_url) = url::Url::parse("http://tauri.localhost/index.html") {
            let _ = window.navigate(shell_url);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_structured_error_marker() {
        let line = r#"QUOTEX_ERROR_JSON:{"title":"Database upgrade failed","message":"Upgrade stopped: delivery note(s) DN-001."}"#;
        let err = parse_structured_error_line(line).expect("should parse");
        assert_eq!(err.title, "Database upgrade failed");
        assert!(err.message.contains("DN-001"));

        assert!(parse_structured_error_line("2026-12-27 INFO normal log").is_none());
    }
}
