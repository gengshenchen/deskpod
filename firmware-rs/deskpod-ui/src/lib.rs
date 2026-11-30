pub mod digits;
pub mod icons;
pub mod theme;

use deskpod_core::{
    DeskPodApp, FocusMode, InfoSubView, NotifyLevel, PageId, SysItem, WeatherKind,
};
use embedded_graphics::{
    mono_font::{
        iso_8859_1::{FONT_10X20, FONT_6X10, FONT_7X13, FONT_7X13_BOLD, FONT_8X13_BOLD},
        MonoTextStyle,
    },
    pixelcolor::Rgb565,
    prelude::*,
    primitives::{Line, PrimitiveStyle, Rectangle, RoundedRectangle},
    text::{Alignment, Baseline, Text, TextStyleBuilder},
};

use crate::digits::{draw_numeric_string, measure_string, DigitSpec};
use crate::icons::{draw_weather_icon, draw_wifi_glyph};

/// Render the entire 280×240 DeskPod screen into any `DrawTarget<Color = Rgb565>`.
/// 100% shared between ESP32-S3 ST7789V2 PSRAM framebuffer and Linux desktop simulator!
pub fn render<D>(target: &mut D, app: &DeskPodApp) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    Rectangle::new(Point::zero(), Size::new(theme::SCREEN_W as u32, theme::SCREEN_H as u32))
        .into_styled(PrimitiveStyle::with_fill(theme::BG))
        .draw(target)?;

    if app.screen_asleep {
        // Minimal OLED-like standby indicator in center (real HW also turns backlight PWM=0)
        draw_text_centered(
            target,
            "STANDBY  ·  PRESS ANY KEY",
            Point::new(theme::SCREEN_W / 2, theme::SCREEN_H / 2),
            &FONT_6X10,
            theme::DIM,
        )?;
        return Ok(());
    }

    draw_top_bar(target, app)?;

    match app.page {
        PageId::Desk => draw_page_desk(target, app)?,
        PageId::Host => draw_page_host(target, app)?,
        PageId::Focus => draw_page_focus(target, app)?,
        PageId::Deck => draw_page_deck(target, app)?,
        PageId::Info => draw_page_info(target, app)?,
        PageId::Sys => draw_page_sys(target, app)?,
    }

    draw_footer_bar(target, app)?;

    // Optional transient toast overlay (centered at top bar)
    if let Some((ref msg, _)) = app.toast {
        let w = ((msg.len() as i32) * 7 + 18).clamp(80, 180);
        let x = (theme::SCREEN_W - w) / 2;
        draw_card(target, x, 3, w, 20, 5, theme::ORANGE_DIM, theme::ORANGE)?;
        draw_text_centered(target, msg, Point::new(theme::SCREEN_W / 2, 13), &FONT_6X10, theme::TEXT)?;
    }

    Ok(())
}

fn draw_top_bar<D>(target: &mut D, app: &DeskPodApp) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    // Braun orange square marker + page tag
    RoundedRectangle::with_equal_corners(
        Rectangle::new(Point::new(10, 10), Size::new(6, 6)),
        Size::new(1, 1),
    )
    .into_styled(PrimitiveStyle::with_fill(theme::ORANGE))
    .draw(target)?;

    draw_text_left(
        target,
        app.page.short_tag(),
        Point::new(22, 13),
        &FONT_7X13_BOLD,
        theme::TEXT,
    )?;

    // Enabled page indicator pills centered
    let pages = app.enabled_pages();
    let total_w: i32 = pages
        .iter()
        .map(|&p| if p == app.page { 12 } else { 4 })
        .sum::<i32>()
        + ((pages.len().saturating_sub(1)) as i32) * 5;
    let mut px = (theme::SCREEN_W - total_w) / 2;
    for &p in &pages {
        let active = p == app.page;
        let pw = if active { 12 } else { 4 };
        let col = if active { theme::ORANGE } else { theme::DIM };
        RoundedRectangle::with_equal_corners(
            Rectangle::new(Point::new(px, 11), Size::new(pw as u32, 4)),
            Size::new(2, 2),
        )
        .into_styled(PrimitiveStyle::with_fill(col))
        .draw(target)?;
        px += pw + 5;
    }

    // Right status: Wi-Fi glyph + USB/BAT badge
    let power_str = if app.power.usb_present {
        format!("USB {}%", app.power.soc_pct)
    } else {
        format!("BAT {}%", app.power.soc_pct)
    };
    let power_col = if app.power.usb_present {
        theme::CYAN
    } else if app.power.soc_pct > 20 {
        theme::GREEN
    } else {
        theme::RED
    };
    draw_text_right(
        target,
        &power_str,
        Point::new(270, 13),
        &FONT_6X10,
        power_col,
    )?;

    let wifi_x = 270 - (power_str.len() as i32) * 6 - 14;
    draw_wifi_glyph(target, Point::new(wifi_x, 8), app.wifi.connected, app.wifi.ap_mode)?;

    // Subtle divider line
    Line::new(Point::new(8, 26), Point::new(272, 26))
        .into_styled(PrimitiveStyle::with_stroke(theme::DIVIDER, 1))
        .draw(target)
}

