mod bezel;
mod fb;
mod web_server;

use std::path::PathBuf;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use deskpod_core::{DeskPodApp, InfoSubView, InputEvent, PageId};
use minifb::{Key, KeyRepeat, MouseButton, MouseMode, Window, WindowOptions};

use crate::bezel::{argb_to_rgb24, compose_hardware_frame, KEY_RECTS, KNOB_CX, KNOB_CY, KNOB_R, WIN_H, WIN_W};
use crate::fb::{save_rgb_png, Framebuffer, FB_H, FB_W};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if let Some(pos) = args.iter().position(|a| a == "--render-all") {
        let out_dir = args
            .get(pos + 1)
            .map(PathBuf::from)
            .unwrap_or_else(|| PathBuf::from("build/ui-preview"));
        if let Err(e) = render_all_pages(&out_dir) {
            eprintln!("[ERR] Failed to render pages: {e}");
            std::process::exit(1);
        }
        return;
    }

    run_interactive_simulator();
}

fn capture_frame(
    fb: &mut Framebuffer,
    out_dir: &std::path::Path,
    frames: &mut Vec<Vec<u8>>,
    app: &DeskPodApp,
    name: &str,
) -> std::io::Result<()> {
    deskpod_ui::render(fb, app).unwrap();
    let file_path = out_dir.join(format!("{name}.png"));
    fb.save_png(&file_path, 2)?;
    println!("[OK] Rendered {}", file_path.display());

    let w = FB_W * 2;
    let h = FB_H * 2;
    let mut rgb = vec![0u8; w * h * 3];
    for y in 0..FB_H {
        for x in 0..FB_W {
            let c = fb.rgb888_at(x, y);
            for sy in 0..2 {
                for sx in 0..2 {
                    let idx = ((y * 2 + sy) * w + (x * 2 + sx)) * 3;
                    rgb[idx] = c[0];
                    rgb[idx + 1] = c[1];
                    rgb[idx + 2] = c[2];
                }
            }
        }
    }
    frames.push(rgb);
    Ok(())
}

