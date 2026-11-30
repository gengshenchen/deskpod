// DeskPod V0.1 — Standalone 11-Step Factory Hardware Bring-up Qualification Firmware
// Build & Flash: `make fw-hwtest-flash && make fw-monitor`
//
// Walks interactively through EVERY single hardware block on the 4-layer PCB one by one
// over native USB-C Serial (115200 baud) AND mirrors live progress on the 1.69" IPS display
// (works cleanly over Serial even before the IPS display is plugged in!).
#include <Arduino.h>
#include <WiFi.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "bsp_display.h"
#include "bsp_input.h"
#include "bsp_power.h"
#include "bsp_rgb.h"
#include "bsp_sht40.h"
#include "deskpod_core.h"
#include "deskpod_pins.h"

namespace {

constexpr uint8_t kTotalTests = 11;

// Verdict values: 0 = SKIP/UNTESTED, +1 = PASS, -1 = FAIL
int8_t g_verdicts[kTotalTests] = {};
const char* const kShortNames[kTotalTests] = {
    "MCU/RAM",
    "PWR/USB",
    "3V3_EXT",
    "SHT40",
    "RGB_LED",
    "IPS_LCD",
    "MX_KEYS",
    "EC11",
    "EXP_16P",
    "WIFI_RF",
    "SLEEP",
};

deskpod::PowerBsp g_power;
deskpod::Sht40Bsp g_sht;
deskpod::RgbBsp g_rgb;
deskpod::InputBsp g_input;
deskpod::DisplayBsp g_disp;
bool g_disp_ready = false;

char read_serial_choice(const char* prompt, uint32_t timeout_ms = 0) {
  Serial.print(prompt);
  Serial.flush();
  // Drain stale newlines
  delay(20);
  while (Serial.available()) {
    const int peeked = Serial.peek();
    if (peeked == '\r' || peeked == '\n') Serial.read();
    else break;
  }
  const uint32_t start = millis();
  while (true) {
    if (Serial.available() > 0) {
      const char c = static_cast<char>(Serial.read());
      if (c == '\r' || c == '\n') continue;
      // Flush rest of line
      delay(20);
      while (Serial.available()) Serial.read();
      Serial.println(c);
      return c;
    }
    if (timeout_ms > 0 && (millis() - start) >= timeout_ms) {
      Serial.println(F("(timeout)"));
      return '\0';
    }
    delay(10);
  }
}

bool ask_yes_no(const char* question) {
  while (true) {
    char c = read_serial_choice(question);
    if (c == 'y' || c == 'Y') return true;
    if (c == 'n' || c == 'N') return false;
    if (c == 's' || c == 'S') return false;
    Serial.println(F("  Please enter 'y' (PASS) or 'n' (FAIL)."));
  }
}

void show_step(uint8_t idx, const char* title, const char* l1, const char* l2, const char* hint, int8_t st = 0) {
  if (g_disp_ready) {
    g_disp.renderHwTestStep(idx + 1, kTotalTests, title, l1, l2, hint, st);
  }
}

// ============================================================================
// TEST 01: MCU, 16MB Quad Flash & 8MB Octal PSRAM (Real Read/Write Pattern!)
// ============================================================================
int8_t test_01_mcu_memory() {
  Serial.println(F("\n[TEST 01/11] MCU, 16MB Flash & 8MB Octal PSRAM Memory Test"));
  const uint32_t flash_mb = ESP.getFlashChipSize() / (1024U * 1024U);
  const bool has_psram = psramFound();
  const uint32_t psram_kb = has_psram ? (ESP.getPsramSize() / 1024U) : 0U;

  bool mem_ok = false;
  if (has_psram) {
    // Allocate 512 KB in Octal PSRAM and verify walking XOR pattern (proves GPIO35/36/37 healthy)
    constexpr size_t kWords = 128 * 1024;  // 512 KB
    uint32_t* buf = static_cast<uint32_t*>(ps_malloc(kWords * sizeof(uint32_t)));
    if (buf) {
      for (size_t i = 0; i < kWords; ++i) buf[i] = static_cast<uint32_t>(i * 0x9E3779B1U ^ 0xA5A55A5AU);
      mem_ok = true;
      for (size_t i = 0; i < kWords; ++i) {
        if (buf[i] != static_cast<uint32_t>(i * 0x9E3779B1U ^ 0xA5A55A5AU)) {
          mem_ok = false;
          break;
        }
      }
      free(buf);
    }
  }

  const bool pass = (flash_mb >= 16U) && has_psram && (psram_kb >= 7000U) && mem_ok;
  Serial.printf("  Chip: %s rev %d | Flash: %lu MB | PSRAM: %lu KB | 512KB R/W: %s\n",
                ESP.getChipModel(), ESP.getChipRevision(),
                static_cast<unsigned long>(flash_mb),
                static_cast<unsigned long>(psram_kb),
                mem_ok ? "OK" : "FAIL");
  Serial.printf("  => VERDICT: %s\n", pass ? "PASS" : "FAIL");
  return pass ? 1 : -1;
}

// ============================================================================
// TEST 02: Power Path, V_SYS_SW ADC1 Divider (GPIO1) & Isolated USB_DET_N (GPIO2)
// ============================================================================
int8_t test_02_power_and_usb() {
  Serial.println(F("\n[TEST 02/11] Power Path (D1/Q1), ADC1 V_SYS_SW (GPIO1) & USB_DET_N (GPIO2)"));
  const deskpod::PowerTelemetry t = g_power.readTelemetry();
  Serial.printf("  ADC1_CH0 (GPIO%d): %lu mV -> V_SYS_SW: %lu mV (100k/100k x2)\n",
                PIN_BAT_ADC, static_cast<unsigned long>(t.adc_mv), static_cast<unsigned long>(t.vsys_mv));
  Serial.printf("  USB_DET_N (GPIO%d): %s (USB=%s) | Est. Battery SoC: %u%%\n",
                PIN_USB_DET_N, t.usb_present ? "LOW" : "HIGH",
                t.usb_present ? "PLUGGED" : "BATTERY", t.soc_pct);
  const bool v_ok = (t.vsys_mv >= 3200U && t.vsys_mv <= 5250U);
  const bool usb_ok = t.usb_present;  // Since we are running on USB-C serial, USB must read PLUGGED!
  const bool pass = v_ok && usb_ok;
  Serial.printf("  => VERDICT: %s (Expect V_SYS 4400-4850mV on USB & USB_DET_N=LOW)\n",
                pass ? "PASS" : "FAIL");
  return pass ? 1 : -1;
}

// ============================================================================
// TEST 03: Switchable 3V3_EXT & VSYS_LED Load Switch (GPIO21 / Q2 / Q4 / Q5)
// ============================================================================
int8_t test_03_ext_power_rail() {
  Serial.println(F("\n[TEST 03/11] Switchable 3V3_EXT & VSYS_LED Rail (GPIO21 Soft-Start)"));
  Serial.println(F("  Step A: Turning 3V3_EXT OFF (GPIO21 = HIGH)..."));
  g_power.setExtPower(false);
  delay(80);
  Serial.println(F("  (Optional multimeter check: C21 / J6.Pin2 should measure ~0.00V now)"));

  Serial.println(F("  Step B: Turning 3V3_EXT ON (GPIO21 = LOW, 25ms soft-start)..."));
  g_power.setExtPower(true);

  // Initialize peripherals powered by 3V3_EXT / VSYS_LED
  const bool sht_ack = g_sht.begin(100000);
  g_rgb.begin(48);
  g_disp_ready = g_disp.begin();
  if (g_disp_ready) g_disp.setBacklight(75);

  uint8_t addrs[16] = {};
  const size_t n = g_sht.scanBus(addrs, 16);
  Serial.printf("  After 3V3_EXT ON: I2C bus sees %u device(s), SHT40(0x45) ACK=%s, Display init=%s\n",
                static_cast<unsigned>(n), sht_ack ? "YES" : "NO", g_disp_ready ? "OK" : "ERR");

  char l1[40], l2[40];
  std::snprintf(l1, sizeof(l1), "I2C devices: %u (0x45:%s)", static_cast<unsigned>(n), sht_ack ? "OK" : "NO");
  std::snprintf(l2, sizeof(l2), "Measure C21/J6.2 = 3.33V");
  const bool pass = sht_ack;
  show_step(2, "03. 3V3_EXT Load Switch", l1, l2, pass ? "3V3_EXT Rail PASS" : "Check Q2 / GPIO21", pass ? 1 : -1);
  Serial.printf("  => VERDICT: %s\n", pass ? "PASS" : "FAIL");
  return pass ? 1 : -1;
}

// ============================================================================
// TEST 04: SHT40-BD1B-R2 (0x45) CRC-8 + Live Airflow & I2C Bus Scan
// ============================================================================
int8_t test_04_sht40_and_i2c() {
  Serial.println(F("\n[TEST 04/11] SHT40-BD1B-R2 (I2C 0x45) & Shared Qwiic/Backpack I2C Bus"));
  show_step(3, "04. SHT40 (0x45) & I2C", "Scanning I2C 0x08..0x77", "Reading CRC-8 samples...", "Check Serial Console", 0);

  uint8_t addrs[16] = {};
  const size_t n = g_sht.scanBus(addrs, 16);
  Serial.printf("  I2C0 Bus Scan (SDA=GPIO%d, SCL=GPIO%d): %u device(s):", PIN_I2C_SDA, PIN_I2C_SCL, static_cast<unsigned>(n));
  for (size_t i = 0; i < n; ++i) Serial.printf(" 0x%02X", addrs[i]);
  Serial.println();

  uint32_t serial_num = 0;
  const bool sn_ok = g_sht.readSerial(serial_num);
  deskpod::Sht40Reading r{};
  int good = 0;
  for (int i = 0; i < 3; ++i) {
    if (g_sht.read(r)) {
      ++good;
      Serial.printf("  Sample %d/3: T = %.2f C, RH = %.1f%% (CRC-8 OK)\n", i + 1, r.temp_c, r.rh_pct);
    } else {
      Serial.printf("  Sample %d/3: READ/CRC FAILED!\n", i + 1);
    }
    delay(120);
  }
  const bool plausible = (r.temp_c > 5.0f && r.temp_c < 55.0f && r.rh_pct >= 5.0f && r.rh_pct <= 98.0f);
  const bool pass = (good == 3) && sn_ok && plausible;

  char l1[40], l2[40];
  std::snprintf(l1, sizeof(l1), "T=%.2fC  RH=%.1f%%", r.temp_c, r.rh_pct);
  std::snprintf(l2, sizeof(l2), "SN=0x%08lX (%d/3 OK)", static_cast<unsigned long>(serial_num), good);
  show_step(3, "04. SHT40 (0x45) & I2C", l1, l2, pass ? "CRC-8 & Range PASS" : "Check U5 / R6 / R7", pass ? 1 : -1);
  Serial.printf("  SHT40 Factory SN: 0x%08lX | Plausible: %s => VERDICT: %s\n",
                static_cast<unsigned long>(serial_num), plausible ? "YES" : "NO", pass ? "PASS" : "FAIL");
  return pass ? 1 : -1;
}

// ============================================================================
// TEST 05: 3x WS2812C-2020 RGB Status Bar (GPIO38 on VSYS_LED)
// ============================================================================
int8_t test_05_rgb_leds() {
  Serial.println(F("\n[TEST 05/11] 3x WS2812C-2020 RGB LED Bar (GPIO38 / VSYS_LED)"));
  show_step(4, "05. WS2812C RGB Bar", "LED1=RED  LED2=GRN", "LED3=BLU  then WHITE", "Confirm in Serial (y/n)", 0);

  Serial.println(F("  Lighting LED1=RED, LED2=GREEN, LED3=BLUE (daisy-chain verification)..."));
  g_rgb.clear();
  g_rgb.setPixel(0, 255, 0, 0);
  delay(450);
  g_rgb.setPixel(1, 0, 255, 0);
  delay(450);
  g_rgb.setPixel(2, 0, 0, 255);
  delay(600);
  Serial.println(F("  Lighting ALL 3 LEDs = WHITE (low brightness)..."));
  g_rgb.setSolid(180, 180, 180);
  delay(500);
  g_rgb.setPixel(0, 255, 0, 0);
  g_rgb.setPixel(1, 0, 255, 0);
  g_rgb.setPixel(2, 0, 0, 255);

  const bool pass = ask_yes_no("  Did all 3 RGB LEDs light R / G / B cleanly? (y/n): ");
  g_rgb.clear();
  show_step(4, "05. WS2812C RGB Bar", pass ? "All 3 pixels verified" : "Check LED1-3 / Q4", "",
            pass ? "RGB PASS" : "RGB FAIL", pass ? 1 : -1);
  Serial.printf("  => VERDICT: %s\n", pass ? "PASS" : "FAIL");
  return pass ? 1 : -1;
}

// ============================================================================
// TEST 06: 1.69" IPS ST7789 Display + Alignment Border + PWM Backlight Ramp
// ============================================================================
int8_t test_06_ips_display() {
  Serial.println(F("\n[TEST 06/11] 1.69\" IPS ST7789 Display & Backlight PWM (GPIO10-16)"));
  if (!g_disp_ready) {
    Serial.println(F("  Display driver did not initialize -> FAIL"));
    return -1;
  }
  Serial.println(F("  Cycling full-screen RED -> GREEN -> BLUE -> WHITE with 2px edge border..."));
  g_disp.fillTestColor(0xEF4444, "RED + EDGE BOX");
  delay(650);
  g_disp.fillTestColor(0x22C55E, "GREEN + EDGE BOX");
  delay(650);
  g_disp.fillTestColor(0x3B82F6, "BLUE + EDGE BOX");
  delay(650);
  g_disp.fillTestColor(0xFFFFFF, "WHITE + EDGE BOX");
  delay(650);

  Serial.println(F("  Testing PWM Backlight fade (10% -> 100% -> 75%)..."));
  show_step(5, "06. 1.69\" IPS & PWM", "Backlight ramping", "10% -> 100% -> 75%", "Confirm in Serial (y/n)", 0);
  for (int pct = 10; pct <= 100; pct += 15) {
    g_disp.setBacklight(static_cast<uint8_t>(pct));
    delay(120);
  }
  g_disp.setBacklight(75);

  const bool pass = ask_yes_no("  Were R/G/B/W colors, white border & backlight fade crisp? (y/n): ");
  show_step(5, "06. 1.69\" IPS & PWM", pass ? "Colors + PWM verified" : "Check J5 / offset_y", "",
            pass ? "DISPLAY PASS" : "DISPLAY FAIL", pass ? 1 : -1);
  Serial.printf("  => VERDICT: %s\n", pass ? "PASS" : "FAIL");
  return pass ? 1 : -1;
}

// ============================================================================
// TEST 07: 3x Kailh MX Mechanical Switches (K1=GPIO4, K2=GPIO5, K3=GPIO6)
// ============================================================================
int8_t test_07_mx_keys() {
  Serial.println(F("\n[TEST 07/11] 3x Mechanical Keys (K1=GPIO4, K2=GPIO5, K3=GPIO6)"));
  // First verify no switch is stuck LOW
  const deskpod::InputCounters c0 = g_input.counters();
  if (c0.k1_down || c0.k2_down || c0.k3_down) {
    Serial.println(F("  WARNING: A key reads LOW while idle (check solder bridge / short)!"));
  }

  bool k_ok[3] = {false, false, false};
  Serial.println(F("  Press K1, K2, and K3 once each within 20s (or send 's' in serial to skip)..."));
  const uint32_t start = millis();
  while (!(k_ok[0] && k_ok[1] && k_ok[2]) && (millis() - start) < 20000U) {
    const deskpod::InputEvents ev = g_input.poll(millis());
    if (ev.k1_clicked && !k_ok[0]) { k_ok[0] = true; Serial.println(F("    [OK] K1 (GPIO4) detected!")); }
    if (ev.k2_clicked && !k_ok[1]) { k_ok[1] = true; Serial.println(F("    [OK] K2 (GPIO5) detected!")); }
    if (ev.k3_clicked && !k_ok[2]) { k_ok[2] = true; Serial.println(F("    [OK] K3 (GPIO6) detected!")); }

    char l1[40], l2[40];
    std::snprintf(l1, sizeof(l1), "K1:%s  K2:%s  K3:%s",
                  k_ok[0] ? "OK" : "..", k_ok[1] ? "OK" : "..", k_ok[2] ? "OK" : "..");
    std::snprintf(l2, sizeof(l2), "Timeout: %lus", static_cast<unsigned long>((20000U - (millis() - start)) / 1000U));
    show_step(6, "07. 3x MX Keys", l1, l2, "Press K1, K2, K3 now!", 0);

    if (Serial.available()) {
      const char ch = static_cast<char>(Serial.read());
      if (ch == 's' || ch == 'S') {
        Serial.println(F("  Skipped by operator."));
        return 0;
      }
    }
    delay(40);
  }
  const bool pass = k_ok[0] && k_ok[1] && k_ok[2];
  show_step(6, "07. 3x MX Keys", pass ? "K1 + K2 + K3 OK!" : "Incomplete key press", "",
            pass ? "KEYS PASS" : "KEYS FAIL", pass ? 1 : -1);
  Serial.printf("  => VERDICT: %s (K1=%d, K2=%d, K3=%d)\n", pass ? "PASS" : "FAIL", k_ok[0], k_ok[1], k_ok[2]);
  return pass ? 1 : -1;
}

// ============================================================================
// TEST 08: EC11 Metal Rotary Encoder (CW +3, CCW -3, Push Switch)
// ============================================================================
int8_t test_08_ec11_encoder() {
  Serial.println(F("\n[TEST 08/11] EC11 Rotary Encoder (A=GPIO47, B=GPIO48, SW=GPIO7)"));
  Serial.println(F("  Turn CW (+3 clicks), turn CCW (-3 clicks), and press knob click within 25s ('s' to skip)..."));

  int32_t cw_clicks = 0, ccw_clicks = 0;
  bool clicked = false;
  const uint32_t start = millis();
  while (!(cw_clicks >= 3 && ccw_clicks >= 3 && clicked) && (millis() - start) < 25000U) {
    const deskpod::InputEvents ev = g_input.poll(millis());
    if (ev.enc_delta > 0) {
      cw_clicks += ev.enc_delta;
      Serial.printf("    [ENC] CW +%ld (total CW=%ld)\n", static_cast<long>(ev.enc_delta), static_cast<long>(cw_clicks));
    } else if (ev.enc_delta < 0) {
      ccw_clicks += (-ev.enc_delta);
      Serial.printf("    [ENC] CCW %ld (total CCW=%ld)\n", static_cast<long>(ev.enc_delta), static_cast<long>(ccw_clicks));
    }
    if (ev.enc_clicked && !clicked) {
      clicked = true;
      Serial.println(F("    [ENC] Switch CLICK detected!"));
    }

    char l1[40], l2[40];
    std::snprintf(l1, sizeof(l1), "CW:%ld/3  CCW:%ld/3", static_cast<long>(cw_clicks), static_cast<long>(ccw_clicks));
    std::snprintf(l2, sizeof(l2), "PUSH SW: %s", clicked ? "OK" : "waiting...");
    show_step(7, "08. EC11 Knob", l1, l2, "Turn CW/CCW & Press!", 0);

    if (Serial.available()) {
      const char ch = static_cast<char>(Serial.read());
      if (ch == 's' || ch == 'S') {
        Serial.println(F("  Skipped by operator."));
        return 0;
      }
    }
    delay(40);
  }
  const bool pass = (cw_clicks >= 3 && ccw_clicks >= 3 && clicked);
  show_step(7, "08. EC11 Knob", pass ? "CW + CCW + SW OK!" : "Incomplete encoder test", "",
            pass ? "EC11 PASS" : "EC11 FAIL", pass ? 1 : -1);
  Serial.printf("  => VERDICT: %s\n", pass ? "PASS" : "FAIL");
  return pass ? 1 : -1;
}

// ============================================================================
// TEST 09: Rear 16-Pin Backpack Bus Pin Health & Optional UART1 Loopback
// ============================================================================
int8_t test_09_backpack_bus() {
  Serial.println(F("\n[TEST 09/11] Rear 16-Pin Backpack Bus (J6) Pin-Short Health Check"));
  // Verify idle pull-up / pull-down switching on unassigned J6 pins (detects shorts to GND or 3V3!)
  const uint8_t test_pins[] = {
      PIN_EXP_UART_TX, PIN_EXP_UART_RX, PIN_SPI_MISO,
      PIN_I2S_BCLK, PIN_I2S_WS, PIN_I2S_DOUT, PIN_I2S_DIN,
  };
  int bad_pins = 0;
  for (uint8_t p : test_pins) {
    pinMode(p, INPUT_PULLUP);
    delayMicroseconds(200);
    const int hi = digitalRead(p);
    pinMode(p, INPUT_PULLDOWN);
    delayMicroseconds(200);
    const int lo = digitalRead(p);
    pinMode(p, INPUT);
    if (hi != HIGH || lo != LOW) {
      Serial.printf("  [FAIL] J6 GPIO%u stuck! (pullup=%d, pulldown=%d)\n", p, hi, lo);
      ++bad_pins;
    }
  }
  // Verify EXP_SPI_CS (GPIO39) has external 10k pull-up R26 to 3V3_EXT!
  pinMode(PIN_EXP_SPI_CS, INPUT);
  delayMicroseconds(200);
  const bool cs_pu_ok = (digitalRead(PIN_EXP_SPI_CS) == HIGH);
  pinMode(PIN_EXP_SPI_CS, OUTPUT);
  digitalWrite(PIN_EXP_SPI_CS, HIGH);

  Serial.printf("  J6 7-pin stuck-short scan: %d fault(s) | R26 EXP_SPI_CS pull-up: %s\n",
                bad_pins, cs_pu_ok ? "HIGH (OK)" : "LOW (FAIL)");

  // Optional live UART1 loopback test if operator places a jumper across J6 Pin 7 (TX) <-> Pin 8 (RX)
  Serial1.begin(115200, SERIAL_8N1, PIN_EXP_UART_RX, PIN_EXP_UART_TX);
  delay(10);
  while (Serial1.available()) Serial1.read();
  Serial1.write("DP_OK");
  Serial1.flush();
  delay(20);
  char rx[8] = {};
  size_t rlen = 0;
  while (Serial1.available() && rlen + 1 < sizeof(rx)) rx[rlen++] = static_cast<char>(Serial1.read());
  Serial1.end();
  const bool loopback_ok = (std::strcmp(rx, "DP_OK") == 0);
  Serial.printf("  Optional UART1 Loopback (J6 Pin7-8 jumper): %s\n",
                loopback_ok ? "CONNECTED & PASSED!" : "Not jumpered (normal without loopback wire)");

  const bool pass = (bad_pins == 0) && cs_pu_ok;
  char l1[40], l2[40];
  std::snprintf(l1, sizeof(l1), "Pin Shorts: %d | CS PU:%s", bad_pins, cs_pu_ok ? "OK" : "NG");
  std::snprintf(l2, sizeof(l2), "UART Loop: %s", loopback_ok ? "PASS" : "No Jumper");
  show_step(8, "09. Backpack 16P", l1, l2, pass ? "BUS PASS" : "Check J6 / R26", pass ? 1 : -1);
  Serial.printf("  => VERDICT: %s\n", pass ? "PASS" : "FAIL");
  return pass ? 1 : -1;
}

// ============================================================================
// TEST 10: Wi-Fi 2.4 GHz RF Antenna & Keepout Validation
// ============================================================================
int8_t test_10_wifi_rf() {
  Serial.println(F("\n[TEST 10/11] Wi-Fi 2.4 GHz RF Antenna & 4-Layer Keepout Scan"));
  show_step(9, "10. Wi-Fi 2.4GHz RF", "Scanning 2.4 GHz APs...", "Testing PCB Antenna", "Please wait ~3s", 0);

  WiFi.mode(WIFI_STA);
  WiFi.disconnect(true);
  delay(100);
  const int n = WiFi.scanNetworks(false, false);
  int best_rssi = -120;
  String best_ssid = "(none)";
  for (int i = 0; i < n; ++i) {
    if (WiFi.RSSI(i) > best_rssi) {
      best_rssi = WiFi.RSSI(i);
      best_ssid = WiFi.SSID(i);
    }
  }
  WiFi.scanDelete();
  WiFi.mode(WIFI_OFF);

  const bool pass = (n > 0) && (best_rssi > -85);
  Serial.printf("  Found %d AP(s) | Strongest: '%s' (%d dBm)\n", n, best_ssid.c_str(), best_rssi);
  char l1[40], l2[40];
  std::snprintf(l1, sizeof(l1), "APs Found: %d", n);
  std::snprintf(l2, sizeof(l2), "Peak RSSI: %d dBm", best_rssi);
  show_step(9, "10. Wi-Fi 2.4GHz RF", l1, l2, pass ? "RF ANTENNA PASS" : "Weak RF / No APs", pass ? 1 : -1);
  Serial.printf("  => VERDICT: %s\n", pass ? "PASS" : "FAIL");
  return pass ? 1 : -1;
}

// ============================================================================
// TEST 11: Back-Feed-Safe Deep Sleep & Wake Check (Optional)
// ============================================================================
int8_t test_11_deep_sleep() {
  Serial.println(F("\n[TEST 11/11] Low-Power Deep Sleep Rail-Cutoff Test (Optional)"));
  show_step(10, "11. Deep Sleep Test", "Cuts 3V3_EXT & sleeps 5s", "USB serial will reconnect", "Enter y=Test, s=Skip", 0);
  const char c = read_serial_choice("  Run 5-second Deep Sleep test? (y=run / s=skip): ");
  if (c == 'y' || c == 'Y') {
    Serial.println(F("  Entering 5s Deep Sleep now (or press K1 to wake early)..."));
    Serial.flush();
    g_rgb.clear();
    g_power.enterDeepSleep(5);
  }
  Serial.println(F("  Skipped (you can re-run anytime by pressing '11' or 'r')."));
  return 0;
}

void print_summary_table() {
  Serial.println(F("\n================ DESKPOD V0.1 HWTEST SUMMARY ================"));
  int pass = 0, fail = 0, skip = 0;
  for (size_t i = 0; i < kTotalTests; ++i) {
    const char* s = (g_verdicts[i] > 0) ? "PASS" : ((g_verdicts[i] < 0) ? "FAIL" : "SKIP");
    if (g_verdicts[i] > 0) ++pass;
    else if (g_verdicts[i] < 0) ++fail;
    else ++skip;
    Serial.printf("  [%02u] %-10s : %s\n", static_cast<unsigned>(i + 1), kShortNames[i], s);
  }
  Serial.printf("  TOTAL: %d PASS | %d FAIL | %d SKIP\n", pass, fail, skip);
  Serial.println(F("  Send 'r' to re-run all tests, or '1'..'9'/'a'/'b' for single test."));
  Serial.println(F("=============================================================\n"));
  if (g_disp_ready) {
    g_disp.renderHwTestSummary(kShortNames, g_verdicts, kTotalTests);
  }
}

void run_all_tests() {
  std::memset(g_verdicts, 0, sizeof(g_verdicts));
  g_verdicts[0] = test_01_mcu_memory();
  g_verdicts[1] = test_02_power_and_usb();
  g_verdicts[2] = test_03_ext_power_rail();
  g_verdicts[3] = test_04_sht40_and_i2c();
  g_verdicts[4] = test_05_rgb_leds();
  g_verdicts[5] = test_06_ips_display();
  g_verdicts[6] = test_07_mx_keys();
  g_verdicts[7] = test_08_ec11_encoder();
  g_verdicts[8] = test_09_backpack_bus();
  g_verdicts[9] = test_10_wifi_rf();
  g_verdicts[10] = test_11_deep_sleep();
  print_summary_table();
}

}  // namespace

