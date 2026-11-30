//! Lightweight pure-std local HTTP server mirroring the ESP32-S3 EspHttpServer API:
//!   GET  /            -> embedded firmware-rs/web/index.html
//!   GET  /api/config  -> redacted DeskPodConfig JSON (+ wifi_pass_set flag, never leaks password)
//!   POST /api/config  -> validate & hot-apply DeskPodConfig live (preserves password if left blank)
//!   POST /api/reset   -> restore factory default config
//!   POST /api/notify  -> push HostNotification to HOST/AI screen live
//!   GET  /api/status  -> telemetry JSON snapshot

use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use deskpod_core::{
    sensors::parse_hex_rgb, DeskPodApp, DeskPodConfig, HostNotification, NotifyLevel,
};
use serde::{Deserialize, Serialize};

const INDEX_HTML: &str = include_str!("../../web/index.html");

#[derive(Deserialize)]
struct NotifyReq {
    id: Option<String>,
    title: Option<String>,
    msg: Option<String>,
    progress: Option<u8>,
    level: Option<NotifyLevel>,
    rgb: Option<String>,
}

#[derive(Serialize)]
struct ConfigApiResp {
    #[serde(flatten)]
    config: DeskPodConfig,
    wifi_pass_set: bool,
}

#[derive(Serialize)]
struct StatusResp {
    hw_rev: &'static str,
    page: &'static str,
    indoor_temp_c: f32,
    indoor_rh_pct: f32,
    usb_present: bool,
    soc_pct: u8,
    backlight_pct: u8,
    active_city: String,
    ip: String,
}

pub fn spawn_web_server(app: Arc<Mutex<DeskPodApp>>, bind_addr: &str) {
    let addr = bind_addr.to_string();
    std::thread::spawn(move || {
        let listener = match TcpListener::bind(&addr) {
            Ok(l) => l,
            Err(e) => {
                eprintln!("[WEB] Failed to bind {addr}: {e}");
                return;
            }
        };
        println!("[WEB] DeskPod Local Web Portal running at http://{addr}/");
        for stream in listener.incoming().flatten() {
            let app_ref = Arc::clone(&app);
            std::thread::spawn(move || handle_conn(stream, app_ref));
        }
    });
}

/// Read complete HTTP/1.1 request including split-packet bodies via Content-Length.
fn read_full_http_request(stream: &mut TcpStream) -> Option<(String, String, String)> {
    let _ = stream.set_read_timeout(Some(Duration::from_millis(800)));
    let mut raw = Vec::with_capacity(4096);
    let mut tmp = [0u8; 4096];
    let mut header_end: Option<usize> = None;
    let mut content_len: usize = 0;

    loop {
        match stream.read(&mut tmp) {
            Ok(0) => break,
            Ok(n) => {
                raw.extend_from_slice(&tmp[..n]);
                if header_end.is_none() {
                    if let Some(pos) = find_header_end(&raw) {
                        header_end = Some(pos);
                        let hdr_str = String::from_utf8_lossy(&raw[..pos]);
                        for line in hdr_str.lines() {
                            if let Some((k, v)) = line.split_once(':') {
                                if k.trim().eq_ignore_ascii_case("content-length") {
                                    content_len = v.trim().parse().unwrap_or(0);
                                }
                            }
                        }
                    }
                }
                if let Some(end) = header_end {
                    if raw.len() >= end + content_len {
                        break;
                    }
                }
                if raw.len() > 128 * 1024 {
                    break;
                }
            }
            Err(_) => break,
        }
    }

    let end = header_end?;
    let hdr_str = String::from_utf8_lossy(&raw[..end]);
    let first = hdr_str.lines().next()?;
    let mut parts = first.split_whitespace();
    let method = parts.next()?.to_string();
    let path = parts.next()?.split('?').next().unwrap_or("/").to_string();
    let body_slice = &raw[end..raw.len().min(end + content_len)];
    let body = String::from_utf8_lossy(body_slice).trim().to_string();
    Some((method, path, body))
}

fn find_header_end(buf: &[u8]) -> Option<usize> {
    if let Some(pos) = buf.windows(4).position(|w| w == b"\r\n\r\n") {
        return Some(pos + 4);
    }
    buf.windows(2).position(|w| w == b"\n\n").map(|p| p + 2)
}

