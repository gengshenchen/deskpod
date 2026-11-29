#pragma once

#include <cstdint>

#include "deskpod_core.h"

namespace deskpod {

class PowerBsp {
 public:
  /// Boot-safe initialization: keeps 3V3_EXT/VSYS_LED OFF and LCD backlight OFF!
  void begin();

  /// Turn switchable 3V3_EXT + VSYS_LED rails ON (with 25ms soft-start settle) or OFF.
  void setExtPower(bool enable);
  bool isExtPowerOn() const { return ext_on_; }

  /// Sample V_SYS_SW voltage (16x averaged ADC1_CH0) and USB-C presence (USB_DET_N).
  PowerTelemetry readTelemetry();

  /// Clean back-feed-safe deep sleep: tri-states 3V3_EXT bus pins, kills 3V3_EXT, sleeps.
  [[noreturn]] void enterDeepSleep(uint32_t wake_seconds);

 private:
  bool ext_on_ = false;
};

}  // namespace deskpod
