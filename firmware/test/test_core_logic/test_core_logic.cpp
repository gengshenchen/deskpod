#include <unity.h>

#include "deskpod_core.h"
#include "deskpod_pins.h"

void test_pins_contract_sanity() {
  // Verify critical hardware contract constants match schematic/PCB v0.1
  TEST_ASSERT_EQUAL(0x45, I2C_ADDR_SHT40_BD1B_R2);
  TEST_ASSERT_EQUAL(0x50, I2C_ADDR_BACKPACK_ID_EEPROM);
  TEST_ASSERT_EQUAL(21, PIN_EXT_PWR_EN_N);
  TEST_ASSERT_EQUAL(1, PIN_BAT_ADC);
  TEST_ASSERT_EQUAL(2, PIN_USB_DET_N);
  TEST_ASSERT_EQUAL(38, PIN_RGB_DATA);
}

void test_sht40_crc_datasheet_vector() {
  // Sensirion SHT4x datasheet official CRC-8 test vector: 0xBEEF -> 0x92
  TEST_ASSERT_EQUAL_HEX8(0x92, deskpod::sht40_crc8(0xBE, 0xEF));
  TEST_ASSERT_EQUAL_HEX8(0x81, deskpod::sht40_crc8(0x00, 0x00));
}

void test_sht40_decode_valid_and_corrupt() {
  // Construct 25.0 C => t_ticks = round((25+45)/175 * 65535) = 26214 = 0x6666
  // Construct 50.0% RH => rh_ticks = round((50+6)/125 * 65535) = 29360 = 0x72B0
  uint8_t raw[6] = {
      0x66, 0x66, deskpod::sht40_crc8(0x66, 0x66),
      0x72, 0xB0, deskpod::sht40_crc8(0x72, 0xB0),
  };
  deskpod::Sht40Reading r{};
  TEST_ASSERT_TRUE(deskpod::sht40_decode(raw, r));
  TEST_ASSERT_TRUE(r.valid);
  TEST_ASSERT_FLOAT_WITHIN(0.05f, 25.0f, r.temp_c);
  TEST_ASSERT_FLOAT_WITHIN(0.10f, 50.0f, r.rh_pct);

  // Corrupt 1 bit in humidity CRC -> must reject!
  raw[5] ^= 0x01;
  TEST_ASSERT_FALSE(deskpod::sht40_decode(raw, r));
  TEST_ASSERT_FALSE(r.valid);

  // Clamp RH < 0% and > 100% cleanly
  uint8_t raw_clamp[6] = {
      0x66, 0x66, deskpod::sht40_crc8(0x66, 0x66),
      0xFF, 0xFF, deskpod::sht40_crc8(0xFF, 0xFF),
  };
  TEST_ASSERT_TRUE(deskpod::sht40_decode(raw_clamp, r));
  TEST_ASSERT_FLOAT_WITHIN(0.001f, 100.0f, r.rh_pct);
}

void test_battery_divider_and_soc_curve() {
  TEST_ASSERT_EQUAL_UINT32(4200, deskpod::battery_adc_mv_to_vsys_mv(2100));
  TEST_ASSERT_EQUAL_UINT32(3700, deskpod::battery_adc_mv_to_vsys_mv(1850));

  TEST_ASSERT_EQUAL_UINT8(0, deskpod::battery_vsys_to_soc_pct(3100));
  TEST_ASSERT_EQUAL_UINT8(0, deskpod::battery_vsys_to_soc_pct(3300));
  TEST_ASSERT_EQUAL_UINT8(100, deskpod::battery_vsys_to_soc_pct(4180));
  TEST_ASSERT_EQUAL_UINT8(100, deskpod::battery_vsys_to_soc_pct(4650));  // USB-C V_SYS

  // Verify strict monotonic non-decreasing curve across full LiPo operating range
  uint8_t prev = 0;
  for (uint32_t mv = 3300; mv <= 4200; mv += 25) {
    uint8_t soc = deskpod::battery_vsys_to_soc_pct(mv);
    TEST_ASSERT_GREATER_OR_EQUAL_UINT8(prev, soc);
    prev = soc;
  }
}

void test_ec11_quadrature_decoder() {
  deskpod::QuadratureDecoder enc(4);
  enc.reset(true, true);

  // One full CW detent sequence (Alps EC11 A-leads-B): 11 -> 01 -> 00 -> 10 -> 11 => +1
  TEST_ASSERT_EQUAL_INT8(0, enc.update(false, true));
  TEST_ASSERT_EQUAL_INT8(0, enc.update(false, false));
  TEST_ASSERT_EQUAL_INT8(0, enc.update(true, false));
  TEST_ASSERT_EQUAL_INT8(+1, enc.update(true, true));

  // Reverse CCW detent sequence (B-leads-A): 11 -> 10 -> 00 -> 01 -> 11 => -1
  TEST_ASSERT_EQUAL_INT8(0, enc.update(true, false));
  TEST_ASSERT_EQUAL_INT8(0, enc.update(false, false));
  TEST_ASSERT_EQUAL_INT8(0, enc.update(false, true));
  TEST_ASSERT_EQUAL_INT8(-1, enc.update(true, true));

  // Contact bounce back and forth (11 -> 10 -> 11) must yield 0 clicks!
  TEST_ASSERT_EQUAL_INT8(0, enc.update(true, false));
  TEST_ASSERT_EQUAL_INT8(0, enc.update(true, true));
  TEST_ASSERT_EQUAL_INT8(0, enc.update(true, false));
  TEST_ASSERT_EQUAL_INT8(0, enc.update(true, true));
}

void test_hex_rgb_parser() {
  uint8_t r = 0, g = 0, b = 0;
  TEST_ASSERT_TRUE(deskpod::parse_hex_rgb("#FF6600", r, g, b));
  TEST_ASSERT_EQUAL_UINT8(0xFF, r);
  TEST_ASSERT_EQUAL_UINT8(0x66, g);
  TEST_ASSERT_EQUAL_UINT8(0x00, b);

  TEST_ASSERT_TRUE(deskpod::parse_hex_rgb("00d4ff", r, g, b));
  TEST_ASSERT_EQUAL_UINT8(0x00, r);
  TEST_ASSERT_EQUAL_UINT8(0xD4, g);
  TEST_ASSERT_EQUAL_UINT8(0xFF, b);

  TEST_ASSERT_FALSE(deskpod::parse_hex_rgb("#12345", r, g, b));
  TEST_ASSERT_FALSE(deskpod::parse_hex_rgb("#GGGGGG", r, g, b));
  TEST_ASSERT_FALSE(deskpod::parse_hex_rgb(nullptr, r, g, b));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_pins_contract_sanity);
  RUN_TEST(test_sht40_crc_datasheet_vector);
  RUN_TEST(test_sht40_decode_valid_and_corrupt);
  RUN_TEST(test_battery_divider_and_soc_curve);
  RUN_TEST(test_ec11_quadrature_decoder);
  RUN_TEST(test_hex_rgb_parser);
  return UNITY_END();
}
