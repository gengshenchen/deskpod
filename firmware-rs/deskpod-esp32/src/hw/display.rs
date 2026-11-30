//! 1.69" 280x240 IPS ST7789V2 driver over SPI2 DMA + LEDC PWM Backlight + PSRAM Rgb565 DrawTarget.
//! Renders the EXACT same `deskpod_ui::render()` crate used by the Linux desktop simulator!

use std::thread;
use std::time::Duration;

use anyhow::Result;
use deskpod_core::pins::{
    PIN_LCD_BL, PIN_LCD_CS, PIN_LCD_DC, PIN_LCD_RST, PIN_SPI_MISO, PIN_SPI_MOSI, PIN_SPI_SCK,
};
use embedded_graphics::{
    pixelcolor::Rgb565,
    prelude::*,
    primitives::Rectangle,
};
use esp_idf_svc::hal::gpio::{Gpio10, Gpio11, Gpio12, Gpio13, Gpio14, Gpio15, Gpio16, Output, PinDriver};
use esp_idf_svc::hal::ledc::{config::TimerConfig, LedcDriver, LedcTimerDriver, CHANNEL0, TIMER0};
use esp_idf_svc::hal::spi::config::{Config as SpiCfg, DriverConfig as SpiDriverCfg};
use esp_idf_svc::hal::spi::{Dma, SpiDeviceDriver, SpiDriver, SPI2};
use esp_idf_svc::hal::units::FromValueType;

const _: () = {
    assert!(PIN_LCD_CS == 10);
    assert!(PIN_SPI_MOSI == 11);
    assert!(PIN_SPI_SCK == 12);
    assert!(PIN_SPI_MISO == 13);
    assert!(PIN_LCD_DC == 14);
    assert!(PIN_LCD_RST == 15);
    assert!(PIN_LCD_BL == 16);
};

pub const LCD_W: usize = 280;
pub const LCD_H: usize = 240;
/// 1.69" 240x280 ST7789V2 panel offset when rotated to 280x240 landscape (matches C++ bsp_display.cpp).
const X_OFFSET: u16 = 20;
const Y_OFFSET: u16 = 0;

/// Full 280x240 RGB565 framebuffer (134.4 KB, allocated in 8 MB Octal PSRAM via sdkconfig SPIRAM_USE_MALLOC).
/// Pixels are stored pre-byte-swapped (big-endian) for zero-copy SPI DMA streaming.
pub struct PsramFramebuffer {
    buf_be: Vec<u16>,
}

impl PsramFramebuffer {
    pub fn new() -> Self {
        Self {
            buf_be: vec![0u16; LCD_W * LCD_H],
        }
    }

    pub fn as_bytes(&self) -> &[u8] {
        // SAFETY: u16 slice of length N reinterpreted as 2*N immutable bytes (big-endian already applied).
        unsafe { core::slice::from_raw_parts(self.buf_be.as_ptr() as *const u8, self.buf_be.len() * 2) }
    }
}

impl OriginDimensions for PsramFramebuffer {
    fn size(&self) -> Size {
        Size::new(LCD_W as u32, LCD_H as u32)
    }
}

impl DrawTarget for PsramFramebuffer {
    type Color = Rgb565;
    type Error = core::convert::Infallible;

    fn draw_iter<I>(&mut self, pixels: I) -> Result<(), Self::Error>
    where
        I: IntoIterator<Item = Pixel<Self::Color>>,
    {
        for Pixel(Point { x, y }, color) in pixels {
            if x >= 0 && y >= 0 && (x as usize) < LCD_W && (y as usize) < LCD_H {
                self.buf_be[(y as usize) * LCD_W + (x as usize)] = color.into_storage().to_be();
            }
        }
        Ok(())
    }

    fn fill_solid(&mut self, area: &Rectangle, color: Self::Color) -> Result<(), Self::Error> {
        let clamped = area.intersection(&self.bounding_box());
        let raw_be = color.into_storage().to_be();
        for y in clamped.top_left.y..(clamped.top_left.y + clamped.size.height as i32) {
            let row = (y as usize) * LCD_W;
            let x0 = clamped.top_left.x as usize;
            let x1 = x0 + clamped.size.width as usize;
            self.buf_be[row + x0..row + x1].fill(raw_be);
        }
        Ok(())
    }
}

