//! Physical input scanner: K1 (GPIO4), K2 (GPIO5), K3 (GPIO6), EC11_SW (GPIO7),
//! and Alps EC11 quadrature encoder (A=GPIO47, B=GPIO48) using deskpod-core's verified Gray decoder.

use anyhow::Result;
use deskpod_core::pins::{PIN_ENC_A, PIN_ENC_B, PIN_ENC_SW, PIN_KEY_1, PIN_KEY_2, PIN_KEY_3};
use deskpod_core::sensors::Ec11Decoder;
use deskpod_core::InputEvent;
use esp_idf_svc::hal::gpio::{Gpio4, Gpio47, Gpio48, Gpio5, Gpio6, Gpio7, Input, PinDriver, Pull};

const _: () = {
    assert!(PIN_KEY_1 == 4);
    assert!(PIN_KEY_2 == 5);
    assert!(PIN_KEY_3 == 6);
    assert!(PIN_ENC_SW == 7);
    assert!(PIN_ENC_A == 47);
    assert!(PIN_ENC_B == 48);
};

struct ButtonTracker {
    pressed: bool,
    last_raw: bool,
    last_change_ms: u64,
    down_since_ms: u64,
    long_fired: bool,
}

impl ButtonTracker {
    fn new() -> Self {
        Self {
            pressed: false,
            last_raw: false,
            last_change_ms: 0,
            down_since_ms: 0,
            long_fired: false,
        }
    }

    /// Returns `(short_click, long_press)` with 25 ms debounce.
    fn poll(&mut self, raw_low_active: bool, now_ms: u64, long_ms: Option<u64>) -> (bool, bool) {
        if raw_low_active != self.last_raw {
            self.last_raw = raw_low_active;
            self.last_change_ms = now_ms;
        }
        let mut short_ev = false;
        let mut long_ev = false;

        if now_ms.saturating_sub(self.last_change_ms) >= 25 {
            if raw_low_active && !self.pressed {
                self.pressed = true;
                self.down_since_ms = now_ms;
                self.long_fired = false;
            } else if !raw_low_active && self.pressed {
                self.pressed = false;
                if !self.long_fired {
                    short_ev = true;
                }
            }
        }

        if self.pressed && !self.long_fired {
            if let Some(th) = long_ms {
                if now_ms.saturating_sub(self.down_since_ms) >= th {
                    self.long_fired = true;
                    long_ev = true;
                }
            }
        }
        (short_ev, long_ev)
    }
}

pub struct InputHw<'d> {
    k1: PinDriver<'d, Input>,
    k2: PinDriver<'d, Input>,
    k3: PinDriver<'d, Input>,
    enc_sw: PinDriver<'d, Input>,
    enc_a: PinDriver<'d, Input>,
    enc_b: PinDriver<'d, Input>,
    t_k1: ButtonTracker,
    t_k2: ButtonTracker,
    t_k3: ButtonTracker,
    t_sw: ButtonTracker,
    enc_dec: Ec11Decoder,
}

impl<'d> InputHw<'d> {
    pub fn new(
        gpio4: Gpio4<'d>,
        gpio5: Gpio5<'d>,
        gpio6: Gpio6<'d>,
        gpio7: Gpio7<'d>,
        gpio47: Gpio47<'d>,
        gpio48: Gpio48<'d>,
    ) -> Result<Self> {
        let k1 = PinDriver::input(gpio4, Pull::Up)?;
        let k2 = PinDriver::input(gpio5, Pull::Up)?;
        let k3 = PinDriver::input(gpio6, Pull::Up)?;
        let enc_sw = PinDriver::input(gpio7, Pull::Up)?;
        let enc_a = PinDriver::input(gpio47, Pull::Up)?;
        let enc_b = PinDriver::input(gpio48, Pull::Up)?;

        let enc_dec = Ec11Decoder::new(enc_a.is_high(), enc_b.is_high());

        Ok(Self {
            k1,
            k2,
            k3,
            enc_sw,
            enc_a,
            enc_b,
            t_k1: ButtonTracker::new(),
            t_k2: ButtonTracker::new(),
            t_k3: ButtonTracker::new(),
            t_sw: ButtonTracker::new(),
            enc_dec,
        })
    }

    pub fn poll(&mut self, now_ms: u64, out: &mut Vec<InputEvent>) {
        // 1. Quadrature EC11
        let d = self.enc_dec.update(self.enc_a.is_high(), self.enc_b.is_high());
        if d != 0 {
            out.push(InputEvent::EncRotate(d));
        }

        // 2. Mechanical switches & EC11 push
        if self.t_k1.poll(self.k1.is_low(), now_ms, None).0 {
            out.push(InputEvent::K1Press);
        }
        if self.t_k2.poll(self.k2.is_low(), now_ms, None).0 {
            out.push(InputEvent::K2Press);
        }
        let (k3_s, k3_l) = self.t_k3.poll(self.k3.is_low(), now_ms, Some(700));
        if k3_l {
            out.push(InputEvent::K3LongPress);
        } else if k3_s {
            out.push(InputEvent::K3Press);
        }
        let (sw_s, sw_l) = self.t_sw.poll(self.enc_sw.is_low(), now_ms, Some(800));
        if sw_l {
            out.push(InputEvent::EncLongPress);
        } else if sw_s {
            out.push(InputEvent::EncShortPress);
        }
    }
}
