//! DeskPod V1.0 — Production ESP32-S3-WROOM-1-N16R8 Firmware (`esp-idf-svc` + shared Rust UI).

mod hw;
mod net;
mod storage;

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use anyhow::Result;
use deskpod_core::sensors::parse_hex_rgb;
use deskpod_core::{AppEffect, ClockTime, DeskPodApp, HostNotification, InputEvent, NotifyLevel};
use esp_idf_svc::eventloop::EspSystemEventLoop;
use esp_idf_svc::hal::peripherals::Peripherals;
use esp_idf_svc::nvs::EspDefaultNvsPartition;
use log::{info, warn};

use crate::hw::display::DisplayHw;
use crate::hw::input::InputHw;
use crate::hw::power::PowerController;
use crate::hw::rgb::RgbHw;
use crate::hw::sht40::Sht40Hw;
use crate::hw::usb_hid::UsbComposite;
use crate::net::fetchers::{spawn_fetch_worker, FetchJob};
use crate::net::web::start_web_server;
use crate::net::wifi::WifiHandle;
use crate::storage::ConfigStore;

fn main() -> Result<()> {
    esp_idf_svc::sys::link_patches();
    esp_idf_svc::log::EspLogger::initialize_default();

    info!("=== DeskPod V1.0 (Rust esp-idf-svc) Booting on {} ===", deskpod_core::pins::DESKPOD_MCU);

    let peripherals = Peripherals::take()?;
    let sysloop = EspSystemEventLoop::take()?;
    let nvs_part = EspDefaultNvsPartition::take()?;

    // 1. Boot-safe power rail sequencing (keeps 3V3_EXT OFF until soft-start!)
    let mut power = PowerController::new(
        peripherals.pins.gpio21,
        peripherals.pins.gpio2,
        peripherals.pins.gpio1,
        peripherals.adc1,
    )?;

    // 2. Load persistent config from Flash NVS
    let store = ConfigStore::open(nvs_part.clone())?;
    let cfg = store.load();
    let store = Arc::new(Mutex::new(store));

    // 3. Soft-start 3V3_EXT + VSYS_LED rails (waits 25 ms RC ramp)
    power.set_ext_power(true)?;

    // 4. Bring up native USB-C Composite Device (HID Keyboard/Media/Mouse + CDC Serial)
    let usb = match UsbComposite::init() {
        Ok(u) => {
            info!("[USB] TinyUSB Composite (HID + CDC) initialized");
            Some(u)
        }
        Err(rc) => {
            warn!("[USB] TinyUSB init returned {rc}; continuing without USB HID");
            None
        }
    };

    // 5. Bring up ST7789V2 Display (SPI2 DMA + PSRAM framebuffer), SHT40, WS2812 RMT, Inputs
    let mut display = DisplayHw::new(
        peripherals.spi2,
        peripherals.pins.gpio12,
        peripherals.pins.gpio11,
        peripherals.pins.gpio13,
        peripherals.pins.gpio10,
        peripherals.pins.gpio14,
        peripherals.pins.gpio15,
        peripherals.pins.gpio16,
        peripherals.ledc.timer0,
        peripherals.ledc.channel0,
    )?;

    let mut sht40 = Sht40Hw::new(
        peripherals.i2c0,
        peripherals.pins.gpio8,
        peripherals.pins.gpio9,
    )?;
    let mut rgb = RgbHw::new(peripherals.pins.gpio38)?;
    let mut inputs = InputHw::new(
        peripherals.pins.gpio4,
        peripherals.pins.gpio5,
        peripherals.pins.gpio6,
        peripherals.pins.gpio7,
        peripherals.pins.gpio47,
        peripherals.pins.gpio48,
    )?;

    // 6. Initialize shared pure-Rust application state & draw first frame BEFORE turning on backlight
    let mut app_state = DeskPodApp::new(cfg.clone());
    app_state.power = power.read_telemetry();
    app_state.indoor = sht40.read();
    app_state.backlight_pct = if app_state.power.usb_present {
        cfg.brightness_usb
    } else {
        cfg.brightness_bat
    };

    deskpod_ui::render(&mut display.fb, &app_state).unwrap();
    display.flush()?;
    display.set_backlight(app_state.backlight_pct)?;

    // 7. Bring up Wi-Fi (STA or SoftAP DeskPod-Setup + Captive Portal DNS)
    let wifi_handle = WifiHandle::start(peripherals.modem, sysloop, nvs_part, &cfg)?;
    app_state.wifi = wifi_handle.state.clone();

    let app = Arc::new(Mutex::new(app_state));
    let dirty = Arc::new(AtomicBool::new(true));

    // 8. Start Embedded Web Config Portal & Multi-Agent Webhook Server
    let _http_server = start_web_server(Arc::clone(&app), Arc::clone(&store), Arc::clone(&dirty))?;

    // 9. Start background HTTPS Weather & Markets worker
    let (fetch_tx, fetch_rx) = mpsc::channel::<FetchJob>();
    spawn_fetch_worker(fetch_rx, Arc::clone(&app), Arc::clone(&dirty));
    if wifi_handle.state.connected {
        let _ = fetch_tx.send(FetchJob::AllCities);
        let _ = fetch_tx.send(FetchJob::Markets);
    }

    info!("[READY] DeskPod V1.0 running main loop (250 Hz input / 30 FPS dirty UI / 1 Hz sensors)");

    let boot_instant = Instant::now();
    let mut last_1hz = Instant::now();
    let mut last_rgb = Instant::now();
    let mut last_net_sync = Instant::now();
    let mut last_activity = Instant::now();
    let mut pending_events: Vec<InputEvent> = Vec::with_capacity(8);

    loop {
        let now_ms = boot_instant.elapsed().as_millis() as u64;

        // A. Poll physical mechanical keys + EC11 quadrature encoder
        pending_events.clear();
        inputs.poll(now_ms, &mut pending_events);

        // B. Poll optional USB-CDC JSON command line (fallback when offline)
        if let Some(ref u) = usb {
            if let Some(line) = u.poll_cdc_line() {
                handle_cdc_json(&line, &app, &dirty, u);
            }
        }

        // C. Process input events & execute hardware side effects
        if !pending_events.is_empty() {
            last_activity = Instant::now();
            let effects = {
                let mut g = app.lock().unwrap();
                let mut all_eff = Vec::new();
                for ev in pending_events.drain(..) {
                    all_eff.extend(g.handle_event(ev));
                }
                all_eff
            };
            dirty.store(true, Ordering::Relaxed);

            for eff in effects {
                match eff {
                    AppEffect::SetBacklight(pct) => {
                        let _ = display.set_backlight(pct);
                    }
                    AppEffect::SyncWeather(idx) => {
                        let _ = fetch_tx.send(FetchJob::WeatherCity(idx));
                    }
                    AppEffect::SyncMarkets => {
                        let _ = fetch_tx.send(FetchJob::Markets);
                    }
                    AppEffect::SendHidKey { action, .. } => {
                        if let Some(ref u) = usb {
                            u.send_action(&action);
                        }
                    }
                    AppEffect::SendHidKnob { mode, delta } => {
                        if let Some(ref u) = usb {
                            u.send_knob(mode, delta);
                        }
                    }
                    AppEffect::SendHostFeedback { action, title } => {
                        if let Some(ref u) = usb {
                            let line = format!("{{\"event\":\"host_key\",\"action\":\"{action}\",\"title\":\"{title}\"}}\n");
                            u.write_cdc(&line);
                        }
                    }
                    AppEffect::SaveConfig => {
                        let cfg_snap = app.lock().unwrap().config.clone();
                        let _ = store.lock().unwrap().save(&cfg_snap);
                    }
                    AppEffect::EnterDeepSleep => {
                        let _ = display.set_backlight(0);
                        let _ = rgb.show([[0, 0, 0]; 3]);
                        power.enter_deep_sleep(0);
                    }
                }
            }
        }

        // D. Periodic 1 Hz tick: clock (SNTP wall time), Pomodoro, SHT40, Battery/USB power rail
        if last_1hz.elapsed() >= Duration::from_secs(1) {
            last_1hz = Instant::now();
            let pwr = power.read_telemetry();
            let env = sht40.read();
            let mut new_bl: Option<u8> = None;

            {
                let mut g = app.lock().unwrap();
                let was_usb = g.power.usb_present;
                g.power = pwr;
                if env.valid {
                    g.indoor = env;
                }
                if was_usb != pwr.usb_present && !g.screen_asleep {
                    g.backlight_pct = if pwr.usb_present {
                        g.config.brightness_usb
                    } else {
                        g.config.brightness_bat
                    };
                    new_bl = Some(g.backlight_pct);
                }

                // Tick Pomodoro & UI highlights every 1s, then override wall clock when SNTP synced
                g.tick_1hz();
                if let Some(clk) = read_sntp_clock(g.config.timezone_offset_min) {
                    g.clock = clk;
                }

                // Auto screen sleep on battery after configured idle minutes
                let sleep_secs = (g.config.auto_sleep_min as u64) * 60;
                if !pwr.usb_present && !g.screen_asleep && last_activity.elapsed().as_secs() >= sleep_secs {
                    g.screen_asleep = true;
                    new_bl = Some(0);
                }
            }

            if let Some(bl) = new_bl {
                let _ = display.set_backlight(bl);
            }
            dirty.store(true, Ordering::Relaxed);
        }

        // E. Periodic 30-minute weather & market background sync
        if wifi_handle.state.connected && last_net_sync.elapsed() >= Duration::from_secs(1800) {
            last_net_sync = Instant::now();
            let _ = fetch_tx.send(FetchJob::AllCities);
            let _ = fetch_tx.send(FetchJob::Markets);
        }

        // F. Smooth 20 Hz RGB bar update
        if last_rgb.elapsed() >= Duration::from_millis(50) {
            last_rgb = Instant::now();
            let leds = app.lock().unwrap().compute_rgb(now_ms);
            let _ = rgb.show(leds);
        }

        // G. Flush screen only when state changed (saves SPI power)
        if dirty.swap(false, Ordering::Relaxed) {
            {
                let g = app.lock().unwrap();
                let _ = deskpod_ui::render(&mut display.fb, &g);
            }
            let _ = display.flush();
        }

        thread::sleep(Duration::from_millis(4));
    }
}