/// Export pixel-exact PNGs for all 6 pages (plus Zhangpu city view, Markets sub-view,
/// hardware bezel hero shot, and a 4×2 studio overview sheet) without requiring a display.
fn render_all_pages(out_dir: &std::path::Path) -> std::io::Result<()> {
    std::fs::create_dir_all(out_dir)?;

    let mut fb = Framebuffer::new();
    let mut frames: Vec<Vec<u8>> = Vec::new();
    let mut app = DeskPodApp::demo_populated();

    // 1. DESK (Shenzhen) + full hardware bezel hero render
    app.page = PageId::Desk;
    app.config.active_city_idx = 0;
    capture_frame(&mut fb, out_dir, &mut frames, &app, "01_desk_shenzhen")?;
    let mut bezel_buf = vec![0u32; WIN_W * WIN_H];
    let leds = app.compute_rgb(1600);
    compose_hardware_frame(&mut bezel_buf, &fb, leds, -45.0, None, app.backlight_pct);
    let hero_path = out_dir.join("00_deskpod_hardware_hero.png");
    save_rgb_png(&hero_path, WIN_W as u32, WIN_H as u32, &argb_to_rgb24(&bezel_buf))?;
    println!("[OK] Rendered {}", hero_path.display());

    // 1b. DESK (Zhangpu — shows knob city switching!)
    app.config.active_city_idx = 1;
    capture_frame(&mut fb, out_dir, &mut frames, &app, "01b_desk_zhangpu")?;
    app.config.active_city_idx = 0;

    // 2. HOST / AI + multi-agent 3-LED radar hardware hero render
    app.page = PageId::Host;
    capture_frame(&mut fb, out_dir, &mut frames, &app, "02_host_ai")?;
    let host_leds = app.compute_rgb(1600);
    compose_hardware_frame(&mut bezel_buf, &fb, host_leds, 0.0, None, app.backlight_pct);
    let multi_hero = out_dir.join("00b_deskpod_multi_agent_hero.png");
    save_rgb_png(&multi_hero, WIN_W as u32, WIN_H as u32, &argb_to_rgb24(&bezel_buf))?;
    println!("[OK] Rendered {}", multi_hero.display());

    // 3. FOCUS Pomodoro
    app.page = PageId::Focus;
    capture_frame(&mut fb, out_dir, &mut frames, &app, "03_focus")?;

    // 4. DECK USB HID (with K2 momentarily pressed highlight!)
    app.page = PageId::Deck;
    app.deck_last_key = Some((1, 2));
    capture_frame(&mut fb, out_dir, &mut frames, &app, "04_deck")?;
    app.deck_last_key = None;

    // 5a. INFO 3-Day Weather Forecast (Xiamen!)
    app.page = PageId::Info;
    app.config.active_city_idx = 2;
    app.info_view = InfoSubView::Weather3Day;
    capture_frame(&mut fb, out_dir, &mut frames, &app, "05a_info_weather3d_xiamen")?;

    // 5b. INFO Markets & FX Watchlist
    app.info_view = InfoSubView::Markets;
    capture_frame(&mut fb, out_dir, &mut frames, &app, "05b_info_markets")?;

    // 6. SYS Settings
    app.page = PageId::Sys;
    app.sys_selected_idx = 2; // Highlight DECK KNOB HID row
    capture_frame(&mut fb, out_dir, &mut frames, &app, "06_sys")?;

    // Compose crisp 4x2 contact sheet (2320 x 1020)
    let tile_w = FB_W * 2;
    let tile_h = FB_H * 2;
    let pad = 20usize;
    let cols = 4usize;
    let rows = 2usize;
    let sheet_w = cols * tile_w + (cols + 1) * pad;
    let sheet_h = rows * tile_h + (rows + 1) * pad;
    let mut sheet = vec![14u8; sheet_w * sheet_h * 3];

    for (idx, rgb) in frames.iter().take(cols * rows).enumerate() {
        let r = idx / cols;
        let c = idx % cols;
        let ox = pad + c * (tile_w + pad);
        let oy = pad + r * (tile_h + pad);
        for y in 0..tile_h {
            let src_row = y * tile_w * 3;
            let dst_row = ((oy + y) * sheet_w + ox) * 3;
            sheet[dst_row..dst_row + tile_w * 3].copy_from_slice(&rgb[src_row..src_row + tile_w * 3]);
        }
    }

    let sheet_path = out_dir.join("deskpod_v1_ui_overview.png");
    save_rgb_png(&sheet_path, sheet_w as u32, sheet_h as u32, &sheet)?;
    println!("[OK] Rendered 4x2 UI overview sheet: {}", sheet_path.display());
    Ok(())
}

