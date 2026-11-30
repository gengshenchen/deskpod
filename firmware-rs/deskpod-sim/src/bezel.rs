//! Renders the realistic matte-black DeskPod V0.1 enclosure around the 2x-scaled 280x240 screen,
//! including the 3 glowing top WS2812C-2020 RGB LEDs, 3 tactile mechanical keycaps, and EC11 knob.

use crate::fb::{Framebuffer, FB_H, FB_W};

pub const WIN_W: usize = 740;
pub const WIN_H: usize = 650;
pub const SCALE: usize = 2;
pub const SCREEN_X: usize = 36;
pub const SCREEN_Y: usize = 68;

/// Hit-test bounding boxes `(x, y, w, h)` for interactive clicking in the simulator window.
pub const KEY_RECTS: [(usize, usize, usize, usize); 3] = [
    (SCREEN_X + 16, SCREEN_Y + FB_H * SCALE + 24, 168, 58),
    (SCREEN_X + 196, SCREEN_Y + FB_H * SCALE + 24, 168, 58),
    (SCREEN_X + 376, SCREEN_Y + FB_H * SCALE + 24, 168, 58),
];
pub const KNOB_CX: i32 = 668;
pub const KNOB_CY: i32 = 308;
pub const KNOB_R: i32 = 44;

