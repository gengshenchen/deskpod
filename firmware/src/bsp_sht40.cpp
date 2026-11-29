#include "bsp_sht40.h"

#include <Arduino.h>
#include <Wire.h>

#include "deskpod_pins.h"

namespace deskpod {

static constexpr uint8_t kCmdMeasureHighPrec = 0xFD;
static constexpr uint8_t kCmdReadSerial = 0x89;
static constexpr uint8_t kCmdSoftReset = 0x94;

bool Sht40Bsp::begin(uint32_t freq_hz) {
  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL, freq_hz);
  Wire.setTimeOut(50);

  // Soft-reset SHT40-BD1B-R2 at 0x45 (note: -BD1B is 0x45, NOT 0x44!)
  Wire.beginTransmission(I2C_ADDR_SHT40_BD1B_R2);
  Wire.write(kCmdSoftReset);
  const uint8_t err = Wire.endTransmission();
  present_ = (err == 0);
  if (present_) {
    delay(2);
  }
  return present_;
}

bool Sht40Bsp::read(Sht40Reading& out) {
  Wire.beginTransmission(I2C_ADDR_SHT40_BD1B_R2);
  Wire.write(kCmdMeasureHighPrec);
  if (Wire.endTransmission() != 0) {
    present_ = false;
    out.valid = false;
    return false;
  }
  // Datasheet max measurement duration for high repeatability = 8.3 ms -> wait 10 ms
  delay(10);

  const uint8_t got = Wire.requestFrom(static_cast<uint8_t>(I2C_ADDR_SHT40_BD1B_R2), static_cast<uint8_t>(6));
  if (got != 6) {
    out.valid = false;
    return false;
  }
  uint8_t raw[6];
  for (int i = 0; i < 6; ++i) {
    raw[i] = static_cast<uint8_t>(Wire.read());
  }
  present_ = true;
  return sht40_decode(raw, out);
}

bool Sht40Bsp::readSerial(uint32_t& serial_out) {
  Wire.beginTransmission(I2C_ADDR_SHT40_BD1B_R2);
  Wire.write(kCmdReadSerial);
  if (Wire.endTransmission() != 0) return false;
  delay(2);

  if (Wire.requestFrom(static_cast<uint8_t>(I2C_ADDR_SHT40_BD1B_R2), static_cast<uint8_t>(6)) != 6) {
    return false;
  }
  uint8_t raw[6];
  for (int i = 0; i < 6; ++i) raw[i] = static_cast<uint8_t>(Wire.read());
  if (sht40_crc8(raw[0], raw[1]) != raw[2] || sht40_crc8(raw[3], raw[4]) != raw[5]) {
    return false;
  }
  serial_out = (static_cast<uint32_t>(raw[0]) << 24) |
               (static_cast<uint32_t>(raw[1]) << 16) |
               (static_cast<uint32_t>(raw[3]) << 8) |
               static_cast<uint32_t>(raw[4]);
  return true;
}

size_t Sht40Bsp::scanBus(uint8_t* addrs_out, size_t max_addrs) {
  size_t found = 0;
  for (uint8_t addr = 0x08; addr <= 0x77; ++addr) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      if (addrs_out && found < max_addrs) {
        addrs_out[found] = addr;
      }
      ++found;
    }
  }
  return found;
}

}  // namespace deskpod