pub struct DisplayHw<'d> {
    spi: SpiDeviceDriver<'d, SpiDriver<'d>>,
    dc: PinDriver<'d, Output>,
    rst: PinDriver<'d, Output>,
    bl: LedcDriver<'d>,
    pub fb: PsramFramebuffer,
}

impl<'d> DisplayHw<'d> {
    #[allow(clippy::too_many_arguments)]
    pub fn new(
        spi2: SPI2<'d>,
        sck: Gpio12<'d>,
        mosi: Gpio11<'d>,
        miso: Gpio13<'d>,
        cs: Gpio10<'d>,
        dc_pin: Gpio14<'d>,
        rst_pin: Gpio15<'d>,
        bl_pin: Gpio16<'d>,
        timer0: TIMER0<'d>,
        ch0: CHANNEL0<'d>,
    ) -> Result<Self> {
        // Start PWM backlight at 0% (dark) before LCD init to prevent white flash
        let timer = LedcTimerDriver::new(timer0, &TimerConfig::default().frequency(5.kHz().into()))?;
        let mut bl = LedcDriver::new(ch0, timer, bl_pin)?;
        bl.set_duty(0)?;

        let drv_cfg = SpiDriverCfg::new().dma(Dma::Auto(4096));
        let bus = SpiDriver::new(spi2, sck, mosi, Some(miso), &drv_cfg)?;
        let dev_cfg = SpiCfg::new().baudrate(40.MHz().into());
        let spi = SpiDeviceDriver::new(bus, Some(cs), &dev_cfg)?;

        let dc = PinDriver::output(dc_pin)?;
        let rst = PinDriver::output(rst_pin)?;

        let mut disp = Self {
            spi,
            dc,
            rst,
            bl,
            fb: PsramFramebuffer::new(),
        };
        disp.init_st7789()?;
        Ok(disp)
    }

    fn cmd(&mut self, c: u8, data: &[u8]) -> Result<()> {
        self.dc.set_low()?;
        self.spi.write(&[c])?;
        if !data.is_empty() {
            self.dc.set_high()?;
            self.spi.write(data)?;
        }
        Ok(())
    }

    fn init_st7789(&mut self) -> Result<()> {
        self.rst.set_high()?;
        thread::sleep(Duration::from_millis(10));
        self.rst.set_low()?;
        thread::sleep(Duration::from_millis(20));
        self.rst.set_high()?;
        thread::sleep(Duration::from_millis(120));

        self.cmd(0x11, &[])?; // SLPOUT
        thread::sleep(Duration::from_millis(120));

        self.cmd(0x3A, &[0x55])?; // COLMOD: 16-bit RGB565
        self.cmd(0x36, &[0x60])?; // MADCTL: Landscape 280x240 (MV=1, MX=1)
        self.cmd(0x21, &[])?; // INVON: IPS color invert
        self.cmd(0x13, &[])?; // NORON
        self.cmd(0x29, &[])?; // DISPON
        thread::sleep(Duration::from_millis(20));
        Ok(())
    }

    pub fn set_backlight(&mut self, pct: u8) -> Result<()> {
        let clamped = pct.min(100) as u32;
        let max_duty = self.bl.get_max_duty();
        self.bl.set_duty((max_duty * clamped) / 100)?;
        Ok(())
    }

    /// Stream the entire 280x240 PSRAM framebuffer to ST7789V2 via 40 MHz SPI DMA.
    pub fn flush(&mut self) -> Result<()> {
        let x0 = X_OFFSET;
        let x1 = X_OFFSET + (LCD_W as u16) - 1;
        let y0 = Y_OFFSET;
        let y1 = Y_OFFSET + (LCD_H as u16) - 1;

        self.cmd(0x2A, &[
            (x0 >> 8) as u8,
            x0 as u8,
            (x1 >> 8) as u8,
            x1 as u8,
        ])?;
        self.cmd(0x2B, &[
            (y0 >> 8) as u8,
            y0 as u8,
            (y1 >> 8) as u8,
            y1 as u8,
        ])?;
        self.cmd(0x2C, &[])?; // RAMWR
        self.dc.set_high()?;

        let bytes = self.fb.as_bytes();
        for chunk in bytes.chunks(4096) {
            self.spi.write(chunk)?;
        }
        Ok(())
    }
}