fn handle_conn(mut stream: TcpStream, app: Arc<Mutex<DeskPodApp>>) {
    let Some((method, path, body)) = read_full_http_request(&mut stream) else {
        return;
    };

    match (method.as_str(), path.as_str()) {
        ("GET", "/") | ("GET", "/index.html") => {
            write_resp(
                &mut stream,
                "200 OK",
                "text/html; charset=utf-8",
                INDEX_HTML.as_bytes(),
            );
        }
        ("GET", "/api/config") => {
            let json = {
                let guard = app.lock().unwrap();
                let resp = ConfigApiResp {
                    config: guard.config.redacted(),
                    wifi_pass_set: !guard.config.wifi_pass.is_empty(),
                };
                serde_json::to_string_pretty(&resp).unwrap_or_else(|_| "{}".into())
            };
            write_resp(&mut stream, "200 OK", "application/json", json.as_bytes());
        }
        ("POST", "/api/config") => match serde_json::from_str::<DeskPodConfig>(&body) {
            Ok(cfg) => {
                let mut guard = app.lock().unwrap();
                guard.apply_config(cfg);
                write_resp(&mut stream, "200 OK", "application/json", br#"{"ok":true}"#);
            }
            Err(e) => {
                let msg = format!(r#"{{"ok":false,"error":{:?}}}"#, e.to_string());
                write_resp(
                    &mut stream,
                    "400 Bad Request",
                    "application/json",
                    msg.as_bytes(),
                );
            }
        },
        ("POST", "/api/reset") => {
            let mut guard = app.lock().unwrap();
            let def = DeskPodConfig {
                wifi_ssid: guard.config.wifi_ssid.clone(),
                wifi_pass: guard.config.wifi_pass.clone(),
                ..Default::default()
            };
            guard.apply_config(def);
            guard.set_toast("FACTORY RESET");
            write_resp(&mut stream, "200 OK", "application/json", br#"{"ok":true}"#);
        }
        ("POST", "/api/notify") => match serde_json::from_str::<NotifyReq>(&body) {
            Ok(nr) => {
                let mut guard = app.lock().unwrap();
                let time_label = format!("{:02}:{:02}", guard.clock.hour, guard.clock.minute);
                let notif = HostNotification {
                    id: nr.id,
                    title: nr.title.unwrap_or_else(|| "HOST ALERT".into()).to_uppercase(),
                    msg: nr.msg.unwrap_or_else(|| "Notification received.".into()),
                    progress: nr.progress.map(|p| p.min(100)),
                    level: nr.level.unwrap_or(NotifyLevel::Info),
                    rgb: nr.rgb.as_deref().and_then(parse_hex_rgb),
                    time_label,
                };
                guard.push_notification(notif);
                write_resp(&mut stream, "200 OK", "application/json", br#"{"ok":true}"#);
            }
            Err(e) => {
                let msg = format!(r#"{{"ok":false,"error":{:?}}}"#, e.to_string());
                write_resp(
                    &mut stream,
                    "400 Bad Request",
                    "application/json",
                    msg.as_bytes(),
                );
            }
        },
        ("GET", "/api/status") => {
            let json = {
                let g = app.lock().unwrap();
                let st = StatusResp {
                    hw_rev: deskpod_core::pins::DESKPOD_HW_REV,
                    page: g.page.short_tag(),
                    indoor_temp_c: g.indoor.temp_c,
                    indoor_rh_pct: g.indoor.rh_pct,
                    usb_present: g.power.usb_present,
                    soc_pct: g.power.soc_pct,
                    backlight_pct: g.backlight_pct,
                    active_city: g.config.active_city().name.clone(),
                    ip: g.wifi.ip.clone(),
                };
                serde_json::to_string(&st).unwrap_or_else(|_| "{}".into())
            };
            write_resp(&mut stream, "200 OK", "application/json", json.as_bytes());
        }
        _ => {
            write_resp(
                &mut stream,
                "404 Not Found",
                "application/json",
                br#"{"ok":false,"error":"not_found"}"#,
            );
        }
    }
}

fn write_resp(stream: &mut TcpStream, status: &str, content_type: &str, body: &[u8]) {
    let header = format!(
        "HTTP/1.1 {status}\r\nContent-Type: {content_type}\r\nContent-Length: {}\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n",
        body.len()
    );
    let _ = stream.write_all(header.as_bytes());
    let _ = stream.write_all(body);
}

#[cfg(test)]
mod tests {
    use super::*;

    fn send_req(port: u16, req: &str) -> String {
        let mut s = TcpStream::connect(("127.0.0.1", port)).unwrap();
        s.write_all(req.as_bytes()).unwrap();
        let mut resp = String::new();
        s.read_to_string(&mut resp).unwrap();
        resp
    }

    #[test]
    fn test_web_portal_redacts_password_and_handles_notify() {
        let mut init = DeskPodApp::demo_populated();
        init.config.wifi_pass = "my_secret_wifi".into();
        let app = Arc::new(Mutex::new(init));

        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let port = listener.local_addr().unwrap().port();
        let app_srv = Arc::clone(&app);
        std::thread::spawn(move || {
            for stream in listener.incoming().take(4).flatten() {
                handle_conn(stream, Arc::clone(&app_srv));
            }
        });

        // 1. GET / returns Chinese Braun web console
        let html = send_req(port, "GET / HTTP/1.1\r\nHost: localhost\r\n\r\n");
        assert!(html.contains("200 OK"));
        assert!(html.contains("DESKPOD V1.0"));

        // 2. GET /api/config redacts password
        let cfg_resp = send_req(port, "GET /api/config HTTP/1.1\r\nHost: localhost\r\n\r\n");
        assert!(cfg_resp.contains("\"wifi_pass_set\": true"));
        assert!(!cfg_resp.contains("my_secret_wifi"));

        // 3. POST /api/notify with urgent error + id jumps to top slot
        let body = r#"{"id":"claude:backend","title":"CLAUDE ERR","msg":"Failed","progress":100,"level":"error"}"#;
        let post = format!(
            "POST /api/notify HTTP/1.1\r\nHost: localhost\r\nContent-Length: {}\r\n\r\n{}",
            body.len(),
            body
        );
        let n_resp = send_req(port, &post);
        assert!(n_resp.contains("{\"ok\":true}"));
        assert_eq!(app.lock().unwrap().active_notification().unwrap().title, "CLAUDE ERR");
        assert_eq!(app.lock().unwrap().notifications.len(), 3); // Upserted, not duplicated!

        // 4. POST /api/reset restores defaults while keeping Wi-Fi secret
        let r_resp = send_req(port, "POST /api/reset HTTP/1.1\r\nHost: localhost\r\nContent-Length: 0\r\n\r\n");
        assert!(r_resp.contains("{\"ok\":true}"));
        assert_eq!(app.lock().unwrap().config.wifi_pass, "my_secret_wifi");
    }
}