void setup() {
  g_power.begin();
  g_input.begin();

  Serial.begin(115200);
  const uint32_t t0 = millis();
  while (!Serial && (millis() - t0) < 3000U) {
    delay(10);
  }

  Serial.println(F("\n*************************************************************"));
  Serial.printf("  DeskPod %s — 11-Step Hardware Qualification Firmware\n", DESKPOD_HW_REV);
  Serial.printf("  Target MCU: %s\n", DESKPOD_MCU);
  const esp_sleep_wakeup_cause_t wake = esp_sleep_get_wakeup_cause();
  if (wake == ESP_SLEEP_WAKEUP_TIMER || wake == ESP_SLEEP_WAKEUP_EXT0) {
    Serial.printf("  [WAKE PASS] Woke cleanly from Deep Sleep (cause=%d)!\n", static_cast<int>(wake));
  }
  Serial.println(F("*************************************************************"));

  run_all_tests();
}

void loop() {
  if (Serial.available() > 0) {
    const char c = static_cast<char>(Serial.read());
    if (c == '\r' || c == '\n') return;
    switch (c) {
      case 'r': case 'R': run_all_tests(); break;
      case '1': g_verdicts[0] = test_01_mcu_memory(); print_summary_table(); break;
      case '2': g_verdicts[1] = test_02_power_and_usb(); print_summary_table(); break;
      case '3': g_verdicts[2] = test_03_ext_power_rail(); print_summary_table(); break;
      case '4': g_verdicts[3] = test_04_sht40_and_i2c(); print_summary_table(); break;
      case '5': g_verdicts[4] = test_05_rgb_leds(); print_summary_table(); break;
      case '6': g_verdicts[5] = test_06_ips_display(); print_summary_table(); break;
      case '7': g_verdicts[6] = test_07_mx_keys(); print_summary_table(); break;
      case '8': g_verdicts[7] = test_08_ec11_encoder(); print_summary_table(); break;
      case '9': g_verdicts[8] = test_09_backpack_bus(); print_summary_table(); break;
      case 'a': case 'A': g_verdicts[9] = test_10_wifi_rf(); print_summary_table(); break;
      case 'b': case 'B': g_verdicts[10] = test_11_deep_sleep(); print_summary_table(); break;
      default: break;
    }
  }
  delay(20);
}
