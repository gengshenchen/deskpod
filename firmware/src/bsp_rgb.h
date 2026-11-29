#pragma once

#include <cstdint>

namespace deskpod {

enum class RgbMode : uint8_t {
  kOff = 0,
  kBreatheIdle,
  kSolid,
  kRainbowTest,
};

class RgbBsp {
 public:
  void begin(uint8_t max_brightness = 48);
  void setMode(RgbMode mode);
  void setSolid(uint8_t r, uint8_t g, uint8_t b);
  void setPixel(uint8_t idx, uint8_t r, uint8_t g, uint8_t b);
  void clear();
  void tick(uint32_t now_ms);

 private:
  RgbMode mode_ = RgbMode::kBreatheIdle;
  uint8_t r_ = 0;
  uint8_t g_ = 160;
  uint8_t b_ = 255;
  uint32_t last_ms_ = 0;
};

}  // namespace deskpod
