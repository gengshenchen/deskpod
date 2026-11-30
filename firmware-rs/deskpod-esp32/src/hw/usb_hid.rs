//! Safe Rust wrapper over C TinyUSB Composite Device (USB HID Keyboard/Media/Mouse + CDC Serial).

use deskpod_core::KnobHidMode;
use esp_idf_svc::sys::deskpod_usb;

// Standard USB HID Consumer Control usage codes
const HID_USAGE_PLAY_PAUSE: u16 = 0x00CD;
const HID_USAGE_SCAN_NEXT: u16 = 0x00B5;
const HID_USAGE_SCAN_PREV: u16 = 0x00B6;
const HID_USAGE_MUTE: u16 = 0x00E2;
const HID_USAGE_VOL_INC: u16 = 0x00E9;
const HID_USAGE_VOL_DEC: u16 = 0x00EA;

// Standard USB HID keyboard modifier bitmasks
const MOD_LCTRL: u8 = 0x01;
const MOD_LSHIFT: u8 = 0x02;
const MOD_LALT: u8 = 0x04;
const MOD_LGUI: u8 = 0x08;

pub struct UsbComposite;

impl UsbComposite {
    pub fn init() -> Result<Self, i32> {
        let rc = unsafe { deskpod_usb::deskpod_usb_init() };
        if rc == 0 {
            Ok(Self)
        } else {
            Err(rc)
        }
    }

    pub fn send_knob(&self, mode: KnobHidMode, delta: i8) {
        let dir = if delta >= 0 { 1 } else { -1 };
        unsafe {
            match mode {
                KnobHidMode::Volume => {
                    deskpod_usb::deskpod_usb_hid_consumer_tap(if dir > 0 {
                        HID_USAGE_VOL_INC
                    } else {
                        HID_USAGE_VOL_DEC
                    });
                }
                KnobHidMode::Scroll => {
                    deskpod_usb::deskpod_usb_hid_wheel(-dir * 3, false);
                }
                KnobHidMode::Zoom => {
                    deskpod_usb::deskpod_usb_hid_wheel(dir, true);
                }
                KnobHidMode::Seek => {
                    // HID Right Arrow = 0x4F, Left Arrow = 0x50
                    deskpod_usb::deskpod_usb_hid_key_tap(0, if dir > 0 { 0x4F } else { 0x50 });
                }
                KnobHidMode::Tabs => {
                    // Ctrl+Tab / Ctrl+Shift+Tab (Tab = 0x2B)
                    let m = if dir > 0 { MOD_LCTRL } else { MOD_LCTRL | MOD_LSHIFT };
                    deskpod_usb::deskpod_usb_hid_key_tap(m, 0x2B);
                }
                KnobHidMode::Disabled => {}
            }
        }
    }

    pub fn send_action(&self, action: &str) {
        let a = action.trim().to_ascii_lowercase();
        if let Some(media) = a.strip_prefix("media:") {
            let usage = match media {
                "play_pause" => HID_USAGE_PLAY_PAUSE,
                "next" => HID_USAGE_SCAN_NEXT,
                "prev" => HID_USAGE_SCAN_PREV,
                "mute" => HID_USAGE_MUTE,
                "vol_up" => HID_USAGE_VOL_INC,
                "vol_down" => HID_USAGE_VOL_DEC,
                _ => return,
            };
            unsafe {
                deskpod_usb::deskpod_usb_hid_consumer_tap(usage);
            }
            return;
        }
        if let Some(combo) = a.strip_prefix("key:") {
            let mut mods: u8 = 0;
            let mut code: u8 = 0;
            for tok in combo.split('+') {
                match tok.trim() {
                    "ctrl" | "control" => mods |= MOD_LCTRL,
                    "shift" => mods |= MOD_LSHIFT,
                    "alt" | "opt" => mods |= MOD_LALT,
                    "gui" | "win" | "cmd" | "super" => mods |= MOD_LGUI,
                    k => code = parse_hid_keycode(k),
                }
            }
            if code != 0 {
                unsafe {
                    deskpod_usb::deskpod_usb_hid_key_tap(mods, code);
                }
            }
        }
    }

    pub fn poll_cdc_line(&self) -> Option<String> {
        let mut buf = [0u8; 384];
        let n = unsafe {
            deskpod_usb::deskpod_usb_cdc_poll_line(buf.as_mut_ptr() as *mut core::ffi::c_char, buf.len() as i32)
        };
        if n > 0 {
            Some(String::from_utf8_lossy(&buf[..n as usize]).trim().to_string())
        } else {
            None
        }
    }

    pub fn write_cdc(&self, msg: &str) {
        unsafe {
            deskpod_usb::deskpod_usb_cdc_write(msg.as_ptr() as *const core::ffi::c_char, msg.len() as i32);
        }
    }
}

fn parse_hid_keycode(tok: &str) -> u8 {
    if tok.len() == 1 {
        let b = tok.as_bytes()[0];
        if b.is_ascii_lowercase() {
            return 0x04 + (b - b'a');
        }
        if (b'1'..=b'9').contains(&b) {
            return 0x1E + (b - b'1');
        }
        if b == b'0' {
            return 0x27;
        }
    }
    match tok {
        "enter" | "return" => 0x28,
        "esc" | "escape" => 0x29,
        "backspace" => 0x2A,
        "tab" => 0x2B,
        "space" => 0x2C,
        "grave" | "`" => 0x35,
        "right" => 0x4F,
        "left" => 0x50,
        "down" => 0x51,
        "up" => 0x52,
        "f1" => 0x3A,
        "f2" => 0x3B,
        "f3" => 0x3C,
        "f4" => 0x3D,
        "f5" => 0x3E,
        "f6" => 0x3F,
        "f7" => 0x40,
        "f8" => 0x41,
        "f9" => 0x42,
        "f10" => 0x43,
        "f11" => 0x44,
        "f12" => 0x45,
        _ => 0,
    }
}
