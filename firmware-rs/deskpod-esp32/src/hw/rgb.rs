//! 3x WS2812C-2020 addressable RGB LED driver on GPIO38 via ESP-IDF v5 RMT TX + BytesEncoder.

use std::time::Duration;

use anyhow::Result;
use deskpod_core::pins::PIN_RGB_DATA;
use esp_idf_svc::hal::gpio::Gpio38;
use esp_idf_svc::hal::rmt::config::{TransmitConfig, TxChannelConfig};
use esp_idf_svc::hal::rmt::encoder::{BytesEncoder, BytesEncoderConfig};
use esp_idf_svc::hal::rmt::{PinState, Pulse, Symbol, TxChannelDriver};
use esp_idf_svc::hal::units::FromValueType;

const _: () = {
    assert!(PIN_RGB_DATA == 38);
};

pub struct RgbHw<'d> {
    tx: TxChannelDriver<'d>,
    encoder: BytesEncoder,
    brightness_scale: u8,
}

impl<'d> RgbHw<'d> {
    pub fn new(gpio38: Gpio38<'d>) -> Result<Self> {
        let res = 10.MHz().into(); // 100 ns tick resolution
        let ch_cfg = TxChannelConfig {
            resolution: res,
            ..Default::default()
        };
        let tx = TxChannelDriver::new(gpio38, &ch_cfg)?;

        // WS2812C-2020 800 kHz timing (T0H=350ns/T0L=800ns, T1H=700ns/T1L=600ns)
        let t0h = Pulse::new_with_duration(res, PinState::High, Duration::from_nanos(350))?;
        let t0l = Pulse::new_with_duration(res, PinState::Low, Duration::from_nanos(800))?;
        let t1h = Pulse::new_with_duration(res, PinState::High, Duration::from_nanos(700))?;
        let t1l = Pulse::new_with_duration(res, PinState::Low, Duration::from_nanos(600))?;

        let encoder = BytesEncoder::with_config(&BytesEncoderConfig {
            bit0: Symbol::new(t0h, t0l),
            bit1: Symbol::new(t1h, t1l),
            msb_first: true,
            ..Default::default()
        })?;

        Ok(Self {
            tx,
            encoder,
            brightness_scale: 72, // Pleasant eye-safe diffuser cap (0..255)
        })
    }

    pub fn show(&mut self, leds: [[u8; 3]; 3]) -> Result<()> {
        let mut grb = [0u8; 9];
        for (i, [r, g, b]) in leds.into_iter().enumerate() {
            let sr = ((r as u16 * self.brightness_scale as u16) >> 8) as u8;
            let sg = ((g as u16 * self.brightness_scale as u16) >> 8) as u8;
            let sb = ((b as u16 * self.brightness_scale as u16) >> 8) as u8;
            // WS2812 wire order: G, R, B
            grb[i * 3] = sg;
            grb[i * 3 + 1] = sr;
            grb[i * 3 + 2] = sb;
        }
        let tx_cfg = TransmitConfig::default();
        // SAFETY: `self.encoder` and `grb` remain alive and unmodified until `wait_all_done` finishes.
        unsafe {
            self.tx.start_send(&mut self.encoder, &grb, &tx_cfg)?;
        }
        self.tx.wait_all_done(Some(Duration::from_millis(50)))?;
        Ok(())
    }
}
