//! Hardware-verified pure Rust algorithms (1:1 parity with deskpod_core C++ bring-up logic).

/// Sensirion SHT40 CRC-8 (polynomial 0x31, init 0xFF).
pub fn sht40_crc8(bytes: &[u8; 2]) -> u8 {
    let mut crc: u8 = 0xFF;
    for &b in bytes {
        crc ^= b;
        for _ in 0..8 {
            if (crc & 0x80) != 0 {
                crc = (crc << 1) ^ 0x31;
            } else {
                crc <<= 1;
            }
        }
    }
    crc
}

/// Decode a raw 6-byte SHT40 measurement frame `[t_hi, t_lo, t_crc, rh_hi, rh_lo, rh_crc]`.
pub fn sht40_decode(raw: &[u8; 6]) -> Option<(f32, f32)> {
    if sht40_crc8(&[raw[0], raw[1]]) != raw[2] {
        return None;
    }
    if sht40_crc8(&[raw[3], raw[4]]) != raw[5] {
        return None;
    }
    let t_raw = u16::from_be_bytes([raw[0], raw[1]]) as f32;
    let rh_raw = u16::from_be_bytes([raw[3], raw[4]]) as f32;
    let temp_c = -45.0 + 175.0 * (t_raw / 65535.0);
    let rh_pct = (-6.0 + 125.0 * (rh_raw / 65535.0)).clamp(0.0, 100.0);
    Some((temp_c, rh_pct))
}

/// Piecewise-linear 1S LiPo State-of-Charge (%) curve from `V_SYS_SW` in millivolts.
pub fn lipo_soc_percent(mv: u32) -> u8 {
    const LUT: &[(u32, u8)] = &[
        (3300, 0),
        (3500, 5),
        (3650, 15),
        (3720, 30),
        (3780, 50),
        (3850, 70),
        (3950, 85),
        (4080, 95),
        (4180, 100),
    ];
    if mv <= LUT[0].0 {
        return 0;
    }
    if mv >= LUT[LUT.len() - 1].0 {
        return 100;
    }
    for win in LUT.windows(2) {
        let (v0, p0) = win[0];
        let (v1, p1) = win[1];
        if mv >= v0 && mv <= v1 {
            let frac = (mv - v0) as f32 / (v1 - v0) as f32;
            return (p0 as f32 + frac * (p1 - p0) as f32).round() as u8;
        }
    }
    100
}

/// Parse `#RRGGBB` or `RRGGBB` hex string into `[r, g, b]`.
pub fn parse_hex_rgb(s: &str) -> Option<[u8; 3]> {
    let hex = s.trim().strip_prefix('#').unwrap_or(s.trim());
    if hex.len() != 6 {
        return None;
    }
    let r = u8::from_str_radix(&hex[0..2], 16).ok()?;
    let g = u8::from_str_radix(&hex[2..4], 16).ok()?;
    let b = u8::from_str_radix(&hex[4..6], 16).ok()?;
    Some([r, g, b])
}

/// 4-step Gray-code quadrature decoder for Alps EC11 rotary encoder.
/// Returns `+1` per CW detent, `-1` per CCW detent, `0` otherwise.
#[derive(Debug, Clone)]
pub struct Ec11Decoder {
    prev_ab: u8,
    accum: i8,
}

impl Ec11Decoder {
    pub const fn new(initial_a: bool, initial_b: bool) -> Self {
        let ab = ((initial_a as u8) << 1) | (initial_b as u8);
        Self {
            prev_ab: ab,
            accum: 0,
        }
    }

    pub fn update(&mut self, a: bool, b: bool) -> i8 {
        const TABLE: [i8; 16] = [
            0, -1, 1, 0, // prev 00
            1, 0, 0, -1, // prev 01
            -1, 0, 0, 1, // prev 10
            0, 1, -1, 0, // prev 11
        ];
        let ab = ((a as u8) << 1) | (b as u8);
        let idx = ((self.prev_ab << 2) | ab) as usize;
        self.prev_ab = ab;
        let step = TABLE[idx];
        if step == 0 {
            return 0;
        }
        self.accum += step;
        if self.accum >= 4 {
            self.accum = 0;
            1
        } else if self.accum <= -4 {
            self.accum = 0;
            -1
        } else {
            0
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_sht40_crc_and_decode() {
        assert_eq!(sht40_crc8(&[0xBE, 0xEF]), 0x92);
        let t_raw: u16 = 26214; // ~25.00 C
        let rh_raw: u16 = 30408; // ~52.00 %RH
        let t_b = t_raw.to_be_bytes();
        let rh_b = rh_raw.to_be_bytes();
        let frame = [
            t_b[0],
            t_b[1],
            sht40_crc8(&t_b),
            rh_b[0],
            rh_b[1],
            sht40_crc8(&rh_b),
        ];
        let (t, rh) = sht40_decode(&frame).expect("valid frame");
        assert!((t - 25.0).abs() < 0.05);
        assert!((rh - 52.0).abs() < 0.1);

        let mut bad = frame;
        bad[2] ^= 0x01;
        assert!(sht40_decode(&bad).is_none());
    }

    #[test]
    fn test_lipo_curve() {
        assert_eq!(lipo_soc_percent(3200), 0);
        assert_eq!(lipo_soc_percent(3780), 50);
        assert_eq!(lipo_soc_percent(4200), 100);
    }

    #[test]
    fn test_ec11_cw_and_ccw() {
        let mut dec = Ec11Decoder::new(true, true);
        // CW detent: 11 -> 01 -> 00 -> 10 -> 11
        let cw = [(false, true), (false, false), (true, false), (true, true)];
        let sum: i8 = cw.iter().map(|&(a, b)| dec.update(a, b)).sum();
        assert_eq!(sum, 1);

        // CCW detent: 11 -> 10 -> 00 -> 01 -> 11
        let ccw = [(true, false), (false, false), (false, true), (true, true)];
        let sum2: i8 = ccw.iter().map(|&(a, b)| dec.update(a, b)).sum();
        assert_eq!(sum2, -1);
    }

    #[test]
    fn test_hex_rgb() {
        assert_eq!(parse_hex_rgb("#FF5A1F"), Some([0xFF, 0x5A, 0x1F]));
        assert_eq!(parse_hex_rgb("38bdf8"), Some([0x38, 0xBD, 0xF8]));
        assert_eq!(parse_hex_rgb("#XYZ123"), None);
    }
}