/// Render complete hardware bezel + screen into `u32` ARGB buffer (`0x00RRGGBB` for `minifb`).
pub fn compose_hardware_frame(
    out_argb: &mut [u32],
    fb: &Framebuffer,
    rgb_leds: [[u8; 3]; 3],
    knob_angle_deg: f32,
    pressed_key: Option<usize>,
    backlight_pct: u8,
) {
    // 1. Matte dark anodized desk background + DeskPod matte charcoal shell
    out_argb.fill(rgb_u32(16, 18, 22));
    fill_rounded_rect(out_argb, 14, 14, WIN_W - 28, WIN_H - 28, 22, rgb_u32(28, 31, 38));
    stroke_rounded_rect(out_argb, 14, 14, WIN_W - 28, WIN_H - 28, 22, rgb_u32(52, 58, 70));

    // 2. Top RGB diffuser pill slot + 3 glowing WS2812C-2020 LEDs
    let slot_x = SCREEN_X + 140;
    let slot_y = 28;
    let slot_w = 280;
    let slot_h = 18;
    fill_rounded_rect(out_argb, slot_x, slot_y, slot_w, slot_h, 9, rgb_u32(14, 16, 20));
    stroke_rounded_rect(out_argb, slot_x, slot_y, slot_w, slot_h, 9, rgb_u32(46, 52, 64));

    let led_xs = [slot_x + 56, slot_x + 140, slot_x + 224];
    let led_cy = (slot_y + slot_h / 2) as i32;
    for (i, &lx) in led_xs.iter().enumerate() {
        draw_led_glow(out_argb, lx as i32, led_cy, 34, rgb_leds[i]);
    }

    // 3. Recessed glossy IPS glass bezel + 2x scaled ST7789V2 screen
    fill_rounded_rect(
        out_argb,
        SCREEN_X - 8,
        SCREEN_Y - 8,
        FB_W * SCALE + 16,
        FB_H * SCALE + 16,
        12,
        rgb_u32(6, 7, 9),
    );
    stroke_rounded_rect(
        out_argb,
        SCREEN_X - 8,
        SCREEN_Y - 8,
        FB_W * SCALE + 16,
        FB_H * SCALE + 16,
        12,
        rgb_u32(44, 50, 62),
    );

    let dim = (backlight_pct.clamp(15, 100) as f32) / 100.0;
    for y in 0..FB_H {
        for x in 0..FB_W {
            let [r, g, b] = fb.rgb888_at(x, y);
            let px = rgb_u32(
                (r as f32 * dim) as u8,
                (g as f32 * dim) as u8,
                (b as f32 * dim) as u8,
            );
            for sy in 0..SCALE {
                let row = (SCREEN_Y + y * SCALE + sy) * WIN_W + SCREEN_X + x * SCALE;
                for sx in 0..SCALE {
                    out_argb[row + sx] = px;
                }
            }
        }
    }

    // 4. Three Kailh MX low-profile physical keycaps underneath screen
    for (i, &(kx, ky, kw, kh)) in KEY_RECTS.iter().enumerate() {
        let down = pressed_key == Some(i);
        let y_off = if down { 2 } else { 0 };
        let fill = if down {
            rgb_u32(58, 36, 26)
        } else {
            rgb_u32(36, 40, 49)
        };
        let border = if down {
            rgb_u32(255, 90, 31)
        } else {
            rgb_u32(68, 76, 92)
        };
        fill_rounded_rect(out_argb, kx, ky + y_off, kw, kh, 10, fill);
        stroke_rounded_rect(out_argb, kx, ky + y_off, kw, kh, 10, border);
        // Subtle Braun concave scoop dish
        fill_rounded_rect(
            out_argb,
            kx + 12,
            ky + 10 + y_off,
            kw - 24,
            kh - 20,
            7,
            if down { rgb_u32(48, 30, 22) } else { rgb_u32(30, 34, 42) },
        );
        // Tactile orange homing bar on K2
        if i == 1 {
            fill_rounded_rect(
                out_argb,
                kx + kw / 2 - 14,
                ky + kh - 14 + y_off,
                28,
                3,
                1,
                rgb_u32(255, 90, 31),
            );
        }
    }

    // 5. Right-side knurled aluminum EC11 rotary encoder knob
    draw_circle_fill(out_argb, KNOB_CX, KNOB_CY, KNOB_R + 6, rgb_u32(18, 20, 25));
    draw_circle_fill(out_argb, KNOB_CX, KNOB_CY, KNOB_R, rgb_u32(54, 60, 72));
    draw_circle_fill(out_argb, KNOB_CX, KNOB_CY, KNOB_R - 5, rgb_u32(38, 43, 52));
    // Knurling notches around rim
    for k in 0..24 {
        let a = (k as f32) * (std::f32::consts::TAU / 24.0) + knob_angle_deg.to_radians();
        let nx = KNOB_CX + ((KNOB_R - 2) as f32 * a.cos()) as i32;
        let ny = KNOB_CY + ((KNOB_R - 2) as f32 * a.sin()) as i32;
        draw_circle_fill(out_argb, nx, ny, 2, rgb_u32(78, 86, 102));
    }
    // Signature Braun orange pointer dot on knob face
    let rad = knob_angle_deg.to_radians();
    let ix = KNOB_CX + ((KNOB_R - 14) as f32 * rad.cos()) as i32;
    let iy = KNOB_CY + ((KNOB_R - 14) as f32 * rad.sin()) as i32;
    draw_circle_fill(out_argb, ix, iy, 4, rgb_u32(255, 90, 31));
}

pub fn argb_to_rgb24(argb: &[u32]) -> Vec<u8> {
    let mut rgb = Vec::with_capacity(argb.len() * 3);
    for &p in argb {
        rgb.push(((p >> 16) & 0xFF) as u8);
        rgb.push(((p >> 8) & 0xFF) as u8);
        rgb.push((p & 0xFF) as u8);
    }
    rgb
}

#[inline]
fn rgb_u32(r: u8, g: u8, b: u8) -> u32 {
    ((r as u32) << 16) | ((g as u32) << 8) | (b as u32)
}