fn draw_footer_bar<D>(target: &mut D, app: &DeskPodApp) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    let labels = app.footer_labels();
    let xs = [8, 98, 188];
    let w = 84;
    for (i, &label) in labels.iter().enumerate() {
        let hi = app.page == PageId::Deck && app.deck_last_key.map(|(k, _)| k == i).unwrap_or(false);
        let fill = if hi { theme::ORANGE_DIM } else { theme::SURFACE };
        let border = if hi { theme::ORANGE } else { theme::BORDER };
        let fg = if hi { theme::ORANGE } else { theme::TEXT_SOFT };
        draw_card(target, xs[i], 212, w, 22, 5, fill, border)?;
        draw_text_centered(
            target,
            label,
            Point::new(xs[i] + w / 2, 223),
            &FONT_7X13_BOLD,
            fg,
        )?;
    }
    Ok(())
}

// ============================================================================
// Page 1: DESK (Hero Clock + Multi-City Weather + SHT40 Indoor)
// ============================================================================
fn draw_page_desk<D>(target: &mut D, app: &DeskPodApp) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    // Hero Clock: HH:MM in Braun geometric digits
    let time_s = format!("{:02}:{:02}", app.clock.hour, app.clock.minute);
    let colon_col = if (app.clock.second & 1) == 0 {
        theme::ORANGE
    } else {
        theme::DIM
    };
    draw_numeric_string(
        target,
        &time_s,
        Point::new(14, 38),
        DigitSpec::HERO_CLOCK,
        theme::TEXT,
        colon_col,
    )?;

    // Right stacked date & seconds pill
    let sec_s = format!(":{:02}", app.clock.second);
    draw_text_right(target, &sec_s, Point::new(268, 48), &FONT_10X20, theme::CYAN)?;
    draw_text_right(
        target,
        &app.clock.weekday,
        Point::new(268, 69),
        &FONT_8X13_BOLD,
        theme::ORANGE,
    )?;
    let date_s = format!("{:02} {}", app.clock.day, app.clock.month);
    draw_text_right(target, &date_s, Point::new(268, 84), &FONT_7X13_BOLD, theme::TEXT_SOFT)?;

    // Weather Hero Card (y=98..164, height=66)
    draw_card(target, 8, 98, 264, 66, 8, theme::SURFACE, theme::BORDER)?;
    if let Some(w) = app.active_weather() {
        draw_weather_icon(target, w.kind, Point::new(36, 131), 32)?;

        // City selector header with knob pagination indicator
        let city_count = app.config.cities.len().max(1);
        let city_idx = app.config.active_city_idx.min(city_count - 1);
        draw_text_left(target, &w.city_name, Point::new(64, 114), &FONT_8X13_BOLD, theme::TEXT)?;

        // Tiny pagination dots next to city name
        let dot_start = 64 + (w.city_name.len() as i32) * 8 + 8;
        for i in 0..city_count.min(5) {
            let col = if i == city_idx { theme::ORANGE } else { theme::DIM };
            RoundedRectangle::with_equal_corners(
                Rectangle::new(Point::new(dot_start + (i as i32) * 7, 112), Size::new(4, 4)),
                Size::new(2, 2),
            )
            .into_styled(PrimitiveStyle::with_fill(col))
            .draw(target)?;
        }

        // Condition + H/L forecast summary
        let cond_col = match w.kind {
            WeatherKind::Clear => theme::ORANGE,
            WeatherKind::Rain | WeatherKind::Snow => theme::CYAN,
            WeatherKind::Storm => theme::AMBER,
            _ => theme::TEXT_SOFT,
        };
        draw_text_left(target, w.kind.label(), Point::new(64, 133), &FONT_7X13_BOLD, cond_col)?;

        let hl_s = format!(
            "H:{:.0}°  L:{:.0}°  POP:{}%",
            w.daily[0].temp_max_c, w.daily[0].temp_min_c, w.daily[0].pop_pct
        );
        draw_text_left(target, &hl_s, Point::new(64, 151), &FONT_6X10, theme::MUTED)?;

        // Right-aligned hero outdoor temp
        let temp_s = format!("{:.0}°", w.temp_c.round());
        let tw = measure_string(&temp_s, DigitSpec::MEDIUM_TEMP);
        draw_numeric_string(
            target,
            &temp_s,
            Point::new(264 - tw, 116),
            DigitSpec::MEDIUM_TEMP,
            theme::TEXT,
            theme::ORANGE,
        )?;
    } else {
        draw_text_centered(
            target,
            "NO WEATHER DATA  ·  PRESS SYNC",
            Point::new(140, 131),
            &FONT_6X10,
            theme::MUTED,
        )?;
    }

    // Bottom Indoor SHT40 Environment Strip (y=171..205, height=34)
    draw_card(target, 8, 171, 264, 34, 7, theme::SURFACE, theme::BORDER)?;
    draw_text_left(target, "INDOOR", Point::new(18, 188), &FONT_6X10, theme::MUTED)?;
    if app.indoor.valid {
        let t_s = format!("{:.1}°C", app.indoor.temp_c);
        let h_s = format!("{:.0}%RH", app.indoor.rh_pct);
        draw_text_left(target, &t_s, Point::new(64, 188), &FONT_8X13_BOLD, theme::TEXT)?;
        draw_text_left(target, &h_s, Point::new(126, 188), &FONT_8X13_BOLD, theme::CYAN)?;

        let tag = app.indoor.comfort_tag();
        let (pill_bg, pill_fg) = match tag {
            "IDEAL" => (theme::GREEN_DIM, theme::GREEN),
            "WARM" => (theme::ORANGE_DIM, theme::ORANGE),
            "HUMID" => (theme::CYAN_DIM, theme::CYAN),
            _ => (theme::AMBER_DIM, theme::AMBER),
        };
        draw_card(target, 208, 178, 54, 20, 4, pill_bg, pill_fg)?;
        draw_text_centered(target, tag, Point::new(235, 188), &FONT_6X10, pill_fg)?;
    } else {
        draw_text_left(target, "SHT40 N/A", Point::new(68, 188), &FONT_7X13_BOLD, theme::RED)?;
    }
    Ok(())
}

