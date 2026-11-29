#include <Arduino.h>
#include <ArduinoJson.h>
#include <cstdio>
#include <cstring>

#include "bsp_display.h"
#include "bsp_input.h"
#include "bsp_power.h"
#include "bsp_rgb.h"
#include "bsp_sht40.h"
#include "deskpod_core.h"
#include "deskpod_pins.h"

namespace {

deskpod::PowerBsp g_power;
deskpod::Sht40Bsp g_sht;
deskpod::RgbBsp g_rgb;
deskpod::InputBsp g_input;
deskpod::DisplayBsp g_disp;

deskpod::UiSnapshot g_ui{};
bool g_rainbow_on = false;
uint32_t g_last_sensor_ms = 0;
uint32_t g_last_ui_ms = 0;
char g_serial_buf[256] = {};
size_t g_serial_len = 0;

void print_help() {
  Serial.println(F("\n=== DeskPod V0.1 USB-CDC CLI & Bring-up Console ==="));
  Serial.println(F("  help                    Show this command list"));
  Serial.println(F("  selftest                Run full automated hardware self-test"));
  Serial.println(F("  status                  Print JSON telemetry snapshot"));
  Serial.println(F("  i2cscan                 Scan shared I2C0 bus (SHT40 / Qwiic / Backpack)"));
  Serial.println(F("  bl <0..100>             Set IPS backlight brightness (%)"));
  Serial.println(F("  rgb <r> <g> <b>         Set RGB bar solid color (0..255)"));
  Serial.println(F("  rainbow                 Toggle RGB rainbow self-test sweep"));
  Serial.println(F("  ext <0|1>               Toggle switchable 3V3_EXT + VSYS_LED rail"));
  Serial.println(F("  page <0|1|2>            Switch UI screen (0=AI, 1=Telemetry, 2=SelfTest)"));
  Serial.println(F("  sleep <sec>             Enter back-feed-safe deep sleep (wake by timer or K1)"));
  Serial.println(F("  {\"cmd\":\"status\",\"title\":\"...\",\"msg\":\"...\",\"progress\":75,\"rgb\":\"#00d4ff\"}"));
  Serial.println(F("===================================================\n"));
}

void print_status_json() {
  JsonDocument doc;
  doc["hw_rev"] = DESKPOD_HW_REV;
  doc["mcu"] = DESKPOD_MCU;
  doc["psram_ok"] = g_ui.psram_ok;
  doc["psram_kb"] = g_ui.psram_kb;
  doc["flash_mb"] = g_ui.flash_mb;
  doc["vsys_mv"] = g_ui.power.vsys_mv;
  doc["soc_pct"] = g_ui.power.soc_pct;
  doc["usb_present"] = g_ui.power.usb_present;
  doc["ext_pwr_on"] = g_ui.power.ext_pwr_on;
  doc["sht40_ok"] = g_ui.sht.valid;
  if (g_ui.sht.valid) {
    doc["temp_c"] = g_ui.sht.temp_c;
    doc["rh_pct"] = g_ui.sht.rh_pct;
  }
  doc["enc_pos"] = g_ui.inputs.enc_position;
  doc["k1"] = g_ui.inputs.k1_count;
  doc["k2"] = g_ui.inputs.k2_count;
  doc["k3"] = g_ui.inputs.k3_count;
  doc["enc_sw"] = g_ui.inputs.enc_btn_count;
  doc["page"] = static_cast<uint8_t>(g_ui.page);
  doc["backlight_pct"] = g_ui.backlight_pct;
  serializeJson(doc, Serial);
  Serial.println();
}

void run_selftest() {
  Serial.println(F("\n[SELFTEST] Running DeskPod V0.1 Hardware Bring-up Self-Test..."));
  g_ui.power = g_power.readTelemetry();
  Serial.printf("  1. Flash / PSRAM  : %lu MB Flash, PSRAM=%s (%lu KB) -> %s\n",
                static_cast<unsigned long>(g_ui.flash_mb),
                g_ui.psram_ok ? "OK" : "MISSING",
                static_cast<unsigned long>(g_ui.psram_kb),
                (g_ui.flash_mb >= 16 && g_ui.psram_ok) ? "PASS" : "CHECK");
  Serial.printf("  2. Power Path     : V_SYS_SW=%lu mV (ADC=%lu mV), USB=%s, SoC=%u%% -> %s\n",
                static_cast<unsigned long>(g_ui.power.vsys_mv),
                static_cast<unsigned long>(g_ui.power.adc_mv),
                g_ui.power.usb_present ? "PLUGGED" : "BATTERY",
                g_ui.power.soc_pct,
                (g_ui.power.vsys_mv >= 3200 && g_ui.power.vsys_mv <= 5200) ? "PASS" : "FAIL");
  Serial.printf("  3. 3V3_EXT Rail   : %s (GPIO%d=%s)\n",
                g_ui.power.ext_pwr_on ? "ENABLED" : "DISABLED",
                PIN_EXT_PWR_EN_N,
                g_ui.power.ext_pwr_on ? "LOW" : "HIGH");

  g_ui.i2c_count = g_sht.scanBus(g_ui.i2c_addrs, sizeof(g_ui.i2c_addrs));
  Serial.printf("  4. I2C0 Bus Scan  : %u device(s):", static_cast<unsigned>(g_ui.i2c_count));
  for (size_t i = 0; i < g_ui.i2c_count; ++i) {
    Serial.printf(" 0x%02X", g_ui.i2c_addrs[i]);
  }
  Serial.println();

  uint32_t sn = 0;
  const bool sht_ok = g_sht.read(g_ui.sht);
  const bool sn_ok = g_sht.readSerial(sn);
  if (sht_ok) {
    Serial.printf("  5. SHT40 (0x45)   : T=%.2f C, RH=%.1f%%, SN=0x%08lX -> PASS\n",
                  g_ui.sht.temp_c, g_ui.sht.rh_pct, static_cast<unsigned long>(sn_ok ? sn : 0));
  } else {
    Serial.println(F("  5. SHT40 (0x45)   : NO ACK / CRC FAIL -> FAIL (check 3V3_EXT & R6/R7)"));
  }

  Serial.printf("  6. Inputs         : K1=%lu K2=%lu K3=%lu ENC_SW=%lu ENC_POS=%ld\n",
                static_cast<unsigned long>(g_ui.inputs.k1_count),
                static_cast<unsigned long>(g_ui.inputs.k2_count),
                static_cast<unsigned long>(g_ui.inputs.k3_count),
                static_cast<unsigned long>(g_ui.inputs.enc_btn_count),
                static_cast<long>(g_ui.inputs.enc_position));
  Serial.println(F("[SELFTEST] Complete. Press K1/K2/K3 & turn EC11 on Page 2 to verify switches.\n"));
}

void handle_json_command(const char* line) {
  JsonDocument doc;
  const DeserializationError err = deserializeJson(doc, line);
  if (err) {
    Serial.printf("{\"ok\":false,\"err\":\"json_parse:%s\"}\n", err.c_str());
    return;
  }
  const char* cmd = doc["cmd"] | "status";
  if (std::strcmp(cmd, "status") == 0) {
    if (doc["title"].is<const char*>()) {
      std::strncpy(g_ui.host.title, doc["title"].as<const char*>(), sizeof(g_ui.host.title) - 1);
      g_ui.host.title[sizeof(g_ui.host.title) - 1] = '\0';
    }
    if (doc["msg"].is<const char*>()) {
      std::strncpy(g_ui.host.msg, doc["msg"].as<const char*>(), sizeof(g_ui.host.msg) - 1);
      g_ui.host.msg[sizeof(g_ui.host.msg) - 1] = '\0';
    }
    if (doc["progress"].is<int>()) {
      int p = doc["progress"].as<int>();
      g_ui.host.progress = (p < 0) ? -1 : static_cast<int8_t>(p > 100 ? 100 : p);
    }
    if (doc["rgb"].is<const char*>()) {
      uint8_t r = 0, g = 0, b = 0;
      if (deskpod::parse_hex_rgb(doc["rgb"].as<const char*>(), r, g, b)) {
        g_ui.host.r = r;
        g_ui.host.g = g;
        g_ui.host.b = b;
        g_ui.host.has_rgb = true;
        g_rainbow_on = false;
        g_rgb.setSolid(r, g, b);
      }
    }
    g_ui.host.updated_ms = millis();
    g_ui.page = deskpod::UiPage::kAiConsole;
    g_disp.render(g_ui);
    Serial.println(F("{\"ok\":true,\"cmd\":\"status\"}"));
  } else if (std::strcmp(cmd, "selftest") == 0) {
    run_selftest();
  } else if (std::strcmp(cmd, "telemetry") == 0) {
    print_status_json();
  } else if (std::strcmp(cmd, "backlight") == 0 && doc["pct"].is<int>()) {
    const int pct = constrain(doc["pct"].as<int>(), 0, 100);
    g_ui.backlight_pct = static_cast<uint8_t>(pct);
    g_disp.setBacklight(g_ui.backlight_pct);
    g_disp.render(g_ui);
    Serial.println(F("{\"ok\":true,\"cmd\":\"backlight\"}"));
  } else if (std::strcmp(cmd, "sleep") == 0) {
    const uint32_t sec = doc["sec"] | 60U;
    Serial.printf("{\"ok\":true,\"cmd\":\"sleep\",\"sec\":%lu}\n", static_cast<unsigned long>(sec));
    Serial.flush();
    g_rgb.clear();
    g_power.enterDeepSleep(sec);
  } else {
    Serial.printf("{\"ok\":false,\"err\":\"unknown_cmd:%s\"}\n", cmd);
  }
}

void handle_serial_line(char* line) {
  // Trim trailing whitespace
  size_t n = std::strlen(line);
  while (n > 0 && (line[n - 1] == '\r' || line[n - 1] == '\n' || line[n - 1] == ' ')) {
    line[--n] = '\0';
  }
  if (n == 0) return;

  if (line[0] == '{') {
    handle_json_command(line);
    return;
  }

  if (std::strcmp(line, "help") == 0) {
    print_help();
  } else if (std::strcmp(line, "selftest") == 0) {
    run_selftest();
  } else if (std::strcmp(line, "status") == 0) {
    print_status_json();
  } else if (std::strcmp(line, "i2cscan") == 0) {
    g_ui.i2c_count = g_sht.scanBus(g_ui.i2c_addrs, sizeof(g_ui.i2c_addrs));
    Serial.printf("[I2C] Found %u device(s):", static_cast<unsigned>(g_ui.i2c_count));
    for (size_t i = 0; i < g_ui.i2c_count; ++i) Serial.printf(" 0x%02X", g_ui.i2c_addrs[i]);
    Serial.println();
  } else if (std::strcmp(line, "rainbow") == 0) {
    g_rainbow_on = !g_rainbow_on;
    g_rgb.setMode(g_rainbow_on ? deskpod::RgbMode::kRainbowTest : deskpod::RgbMode::kBreatheIdle);
    Serial.printf("[RGB] Rainbow test = %s\n", g_rainbow_on ? "ON" : "OFF");
  } else if (std::strncmp(line, "bl ", 3) == 0) {
    const int pct = constrain(std::atoi(line + 3), 0, 100);
    g_ui.backlight_pct = static_cast<uint8_t>(pct);
    g_disp.setBacklight(g_ui.backlight_pct);
    g_disp.render(g_ui);
    Serial.printf("[LCD] Backlight = %u%%\n", g_ui.backlight_pct);
  } else if (std::strncmp(line, "rgb ", 4) == 0) {
    int r = 0, g = 0, b = 0;
    if (std::sscanf(line + 4, "%d %d %d", &r, &g, &b) == 3) {
      g_rainbow_on = false;
      g_rgb.setSolid(static_cast<uint8_t>(constrain(r, 0, 255)),
                     static_cast<uint8_t>(constrain(g, 0, 255)),
                     static_cast<uint8_t>(constrain(b, 0, 255)));
      Serial.printf("[RGB] Solid (%d, %d, %d)\n", r, g, b);
    }
  } else if (std::strncmp(line, "ext ", 4) == 0) {
    const bool on = (std::atoi(line + 4) != 0);
    g_power.setExtPower(on);
    if (on) {
      g_sht.begin(100000);
      g_rgb.begin(48);
      g_disp.begin();
      g_disp.setBacklight(g_ui.backlight_pct);
    }
    Serial.printf("[PWR] 3V3_EXT + VSYS_LED = %s\n", on ? "ON" : "OFF");
  } else if (std::strncmp(line, "page ", 5) == 0) {
    const int p = constrain(std::atoi(line + 5), 0, 2);
    g_ui.page = static_cast<deskpod::UiPage>(p);
    g_disp.render(g_ui);
    Serial.printf("[UI] Page = %d\n", p);
  } else if (std::strncmp(line, "sleep ", 6) == 0) {
    const uint32_t sec = static_cast<uint32_t>(std::max(1, std::atoi(line + 6)));
    Serial.printf("[PWR] Entering deep sleep for %lu s (or press K1 to wake)...\n", static_cast<unsigned long>(sec));
    Serial.flush();
    g_rgb.clear();
    g_power.enterDeepSleep(sec);
  } else {
    Serial.printf("[CLI] Unknown command: '%s' (type 'help')\n", line);
  }
}

void poll_serial() {
  while (Serial.available() > 0) {
    const char c = static_cast<char>(Serial.read());
    if (c == '\n') {
      g_serial_buf[g_serial_len] = '\0';
      handle_serial_line(g_serial_buf);
      g_serial_len = 0;
    } else if (c != '\r') {
      if (g_serial_len + 1 < sizeof(g_serial_buf)) {
        g_serial_buf[g_serial_len++] = c;
      }
    }
  }
}

}  // namespace

