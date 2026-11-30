//! Sensirion SHT40-BD1B-R2 (I2C addr 0x45) driver on shared I2C0 (SDA=GPIO8, SCL=GPIO9).

use std::thread;
use std::time::Duration;

use anyhow::Result;
use deskpod_core::pins::{I2C_ADDR_SHT40_BD1B_R2, PIN_I2C_SCL, PIN_I2C_SDA};
use deskpod_core::sensors::sht40_decode;
use deskpod_core::IndoorEnv;
use esp_idf_svc::hal::gpio::{Gpio8, Gpio9};
use esp_idf_svc::hal::i2c::{I2cConfig, I2cDriver, I2C0};
use esp_idf_svc::hal::units::FromValueType;

const _: () = {
    assert!(PIN_I2C_SDA == 8);
    assert!(PIN_I2C_SCL == 9);
    assert!(I2C_ADDR_SHT40_BD1B_R2 == 0x45);
};

pub struct Sht40Hw<'d> {
    i2c: I2cDriver<'d>,
}

impl<'d> Sht40Hw<'d> {
    pub fn new(i2c0: I2C0<'d>, sda: Gpio8<'d>, scl: Gpio9<'d>) -> Result<Self> {
        let cfg = I2cConfig::new().baudrate(100.kHz().into());
        let i2c = I2cDriver::new(i2c0, sda, scl, &cfg)?;
        Ok(Self { i2c })
    }

    pub fn read(&mut self) -> IndoorEnv {
        if self.i2c.write(I2C_ADDR_SHT40_BD1B_R2, &[0xFD], 50).is_err() {
            return IndoorEnv {
                temp_c: 0.0,
                rh_pct: 0.0,
                valid: false,
            };
        }
        thread::sleep(Duration::from_millis(10));
        let mut raw = [0u8; 6];
        if self.i2c.read(I2C_ADDR_SHT40_BD1B_R2, &mut raw, 50).is_err() {
            return IndoorEnv {
                temp_c: 0.0,
                rh_pct: 0.0,
                valid: false,
            };
        }
        match sht40_decode(&raw) {
            Some((temp_c, rh_pct)) => IndoorEnv {
                temp_c,
                rh_pct,
                valid: true,
            },
            None => IndoorEnv {
                temp_c: 0.0,
                rh_pct: 0.0,
                valid: false,
            },
        }
    }
}