// ============================================================================
// Page 2: HOST / AI (Multi-Agent Radar & Webhook Progress Console)
// ============================================================================
fn draw_page_host<D>(target: &mut D, app: &DeskPodApp) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    let level_colors = |lvl: NotifyLevel| -> (Rgb565, Rgb565) {
        match lvl {
            NotifyLevel::Running | NotifyLevel::Info => (theme::CYAN_DIM, theme::CYAN),
            NotifyLevel::Waiting => (theme::AMBER_DIM, theme::AMBER),
            NotifyLevel::Success => (theme::GREEN_DIM, theme::GREEN),
            NotifyLevel::Error => (theme::RED_DIM, theme::RED),
        }
    };

    if let Some(n) = app.active_notification() {
        let (badge_bg, badge_fg) = level_colors(n.level);
        let accent = n.rgb.map(theme::rgb888_to_565).unwrap_or(badge_fg);

        // Top Multi-Agent Radar Strip (maps 1:1 to top 3 physical WS2812 RGB LEDs!)
        if app.notifications.len() >= 2 {
            let slot_xs = [8, 98, 188];
            let slot_w = 84;
            for (slot, &sx) in slot_xs.iter().enumerate() {
                if let Some(ag) = app.notifications.get(slot) {
                    let (s_bg, s_fg) = level_colors(ag.level);
                    let selected = slot == app.active_notif_idx;
                    draw_card(
                        target,
                        sx,
                        33,
                        slot_w,
                        19,
                        4,
                        if selected { s_bg } else { theme::SURFACE },
                        if selected { s_fg } else { theme::DIVIDER },
                    )?;
                    // Colored LED dot inside pill
                    RoundedRectangle::with_equal_corners(
                        Rectangle::new(Point::new(sx + 6, 39), Size::new(6, 6)),
                        Size::new(3, 3),
                    )
                    .into_styled(PrimitiveStyle::with_fill(s_fg))
                    .draw(target)?;
                    let tag = format!("{}·{}", slot + 1, ag.level.badge());
                    draw_text_left(
                        target,
                        &tag,
                        Point::new(sx + 16, 42),
                        &FONT_6X10,
                        if selected { theme::TEXT } else { s_fg },
                    )?;
                } else {
                    draw_card(target, sx, 33, slot_w, 19, 4, theme::BG, theme::DIVIDER)?;
                    draw_text_centered(target, "--", Point::new(sx + slot_w / 2, 42), &FONT_6X10, theme::DIM)?;
                }
            }
        } else {
            draw_card(target, 8, 33, 48, 19, 4, badge_bg, badge_fg)?;
            draw_text_centered(target, n.level.badge(), Point::new(32, 42), &FONT_6X10, badge_fg)?;
            draw_text_left(target, "1 AGENT", Point::new(64, 42), &FONT_6X10, theme::MUTED)?;
            draw_text_right(target, &n.time_label, Point::new(270, 42), &FONT_6X10, theme::MUTED)?;
        }

        // Main Notification Card (y=58..184)
        draw_card(target, 8, 58, 264, 126, 8, theme::SURFACE, theme::BORDER)?;
        // Signature Braun vertical accent bar
        RoundedRectangle::with_equal_corners(
            Rectangle::new(Point::new(14, 68), Size::new(4, 106)),
            Size::new(2, 2),
        )
        .into_styled(PrimitiveStyle::with_fill(accent))
        .draw(target)?;

        draw_text_left(target, &truncate_str(&n.title, 22), Point::new(26, 76), &FONT_8X13_BOLD, theme::TEXT)?;
        draw_text_right(target, &n.time_label, Point::new(262, 76), &FONT_6X10, theme::MUTED)?;

        // Wrapped message body (up to 3 clean lines)
        let lines = wrap_words(&n.msg, 32, 3);
        for (i, line) in lines.iter().enumerate() {
            draw_text_left(
                target,
                line,
                Point::new(26, 98 + (i as i32) * 16),
                &FONT_7X13,
                theme::TEXT_SOFT,
            )?;
        }

        // Optional segmented Braun progress bar
        if let Some(p) = n.progress {
            let p_clamped = p.min(100);
            draw_segmented_bar(target, 26, 152, 188, 14, 20, p_clamped, accent)?;
            let pct_s = format!("{p_clamped}%");
            draw_text_right(target, &pct_s, Point::new(262, 159), &FONT_8X13_BOLD, theme::TEXT)?;
        } else {
            draw_text_left(
                target,
                "K1: APPROVE   ·   TURN: AGENTS",
                Point::new(26, 162),
                &FONT_6X10,
                theme::MUTED,
            )?;
        }

        // Multi-agent summary or webhook footer hint
        if app.notifications.len() >= 2 {
            let wait_n = app
                .notifications
                .iter()
                .filter(|x| matches!(x.level, NotifyLevel::Waiting | NotifyLevel::Error))
                .count();
            let run_n = app
                .notifications
                .iter()
                .filter(|x| x.level == NotifyLevel::Running)
                .count();
            let done_n = app
                .notifications
                .iter()
                .filter(|x| x.level == NotifyLevel::Success)
                .count();
            let summary = format!(
                "{} AGENTS · {} WAIT · {} RUN · {} DONE",
                app.notifications.len(),
                wait_n,
                run_n,
                done_n
            );
            draw_text_centered(target, &summary, Point::new(140, 198), &FONT_6X10, theme::MUTED)?;
        } else {
            let url = format!("WEBHOOK: http://{}/api/notify", app.wifi.ip);
            draw_text_centered(target, &url, Point::new(140, 198), &FONT_6X10, theme::DIM)?;
        }
    } else {
        draw_card(target, 8, 44, 264, 148, 8, theme::SURFACE, theme::BORDER)?;
        draw_text_centered(target, "NO ACTIVE AGENTS", Point::new(140, 96), &FONT_8X13_BOLD, theme::TEXT_SOFT)?;
        let url = format!("POST http://{}/api/notify", app.wifi.ip);
        draw_text_centered(target, &url, Point::new(140, 122), &FONT_6X10, theme::CYAN)?;
        draw_text_centered(
            target,
            "USE scripts/deskpod-notify.sh IN HOOKS",
            Point::new(140, 142),
            &FONT_6X10,
            theme::MUTED,
        )?;
    }
    Ok(())
}