void setup() {
  // 1. Boot-safe power rail sequencing (keeps 3V3_EXT OFF & backlight dark first!)
  g_power.begin();

  // 2. Native ESP32-S3 USB-C CDC Serial Console (GPIO19/20)
  Serial.begin(115200);
  const uint32_t t0 = millis();
  while (!Serial && (millis() - t0) < 1200) {
    delay(10);
  }

  g_ui.psram_ok = psramFound();
  g_ui.psram_kb = g_ui.psram_ok ? (ESP.getPsramSize() / 1024U) : 0U;
  g_ui.flash_mb = ESP.getFlashChipSize() / (1024U * 1024U);

  Serial.printf("\n[BOOT] DeskPod %s (%s) starting...\n", DESKPOD_HW_REV, DESKPOD_MCU);

  // 3. Soft-start 3V3_EXT + VSYS_LED rails (waits 25 ms for Q2 RC ramp)
  g_power.setExtPower(true);

  // 4. Bring up peripherals in clean order
  g_input.begin();
  g_sht.begin(100000);
  g_rgb.begin(48);
  g_rgb.setMode(deskpod::RgbMode::kBreatheIdle);

  g_disp.begin();
  g_ui.backlight_pct = 75;
  g_disp.setBacklight(g_ui.backlight_pct);

  // 5. Initial Bring-up self-test & first screen frame
  run_selftest();
  print_help();
  g_disp.render(g_ui);
}

