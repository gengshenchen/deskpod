use embedded_graphics::{
    pixelcolor::Rgb565,
    prelude::*,
    primitives::Rectangle,
};

pub const FB_W: usize = 280;
pub const FB_H: usize = 240;

pub struct Framebuffer {
    pub pixels: Vec<Rgb565>,
}

impl Framebuffer {
    pub fn new() -> Self {
        Self {
            pixels: vec![Rgb565::BLACK; FB_W * FB_H],
        }
    }

    pub fn rgb888_at(&self, x: usize, y: usize) -> [u8; 3] {
        let p = self.pixels[y * FB_W + x];
        let r5 = p.r();
        let g6 = p.g();
        let b5 = p.b();
        [
            (r5 << 3) | (r5 >> 2),
            (g6 << 2) | (g6 >> 4),
            (b5 << 3) | (b5 >> 2),
        ]
    }

    /// Save scaled PNG (e.g. `scale = 2` -> `560x480` crisp nearest-neighbor).
    pub fn save_png(&self, path: &std::path::Path, scale: usize) -> std::io::Result<()> {
        let w = FB_W * scale;
        let h = FB_H * scale;
        let mut rgb = vec![0u8; w * h * 3];
        for y in 0..FB_H {
            for x in 0..FB_W {
                let c = self.rgb888_at(x, y);
                for sy in 0..scale {
                    for sx in 0..scale {
                        let idx = ((y * scale + sy) * w + (x * scale + sx)) * 3;
                        rgb[idx] = c[0];
                        rgb[idx + 1] = c[1];
                        rgb[idx + 2] = c[2];
                    }
                }
            }
        }
        save_rgb_png(path, w as u32, h as u32, &rgb)
    }
}

impl Default for Framebuffer {
    fn default() -> Self {
        Self::new()
    }
}

impl OriginDimensions for Framebuffer {
    fn size(&self) -> Size {
        Size::new(FB_W as u32, FB_H as u32)
    }
}

impl DrawTarget for Framebuffer {
    type Color = Rgb565;
    type Error = core::convert::Infallible;

    fn draw_iter<I>(&mut self, pixels: I) -> Result<(), Self::Error>
    where
        I: IntoIterator<Item = Pixel<Self::Color>>,
    {
        for Pixel(Point { x, y }, color) in pixels {
            if x >= 0 && y >= 0 && (x as usize) < FB_W && (y as usize) < FB_H {
                self.pixels[(y as usize) * FB_W + (x as usize)] = color;
            }
        }
        Ok(())
    }

    fn fill_solid(&mut self, area: &Rectangle, color: Self::Color) -> Result<(), Self::Error> {
        let clamped = area.intersection(&self.bounding_box());
        for y in clamped.top_left.y..(clamped.top_left.y + clamped.size.height as i32) {
            let row_start = (y as usize) * FB_W;
            let x0 = clamped.top_left.x as usize;
            let x1 = x0 + clamped.size.width as usize;
            self.pixels[row_start + x0..row_start + x1].fill(color);
        }
        Ok(())
    }
}

pub fn save_rgb_png(path: &std::path::Path, w: u32, h: u32, rgb: &[u8]) -> std::io::Result<()> {
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent)?;
    }
    let file = std::fs::File::create(path)?;
    let w_buf = std::io::BufWriter::new(file);
    let mut encoder = png::Encoder::new(w_buf, w, h);
    encoder.set_color(png::ColorType::Rgb);
    encoder.set_depth(png::BitDepth::Eight);
    let mut writer = encoder.write_header().map_err(std::io::Error::other)?;
    writer.write_image_data(rgb).map_err(std::io::Error::other)
}