// ============================================================================
// Page 3: FOCUS (Physical Pomodoro Timer)
// ============================================================================
fn draw_page_focus<D>(target: &mut D, app: &DeskPodApp) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    let f = &app.focus;
    let (mode_bg, mode_fg) = match f.mode {
        FocusMode::Work => (theme::ORANGE_DIM, theme::ORANGE),
        FocusMode::Break => (theme::GREEN_DIM, theme::GREEN),
    };

    // Mode pill + state + session count
    draw_card(target, 10, 34, 58, 20, 4, mode_bg, mode_fg)?;
    draw_text_centered(target, f.mode.label(), Point::new(39, 44), &FONT_7X13_BOLD, mode_fg)?;

    let state_s = if f.finished {
        "SESSION COMPLETE"
    } else if f.running {
        "RUNNING"
    } else {
        "PAUSED · TURN +/-5M"
    };
    let state_col = if f.finished {
        theme::GREEN
    } else if f.running {
        theme::CYAN
    } else {
        theme::MUTED
    };
    draw_text_left(target, state_s, Point::new(76, 44), &FONT_6X10, state_col)?;

    let sess_s = format!("#{}", f.completed_sessions);
    draw_text_right(target, &sess_s, Point::new(268, 44), &FONT_7X13_BOLD, theme::ORANGE)?;

    // Hero countdown MM:SS
    let mins = f.remaining_sec / 60;
    let secs = f.remaining_sec % 60;
    let cd_s = format!("{mins:02}:{secs:02}");
    let digit_col = if f.finished {
        theme::GREEN
    } else if f.running && f.remaining_sec <= 60 {
        theme::AMBER
    } else {
        theme::TEXT
    };
    let tw = measure_string(&cd_s, DigitSpec::HERO_TIMER);
    draw_numeric_string(
        target,
        &cd_s,
        Point::new((theme::SCREEN_W - tw) / 2, 68),
        DigitSpec::HERO_TIMER,
        digit_col,
        if f.running && (secs % 2 == 1) {
            theme::DIM
        } else {
            mode_fg
        },
    )?;

    // Segmented progress bar card
    let pct = f.progress_pct();
    draw_card(target, 8, 144, 264, 34, 7, theme::SURFACE, theme::BORDER)?;
    let bar_col = if f.finished || f.mode == FocusMode::Break {
        theme::GREEN
    } else if f.running && f.remaining_sec <= 60 {
        theme::AMBER
    } else {
        theme::CYAN
    };
    draw_segmented_bar(target, 18, 154, 198, 14, 22, pct, bar_col)?;
    let pct_s = format!("{pct}%");
    draw_text_right(target, &pct_s, Point::new(262, 161), &FONT_7X13_BOLD, theme::TEXT)?;

    // Subtle status line below
    let sub = format!(
        "LED CUE: {}  ·  TARGET {}M",
        if f.mode == FocusMode::Work { "CYAN->AMBER" } else { "MINT" },
        f.total_sec / 60
    );
    draw_text_centered(target, &sub, Point::new(140, 194), &FONT_6X10, theme::MUTED)
}

