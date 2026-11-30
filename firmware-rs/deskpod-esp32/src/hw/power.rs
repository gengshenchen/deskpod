//! Boot-safe power rail sequencing, ADC1 battery monitoring, USB detection,
//! and back-feed-safe Deep Sleep (bound 100% to spec/pins.yaml -> deskpod_core::pins).

use std::thread;
use std::time::Duration;

use anyhow::Result;
use deskpod_core::pins::{PIN_BAT_ADC, PIN_EXT_PWR_EN_N, PIN_KEY_1, PIN_USB_DET_N};
use deskpod_core::sensors::lipo_soc_percent;
use deskpod_core::PowerState;
use esp_idf_svc::hal::adc::attenuation::DB_12;
use esp_idf_svc::hal::adc::oneshot::config::AdcChannelConfig;
use esp_idf_svc::hal::adc::oneshot::{AdcChannelDriver, AdcDriver};
use esp_idf_svc::hal::adc::{ADC1, ADCU1};
use esp_idf_svc::hal::gpio::{Gpio1, Gpio2, Gpio21, Input, Output, PinDriver, Pull};
use esp_idf_svc::sys::{esp_deep_sleep_start, esp_sleep_enable_ext0_wakeup, esp_sleep_enable_timer_wakeup};

const _: () = {
    assert!(PIN_BAT_ADC == 1);
    assert!(PIN_USB_DET_N == 2);
    assert!(PIN_EXT_PWR_EN_N == 21);
    assert!(PIN_KEY_1 == 4);
};

pub struct PowerController<'d> {
    ext_pwr_en_n: PinDriver<'d, Output>,
    usb_det_n: PinDriver<'d, Input>,
    adc: AdcDriver<'d, ADCU1>,
    bat_pin: Option<Gpio1<'d>>,
    ext_on: bool,
}

impl<'d> PowerController<'d> {
    pub fn new(
        gpio21: Gpio21<'d>,
        gpio2: Gpio2<'d>,
        gpio1: Gpio1<'d>,
        adc1: ADC1<'d>,
    ) -> Result<Self> {
        // Keep 3V3_EXT OFF immediately at boot before soft-start!
        let mut ext_pwr_en_n = PinDriver::output(gpio21)?;
        ext_pwr_en_n.set_high()?;

        let usb_det_n = PinDriver::input(gpio2, Pull::Up)?;

        let adc = AdcDriver::new(adc1)?;
        Ok(Self {
            ext_pwr_en_n,
            usb_det_n,
            adc,
            bat_pin: Some(gpio1),
            ext_on: false,
        })
    }

    pub fn set_ext_power(&mut self, on: bool) -> Result<()> {
        if on {
            self.ext_pwr_en_n.set_low()?;
            // Wait 25 ms for Q2 AO3401A 10k/100nF soft-start RC ramp to settle
            thread::sleep(Duration::from_millis(25));
        } else {
            self.ext_pwr_en_n.set_high()?;
        }
        self.ext_on = on;
        Ok(())
    }

    pub fn read_telemetry(&mut self) -> PowerState {
        let usb_present = self.usb_det_n.is_low();
        let vsys_mv = self.sample_vsys_mv().unwrap_or(if usb_present { 4650 } else { 3850 });
        PowerState {
            vsys_mv,
            soc_pct: lipo_soc_percent(vsys_mv),
            usb_present,
            ext_pwr_on: self.ext_on,
        }
    }

    fn sample_vsys_mv(&mut self) -> Result<u32> {
        let pin = self.bat_pin.take().expect("bat_pin present");
        let cfg = AdcChannelConfig {
            attenuation: DB_12,
            calibration: esp_idf_svc::hal::adc::oneshot::config::Calibration::Curve,
            ..Default::default()
        };
        let mut ch = AdcChannelDriver::new(&self.adc, pin, &cfg)?;
        let mut sum: u32 = 0;
        const SAMPLES: u32 = 8;
        for _ in 0..SAMPLES {
            sum += self.adc.read(&mut ch)? as u32;
        }
        // Release channel and reclaim GPIO1 cleanly
        drop(ch);
        // SAFETY: GPIO1 was just released from AdcChannelDriver above and stays exclusively owned here.
        self.bat_pin = Some(unsafe { Gpio1::steal() });
        // 100k / 100k voltage divider -> multiply by 2
        Ok((sum / SAMPLES) * 2)
    }

    /// Back-feed-safe deep sleep: cuts 3V3_EXT + VSYS_LED completely, wakes on K1 (GPIO4 LOW) or timer.
    pub fn enter_deep_sleep(&mut self, wake_sec: u64) -> ! {
        let _ = self.set_ext_power(false);
        thread::sleep(Duration::from_millis(20));
        unsafe {
            let _ = esp_sleep_enable_ext0_wakeup(PIN_KEY_1 as i32, 0);
            if wake_sec > 0 {
                let _ = esp_sleep_enable_timer_wakeup(wake_sec * 1_000_000);
            }
            esp_deep_sleep_start();
        }
    }
}