fn run_interactive_simulator() {
    let app = Arc::new(Mutex::new(DeskPodApp::demo_populated()));
    web_server::spawn_web_server(Arc::clone(&app), "127.0.0.1:8088");

    println!("\n=== DeskPod V1.0 Rust Interactive Simulator ===");
    println!("  Keys [1] [2] [3]      : Physical K1 / K2 / K3 (Shift+3 = K3 Long Press)");
    println!("  [Left]/[Right] / Wheel: Twist EC11 Rotary Knob (CCW / CW)");
    println!("  [Space] / [Enter]     : EC11 Short Press (Next Page)");
    println!("  [S]                   : EC11 Long Press (Screen Sleep / Wake)");
    println!("  [U]                   : Toggle USB-C vs Battery Power Mode");
    println!("  Web Config Portal     : http://127.0.0.1:8088/");
    println!("  Webhook Test Command  : curl -X POST http://127.0.0.1:8088/api/notify -d '{{\"title\":\"BUILD OK\",\"msg\":\"0 warnings\",\"progress\":100,\"level\":\"success\"}}'");
    println!("===============================================\n");

    let mut window = Window::new(
        "DeskPod V1.0 — Rust Simulator (Web UI: http://127.0.0.1:8088)",
        WIN_W,
        WIN_H,
        WindowOptions::default(),
    )
    .expect("Failed to open simulator window (is DISPLAY set?)");
    window.set_target_fps(30);

    let mut fb = Framebuffer::new();
    let mut win_buf = vec![0u32; WIN_W * WIN_H];
    let mut knob_angle: f32 = -45.0;
    let mut last_tick = Instant::now();
    let start = Instant::now();
    let mut prev_mouse_down = false;

    while window.is_open() && !window.is_key_down(Key::Escape) {
        let mut events: Vec<InputEvent> = Vec::new();
        let mut pressed_visual: Option<usize> = None;

        // Keyboard controls
        let shift = window.is_key_down(Key::LeftShift) || window.is_key_down(Key::RightShift);
        if window.is_key_pressed(Key::Key1, KeyRepeat::No) {
            events.push(InputEvent::K1Press);
            pressed_visual = Some(0);
        }
        if window.is_key_pressed(Key::Key2, KeyRepeat::No) {
            events.push(InputEvent::K2Press);
            pressed_visual = Some(1);
        }
        if window.is_key_pressed(Key::Key3, KeyRepeat::No) {
            if shift {
                events.push(InputEvent::K3LongPress);
            } else {
                events.push(InputEvent::K3Press);
            }
            pressed_visual = Some(2);
        }
        if window.is_key_pressed(Key::Left, KeyRepeat::Yes) || window.is_key_pressed(Key::LeftBracket, KeyRepeat::Yes) {
            events.push(InputEvent::EncRotate(-1));
            knob_angle -= 18.0;
        }
        if window.is_key_pressed(Key::Right, KeyRepeat::Yes) || window.is_key_pressed(Key::RightBracket, KeyRepeat::Yes) {
            events.push(InputEvent::EncRotate(1));
            knob_angle += 18.0;
        }
        if window.is_key_pressed(Key::Space, KeyRepeat::No) || window.is_key_pressed(Key::Enter, KeyRepeat::No) {
            events.push(InputEvent::EncShortPress);
        }
        if window.is_key_pressed(Key::S, KeyRepeat::No) {
            events.push(InputEvent::EncLongPress);
        }
        if window.is_key_pressed(Key::U, KeyRepeat::No) {
            let mut g = app.lock().unwrap();
            g.power.usb_present = !g.power.usb_present;
            g.backlight_pct = if g.power.usb_present {
                g.config.brightness_usb
            } else {
                g.config.brightness_bat
            };
            let mode_s = if g.power.usb_present { "USB POWER" } else { "BATTERY MODE" };
            g.set_toast(mode_s);
        }

        // Mouse wheel -> EC11 rotation
        if let Some((_, sy)) = window.get_scroll_wheel() {
            if sy > 0.1 {
                events.push(InputEvent::EncRotate(1));
                knob_angle += 18.0;
            } else if sy < -0.1 {
                events.push(InputEvent::EncRotate(-1));
                knob_angle -= 18.0;
            }
        }

        // Mouse clicks on physical K1/K2/K3 keycaps and EC11 knob
        let mouse_down = window.get_mouse_down(MouseButton::Left);
        if mouse_down && !prev_mouse_down {
            if let Some((mx, my)) = window.get_mouse_pos(MouseMode::Clamp) {
                let (mx, my) = (mx as usize, my as usize);
                for (i, &(rx, ry, rw, rh)) in KEY_RECTS.iter().enumerate() {
                    if mx >= rx && mx < rx + rw && my >= ry && my < ry + rh {
                        pressed_visual = Some(i);
                        events.push(match i {
                            0 => InputEvent::K1Press,
                            1 => InputEvent::K2Press,
                            _ => InputEvent::K3Press,
                        });
                    }
                }
                let dx = mx as i32 - KNOB_CX;
                let dy = my as i32 - KNOB_CY;
                if dx * dx + dy * dy <= KNOB_R * KNOB_R {
                    events.push(InputEvent::EncShortPress);
                }
            }
        }
        prev_mouse_down = mouse_down;

        // Tick 1Hz clock & Pomodoro + process input events
        let now_ms = start.elapsed().as_millis() as u64;
        let (leds, bl) = {
            let mut g = app.lock().unwrap();
            if last_tick.elapsed() >= Duration::from_secs(1) {
                last_tick = Instant::now();
                g.tick_1hz();
            }
            for ev in events {
                let effects = g.handle_event(ev);
                for eff in effects {
                    println!("[EFFECT] {eff:?}");
                }
            }
            deskpod_ui::render(&mut fb, &g).unwrap();
            (g.compute_rgb(now_ms), g.backlight_pct)
        };

        compose_hardware_frame(&mut win_buf, &fb, leds, knob_angle, pressed_visual, bl);
        window.update_with_buffer(&win_buf, WIN_W, WIN_H).unwrap();
    }
}