// ============================================================================
// Page 4: DECK (USB HID Macro Console + Configurable EC11 Knob)
// ============================================================================
fn draw_page_deck<D>(target: &mut D, app: &DeskPodApp) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    let prof = app.config.active_deck();

    // Left: Profile card
    draw_card(target, 8, 34, 126, 48, 7, theme::SURFACE, theme::BORDER)?;
    draw_text_left(target, "PROFILE (HOLD K3)", Point::new(16, 46), &FONT_6X10, theme::MUTED)?;
    draw_text_left(target, &prof.name, Point::new(16, 66), &FONT_10X20, theme::ORANGE)?;

    // Right: Configurable EC11 Knob HID card (symmetric with Profile card)
    let knob_hi = app.deck_last_knob.is_some();
    draw_card(
        target,
        142,
        34,
        130,
        48,
        7,
        if knob_hi { theme::CYAN_DIM } else { theme::SURFACE },
        if knob_hi { theme::CYAN } else { theme::BORDER },
    )?;
    draw_text_left(target, "KNOB", Point::new(150, 46), &FONT_6X10, theme::MUTED)?;
    draw_text_right(
        target,
        prof.knob_mode.hint(),
        Point::new(264, 46),
        &FONT_6X10,
        theme::TEXT_SOFT,
    )?;
    draw_text_left(
        target,
        prof.knob_mode.label(),
        Point::new(150, 66),
        &FONT_10X20,
        theme::CYAN,
    )?;

    // 3 Physical Keycap Cards aligned over K1 / K2 / K3
    let xs = [8, 99, 190];
    let kw = 82;
    for (i, key) in prof.keys.iter().enumerate() {
        let active = app.deck_last_key.map(|(idx, _)| idx == i).unwrap_or(false);
        let fill = if active { theme::ORANGE_DIM } else { theme::SURFACE };
        let border = if active { theme::ORANGE } else { theme::BORDER };
        draw_card(target, xs[i], 90, kw, 98, 8, fill, border)?;

        // Top K1/K2/K3 micro pill
        let ktag = format!("K{}", i + 1);
        draw_card(target, xs[i] + 8, 98, 24, 15, 3, theme::SURFACE_HI, theme::DIVIDER)?;
        draw_text_centered(
            target,
            &ktag,
            Point::new(xs[i] + 20, 105),
            &FONT_6X10,
            if active { theme::ORANGE } else { theme::MUTED },
        )?;

        // Main macro label
        draw_text_centered(
            target,
            &truncate_str(&key.label, 8),
            Point::new(xs[i] + kw / 2, 138),
            &FONT_8X13_BOLD,
            if active { theme::ORANGE } else { theme::TEXT },
        )?;

        // Combo hint
        draw_text_centered(
            target,
            &truncate_str(&key.combo, 11),
            Point::new(xs[i] + kw / 2, 166),
            &FONT_6X10,
            theme::MUTED,
        )?;
    }

    let hid_line = if app.power.usb_present {
        "USB HID COMPOSITE ACTIVE · EDIT IN WEB UI"
    } else {
        "BATTERY MODE · PLUG USB-C FOR HID"
    };
    draw_text_centered(
        target,
        hid_line,
        Point::new(140, 200),
        &FONT_6X10,
        if app.power.usb_present { theme::DIM } else { theme::AMBER },
    )
}

