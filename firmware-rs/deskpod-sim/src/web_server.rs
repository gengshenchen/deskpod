//! Lightweight pure-std local HTTP server mirroring the ESP32-S3 EspHttpServer API:
//!   GET  /            -> embedded firmware-rs/web/index.html
//!   GET  /api/config  -> current DeskPodConfig JSON
//!   POST /api/config  -> validate & hot-apply DeskPodConfig live
//!   POST /api/notify  -> push HostNotification to HOST/AI screen live
//!   GET  /api/status  -> telemetry JSON snapshot

use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::{Arc, Mutex};

use deskpod_core::{
    sensors::parse_hex_rgb, DeskPodApp, DeskPodConfig, HostNotification, NotifyLevel,
};
use serde::{Deserialize, Serialize};

const INDEX_HTML: &str = include_str!("../../web/index.html");

#[derive(Deserialize)]
struct NotifyReq {
    title: Option<String>,
    msg: Option<String>,
    progress: Option<u8>,
    level: Option<NotifyLevel>,
    rgb: Option<String>,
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

fn handle_conn(mut stream: TcpStream, app: Arc<Mutex<DeskPodApp>>) {
    let mut buf = vec![0u8; 32 * 1024];
    let n = match stream.read(&mut buf) {
        Ok(0) | Err(_) => return,
        Ok(n) => n,
    };
    let req = String::from_utf8_lossy(&buf[..n]);
    let mut lines = req.lines();
    let first = lines.next().unwrap_or("");
    let mut parts = first.split_whitespace();
    let method = parts.next().unwrap_or("");
    let path = parts.next().unwrap_or("/");

    let body = req
        .split("\r\n\r\n")
        .nth(1)
        .or_else(|| req.split("\n\n").nth(1))
        .unwrap_or("")
        .trim();

    match (method, path) {
        ("GET", "/") | ("GET", "/index.html") => {
            write_resp(&mut stream, "200 OK", "text/html; charset=utf-8", INDEX_HTML.as_bytes());
        }
        ("GET", "/api/config") => {
            let json = {
                let guard = app.lock().unwrap();
                serde_json::to_string_pretty(&guard.config).unwrap_or_else(|_| "{}".into())
            };
            write_resp(&mut stream, "200 OK", "application/json", json.as_bytes());
        }
        ("POST", "/api/config") => match serde_json::from_str::<DeskPodConfig>(body) {
            Ok(cfg) => {
                let mut guard = app.lock().unwrap();
                guard.apply_config(cfg);
                write_resp(&mut stream, "200 OK", "application/json", br#"{"ok":true}"#);
            }
            Err(e) => {
                let msg = format!(r#"{{"ok":false,"error":{:?}}}"#, e.to_string());
                write_resp(&mut stream, "400 Bad Request", "application/json", msg.as_bytes());
            }
        },
        ("POST", "/api/notify") => match serde_json::from_str::<NotifyReq>(body) {
            Ok(nr) => {
                let mut guard = app.lock().unwrap();
                let time_label = format!("{:02}:{:02}", guard.clock.hour, guard.clock.minute);
                let notif = HostNotification {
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
                write_resp(&mut stream, "400 Bad Request", "application/json", msg.as_bytes());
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
                };
                serde_json::to_string(&st).unwrap_or_else(|_| "{}".into())
            };
            write_resp(&mut stream, "200 OK", "application/json", json.as_bytes());
        }
        _ => {
            write_resp(&mut stream, "404 Not Found", "application/json", br#"{"ok":false,"error":"not_found"}"#);
        }
    }
}

fn write_resp(stream: &mut TcpStream, status: &str, content_type: &str, body: &[u8]) {
    let header = format!(
        "HTTP/1.1 {status}\r\nContent-Type: {content_type}\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
        body.len()
    );
    let _ = stream.write_all(header.as_bytes());
    let _ = stream.write_all(body);
}
