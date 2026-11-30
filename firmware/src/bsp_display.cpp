#include "bsp_display.h"

#include <Arduino.h>
#include <LovyanGFX.hpp>
#include <cstdio>

#include "deskpod_pins.h"

namespace deskpod {

// Hardware-exact LovyanGFX driver bound 100% to firmware/include/deskpod_pins.h
// Panel: 1.69" 240x280 IPS ST7789V2 (landscape 280x240, Y offset 20, IPS color invert ON)
class LGFX_DeskPod : public lgfx::LGFX_Device {
  lgfx::Panel_ST7789 panel_;
  lgfx::Bus_SPI bus_;
  lgfx::Light_PWM light_;

 public:
  LGFX_DeskPod() {
    {
      auto cfg = bus_.config();
      cfg.spi_host = SPI2_HOST;
      cfg.spi_mode = 0;
      cfg.freq_write = 40000000;
      cfg.freq_read = 16000000;
      cfg.spi_3wire = false;
      cfg.use_lock = true;
      cfg.dma_channel = SPI_DMA_CH_AUTO;
      cfg.pin_sclk = PIN_SPI_SCK;
      cfg.pin_mosi = PIN_SPI_MOSI;
      cfg.pin_miso = PIN_SPI_MISO;
      cfg.pin_dc = PIN_LCD_DC;
      bus_.config(cfg);
      panel_.setBus(&bus_);
    }
    {
      auto cfg = panel_.config();
      cfg.pin_cs = PIN_LCD_CS;
      cfg.pin_rst = PIN_LCD_RST;
      cfg.pin_busy = -1;
      cfg.panel_width = 240;
      cfg.panel_height = 280;
      cfg.offset_x = 0;
      cfg.offset_y = 20;
      cfg.offset_rotation = 0;
      cfg.dummy_read_pixel = 8;
      cfg.dummy_read_bits = 1;
      cfg.readable = false;
      cfg.invert = true;
      cfg.rgb_order = false;
      cfg.dlen_16bit = false;
      cfg.bus_shared = true;  // Shared SPI2 bus with rear 16-Pin Backpack slot!
      panel_.config(cfg);
    }
    {
      auto cfg = light_.config();
      cfg.pin_bl = PIN_LCD_BL;
      cfg.invert = false;
      cfg.freq = 44100;
      cfg.pwm_channel = 0;
      light_.config(cfg);
      panel_.setLight(&light_);
    }
    setPanel(&panel_);
  }
};

static LGFX_DeskPod s_tft;
static LGFX_Sprite s_canvas(&s_tft);

// Clean dark industrial palette (Teenage Engineering accent orange + slate charcoal)
static constexpr uint32_t kColBg = 0x0F172A;
static constexpr uint32_t kColCard = 0x1E293B;
static constexpr uint32_t kColBorder = 0x334155;
static constexpr uint32_t kColText = 0xF8FAFC;
static constexpr uint32_t kColMuted = 0x94A3B8;
static constexpr uint32_t kColAccent = 0xF97316;
static constexpr uint32_t kColCyan = 0x38BDF8;
static constexpr uint32_t kColGreen = 0x22C55E;
static constexpr uint32_t kColRed = 0xEF4444;

bool DisplayBsp::begin() {
  if (!s_tft.init()) return false;
  s_tft.setRotation(1);  // Landscape 280 x 240 matching DeskPod horizontal display window
  s_tft.setBrightness(0);
  s_tft.fillScreen(kColBg);

  // Allocate full 280x240 16-bit double-buffer sprite in 8MB Octal PSRAM (fallback to SRAM)
  s_canvas.setColorDepth(16);
  s_canvas.setPsram(true);
  if (!s_canvas.createSprite(280, 240)) {
    s_canvas.setPsram(false);
    s_canvas.createSprite(280, 240);
  }
  ready_ = true;
  return true;
}

void DisplayBsp::setBacklight(uint8_t pct) {
  if (pct > 100) pct = 100;
  bl_pct_ = pct;
  if (ready_) {
    s_tft.setBrightness(static_cast<uint8_t>((static_cast<uint16_t>(pct) * 255U) / 100U));
  }
}

static void draw_header(const UiSnapshot& snap, const char* page_tag) {
  s_canvas.fillRoundRect(8, 6, 264, 28, 6, kColCard);
  s_canvas.setTextDatum(TL_DATUM);
  s_canvas.setTextSize(1);
  s_canvas.setTextColor(kColAccent, kColCard);
  s_canvas.drawString("DESKPOD", 16, 14, &fonts::Font2);

  s_canvas.setTextColor(kColMuted, kColCard);
  s_canvas.drawString(page_tag, 90, 16, &fonts::Font0);

  // Battery / USB badge on top-right
  char pbuf[24];
  if (snap.power.usb_present) {
    std::snprintf(pbuf, sizeof(pbuf), "USB %.2fV", snap.power.vsys_mv / 1000.0f);
    s_canvas.setTextColor(kColCyan, kColCard);
  } else {
    std::snprintf(pbuf, sizeof(pbuf), "BAT %u%%", snap.power.soc_pct);
    s_canvas.setTextColor(snap.power.soc_pct > 20 ? kColGreen : kColRed, kColCard);
  }
  s_canvas.setTextDatum(TR_DATUM);
  s_canvas.drawString(pbuf, 264, 16, &fonts::Font0);
  s_canvas.setTextDatum(TL_DATUM);
}

static void draw_footer(uint8_t bl_pct) {
  s_canvas.fillRoundRect(8, 212, 264, 22, 5, kColCard);
  s_canvas.setTextColor(kColMuted, kColCard);
  s_canvas.setTextSize(1);
  char fbuf[48];
  std::snprintf(fbuf, sizeof(fbuf), "K1:PREV  K2:ACT  K3:NEXT  BL:%u%%", bl_pct);
  s_canvas.drawString(fbuf, 16, 219, &fonts::Font0);
}

void DisplayBsp::render(const UiSnapshot& snap) {
  if (!ready_) return;
  s_canvas.fillSprite(kColBg);

  if (snap.page == UiPage::kAiConsole) {
    draw_header(snap, "AI CONSOLE");

    // Main Host AI / Agent Status Card
    s_canvas.fillRoundRect(8, 42, 264, 114, 8, kColCard);
    s_canvas.drawRoundRect(8, 42, 264, 114, 8, kColBorder);

    s_canvas.setTextColor(kColCyan, kColCard);
    s_canvas.drawString(snap.host.title, 18, 52, &fonts::Font2);

    s_canvas.setTextColor(kColText, kColCard);
    s_canvas.drawString(snap.host.msg, 18, 80, &fonts::Font2);

    if (snap.host.progress >= 0 && snap.host.progress <= 100) {
      s_canvas.drawRoundRect(18, 120, 200, 16, 4, kColBorder);
      const int fill_w = (196 * snap.host.progress) / 100;
      if (fill_w > 0) {
        s_canvas.fillRoundRect(20, 122, fill_w, 12, 3, kColAccent);
      }
      char pct_s[10];
      std::snprintf(pct_s, sizeof(pct_s), "%d%%", snap.host.progress);
      s_canvas.setTextColor(kColText, kColCard);
      s_canvas.drawString(pct_s, 226, 121, &fonts::Font2);
    } else {
      s_canvas.setTextColor(kColMuted, kColCard);
      s_canvas.drawString("Send JSON over USB-C serial to update", 18, 124, &fonts::Font0);
    }

    // Bottom split pills: SHT40 live reading + Knob counter
    s_canvas.fillRoundRect(8, 164, 164, 40, 6, kColCard);
    if (snap.sht.valid) {
      char env_s[32];
      std::snprintf(env_s, sizeof(env_s), "%.1fC  %.0f%%RH", snap.sht.temp_c, snap.sht.rh_pct);
      s_canvas.setTextColor(kColGreen, kColCard);
      s_canvas.drawString(env_s, 18, 176, &fonts::Font2);
    } else {
      s_canvas.setTextColor(kColRed, kColCard);
      s_canvas.drawString("SHT40 0x45 N/A", 18, 176, &fonts::Font2);
    }

    s_canvas.fillRoundRect(180, 164, 92, 40, 6, kColCard);
    char kn_s[20];
    std::snprintf(kn_s, sizeof(kn_s), "ENC %ld", static_cast<long>(snap.inputs.enc_position));
    s_canvas.setTextColor(kColAccent, kColCard);
    s_canvas.drawString(kn_s, 190, 176, &fonts::Font2);

  } else if (snap.page == UiPage::kTelemetry) {
    draw_header(snap, "TELEMETRY");

    // Left: Big SHT40 Environment Card
    s_canvas.fillRoundRect(8, 42, 132, 92, 8, kColCard);
    s_canvas.setTextColor(kColMuted, kColCard);
    s_canvas.drawString("SHT40 (0x45)", 16, 50, &fonts::Font0);
    if (snap.sht.valid) {
      char t_s[16], h_s[16];
      std::snprintf(t_s, sizeof(t_s), "%.2f C", snap.sht.temp_c);
      std::snprintf(h_s, sizeof(h_s), "%.1f %%RH", snap.sht.rh_pct);
      s_canvas.setTextColor(kColText, kColCard);
      s_canvas.drawString(t_s, 16, 70, &fonts::Font4);
      s_canvas.setTextColor(kColCyan, kColCard);
      s_canvas.drawString(h_s, 16, 108, &fonts::Font2);
    } else {
      s_canvas.setTextColor(kColRed, kColCard);
      s_canvas.drawString("NO ACK", 16, 78, &fonts::Font4);
    }

    // Right: Power Path & Battery Card
    s_canvas.fillRoundRect(148, 42, 124, 92, 8, kColCard);
    s_canvas.setTextColor(kColMuted, kColCard);
    s_canvas.drawString("POWER RAIL", 156, 50, &fonts::Font0);
    char v_s[20], s_s[20];
    std::snprintf(v_s, sizeof(v_s), "%.2fV", snap.power.vsys_mv / 1000.0f);
    std::snprintf(s_s, sizeof(s_s), "%s %u%%", snap.power.usb_present ? "USB" : "BAT", snap.power.soc_pct);
    s_canvas.setTextColor(kColGreen, kColCard);
    s_canvas.drawString(v_s, 156, 70, &fonts::Font4);
    s_canvas.setTextColor(kColText, kColCard);
    s_canvas.drawString(s_s, 156, 108, &fonts::Font2);

    // Bottom: System & I2C Bus Scan Card
    s_canvas.fillRoundRect(8, 142, 264, 62, 8, kColCard);
    char sys_s[56];
    std::snprintf(sys_s, sizeof(sys_s), "Flash:%luMB  PSRAM:%s (%luKB)",
                  static_cast<unsigned long>(snap.flash_mb),
                  snap.psram_ok ? "OK" : "NO",
                  static_cast<unsigned long>(snap.psram_kb));
    s_canvas.setTextColor(kColText, kColCard);
    s_canvas.drawString(sys_s, 16, 150, &fonts::Font0);

    char i2c_s[64] = "I2C Bus:";
    size_t pos = 8;
    for (size_t i = 0; i < snap.i2c_count && i < 8 && pos + 6 < sizeof(i2c_s); ++i) {
      pos += static_cast<size_t>(std::snprintf(i2c_s + pos, sizeof(i2c_s) - pos, " 0x%02X", snap.i2c_addrs[i]));
    }
    if (snap.i2c_count == 0) std::snprintf(i2c_s, sizeof(i2c_s), "I2C Bus: (none)");
    s_canvas.setTextColor(kColCyan, kColCard);
    s_canvas.drawString(i2c_s, 16, 174, &fonts::Font2);

  } else {
    draw_header(snap, "BRING-UP TEST");

    s_canvas.fillRoundRect(8, 42, 264, 162, 8, kColCard);
    auto row = [&](int y, const char* label, bool ok, const char* detail) {
      s_canvas.setTextColor(kColMuted, kColCard);
      s_canvas.drawString(label, 18, y, &fonts::Font2);
      s_canvas.setTextColor(ok ? kColGreen : kColRed, kColCard);
      s_canvas.drawString(detail, 130, y, &fonts::Font2);
    };

    char buf[32];
    row(50, "PSRAM 8MB", snap.psram_ok, snap.psram_ok ? "PASS" : "FAIL");
    row(74, "3V3_EXT", snap.power.ext_pwr_on, snap.power.ext_pwr_on ? "ON" : "OFF");
    std::snprintf(buf, sizeof(buf), snap.sht.valid ? "PASS %.1fC" : "NO ACK", snap.sht.temp_c);
    row(98, "SHT40 0x45", snap.sht.valid, buf);

    std::snprintf(buf, sizeof(buf), "1:%lu 2:%lu 3:%lu",
                  static_cast<unsigned long>(snap.inputs.k1_count),
                  static_cast<unsigned long>(snap.inputs.k2_count),
                  static_cast<unsigned long>(snap.inputs.k3_count));
    row(122, "MX KEYS", (snap.inputs.k1_count + snap.inputs.k2_count + snap.inputs.k3_count) > 0, buf);

    std::snprintf(buf, sizeof(buf), "POS:%ld SW:%lu",
                  static_cast<long>(snap.inputs.enc_position),
                  static_cast<unsigned long>(snap.inputs.enc_btn_count));
    row(146, "EC11 KNOB", snap.inputs.enc_position != 0 || snap.inputs.enc_btn_count > 0, buf);

    s_canvas.setTextColor(kColAccent, kColCard);
    s_canvas.drawString("K2: Toggle RGB Rainbow Sweep", 18, 178, &fonts::Font2);
  }

  draw_footer(snap.backlight_pct);
  s_canvas.pushSprite(0, 0);
}

void DisplayBsp::fillTestColor(uint32_t rgb888, const char* label) {
  if (!ready_) return;
  s_canvas.fillSprite(rgb888);
  // Crisp 2px contrasting border along exact 280x240 perimeter to verify offset_y=20 alignment
  const uint32_t border = (rgb888 == 0xFFFFFF) ? 0x000000 : 0xFFFFFF;
  s_canvas.drawRect(0, 0, 280, 240, border);
  s_canvas.drawRect(1, 1, 278, 238, border);
  if (label) {
    s_canvas.fillRoundRect(54, 96, 172, 48, 8, 0x0F172A);
    s_canvas.drawRoundRect(54, 96, 172, 48, 8, 0xF8FAFC);
    s_canvas.setTextDatum(MC_DATUM);
    s_canvas.setTextColor(0xF8FAFC, 0x0F172A);
    s_canvas.drawString(label, 140, 120, &fonts::Font2);
    s_canvas.setTextDatum(TL_DATUM);
  }
  s_canvas.pushSprite(0, 0);
}

void DisplayBsp::renderHwTestStep(uint8_t step_num, uint8_t total_steps, const char* title,
                                  const char* line1, const char* line2, const char* hint, int8_t status) {
  if (!ready_) return;
  s_canvas.fillSprite(kColBg);

  // Top progress header
  s_canvas.fillRoundRect(8, 8, 264, 34, 6, kColCard);
  char hbuf[32];
  std::snprintf(hbuf, sizeof(hbuf), "HWTEST  %u / %u", step_num, total_steps);
  s_canvas.setTextColor(kColAccent, kColCard);
  s_canvas.drawString(hbuf, 16, 17, &fonts::Font2);

  const char* st_txt = (status > 0) ? "PASS" : ((status < 0) ? "FAIL" : "TESTING");
  const uint32_t st_col = (status > 0) ? kColGreen : ((status < 0) ? kColRed : kColCyan);
  s_canvas.setTextDatum(TR_DATUM);
  s_canvas.setTextColor(st_col, kColCard);
  s_canvas.drawString(st_txt, 264, 17, &fonts::Font2);
  s_canvas.setTextDatum(TL_DATUM);

  // Main step card
  s_canvas.fillRoundRect(8, 50, 264, 134, 8, kColCard);
  s_canvas.drawRoundRect(8, 50, 264, 134, 8, st_col);

  s_canvas.setTextColor(kColText, kColCard);
  s_canvas.drawString(title ? title : "", 16, 62, &fonts::Font2);

  s_canvas.setTextColor(kColCyan, kColCard);
  s_canvas.drawString(line1 ? line1 : "", 16, 98, &fonts::Font2);

  s_canvas.setTextColor(kColMuted, kColCard);
  s_canvas.drawString(line2 ? line2 : "", 16, 128, &fonts::Font2);

  // Bottom operator prompt bar
  s_canvas.fillRoundRect(8, 194, 264, 38, 6, kColCard);
  s_canvas.setTextColor(kColAccent, kColCard);
  s_canvas.drawString(hint ? hint : "Check USB-C Serial Console", 16, 205, &fonts::Font2);

  s_canvas.pushSprite(0, 0);
}

void DisplayBsp::renderHwTestSummary(const char* const* names, const int8_t* results, size_t count) {
  if (!ready_) return;
  s_canvas.fillSprite(kColBg);

  size_t passed = 0, failed = 0;
  for (size_t i = 0; i < count; ++i) {
    if (results[i] > 0) ++passed;
    else if (results[i] < 0) ++failed;
  }

  s_canvas.fillRoundRect(8, 6, 264, 28, 6, kColCard);
  char hdr[40];
  std::snprintf(hdr, sizeof(hdr), "HWTEST DONE: %u PASS / %u FAIL",
                static_cast<unsigned>(passed), static_cast<unsigned>(failed));
  s_canvas.setTextColor(failed == 0 ? kColGreen : kColRed, kColCard);
  s_canvas.drawString(hdr, 16, 12, &fonts::Font2);

  // Compact 2-column checklist for all 11 hardware subsystems
  s_canvas.fillRoundRect(8, 40, 264, 194, 8, kColCard);
  for (size_t i = 0; i < count && i < 12; ++i) {
    const int col = (i < 6) ? 0 : 1;
    const int row = static_cast<int>(i % 6);
    const int x = (col == 0) ? 16 : 146;
    const int y = 50 + row * 30;
    const uint32_t c = (results[i] > 0) ? kColGreen : ((results[i] < 0) ? kColRed : kColMuted);
    const char* tag = (results[i] > 0) ? "OK" : ((results[i] < 0) ? "NG" : "--");
    char item[24];
    std::snprintf(item, sizeof(item), "%s %s", tag, names[i]);
    s_canvas.setTextColor(c, kColCard);
    s_canvas.drawString(item, x, y, &fonts::Font2);
  }
  s_canvas.pushSprite(0, 0);
}

}  // namespace deskpod
