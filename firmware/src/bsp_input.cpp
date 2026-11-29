#include "bsp_input.h"

#include <Arduino.h>

#include "deskpod_core.h"
#include "deskpod_pins.h"

namespace deskpod {

static QuadratureDecoder s_enc_decoder(4);
static volatile int32_t s_enc_pending = 0;

static void IRAM_ATTR isr_encoder() {
  const bool a = (digitalRead(PIN_ENC_A) == HIGH);
  const bool b = (digitalRead(PIN_ENC_B) == HIGH);
  const int8_t d = s_enc_decoder.update(a, b);
  if (d != 0) {
    s_enc_pending += d;
  }
}

void InputBsp::begin() {
  const uint8_t pins[4] = {PIN_KEY_1, PIN_KEY_2, PIN_KEY_3, PIN_ENC_SW};
  for (int i = 0; i < 4; ++i) {
    btns_[i].pin = pins[i];
    pinMode(pins[i], INPUT_PULLUP);
    const bool down = (digitalRead(pins[i]) == LOW);
    btns_[i].stable_down = down;
    btns_[i].last_raw_down = down;
    btns_[i].last_change_ms = millis();
  }

  pinMode(PIN_ENC_A, INPUT_PULLUP);
  pinMode(PIN_ENC_B, INPUT_PULLUP);
  s_enc_decoder.reset(digitalRead(PIN_ENC_A) == HIGH, digitalRead(PIN_ENC_B) == HIGH);
  s_enc_pending = 0;
  attachInterrupt(digitalPinToInterrupt(PIN_ENC_A), isr_encoder, CHANGE);
  attachInterrupt(digitalPinToInterrupt(PIN_ENC_B), isr_encoder, CHANGE);
}

InputEvents InputBsp::poll(uint32_t now_ms) {
  constexpr uint32_t kDebounceMs = 25;
  InputEvents ev{};

  bool clicked[4] = {false, false, false, false};
  for (int i = 0; i < 4; ++i) {
    const bool raw_down = (digitalRead(btns_[i].pin) == LOW);
    if (raw_down != btns_[i].last_raw_down) {
      btns_[i].last_raw_down = raw_down;
      btns_[i].last_change_ms = now_ms;
    }
    if ((now_ms - btns_[i].last_change_ms) >= kDebounceMs && raw_down != btns_[i].stable_down) {
      btns_[i].stable_down = raw_down;
      if (raw_down) {
        clicked[i] = true;
      }
    }
  }

  ev.k1_clicked = clicked[0];
  ev.k2_clicked = clicked[1];
  ev.k3_clicked = clicked[2];
  ev.enc_clicked = clicked[3];

  counters_.k1_down = btns_[0].stable_down;
  counters_.k2_down = btns_[1].stable_down;
  counters_.k3_down = btns_[2].stable_down;
  counters_.enc_down = btns_[3].stable_down;
  if (ev.k1_clicked) ++counters_.k1_count;
  if (ev.k2_clicked) ++counters_.k2_count;
  if (ev.k3_clicked) ++counters_.k3_count;
  if (ev.enc_clicked) ++counters_.enc_btn_count;

  noInterrupts();
  const int32_t delta = s_enc_pending;
  s_enc_pending = 0;
  interrupts();

  ev.enc_delta = delta;
  counters_.enc_position += delta;
  return ev;
}

}  // namespace deskpod
