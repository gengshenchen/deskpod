#include "deskpod_core.h"

namespace deskpod {

uint8_t sht40_crc8(uint8_t msb, uint8_t lsb) {
  const uint8_t data[2] = {msb, lsb};
  uint8_t crc = 0xFF;
  for (uint8_t byte : data) {
    crc ^= byte;
    for (int bit = 0; bit < 8; ++bit) {
      if (crc & 0x80) {
        crc = static_cast<uint8_t>((crc << 1) ^ 0x31);
      } else {
        crc = static_cast<uint8_t>(crc << 1);
      }
    }
  }
  return crc;
}

bool sht40_decode(const uint8_t raw[6], Sht40Reading& out) {
  if (!raw) {
    out.valid = false;
    return false;
  }
  if (sht40_crc8(raw[0], raw[1]) != raw[2] || sht40_crc8(raw[3], raw[4]) != raw[5]) {
    out.valid = false;
    return false;
  }
  const uint16_t t_ticks = (static_cast<uint16_t>(raw[0]) << 8) | raw[1];
  const uint16_t rh_ticks = (static_cast<uint16_t>(raw[3]) << 8) | raw[4];

  out.temp_c = -45.0f + 175.0f * (static_cast<float>(t_ticks) / 65535.0f);
  float rh = -6.0f + 125.0f * (static_cast<float>(rh_ticks) / 65535.0f);
  if (rh < 0.0f) rh = 0.0f;
  if (rh > 100.0f) rh = 100.0f;
  out.rh_pct = rh;
  out.valid = true;
  return true;
}

uint32_t battery_adc_mv_to_vsys_mv(uint32_t adc_mv) {
  // Exact R13 = 100k (top), R14 = 100k (bottom) => V_SYS_SW = 2.0 * V_ADC
  return adc_mv * 2U;
}

uint8_t battery_vsys_to_soc_pct(uint32_t vsys_mv) {
  // Piecewise-linear 1S LiPo curve under typical ~100 mA DeskPod load
  struct Point {
    uint32_t mv;
    uint8_t pct;
  };
  static constexpr Point kCurve[] = {
      {3300, 0},
      {3500, 8},
      {3650, 20},
      {3740, 40},
      {3820, 60},
      {3940, 80},
      {4080, 94},
      {4180, 100},
  };
  constexpr size_t kN = sizeof(kCurve) / sizeof(kCurve[0]);
  if (vsys_mv <= kCurve[0].mv) return 0;
  if (vsys_mv >= kCurve[kN - 1].mv) return 100;

  for (size_t i = 1; i < kN; ++i) {
    if (vsys_mv <= kCurve[i].mv) {
      const uint32_t mv0 = kCurve[i - 1].mv;
      const uint32_t mv1 = kCurve[i].mv;
      const uint32_t p0 = kCurve[i - 1].pct;
      const uint32_t p1 = kCurve[i].pct;
      const uint32_t num = (vsys_mv - mv0) * (p1 - p0);
      const uint32_t den = mv1 - mv0;
      return static_cast<uint8_t>(p0 + (num + den / 2U) / den);
    }
  }
  return 100;
}

static int hex_nibble(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return 10 + (c - 'a');
  if (c >= 'A' && c <= 'F') return 10 + (c - 'A');
  return -1;
}

bool parse_hex_rgb(const char* hex, uint8_t& r, uint8_t& g, uint8_t& b) {
  if (!hex) return false;
  if (hex[0] == '#') ++hex;
  int n[6];
  for (int i = 0; i < 6; ++i) {
    if (hex[i] == '\0') return false;
    n[i] = hex_nibble(hex[i]);
    if (n[i] < 0) return false;
  }
  if (hex[6] != '\0') return false;
  r = static_cast<uint8_t>((n[0] << 4) | n[1]);
  g = static_cast<uint8_t>((n[2] << 4) | n[3]);
  b = static_cast<uint8_t>((n[4] << 4) | n[5]);
  return true;
}

void QuadratureDecoder::reset(bool a_high, bool b_high) {
  prev_state_ = static_cast<uint8_t>((a_high ? 2U : 0U) | (b_high ? 1U : 0U));
  sub_steps_ = 0;
  accum_total_ = 0;
}

int8_t QuadratureDecoder::update(bool a_high, bool b_high) {
  // Gray-code transition table indexed by (prev_state << 2) | curr_state
  static constexpr int8_t kTable[16] = {
      0, -1, +1,  0,
     +1,  0,  0, -1,
     -1,  0,  0, +1,
      0, +1, -1,  0,
  };
  const uint8_t curr = static_cast<uint8_t>((a_high ? 2U : 0U) | (b_high ? 1U : 0U));
  const int8_t delta = kTable[(prev_state_ << 2) | curr];
  prev_state_ = curr;
  if (delta == 0) return 0;

  sub_steps_ = static_cast<int8_t>(sub_steps_ + delta);
  accum_total_ += delta;
  if (sub_steps_ >= steps_per_detent_) {
    sub_steps_ = 0;
    return +1;
  }
  if (sub_steps_ <= -steps_per_detent_) {
    sub_steps_ = 0;
    return -1;
  }
  return 0;
}

}  // namespace deskpod