fn handle_cdc_json(line: &str, app: &Arc<Mutex<DeskPodApp>>, dirty: &Arc<AtomicBool>, usb: &UsbComposite) {
    if !line.starts_with('{') {
        return;
    }
    #[derive(serde::Deserialize)]
    struct CdcNotify {
        id: Option<String>,
        title: Option<String>,
        msg: Option<String>,
        progress: Option<u8>,
        level: Option<NotifyLevel>,
        rgb: Option<String>,
    }
    if let Ok(nr) = serde_json::from_str::<CdcNotify>(line) {
        let mut g = app.lock().unwrap();
        let time_label = format!("{:02}:{:02}", g.clock.hour, g.clock.minute);
        g.push_notification(HostNotification {
            id: nr.id,
            title: nr.title.unwrap_or_else(|| "USB ALERT".into()).to_uppercase(),
            msg: nr.msg.unwrap_or_else(|| "Received via USB-C".into()),
            progress: nr.progress.map(|p| p.min(100)),
            level: nr.level.unwrap_or(NotifyLevel::Info),
            rgb: nr.rgb.as_deref().and_then(parse_hex_rgb),
            time_label,
        });
        dirty.store(true, Ordering::Relaxed);
        usb.write_cdc("{\"ok\":true}\n");
    }
}