// ============================================================================
// Page 5: INFO (Sub-view A: 3-Day Weather | Sub-view B: Markets & FX)
// ============================================================================
fn draw_page_info<D>(target: &mut D, app: &DeskPodApp) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    // Top sub-view switcher pills
    let w_act = app.info_view == InfoSubView::Weather3Day;
    draw_card(
        target,
        8,
        33,
        104,
        20,
        5,
        if w_act { theme::ORANGE_DIM } else { theme::SURFACE },
        if w_act { theme::ORANGE } else { theme::BORDER },
    )?;
    draw_text_centered(
        target,
        "3-DAY FORECAST",
        Point::new(60, 43),
        &FONT_6X10,
        if w_act { theme::ORANGE } else { theme::MUTED },
    )?;

    draw_card(
        target,
        118,
        33,
        74,
        20,
        5,
        if !w_act { theme::ORANGE_DIM } else { theme::SURFACE },
        if !w_act { theme::ORANGE } else { theme::BORDER },
    )?;
    draw_text_centered(
        target,
        "MARKETS",
        Point::new(155, 43),
        &FONT_6X10,
        if !w_act { theme::ORANGE } else { theme::MUTED },
    )?;

    match app.info_view {
        InfoSubView::Weather3Day => {
            if let Some(w) = app.active_weather() {
                draw_text_right(
                    target,
                    &w.city_name,
                    Point::new(270, 43),
                    &FONT_7X13_BOLD,
                    theme::TEXT,
                )?;

                // Current details summary strip (y=58..84)
                draw_card(target, 8, 58, 264, 26, 6, theme::SURFACE, theme::BORDER)?;
                let detail = format!(
                    "NOW {:.0}°C  FEELS {:.0}°C  RH {}%  WIND {:.0}K",
                    w.temp_c, w.feels_like_c, w.humidity_pct, w.wind_kmh
                );
                draw_text_centered(target, &detail, Point::new(140, 71), &FONT_6X10, theme::TEXT_SOFT)?;

                // 3-Day equal columns (y=90..204)
                let xs = [8, 99, 190];
                let cw = 82;
                for (i, d) in w.daily.iter().enumerate() {
                    let is_today = i == 0;
                    draw_card(
                        target,
                        xs[i],
                        90,
                        cw,
                        114,
                        7,
                        theme::SURFACE,
                        if is_today { theme::ORANGE } else { theme::BORDER },
                    )?;
                    draw_text_centered(
                        target,
                        &d.day_label,
                        Point::new(xs[i] + cw / 2, 103),
                        &FONT_7X13_BOLD,
                        if is_today { theme::ORANGE } else { theme::TEXT },
                    )?;

                    draw_weather_icon(target, d.kind, Point::new(xs[i] + cw / 2, 132), 26)?;

                    let hl = format!("{:.0}°/{:.0}°", d.temp_max_c.round(), d.temp_min_c.round());
                    draw_text_centered(
                        target,
                        &hl,
                        Point::new(xs[i] + cw / 2, 165),
                        &FONT_7X13_BOLD,
                        theme::TEXT,
                    )?;

                    let pop_s = format!("RAIN {}%", d.pop_pct);
                    let pop_col = if d.pop_pct >= 50 { theme::CYAN } else { theme::MUTED };
                    draw_text_centered(
                        target,
                        &pop_s,
                        Point::new(xs[i] + cw / 2, 186),
                        &FONT_6X10,
                        pop_col,
                    )?;
                }
            }
        }
        InfoSubView::Markets => {
            draw_text_right(target, "LIVE FX/SPOT", Point::new(270, 43), &FONT_6X10, theme::MUTED)?;

            for (i, q) in app.markets.iter().take(3).enumerate() {
                let y = 60 + (i as i32) * 49;
                draw_card(target, 8, y, 264, 44, 7, theme::SURFACE, theme::BORDER)?;

                // Left symbol + category
                draw_text_left(target, &q.symbol, Point::new(16, y + 15), &FONT_8X13_BOLD, theme::TEXT)?;
                draw_text_left(target, &q.name, Point::new(16, y + 32), &FONT_6X10, theme::MUTED)?;

                // Center mini sparkline
                let up = q.change_pct >= 0.0;
                let trend_col = if up { theme::GREEN } else { theme::RED };
                draw_sparkline(target, 104, y + 10, 62, 24, &q.sparkline, trend_col)?;

                // Right price + change badge
                let price_s = match q.decimals {
                    0 => format!("{:.0}", q.price),
                    1 => format!("{:.1}", q.price),
                    2 => format!("{:.2}", q.price),
                    _ => format!("{:.4}", q.price),
                };
                draw_text_right(target, &price_s, Point::new(264, y + 15), &FONT_8X13_BOLD, theme::TEXT)?;

                let chg_s = format!("{:+.2}%", q.change_pct);
                draw_text_right(target, &chg_s, Point::new(264, y + 32), &FONT_6X10, trend_col)?;
            }
        }
    }
    Ok(())
}

