#pragma once

#include <cstddef>
#include <cstdint>

namespace deskpod {

struct Sht40Reading {
  float temp_c = 0.0f;
  float rh_pct = 0.0f;
  bool valid = false;
};

struct PowerTelemetry {
  uint32_t adc_mv = 0;       // Calibrated mV at GPIO1 (VSYS_ADC)
  uint32_t vsys_mv = 0;      // Reconstructed V_SYS_SW voltage (mV) after 100k/100k divider
  uint8_t soc_pct = 0;       // Estimated 1S LiPo state-of-charge (0..100%)
  bool usb_present = false;  // Derived from active-LOW USB_DET_N (GPIO2)
  bool ext_pwr_on = false;   // Current state of 3V3_EXT + VSYS_LED rail
};

struct HostStatus {
  char title[32] = "DeskPod V0.1";
  char msg[96] = "Ready for USB / AI bridge";
  int8_t progress = -1;      // -1 = hidden, 0..100 = progress bar
  uint8_t r = 0;
  uint8_t g = 180;
  uint8_t b = 255;
  bool has_rgb = false;
  uint32_t updated_ms = 0;
};

/// Sensirion SHT4x CRC-8 (polynomial 0x31, initial value 0xFF).
uint8_t sht40_crc8(uint8_t msb, uint8_t lsb);

/// Decode 6-byte raw SHT40 response [T_MSB, T_LSB, T_CRC, RH_MSB, RH_LSB, RH_CRC].
bool sht40_decode(const uint8_t raw[6], Sht40Reading& out);

/// Convert calibrated GPIO1 ADC mV to V_SYS_SW mV (R13=100k, R14=100k => 2.0x).
uint32_t battery_adc_mv_to_vsys_mv(uint32_t adc_mv);

/// Piecewise-linear 1S LiPo voltage-to-SoC (%) lookup (3.30V..4.18V).
uint8_t battery_vsys_to_soc_pct(uint32_t vsys_mv);

/// Parse "#RRGGBB" or "RRGGBB" hex string into 8-bit RGB channels.
bool parse_hex_rgb(const char* hex, uint8_t& r, uint8_t& g, uint8_t& b);

/// Noise-immune 4-state Gray-code quadrature decoder for EC11 rotary encoders.
class QuadratureDecoder {
 public:
  explicit QuadratureDecoder(int8_t steps_per_detent = 4)
      : steps_per_detent_(steps_per_detent > 0 ? steps_per_detent : 4) {}

  void reset(bool a_high, bool b_high);

  /// Feed raw A/B pin levels; returns -1, 0, or +1 detent clicks.
  int8_t update(bool a_high, bool b_high);

  int32_t raw_steps() const { return accum_total_; }

 private:
  uint8_t prev_state_ = 0x03;
  int8_t sub_steps_ = 0;
  int8_t steps_per_detent_ = 4;
  int32_t accum_total_ = 0;
};

}  // namespace deskpod
