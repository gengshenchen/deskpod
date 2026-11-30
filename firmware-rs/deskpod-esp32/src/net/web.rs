//! Embedded EspHttpServer serving the shared gzipped single-file Web Console (`index.html.gz`),
//! Captive Portal redirects, config NVS persistence, and the Multi-Agent `/api/notify` Webhook.

use std::sync::{Arc, Mutex};

use anyhow::Result;
use deskpod_core::sensors::parse_hex_rgb;
use deskpod_core::{DeskPodApp, DeskPodConfig, HostNotification, NotifyLevel};
use embedded_svc::http::Method;
use embedded_svc::io::Write;
use esp_idf_svc::http::server::{Configuration as HttpCfg, EspHttpServer};
use log::info;
use serde::{Deserialize, Serialize};

use crate::storage::ConfigStore;

const INDEX_HTML_GZ: &[u8] = include_bytes!(concat!(env!("OUT_DIR"), "/index.html.gz"));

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

pub fn start_web_server(
    app: Arc<Mutex<DeskPodApp>>,
    store: Arc<Mutex<ConfigStore>>,
    dirty_flag: Arc<std::sync::atomic::AtomicBool>,
) -> Result<EspHttpServer<'static>> {
    let cfg = HttpCfg {
        stack_size: 10240,
        max_uri_handlers: 16,
        ..Default::default()
    };
    let mut server = EspHttpServer::new(&cfg)?;

    // 1. GET / -> gzipped single-file Braun Chinese Web Console (~8.9 KB)
    server.fn_handler("/", Method::Get, |req| {
        let headers = [
            ("Content-Type", "text/html; charset=utf-8"),
            ("Content-Encoding", "gzip"),
            ("Cache-Control", "no-store"),
        ];
        let mut resp = req.into_response(200, Some("OK"), &headers)?;
        resp.write_all(INDEX_HTML_GZ)?;
        Ok::<(), anyhow::Error>(())
    })?;

    // Captive Portal OS detection probes -> redirect cleanly to http://192.168.4.1/
    for probe in ["/generate_204", "/hotspot-detect.html", "/ncsi.txt", "/connecttest.txt"] {
        server.fn_handler(probe, Method::Get, |req| {
            let mut resp = req.into_response(302, Some("Found"), &[("Location", "http://192.168.4.1/")])?;
            resp.write_all(b"Redirecting to DeskPod Setup...")?;
            Ok::<(), anyhow::Error>(())
        })?;
    }

    // 2. GET /api/config (redacted password)
    {
        let app_c = Arc::clone(&app);
        server.fn_handler("/api/config", Method::Get, move |req| {
            let body = {
                let g = app_c.lock().unwrap();
                let payload = ConfigApiResp {
                    config: g.config.redacted(),
                    wifi_pass_set: !g.config.wifi_pass.is_empty(),
                };
                serde_json::to_string(&payload).unwrap_or_else(|_| "{}".into())
            };
            let mut resp = req.into_response(
                200,
                Some("OK"),
                &[("Content-Type", "application/json"), ("Cache-Control", "no-store")],
            )?;
            resp.write_all(body.as_bytes())?;
            Ok::<(), anyhow::Error>(())
        })?;
    }

    // 3. POST /api/config (validate, hot-apply, and persist to Flash NVS)
    {
        let app_c = Arc::clone(&app);
        let store_c = Arc::clone(&store);
        let dirty_c = Arc::clone(&dirty_flag);
        server.fn_handler("/api/config", Method::Post, move |mut req| {
            let mut buf = vec![0u8; 8192];
            let mut total = 0usize;
            while total < buf.len() {
                match req.read(&mut buf[total..]) {
                    Ok(0) => break,
                    Ok(n) => total += n,
                    Err(_) => break,
                }
            }
            let body_str = core::str::from_utf8(&buf[..total]).unwrap_or("");
            match serde_json::from_str::<DeskPodConfig>(body_str) {
                Ok(new_cfg) => {
                    let saved_cfg = {
                        let mut g = app_c.lock().unwrap();
                        g.apply_config(new_cfg);
                        g.config.clone()
                    };
                    let _ = store_c.lock().unwrap().save(&saved_cfg);
                    dirty_c.store(true, std::sync::atomic::Ordering::Relaxed);
                    let mut resp = req.into_ok_response()?;
                    resp.write_all(br#"{"ok":true}"#)?;
                }
                Err(e) => {
                    let mut resp = req.into_status_response(400)?;
                    let err_json = format!(r#"{{"ok":false,"error":{:?}}}"#, e.to_string());
                    resp.write_all(err_json.as_bytes())?;
                }
            }
            Ok::<(), anyhow::Error>(())
        })?;
    }

    // 4. POST /api/reset
    {
        let app_c = Arc::clone(&app);
        let store_c = Arc::clone(&store);
        let dirty_c = Arc::clone(&dirty_flag);
        server.fn_handler("/api/reset", Method::Post, move |req| {
            let saved_cfg = {
                let mut g = app_c.lock().unwrap();
                let def = DeskPodConfig {
                    wifi_ssid: g.config.wifi_ssid.clone(),
                    wifi_pass: g.config.wifi_pass.clone(),
                    ..Default::default()
                };
                g.apply_config(def);
                g.set_toast("FACTORY RESET");
                g.config.clone()
            };
            let _ = store_c.lock().unwrap().save(&saved_cfg);
            dirty_c.store(true, std::sync::atomic::Ordering::Relaxed);
            let mut resp = req.into_ok_response()?;
            resp.write_all(br#"{"ok":true}"#)?;
            Ok::<(), anyhow::Error>(())
        })?;
    }

    // 5. POST /api/notify (Multi-Agent Webhook with ID Upsert & urgency auto-focus!)
    {
        let app_c = Arc::clone(&app);
        let dirty_c = Arc::clone(&dirty_flag);
        server.fn_handler("/api/notify", Method::Post, move |mut req| {
            let mut buf = [0u8; 2048];
            let mut total = 0usize;
            while total < buf.len() {
                match req.read(&mut buf[total..]) {
                    Ok(0) => break,
                    Ok(n) => total += n,
                    Err(_) => break,
                }
            }
            let body_str = core::str::from_utf8(&buf[..total]).unwrap_or("");
            match serde_json::from_str::<NotifyReq>(body_str) {
                Ok(nr) => {
                    let mut g = app_c.lock().unwrap();
                    let time_label = format!("{:02}:{:02}", g.clock.hour, g.clock.minute);
                    g.push_notification(HostNotification {
                        id: nr.id,
                        title: nr.title.unwrap_or_else(|| "HOST ALERT".into()).to_uppercase(),
                        msg: nr.msg.unwrap_or_else(|| "Notification received.".into()),
                        progress: nr.progress.map(|p| p.min(100)),
                        level: nr.level.unwrap_or(NotifyLevel::Info),
                        rgb: nr.rgb.as_deref().and_then(parse_hex_rgb),
                        time_label,
                    });
                    dirty_c.store(true, std::sync::atomic::Ordering::Relaxed);
                    let mut resp = req.into_ok_response()?;
                    resp.write_all(br#"{"ok":true}"#)?;
                }
                Err(e) => {
                    let mut resp = req.into_status_response(400)?;
                    let err_json = format!(r#"{{"ok":false,"error":{:?}}}"#, e.to_string());
                    resp.write_all(err_json.as_bytes())?;
                }
            }
            Ok::<(), anyhow::Error>(())
        })?;
    }

    // 6. GET /api/status
    {
        let app_c = Arc::clone(&app);
        server.fn_handler("/api/status", Method::Get, move |req| {
            let body = {
                let g = app_c.lock().unwrap();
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
            let mut resp = req.into_response(
                200,
                Some("OK"),
                &[("Content-Type", "application/json"), ("Cache-Control", "no-store")],
            )?;
            resp.write_all(body.as_bytes())?;
            Ok::<(), anyhow::Error>(())
        })?;
    }

    info!("[HTTP] Embedded Web Portal & Webhook Server started");
    Ok(server)
}