// ============================================================================
// Page 6: SYS (System Telemetry & Interactive Settings)
// ============================================================================
fn draw_page_sys<D>(target: &mut D, app: &DeskPodApp) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    // Hardware summary bar (y=33..63)
    draw_card(target, 8, 33, 264, 30, 6, theme::SURFACE, theme::BORDER)?;
    let v_s = format!(
        "V0.1 · {:.2}V ({}%) · {} CITIES",
        app.power.vsys_mv as f32 / 1000.0,
        app.power.soc_pct,
        app.config.cities.len()
    );
    draw_text_centered(target, &v_s, Point::new(140, 48), &FONT_6X10, theme::CYAN)?;

    // 5 interactive settings rows (y=69..204, 26px each)
    let rows: [(&str, String); 5] = [
        ("BRIGHTNESS", format!("{}%", app.backlight_pct)),
        ("RGB BAR MODE", app.config.rgb_mode.label().to_string()),
        (
            "DECK KNOB HID",
            app.config.active_deck().knob_mode.label().to_string(),
        ),
        ("AUTO SLEEP", format!("{} MIN", app.config.auto_sleep_min)),
        (
            "WEB PORTAL",
            if app.wifi.connected {
                format!("{}.local", app.config.hostname)
            } else {
                "192.168.4.1 (AP)".into()
            },
        ),
    ];

    for (i, (label, val)) in rows.iter().enumerate() {
        let sel = i == (app.sys_selected_idx % SysItem::ALL.len());
        let y = 70 + (i as i32) * 27;
        draw_card(
            target,
            8,
            y,
            264,
            24,
            5,
            if sel { theme::SURFACE_HI } else { theme::SURFACE },
            if sel { theme::ORANGE } else { theme::DIVIDER },
        )?;
        if sel {
            Rectangle::new(Point::new(10, y + 4), Size::new(3, 16))
                .into_styled(PrimitiveStyle::with_fill(theme::ORANGE))
                .draw(target)?;
        }
        draw_text_left(
            target,
            label,
            Point::new(18, y + 12),
            &FONT_6X10,
            if sel { theme::TEXT } else { theme::MUTED },
        )?;
        draw_text_right(
            target,
            val,
            Point::new(262, y + 12),
            &FONT_7X13_BOLD,
            if sel { theme::ORANGE } else { theme::TEXT_SOFT },
        )?;
    }
    Ok(())
}

// ============================================================================
// Primitive Helpers
// ============================================================================

#[allow(clippy::too_many_arguments)]
fn draw_card<D>(
    target: &mut D,
    x: i32,
    y: i32,
    w: i32,
    h: i32,
    radius: u32,
    fill: Rgb565,
    border: Rgb565,
) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    let rr = RoundedRectangle::with_equal_corners(
        Rectangle::new(Point::new(x, y), Size::new(w as u32, h as u32)),
        Size::new(radius, radius),
    );
    rr.into_styled(PrimitiveStyle::with_fill(fill)).draw(target)?;
    rr.into_styled(PrimitiveStyle::with_stroke(border, 1)).draw(target)
}

