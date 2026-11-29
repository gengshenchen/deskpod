#pragma once

#include <cstddef>
#include <cstdint>

#include "bsp_input.h"
#include "deskpod_core.h"

namespace deskpod {

enum class UiPage : uint8_t {
  kAiConsole = 0,
  kTelemetry = 1,
  kBringupSelfTest = 2,
};

struct UiSnapshot {
  UiPage page = UiPage::kAiConsole;
  uint8_t backlight_pct = 75;
  PowerTelemetry power = {};
  Sht40Reading sht = {};
  HostStatus host = {};
  InputCounters inputs = {};
  uint8_t i2c_addrs[16] = {};
  size_t i2c_count = 0;
  bool psram_ok = false;
  uint32_t psram_kb = 0;
  uint32_t flash_mb = 0;
};

class DisplayBsp {
 public:
  bool begin();
  void setBacklight(uint8_t pct);
  void render(const UiSnapshot& snap);

 private:
  bool ready_ = false;
  uint8_t bl_pct_ = 0;
};

}  // namespace deskpod