void loop() {
  const uint32_t now = millis();
  poll_serial();

  const deskpod::InputEvents ev = g_input.poll(now);
  g_ui.inputs = g_input.counters();
  bool dirty = false;

  // K1 / K3 cycle pages; K2 executes page action; EC11 adjusts backlight (or clicks to toggle RGB test)
  if (ev.k1_clicked) {
    const uint8_t cur = static_cast<uint8_t>(g_ui.page);
    g_ui.page = static_cast<deskpod::UiPage>((cur + 2U) % 3U);
    Serial.printf("[INPUT] K1 -> Page %u\n", static_cast<unsigned>(g_ui.page));
    dirty = true;
  }
  if (ev.k3_clicked) {
    const uint8_t cur = static_cast<uint8_t>(g_ui.page);
    g_ui.page = static_cast<deskpod::UiPage>((cur + 1U) % 3U);
    Serial.printf("[INPUT] K3 -> Page %u\n", static_cast<unsigned>(g_ui.page));
    dirty = true;
  }
  if (ev.k2_clicked) {
    if (g_ui.page == deskpod::UiPage::kBringupSelfTest) {
      g_rainbow_on = !g_rainbow_on;
      g_rgb.setMode(g_rainbow_on ? deskpod::RgbMode::kRainbowTest : deskpod::RgbMode::kBreatheIdle);
      Serial.printf("[INPUT] K2 -> RGB Rainbow %s\n", g_rainbow_on ? "ON" : "OFF");
    } else {
      run_selftest();
    }
    dirty = true;
  }
  if (ev.enc_clicked) {
    Serial.println(F("[INPUT] EC11_SW clicked"));
    if (g_ui.backlight_pct > 0) {
      g_ui.backlight_pct = 0;
    } else {
      g_ui.backlight_pct = 75;
    }
    g_disp.setBacklight(g_ui.backlight_pct);
    dirty = true;
  }
  if (ev.enc_delta != 0) {
    const int next_bl = constrain(static_cast<int>(g_ui.backlight_pct) + static_cast<int>(ev.enc_delta) * 5, 5, 100);
    g_ui.backlight_pct = static_cast<uint8_t>(next_bl);
    g_disp.setBacklight(g_ui.backlight_pct);
    Serial.printf("[INPUT] EC11 delta=%ld -> BL=%u%%\n", static_cast<long>(ev.enc_delta), g_ui.backlight_pct);
    dirty = true;
  }

  // Periodic 1 Hz telemetry & SHT40 sampling
  if (now - g_last_sensor_ms >= 1000) {
    g_last_sensor_ms = now;
    g_ui.power = g_power.readTelemetry();
    if (g_power.isExtPowerOn()) {
      g_sht.read(g_ui.sht);
    }
    dirty = true;
  }

  // Refresh IPS sprite at up to ~15 Hz when state changes
  if (dirty && (now - g_last_ui_ms >= 66)) {
    g_last_ui_ms = now;
    g_disp.render(g_ui);
  }

  g_rgb.tick(now);
  delay(2);
}