fn draw_led_glow(buf: &mut [u32], cx: i32, cy: i32, radius: i32, rgb: [u8; 3]) {
    if rgb == [0, 0, 0] {
        draw_circle_fill(buf, cx, cy, 4, rgb_u32(26, 30, 36));
        return;
    }
    for dy in -radius..=radius {
        let y = cy + dy;
        if y < 0 || y >= WIN_H as i32 {
            continue;
        }
        for dx in -radius..=radius {
            let x = cx + dx;
            if x < 0 || x >= WIN_W as i32 {
                continue;
            }
            let d2 = (dx * dx + dy * dy) as f32;
            let r2 = (radius * radius) as f32;
            if d2 > r2 {
                continue;
            }
            let falloff = (1.0 - (d2 / r2).sqrt()).powi(2);
            let idx = (y as usize) * WIN_W + (x as usize);
            let dst = buf[idx];
            let dr = ((dst >> 16) & 0xFF) as f32;
            let dg = ((dst >> 8) & 0xFF) as f32;
            let db = (dst & 0xFF) as f32;
            let nr = (dr + rgb[0] as f32 * falloff * 0.95).min(255.0) as u8;
            let ng = (dg + rgb[1] as f32 * falloff * 0.95).min(255.0) as u8;
            let nb = (db + rgb[2] as f32 * falloff * 0.95).min(255.0) as u8;
            buf[idx] = rgb_u32(nr, ng, nb);
        }
    }
    draw_circle_fill(buf, cx, cy, 5, rgb_u32(rgb[0], rgb[1], rgb[2]));
}

fn draw_circle_fill(buf: &mut [u32], cx: i32, cy: i32, r: i32, col: u32) {
    let r2 = r * r;
    for dy in -r..=r {
        let y = cy + dy;
        if y < 0 || y >= WIN_H as i32 {
            continue;
        }
        for dx in -r..=r {
            let x = cx + dx;
            if x < 0 || x >= WIN_W as i32 {
                continue;
            }
            if dx * dx + dy * dy <= r2 {
                buf[(y as usize) * WIN_W + (x as usize)] = col;
            }
        }
    }
}

fn in_rounded_rect(x: i32, y: i32, rx: i32, ry: i32, rw: i32, rh: i32, r: i32) -> bool {
    if x < rx || x >= rx + rw || y < ry || y >= ry + rh {
        return false;
    }
    let r = r.max(0).min((rw - 1) / 2).min((rh - 1) / 2);
    let lx = rx + r;
    let hx = (rx + rw - 1 - r).max(lx);
    let ly = ry + r;
    let hy = (ry + rh - 1 - r).max(ly);
    let cx = x.clamp(lx, hx);
    let cy = y.clamp(ly, hy);
    let dx = x - cx;
    let dy = y - cy;
    dx * dx + dy * dy <= r * r
}

fn fill_rounded_rect(buf: &mut [u32], rx: usize, ry: usize, rw: usize, rh: usize, r: usize, col: u32) {
    let (rx, ry, rw, rh, r) = (rx as i32, ry as i32, rw as i32, rh as i32, r as i32);
    for y in ry..(ry + rh) {
        if y < 0 || y >= WIN_H as i32 {
            continue;
        }
        for x in rx..(rx + rw) {
            if x < 0 || x >= WIN_W as i32 {
                continue;
            }
            if in_rounded_rect(x, y, rx, ry, rw, rh, r) {
                buf[(y as usize) * WIN_W + (x as usize)] = col;
            }
        }
    }
}

fn stroke_rounded_rect(buf: &mut [u32], rx: usize, ry: usize, rw: usize, rh: usize, r: usize, col: u32) {
    let (rx, ry, rw, rh, r) = (rx as i32, ry as i32, rw as i32, rh as i32, r as i32);
    for y in ry..(ry + rh) {
        if y < 0 || y >= WIN_H as i32 {
            continue;
        }
        for x in rx..(rx + rw) {
            if x < 0 || x >= WIN_W as i32 {
                continue;
            }
            if in_rounded_rect(x, y, rx, ry, rw, rh, r)
                && !in_rounded_rect(x, y, rx + 1, ry + 1, rw - 2, rh - 2, (r - 1).max(0))
            {
                buf[(y as usize) * WIN_W + (x as usize)] = col;
            }
        }
    }
}
