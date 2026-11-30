//! Crisp Braun / Dieter Rams geometric rounded-bar numeral renderer.
//! Avoids blocky bitmap scaling and renders ultra-clean hero clocks, temperatures, and timers.

use embedded_graphics::{
    pixelcolor::Rgb565,
    prelude::*,
    primitives::{Circle, PrimitiveStyle, RoundedRectangle},
};

#[derive(Debug, Clone, Copy)]
pub struct DigitSpec {
    pub width: i32,
    pub height: i32,
    pub stroke: i32,
    pub gap: i32,
}

impl DigitSpec {
    pub const HERO_CLOCK: Self = Self {
        width: 28,
        height: 48,
        stroke: 5,
        gap: 6,
    };

    pub const HERO_TIMER: Self = Self {
        width: 34,
        height: 58,
        stroke: 6,
        gap: 7,
    };

    pub const MEDIUM_TEMP: Self = Self {
        width: 17,
        height: 30,
        stroke: 4,
        gap: 4,
    };
}

/// Draw a single rounded-bar geometric digit (`'0'..='9'`, `'-'`) at top-left `pos`.
pub fn draw_digit<D>(
    target: &mut D,
    ch: char,
    pos: Point,
    spec: DigitSpec,
    color: Rgb565,
) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    // Segment bitmask: a(top)=0, b(top-r)=1, c(bot-r)=2, d(bot)=3, e(bot-l)=4, f(top-l)=5, g(mid)=6
    let mask: u8 = match ch {
        '0' => 0b011_1111,
        '1' => 0b000_0110,
        '2' => 0b101_1011,
        '3' => 0b100_1111,
        '4' => 0b110_0110,
        '5' => 0b110_1101,
        '6' => 0b111_1101,
        '7' => 0b000_0111,
        '8' => 0b111_1111,
        '9' => 0b110_1111,
        '-' => 0b100_0000,
        _ => 0,
    };
    if mask == 0 {
        return Ok(());
    }

    let w = spec.width;
    let h = spec.height;
    let s = spec.stroke;
    let r = (s / 2).max(1) as u32;
    let mid_y = (h - s) / 2;
    let inset = (s / 2).max(1);
    let h_len = (w - inset * 2).max(s);
    let v_top_len = (mid_y - inset + s / 2).max(s);
    let v_bot_len = (h - mid_y - s / 2 - inset).max(s);

    let style = PrimitiveStyle::with_fill(color);
    let mut seg = |x: i32, y: i32, rw: i32, rh: i32| -> Result<(), D::Error> {
        RoundedRectangle::with_equal_corners(
            embedded_graphics::primitives::Rectangle::new(
                Point::new(pos.x + x, pos.y + y),
                Size::new(rw.max(1) as u32, rh.max(1) as u32),
            ),
            Size::new(r, r),
        )
        .into_styled(style)
        .draw(target)
    };

    if (mask & (1 << 0)) != 0 {
        seg(inset, 0, h_len, s)?; // a: top
    }
    if (mask & (1 << 1)) != 0 {
        seg(w - s, inset, s, v_top_len)?; // b: top-right
    }
    if (mask & (1 << 2)) != 0 {
        seg(w - s, mid_y + s / 2, s, v_bot_len)?; // c: bot-right
    }
    if (mask & (1 << 3)) != 0 {
        seg(inset, h - s, h_len, s)?; // d: bottom
    }
    if (mask & (1 << 4)) != 0 {
        seg(0, mid_y + s / 2, s, v_bot_len)?; // e: bot-left
    }
    if (mask & (1 << 5)) != 0 {
        seg(0, inset, s, v_top_len)?; // f: top-left
    }
    if (mask & (1 << 6)) != 0 {
        seg(inset, mid_y, h_len, s)?; // g: middle
    }
    Ok(())
}

/// Measure total pixel width of a numeric string (supports digits, `-`, `:`, `.`, `°`).
pub fn measure_string(text: &str, spec: DigitSpec) -> i32 {
    let mut total = 0i32;
    let count = text.chars().count();
    for (i, ch) in text.chars().enumerate() {
        let cw = match ch {
            ':' => spec.stroke + 4,
            '.' => spec.stroke + 2,
            '°' => spec.stroke * 2 + 2,
            ' ' => spec.width / 2,
            _ => spec.width,
        };
        total += cw;
        if i + 1 < count {
            total += spec.gap;
        }
    }
    total
}

/// Draw a numeric string like `"17:35"`, `"23°"`, or `"25:00"`.
pub fn draw_numeric_string<D>(
    target: &mut D,
    text: &str,
    pos: Point,
    spec: DigitSpec,
    color: Rgb565,
    colon_color: Rgb565,
) -> Result<(), D::Error>
where
    D: DrawTarget<Color = Rgb565>,
{
    let mut x = pos.x;
    for ch in text.chars() {
        match ch {
            ':' => {
                let d = (spec.stroke + 1) as u32;
                let cx = x + 2;
                let y1 = pos.y + spec.height / 3 - (d as i32 / 2);
                let y2 = pos.y + (spec.height * 2) / 3 - (d as i32 / 2);
                let st = PrimitiveStyle::with_fill(colon_color);
                Circle::new(Point::new(cx, y1), d).into_styled(st).draw(target)?;
                Circle::new(Point::new(cx, y2), d).into_styled(st).draw(target)?;
                x += spec.stroke + 4 + spec.gap;
            }
            '.' => {
                let d = (spec.stroke + 1) as u32;
                Circle::new(Point::new(x + 1, pos.y + spec.height - d as i32), d)
                    .into_styled(PrimitiveStyle::with_fill(color))
                    .draw(target)?;
                x += spec.stroke + 2 + spec.gap;
            }
            '°' => {
                let d = (spec.stroke * 2 + 2) as u32;
                Circle::new(Point::new(x, pos.y + 1), d)
                    .into_styled(PrimitiveStyle::with_stroke(color, 2))
                    .draw(target)?;
                x += d as i32 + spec.gap;
            }
            ' ' => {
                x += spec.width / 2 + spec.gap;
            }
            _ => {
                draw_digit(target, ch, Point::new(x, pos.y), spec, color)?;
                x += spec.width + spec.gap;
            }
        }
    }
    Ok(())
}
