#include "bsp_rgb.h"

#include <Adafruit_NeoPixel.h>
#include <Arduino.h>
#include <cmath>

#include "deskpod_pins.h"

namespace deskpod {

static constexpr uint16_t kNumLeds = 3;
static Adafruit_NeoPixel s_strip(kNumLeds, PIN_RGB_DATA, NEO_GRB + NEO_KHZ800);

void RgbBsp::begin(uint8_t max_brightness) {
  s_strip.begin();
  s_strip.setBrightness(max_brightness);
  s_strip.clear();
  s_strip.show();
}

void RgbBsp::setMode(RgbMode mode) {
  mode_ = mode;
  if (mode_ == RgbMode::kOff) {
    clear();
  }
}

void RgbBsp::setSolid(uint8_t r, uint8_t g, uint8_t b) {
  mode_ = RgbMode::kSolid;
  r_ = r;
  g_ = g;
  b_ = b;
  for (uint16_t i = 0; i < kNumLeds; ++i) {
    s_strip.setPixelColor(i, s_strip.Color(r_, g_, b_));
  }
  s_strip.show();
}

void RgbBsp::setPixel(uint8_t idx, uint8_t r, uint8_t g, uint8_t b) {
  if (idx >= kNumLeds) return;
  mode_ = RgbMode::kSolid;
  s_strip.setPixelColor(idx, s_strip.Color(r, g, b));
  s_strip.show();
}

void RgbBsp::clear() {
  s_strip.clear();
  s_strip.show();
}

void RgbBsp::tick(uint32_t now_ms) {
  if (now_ms - last_ms_ < 30) return;
  last_ms_ = now_ms;

  if (mode_ == RgbMode::kBreatheIdle) {
    const float phase = static_cast<float>(now_ms % 3200U) / 3200.0f * 6.2831853f;
    const float gain = 0.20f + 0.80f * (0.5f - 0.5f * cosf(phase));
    const uint8_t rr = static_cast<uint8_t>(r_ * gain);
    const uint8_t gg = static_cast<uint8_t>(g_ * gain);
    const uint8_t bb = static_cast<uint8_t>(b_ * gain);
    for (uint16_t i = 0; i < kNumLeds; ++i) {
      s_strip.setPixelColor(i, s_strip.Color(rr, gg, bb));
    }
    s_strip.show();
  } else if (mode_ == RgbMode::kRainbowTest) {
    const uint16_t base_hue = static_cast<uint16_t>((now_ms * 18U) & 0xFFFFU);
    for (uint16_t i = 0; i < kNumLeds; ++i) {
      const uint32_t c = s_strip.gamma32(s_strip.ColorHSV(base_hue + i * 21845U, 255, 255));
      s_strip.setPixelColor(i, c);
    }
    s_strip.show();
  }
}

}  // namespace deskpod
