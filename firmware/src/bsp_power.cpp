#include "bsp_power.h"

#include <Arduino.h>
#include <esp_sleep.h>

#include "deskpod_pins.h"

namespace deskpod {

void PowerBsp::begin() {
  // 1. Keep switchable peripheral rails OFF & LCD backlight dark until ready
  pinMode(PIN_EXT_PWR_EN_N, OUTPUT);
  digitalWrite(PIN_EXT_PWR_EN_N, HIGH);  // Active-LOW P-MOS Q2 -> HIGH = OFF
  ext_on_ = false;

  pinMode(PIN_LCD_BL, OUTPUT);
  digitalWrite(PIN_LCD_BL, LOW);

  // 2. Keep Backpack SPI CS inactive once bus powers up
  pinMode(PIN_EXP_SPI_CS, INPUT);

  // 3. Configure USB-C isolated open-drain detector (2N7002 Q3: LOW = USB plugged)
  pinMode(PIN_USB_DET_N, INPUT_PULLUP);

  // 4. Configure calibrated ADC1_CH0 (GPIO1) for 0..2.5V V_SYS_SW/2 sensing
  analogReadResolution(12);
  analogSetPinAttenuation(PIN_BAT_ADC, ADC_11db);
}

void PowerBsp::setExtPower(bool enable) {
  if (enable == ext_on_) return;

  if (enable) {
    // Turn ON Q2 (3V3_EXT soft-start RC 10k/100nF) & Q4/Q5 (VSYS_LED)
    digitalWrite(PIN_EXT_PWR_EN_N, LOW);
    ext_on_ = true;
    // Wait 25 ms for 3V3_EXT (22uF + soft-start) to reach >99% steady state
    delay(25);
    // Keep external Backpack SPI chip-select cleanly deselected
    pinMode(PIN_EXP_SPI_CS, OUTPUT);
    digitalWrite(PIN_EXP_SPI_CS, HIGH);
  } else {
    // CRITICAL EMBEDDED SAFETY: Tri-state all GPIOs connected to the 3V3_EXT domain
    // BEFORE cutting 3V3_EXT so MCU pins cannot back-power sensors via ESD clamping diodes!
    pinMode(PIN_LCD_BL, OUTPUT);
    digitalWrite(PIN_LCD_BL, LOW);
    pinMode(PIN_RGB_DATA, INPUT);
    pinMode(PIN_I2C_SDA, INPUT);
    pinMode(PIN_I2C_SCL, INPUT);
    pinMode(PIN_SPI_SCK, INPUT);
    pinMode(PIN_SPI_MOSI, INPUT);
    pinMode(PIN_SPI_MISO, INPUT);
    pinMode(PIN_LCD_CS, INPUT);
    pinMode(PIN_LCD_DC, INPUT);
    pinMode(PIN_LCD_RST, INPUT);
    pinMode(PIN_EXP_SPI_CS, INPUT);

    digitalWrite(PIN_EXT_PWR_EN_N, HIGH);
    ext_on_ = false;
    delay(5);
  }
}

PowerTelemetry PowerBsp::readTelemetry() {
  constexpr int kSamples = 16;
  uint32_t sum_mv = 0;
  for (int i = 0; i < kSamples; ++i) {
    sum_mv += static_cast<uint32_t>(analogReadMilliVolts(PIN_BAT_ADC));
  }
  const uint32_t avg_mv = sum_mv / kSamples;
  const uint32_t vsys_mv = battery_adc_mv_to_vsys_mv(avg_mv);
  const bool usb_present = (digitalRead(PIN_USB_DET_N) == LOW);

  PowerTelemetry t{};
  t.adc_mv = avg_mv;
  t.vsys_mv = vsys_mv;
  t.soc_pct = battery_vsys_to_soc_pct(vsys_mv);
  t.usb_present = usb_present;
  t.ext_pwr_on = ext_on_;
  return t;
}

void PowerBsp::enterDeepSleep(uint32_t wake_seconds) {
  setExtPower(false);
  // Hold EXT_PWR_EN_N HIGH across deep sleep so 3V3_EXT stays completely cut off (~0 uA peripheral draw)
  gpio_hold_en(static_cast<gpio_num_t>(PIN_EXT_PWR_EN_N));
  gpio_deep_sleep_hold_en();

  if (wake_seconds > 0) {
    esp_sleep_enable_timer_wakeup(static_cast<uint64_t>(wake_seconds) * 1000000ULL);
  }
  // Also allow wake on KEY1 (GPIO4, RTC GPIO, active LOW)
  esp_sleep_enable_ext0_wakeup(static_cast<gpio_num_t>(PIN_KEY_1), 0);
  esp_deep_sleep_start();
}

}  // namespace deskpod