#[allow(clippy::too_many_arguments)]
fn draw_segmented_bar<D>(
    target: &mut D,
    x: i32,
    y: i32,
    w: i32,
    h: i32,
    segments: usize,
    pct: u8,
    active_col: Rgb565,
) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    let gap = 2i32;
    let n = segments.max(1) as i32;
    let seg_w = ((w - gap * (n - 1)) / n).max(2);
    let filled = ((pct as usize) * segments + 50) / 100;
    for i in 0..segments {
        let sx = x + (i as i32) * (seg_w + gap);
        let col = if i < filled { active_col } else { theme::SURFACE_HI };
        RoundedRectangle::with_equal_corners(
            Rectangle::new(Point::new(sx, y), Size::new(seg_w as u32, h as u32)),
            Size::new(1, 1),
        )
        .into_styled(PrimitiveStyle::with_fill(col))
        .draw(target)?;
    }
    Ok(())
}

fn draw_sparkline<D>(
    target: &mut D,
    x: i32,
    y: i32,
    w: i32,
    h: i32,
    pts: &[f32],
    col: Rgb565,
) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    if pts.len() < 2 {
        return Ok(());
    }
    let min = pts.iter().copied().fold(f32::INFINITY, f32::min);
    let max = pts.iter().copied().fold(f32::NEG_INFINITY, f32::max);
    let span = (max - min).max(1e-6);
    let st = PrimitiveStyle::with_stroke(col, 2);
    let step_x = w as f32 / (pts.len() - 1) as f32;

    let mut prev: Option<Point> = None;
    for (i, &v) in pts.iter().enumerate() {
        let px = x + (i as f32 * step_x).round() as i32;
        let norm = (v - min) / span;
        let py = y + h - (norm * (h as f32)).round() as i32;
        let cur = Point::new(px, py);
        if let Some(p0) = prev {
            Line::new(p0, cur).into_styled(st).draw(target)?;
        }
        prev = Some(cur);
    }
    Ok(())
}

fn draw_text_left<D>(
    target: &mut D,
    text: &str,
    pos: Point,
    font: &embedded_graphics::mono_font::MonoFont<'_>,
    color: Rgb565,
) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    let char_style = MonoTextStyle::new(font, color);
    let text_style = TextStyleBuilder::new()
        .alignment(Alignment::Left)
        .baseline(Baseline::Middle)
        .build();
    Text::with_text_style(text, pos, char_style, text_style).draw(target)?;
    Ok(())
}

fn draw_text_right<D>(
    target: &mut D,
    text: &str,
    pos: Point,
    font: &embedded_graphics::mono_font::MonoFont<'_>,
    color: Rgb565,
) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    let char_style = MonoTextStyle::new(font, color);
    let text_style = TextStyleBuilder::new()
        .alignment(Alignment::Right)
        .baseline(Baseline::Middle)
        .build();
    Text::with_text_style(text, pos, char_style, text_style).draw(target)?;
    Ok(())
}

fn draw_text_centered<D>(
    target: &mut D,
    text: &str,
    pos: Point,
    font: &embedded_graphics::mono_font::MonoFont<'_>,
    color: Rgb565,
) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    let char_style = MonoTextStyle::new(font, color);
    let text_style = TextStyleBuilder::new()
        .alignment(Alignment::Center)
        .baseline(Baseline::Middle)
        .build();
    Text::with_text_style(text, pos, char_style, text_style).draw(target)?;
    Ok(())
}

fn truncate_str(s: &str, max_chars: usize) -> String {
    if s.chars().count() <= max_chars {
        s.to_string()
    } else {
        let mut out: String = s.chars().take(max_chars.saturating_sub(2)).collect();
        out.push_str("..");
        out
    }
}

fn wrap_words(text: &str, max_cols: usize, max_lines: usize) -> Vec<String> {
    let mut lines = Vec::new();
    let mut cur = String::new();
    for word in text.split_whitespace() {
        if cur.is_empty() {
            cur.push_str(word);
        } else if cur.len() + 1 + word.len() <= max_cols {
            cur.push(' ');
            cur.push_str(word);
        } else {
            lines.push(cur);
            if lines.len() >= max_lines {
                return lines;
            }
            cur = word.to_string();
        }
    }
    if !cur.is_empty() && lines.len() < max_lines {
        lines.push(cur);
    }
    lines
}
