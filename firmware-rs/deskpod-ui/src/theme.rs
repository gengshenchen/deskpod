use embedded_graphics::pixelcolor::Rgb565;

/// Braun / Nothing industrial dark palette (calibrated for 1.69" IPS ST7789V2).
pub const BG: Rgb565 = Rgb565::new(1, 3, 2); // #0A0C10
pub const SURFACE: Rgb565 = Rgb565::new(2, 6, 4); // #141820
pub const SURFACE_HI: Rgb565 = Rgb565::new(4, 9, 6); // #1F2633
pub const BORDER: Rgb565 = Rgb565::new(5, 11, 7); // #262E3D
pub const DIVIDER: Rgb565 = Rgb565::new(3, 8, 5); // #1B212C

pub const TEXT: Rgb565 = Rgb565::new(30, 61, 31); // #F4F6FA
pub const TEXT_SOFT: Rgb565 = Rgb565::new(24, 51, 27); // #C4CCDC
pub const MUTED: Rgb565 = Rgb565::new(15, 34, 19); // #7B889C
pub const DIM: Rgb565 = Rgb565::new(9, 20, 12); // #495264

/// Signature Braun signal orange (#FF5A1F)
pub const ORANGE: Rgb565 = Rgb565::new(31, 22, 4);
/// Ice cyan (#38BDF8)
pub const CYAN: Rgb565 = Rgb565::new(7, 47, 31);
/// Signal mint green (#22C55E)
pub const GREEN: Rgb565 = Rgb565::new(4, 49, 11);
/// Amber warning (#F59E0B)
pub const AMBER: Rgb565 = Rgb565::new(30, 39, 1);
/// Coral red (#EF4444)
pub const RED: Rgb565 = Rgb565::new(29, 17, 8);
/// Soft pill fill tints (darkened for crisp contrast behind bright text)
pub const ORANGE_DIM: Rgb565 = Rgb565::new(8, 7, 2);
pub const CYAN_DIM: Rgb565 = Rgb565::new(2, 13, 9);
pub const GREEN_DIM: Rgb565 = Rgb565::new(2, 14, 4);
pub const AMBER_DIM: Rgb565 = Rgb565::new(8, 12, 1);
pub const RED_DIM: Rgb565 = Rgb565::new(8, 5, 3);

pub const SCREEN_W: i32 = 280;
pub const SCREEN_H: i32 = 240;

pub fn rgb888_to_565(rgb: [u8; 3]) -> Rgb565 {
    Rgb565::new(rgb[0] >> 3, rgb[1] >> 2, rgb[2] >> 3)
}
