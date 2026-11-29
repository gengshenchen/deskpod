#pragma once

#include <cstddef>
#include <cstdint>

#include "deskpod_core.h"

namespace deskpod {

class Sht40Bsp {
 public:
  /// Initialize shared I2C0 bus (SDA=GPIO8, SCL=GPIO9) AFTER 3V3_EXT is powered on.
  bool begin(uint32_t freq_hz = 100000);

  /// Trigger high-precision measurement (0xFD, ~10ms) and verify Sensirion CRC-8.
  bool read(Sht40Reading& out);

  /// Read 32-bit factory unique serial number (0x89).
  bool readSerial(uint32_t& serial_out);

  /// Probe all standard 7-bit I2C addresses (0x08..0x77) for Bring-up & Qwiic/Backpack discovery.
  size_t scanBus(uint8_t* addrs_out, size_t max_addrs);

  bool isPresent() const { return present_; }

 private:
  bool present_ = false;
};

}  // namespace deskpod