/// Convert ESP-IDF SNTP `SystemTime` + configured UTC offset minutes into `ClockTime`.
fn read_sntp_clock(tz_offset_min: i16) -> Option<ClockTime> {
    let secs = SystemTime::now().duration_since(UNIX_EPOCH).ok()?.as_secs();
    if secs < 1_704_067_200 {
        return None; // Not synced yet (< 2024-01-01)
    }
    let local = (secs as i64) + (tz_offset_min as i64) * 60;
    let day_secs = local.rem_euclid(86_400) as u32;
    let days = local.div_euclid(86_400);

    let hour = (day_secs / 3600) as u8;
    let minute = ((day_secs % 3600) / 60) as u8;
    let second = (day_secs % 60) as u8;

    // 1970-01-01 was Thursday (index 4 in Sun=0..Sat=6)
    const WDAYS: [&str; 7] = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
    const MONTHS: [&str; 12] = [
        "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
    ];
    let wd = WDAYS[(days + 4).rem_euclid(7) as usize];

    // Howard Hinnant civil-from-days algorithm (zero libc timezone deps)
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = (z - era * 146_097) as u32;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = (doy - (153 * mp + 2) / 5 + 1) as u8;
    let m = if mp < 10 { mp + 3 } else { mp - 9 } as usize;

    Some(ClockTime {
        hour,
        minute,
        second,
        weekday: wd.into(),
        day: d,
        month: MONTHS[(m - 1).min(11)].into(),
        synced: true,
    })
}
