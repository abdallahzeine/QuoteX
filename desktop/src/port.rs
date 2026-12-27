use std::env;
use std::fs;
use std::io::{Read, Write};
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::Path;
use std::time::Duration;

/// Stable default port on 127.0.0.1 so WebView2 storage/cookies persist across
/// restarts while avoiding common dev ports like 8000/3000/5173.
pub const DEFAULT_PREFERRED_PORT: u16 = 18473;

/// Read preferred port from `QUOTEX_PORT` env var, then `data_dir/.env`, else default.
pub fn preferred_port(data_dir: &Path) -> u16 {
    if let Ok(val) = env::var("QUOTEX_PORT") {
        if let Ok(port) = val.trim().parse::<u16>() {
            if port > 0 {
                return port;
            }
        }
    }

    let env_file = data_dir.join(".env");
    if let Ok(contents) = fs::read_to_string(env_file) {
        if let Some(port) = parse_env_port(&contents) {
            return port;
        }
    }

    DEFAULT_PREFERRED_PORT
}

fn parse_env_port(contents: &str) -> Option<u16> {
    for raw_line in contents.lines() {
        let line = raw_line.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        if let Some(rest) = line.strip_prefix("QUOTEX_PORT") {
            let rest = rest.trim_start();
            if let Some(val) = rest.strip_prefix('=') {
                let cleaned = val.trim().trim_matches(|c| c == '\'' || c == '"');
                if let Ok(port) = cleaned.parse::<u16>() {
                    if port > 0 {
                        return Some(port);
                    }
                }
            }
        }
    }
    None
}

/// Bind `127.0.0.1:preferred` if free; otherwise fall back to an OS-assigned free port.
pub fn pick_port(preferred: u16) -> Result<u16, String> {
    if preferred > 0 {
        if let Ok(listener) = TcpListener::bind(("127.0.0.1", preferred)) {
            let port = listener
                .local_addr()
                .map_err(|e| format!("Could not read bound port: {e}"))?
                .port();
            drop(listener);
            return Ok(port);
        }
    }

    let listener = TcpListener::bind(("127.0.0.1", 0))
        .map_err(|e| format!("Could not allocate a free localhost port: {e}"))?;
    let port = listener
        .local_addr()
        .map_err(|e| format!("Could not read allocated port: {e}"))?
        .port();
    drop(listener);
    Ok(port)
}

/// Generate a cryptographically random 32-byte hex per-start verification token.
pub fn generate_health_token() -> String {
    let mut bytes = [0u8; 32];
    getrandom::fill(&mut bytes).expect("OS CSPRNG unavailable");
    let mut hex = String::with_capacity(64);
    for b in bytes {
        use std::fmt::Write as _;
        let _ = write!(&mut hex, "{b:02x}");
    }
    hex
}

/// Probe `GET http://127.0.0.1:<port>/api/health/` with `X-QuoteX-Token` and
/// verify the response proves this port is served by OUR QuoteX backend instance.
pub fn check_health(port: u16, expected_token: &str) -> bool {
    let addr = SocketAddr::from(([127, 0, 0, 1], port));
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, Duration::from_millis(400)) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(800)));
    let _ = stream.set_write_timeout(Some(Duration::from_millis(800)));

    let req = format!(
        "GET /api/health/ HTTP/1.1\r\n\
         Host: 127.0.0.1:{port}\r\n\
         X-QuoteX-Token: {expected_token}\r\n\
         Connection: close\r\n\r\n"
    );
    if stream.write_all(req.as_bytes()).is_err() {
        return false;
    }

    let mut raw = Vec::with_capacity(512);
    let mut buf = [0u8; 512];
    while raw.len() < 4096 {
        match stream.read(&mut buf) {
            Ok(0) => break,
            Ok(n) => raw.extend_from_slice(&buf[..n]),
            Err(_) => break,
        }
    }

    verify_health_http_response(&raw, expected_token)
}

pub fn verify_health_http_response(raw: &[u8], expected_token: &str) -> bool {
    let Ok(text) = std::str::from_utf8(raw) else {
        return false;
    };
    let Some((head, body)) = text.split_once("\r\n\r\n") else {
        return false;
    };
    let status_line = head.lines().next().unwrap_or("");
    if !status_line.starts_with("HTTP/1.") || !status_line.contains(" 200") {
        return false;
    }
    let Ok(json) = serde_json::from_str::<serde_json::Value>(body.trim()) else {
        return false;
    };
    json.get("status").and_then(|v| v.as_str()) == Some("ok")
        && json.get("app").and_then(|v| v.as_str()) == Some("quotex")
        && json.get("token").and_then(|v| v.as_str()) == Some(expected_token)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn picks_preferred_port_or_falls_back_when_taken() {
        let free = pick_port(0).unwrap();
        assert_eq!(pick_port(free).unwrap(), free);

        // Hold the port so pick_port must fall back to a different free port.
        let occupied = TcpListener::bind(("127.0.0.1", 0)).unwrap();
        let taken_port = occupied.local_addr().unwrap().port();
        let fallback = pick_port(taken_port).unwrap();
        assert_ne!(fallback, taken_port);
        assert!(fallback > 0);
        drop(occupied);
    }

    #[test]
    fn parses_port_from_dotenv() {
        assert_eq!(
            parse_env_port("SECRET_KEY=abc\nQUOTEX_PORT=19001\n"),
            Some(19001)
        );
        assert_eq!(
            parse_env_port("# QUOTEX_PORT=9999\nQUOTEX_PORT = '18500'"),
            Some(18500)
        );
        assert_eq!(parse_env_port("QUOTEX_PORT=notanumber"), None);
    }

    #[test]
    fn verifies_health_response_strictly_with_token() {
        let good = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n{\"status\":\"ok\",\"app\":\"quotex\",\"token\":\"abc123\"}";
        assert!(verify_health_http_response(good, "abc123"));
        assert!(!verify_health_http_response(good, "wrong"));

        let impostor = b"HTTP/1.1 200 OK\r\n\r\n{\"status\":\"ok\"}";
        assert!(!verify_health_http_response(impostor, "abc123"));

        let forbidden = b"HTTP/1.1 403 Forbidden\r\n\r\n{\"detail\":\"Forbidden\"}";
        assert!(!verify_health_http_response(forbidden, "abc123"));
    }

    #[test]
    fn generates_distinct_64_char_hex_tokens() {
        let a = generate_health_token();
        let b = generate_health_token();
        assert_eq!(a.len(), 64);
        assert!(a.chars().all(|c| c.is_ascii_hexdigit()));
        assert_ne!(a, b);
    }
}
