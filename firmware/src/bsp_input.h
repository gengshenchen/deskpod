#pragma once

#include <cstdint>

namespace deskpod {

struct InputEvents {
  bool k1_clicked = false;
  bool k2_clicked = false;
  bool k3_clicked = false;
  bool enc_clicked = false;
  int32_t enc_delta = 0;
};

struct InputCounters {
  uint32_t k1_count = 0;
  uint32_t k2_count = 0;
  uint32_t k3_count = 0;
  uint32_t enc_btn_count = 0;
  int32_t enc_position = 0;
  bool k1_down = false;
  bool k2_down = false;
  bool k3_down = false;
  bool enc_down = false;
};

class InputBsp {
 public:
  void begin();
  InputEvents poll(uint32_t now_ms);
  const InputCounters& counters() const { return counters_; }

 private:
  struct ButtonState {
    uint8_t pin = 0;
    bool stable_down = false;
    bool last_raw_down = false;
    uint32_t last_change_ms = 0;
  };
  ButtonState btns_[4] = {};
  InputCounters counters_ = {};
};

}  // namespace deskpod
