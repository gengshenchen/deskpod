//! Minimal geometric vector weather & status icons (Braun / Nothing style).

use deskpod_core::WeatherKind;
use embedded_graphics::{
    pixelcolor::Rgb565,
    prelude::*,
    primitives::{Circle, Line, PrimitiveStyle, Rectangle, RoundedRectangle, Triangle},
};

use crate::theme;

/// Draw a clean vector weather icon centered at `center`, scaled roughly to `size` (24..36 px).
pub fn draw_weather_icon<D>(
    target: &mut D,
    kind: WeatherKind,
    center: Point,
    size: i32,
) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    let s = size.max(20);
    match kind {
        WeatherKind::Clear => draw_sun(target, center, s / 2 - 4, theme::ORANGE),
        WeatherKind::PartlyCloudy => {
            draw_sun(
                target,
                Point::new(center.x + s / 6, center.y - s / 6),
                s / 4,
                theme::ORANGE,
            )?;
            draw_cloud(
                target,
                Point::new(center.x - 2, center.y + s / 8),
                (s * 3) / 4,
                theme::TEXT,
            )
        }
        WeatherKind::Cloudy => {
            draw_cloud(
                target,
                Point::new(center.x + 3, center.y - 3),
                (s * 2) / 3,
                theme::MUTED,
            )?;
            draw_cloud(
                target,
                Point::new(center.x - 2, center.y + 3),
                (s * 3) / 4,
                theme::TEXT_SOFT,
            )
        }
        WeatherKind::Fog => {
            draw_cloud(
                target,
                Point::new(center.x, center.y - 4),
                (s * 3) / 4,
                theme::MUTED,
            )?;
            let st = PrimitiveStyle::with_stroke(theme::TEXT_SOFT, 2);
            for dy in [6, 11] {
                Line::new(
                    Point::new(center.x - s / 3, center.y + dy),
                    Point::new(center.x + s / 3, center.y + dy),
                )
                .into_styled(st)
                .draw(target)?;
            }
            Ok(())
        }
        WeatherKind::Rain => {
            draw_cloud(
                target,
                Point::new(center.x, center.y - 5),
                (s * 3) / 4,
                theme::TEXT_SOFT,
            )?;
            let drop = PrimitiveStyle::with_stroke(theme::CYAN, 2);
            for dx in [-7, 0, 7] {
                Line::new(
                    Point::new(center.x + dx + 1, center.y + 4),
                    Point::new(center.x + dx - 2, center.y + 11),
                )
                .into_styled(drop)
                .draw(target)?;
            }
            Ok(())
        }
        WeatherKind::Snow => {
            draw_cloud(
                target,
                Point::new(center.x, center.y - 5),
                (s * 3) / 4,
                theme::TEXT_SOFT,
            )?;
            let flake = PrimitiveStyle::with_fill(theme::CYAN);
            for (dx, dy) in [(-7, 6), (0, 9), (7, 6)] {
                Circle::with_center(Point::new(center.x + dx, center.y + dy), 3)
                    .into_styled(flake)
                    .draw(target)?;
            }
            Ok(())
        }
        WeatherKind::Storm => {
            draw_cloud(
                target,
                Point::new(center.x, center.y - 5),
                (s * 3) / 4,
                theme::TEXT_SOFT,
            )?;
            // Crisp amber lightning bolt
            Triangle::new(
                Point::new(center.x + 1, center.y + 1),
                Point::new(center.x - 5, center.y + 8),
                Point::new(center.x + 1, center.y + 8),
            )
            .into_styled(PrimitiveStyle::with_fill(theme::AMBER))
            .draw(target)?;
            Triangle::new(
                Point::new(center.x - 1, center.y + 7),
                Point::new(center.x + 5, center.y + 7),
                Point::new(center.x - 2, center.y + 14),
            )
            .into_styled(PrimitiveStyle::with_fill(theme::AMBER))
            .draw(target)
        }
    }
}

fn draw_sun<D>(target: &mut D, center: Point, r: i32, color: Rgb565) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    let rad = r.max(4);
    Circle::with_center(center, (rad * 2 - 4).max(6) as u32)
        .into_styled(PrimitiveStyle::with_fill(color))
        .draw(target)?;

    let ray = PrimitiveStyle::with_stroke(color, 2);
    let inner = rad;
    let outer = rad + 4;
    let dirs = [
        (1, 0),
        (-1, 0),
        (0, 1),
        (0, -1),
    ];
    for (dx, dy) in dirs {
        Line::new(
            Point::new(center.x + dx * inner, center.y + dy * inner),
            Point::new(center.x + dx * outer, center.y + dy * outer),
        )
        .into_styled(ray)
        .draw(target)?;
    }
    let d_in = (inner * 7) / 10;
    let d_out = (outer * 7) / 10;
    for (dx, dy) in [(1, 1), (-1, 1), (1, -1), (-1, -1)] {
        Line::new(
            Point::new(center.x + dx * d_in, center.y + dy * d_in),
            Point::new(center.x + dx * d_out, center.y + dy * d_out),
        )
        .into_styled(ray)
        .draw(target)?;
    }
    Ok(())
}

fn draw_cloud<D>(target: &mut D, center: Point, width: i32, color: Rgb565) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    let w = width.max(16);
    let h = (w * 42) / 100;
    let st = PrimitiveStyle::with_fill(color);
    // Flat-bottom rounded pill base
    RoundedRectangle::with_equal_corners(
        Rectangle::new(
            Point::new(center.x - w / 2, center.y - h / 3),
            Size::new(w as u32, h as u32),
        ),
        Size::new((h / 2) as u32, (h / 2) as u32),
    )
    .into_styled(st)
    .draw(target)?;
    // Two puffs on top
    Circle::with_center(
        Point::new(center.x - w / 6, center.y - h / 3),
        ((w * 44) / 100) as u32,
    )
    .into_styled(st)
    .draw(target)?;
    Circle::with_center(
        Point::new(center.x + w / 5, center.y - h / 6),
        ((w * 34) / 100) as u32,
    )
    .into_styled(st)
    .draw(target)
}

/// Tiny crisp 3-bar Wi-Fi signal glyph at top-left `pos` (10×9 px).
pub fn draw_wifi_glyph<D>(
    target: &mut D,
    pos: Point,
    connected: bool,
    ap_mode: bool,
) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    let col = if connected {
        theme::CYAN
    } else if ap_mode {
        theme::AMBER
    } else {
        theme::DIM
    };
    let st = PrimitiveStyle::with_fill(col);
    // 3 minimalist signal bars (clean, zero aliasing at 280x240)
    Rectangle::new(Point::new(pos.x, pos.y + 5), Size::new(2, 4))
        .into_styled(st)
        .draw(target)?;
    Rectangle::new(Point::new(pos.x + 3, pos.y + 3), Size::new(2, 6))
        .into_styled(st)
        .draw(target)?;
    Rectangle::new(Point::new(pos.x + 6, pos.y), Size::new(2, 9))
        .into_styled(st)
        .draw(target)
}
