// AUTO-GENERATED FILE — DO NOT EDIT MANUALLY!
// Source of truth: spec/pins.yaml (regenerate via `make sync-pins`)
#pragma once

#define DESKPOD_HW_REV "v0.1"
#define DESKPOD_MCU    "ESP32-S3-WROOM-1-N16R8"

// --- GPIO Pin Definitions ---
#define PIN_BTN_BOOT         0   // BTN_BOOT: Strapping 引脚：按住上电进入 USB 烧录模式
#define PIN_BAT_ADC          1   // VSYS_ADC: ADC1_CH0（与 Wi-Fi 无冲突）；V_SYS_SW（物理开关后）经 100k/100k 分压 + 100nF 滤波，关机 0uA 漏电
#define PIN_USB_DET_N        2   // USB_DET_N: 经 2N7002 开漏反相隔离：LOW=已插 USB-C，HIGH=纯电池供电（关机 0V 防倒灌）
#define PIN_I2S_DIN          3   // I2S_DIN: 背面扩展槽 I2S 麦克风数据输入（3V3_EXT 上电前断电，避免影响上电）
#define PIN_KEY_1            4   // KEY1: 正面机械键 #1（左），低电平有效
#define PIN_KEY_2            5   // KEY2: 正面机械键 #2（中），低电平有效
#define PIN_KEY_3            6   // KEY3: 正面机械键 #3（右），低电平有效
#define PIN_ENC_SW           7   // ENC_SW: EC11 旋钮按压微动，低电平有效
#define PIN_I2C_SDA          8   // I2C_SDA: 共享 I2C SDA（4.7kΩ 上拉到 3V3_EXT）
#define PIN_I2C_SCL          9   // I2C_SCL: 共享 I2C SCL（4.7kΩ 上拉到 3V3_EXT）
#define PIN_LCD_CS           10  // LCD_CS: 1.69 IPS ST7789 片选，低有效
#define PIN_SPI_MOSI         11  // SPI_MOSI: 共享 SPI MOSI（IPS 屏 + 扩展槽）
#define PIN_SPI_SCK          12  // SPI_SCK: 共享 SPI SCK（IPS 屏 + 扩展槽）
#define PIN_SPI_MISO         13  // SPI_MISO: 共享 SPI MISO（扩展槽回读）
#define PIN_LCD_DC           14  // LCD_DC: ST7789 数据/命令切换
#define PIN_LCD_RST          15  // LCD_RST: ST7789 硬件复位，低有效
#define PIN_LCD_BL           16  // LCD_BL: ST7789 背光 PWM 调光（10kΩ 下拉，启动默认暗屏防闪白）
#define PIN_EXP_UART_TX      17  // EXP_UART_TX: 背面扩展槽 UART1 TX
#define PIN_EXP_UART_RX      18  // EXP_UART_RX: 背面扩展槽 UART1 RX
#define PIN_USB_DM           19  // USB_DM: ESP32-S3 原生 USB D-（经 USBLC6 ESD 防护）
#define PIN_USB_DP           20  // USB_DP: ESP32-S3 原生 USB D+（经 USBLC6 ESD 防护）
#define PIN_EXT_PWR_EN_N     21  // EXT_PWR_EN_N: 3V3_EXT 负载开关控制：输出 LOW 开启外设电源，HIGH/浮空关断
#define PIN_RGB_DATA         38  // RGB_DATA: 3 颗 WS2812C-2020 级联数据线（供电接 VSYS_LED，随 3V3_EXT 自动联动开关）
#define PIN_EXP_SPI_CS       39  // EXP_SPI_CS: 背面扩展槽 SPI 片选（10kΩ 上拉到 3V3_EXT）
#define PIN_I2S_BCLK         40  // I2S_BCLK: 背面扩展槽 I2S 位时钟
#define PIN_I2S_WS           41  // I2S_WS: 背面扩展槽 I2S 声道时钟 (LRCK)
#define PIN_I2S_DOUT         42  // I2S_DOUT: 背面扩展槽 I2S 音频输出（接 MAX98357A）
#define PIN_ENC_A            47  // ENC_A: EC11 旋转编码器 A 相（10k 上拉 + 10k/100nF 硬件 RC 消抖，τ=1.0ms）
#define PIN_ENC_B            48  // ENC_B: EC11 旋转编码器 B 相（10k 上拉 + 10k/100nF 硬件 RC 消抖，τ=1.0ms）

// --- I2C Device Addresses ---
#define I2C_ADDR_SHT40_BD1B_R2        0x45  // 注意 -BD1B 变体 I2C 地址为 0x45（-AD1B 为 0x44）
#define I2C_ADDR_BACKPACK_ID_EEPROM   0x50  // 预留给未来扩展背夹的 AT24C02 自动识别 EEPROM

// --- Compile-Time Safety Guardrails (ESP32-S3-WROOM-1-N16R8) ---
#ifdef __cplusplus
#define DESKPOD_STATIC_ASSERT static_assert
#else
#define DESKPOD_STATIC_ASSERT _Static_assert
#endif
DESKPOD_STATIC_ASSERT(PIN_BAT_ADC != 35, "PIN_BAT_ADC conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_BTN_BOOT != 35, "PIN_BTN_BOOT conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_ENC_A != 35, "PIN_ENC_A conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_ENC_B != 35, "PIN_ENC_B conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_ENC_SW != 35, "PIN_ENC_SW conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_EXP_SPI_CS != 35, "PIN_EXP_SPI_CS conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_EXP_UART_RX != 35, "PIN_EXP_UART_RX conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_EXP_UART_TX != 35, "PIN_EXP_UART_TX conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_EXT_PWR_EN_N != 35, "PIN_EXT_PWR_EN_N conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_I2C_SCL != 35, "PIN_I2C_SCL conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_I2C_SDA != 35, "PIN_I2C_SDA conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_I2S_BCLK != 35, "PIN_I2S_BCLK conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_I2S_DIN != 35, "PIN_I2S_DIN conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_I2S_DOUT != 35, "PIN_I2S_DOUT conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_I2S_WS != 35, "PIN_I2S_WS conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_KEY_1 != 35, "PIN_KEY_1 conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_KEY_2 != 35, "PIN_KEY_2 conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_KEY_3 != 35, "PIN_KEY_3 conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_LCD_BL != 35, "PIN_LCD_BL conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_LCD_CS != 35, "PIN_LCD_CS conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_LCD_DC != 35, "PIN_LCD_DC conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_LCD_RST != 35, "PIN_LCD_RST conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_RGB_DATA != 35, "PIN_RGB_DATA conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_SPI_MISO != 35, "PIN_SPI_MISO conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_SPI_MOSI != 35, "PIN_SPI_MOSI conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_SPI_SCK != 35, "PIN_SPI_SCK conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_USB_DET_N != 35, "PIN_USB_DET_N conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_USB_DM != 35, "PIN_USB_DM conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_USB_DP != 35, "PIN_USB_DP conflicts with reserved GPIO35");
DESKPOD_STATIC_ASSERT(PIN_BAT_ADC != 36, "PIN_BAT_ADC conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_BTN_BOOT != 36, "PIN_BTN_BOOT conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_ENC_A != 36, "PIN_ENC_A conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_ENC_B != 36, "PIN_ENC_B conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_ENC_SW != 36, "PIN_ENC_SW conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_EXP_SPI_CS != 36, "PIN_EXP_SPI_CS conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_EXP_UART_RX != 36, "PIN_EXP_UART_RX conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_EXP_UART_TX != 36, "PIN_EXP_UART_TX conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_EXT_PWR_EN_N != 36, "PIN_EXT_PWR_EN_N conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_I2C_SCL != 36, "PIN_I2C_SCL conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_I2C_SDA != 36, "PIN_I2C_SDA conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_I2S_BCLK != 36, "PIN_I2S_BCLK conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_I2S_DIN != 36, "PIN_I2S_DIN conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_I2S_DOUT != 36, "PIN_I2S_DOUT conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_I2S_WS != 36, "PIN_I2S_WS conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_KEY_1 != 36, "PIN_KEY_1 conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_KEY_2 != 36, "PIN_KEY_2 conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_KEY_3 != 36, "PIN_KEY_3 conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_LCD_BL != 36, "PIN_LCD_BL conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_LCD_CS != 36, "PIN_LCD_CS conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_LCD_DC != 36, "PIN_LCD_DC conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_LCD_RST != 36, "PIN_LCD_RST conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_RGB_DATA != 36, "PIN_RGB_DATA conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_SPI_MISO != 36, "PIN_SPI_MISO conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_SPI_MOSI != 36, "PIN_SPI_MOSI conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_SPI_SCK != 36, "PIN_SPI_SCK conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_USB_DET_N != 36, "PIN_USB_DET_N conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_USB_DM != 36, "PIN_USB_DM conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_USB_DP != 36, "PIN_USB_DP conflicts with reserved GPIO36");
DESKPOD_STATIC_ASSERT(PIN_BAT_ADC != 37, "PIN_BAT_ADC conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_BTN_BOOT != 37, "PIN_BTN_BOOT conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_ENC_A != 37, "PIN_ENC_A conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_ENC_B != 37, "PIN_ENC_B conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_ENC_SW != 37, "PIN_ENC_SW conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_EXP_SPI_CS != 37, "PIN_EXP_SPI_CS conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_EXP_UART_RX != 37, "PIN_EXP_UART_RX conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_EXP_UART_TX != 37, "PIN_EXP_UART_TX conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_EXT_PWR_EN_N != 37, "PIN_EXT_PWR_EN_N conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_I2C_SCL != 37, "PIN_I2C_SCL conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_I2C_SDA != 37, "PIN_I2C_SDA conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_I2S_BCLK != 37, "PIN_I2S_BCLK conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_I2S_DIN != 37, "PIN_I2S_DIN conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_I2S_DOUT != 37, "PIN_I2S_DOUT conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_I2S_WS != 37, "PIN_I2S_WS conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_KEY_1 != 37, "PIN_KEY_1 conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_KEY_2 != 37, "PIN_KEY_2 conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_KEY_3 != 37, "PIN_KEY_3 conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_LCD_BL != 37, "PIN_LCD_BL conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_LCD_CS != 37, "PIN_LCD_CS conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_LCD_DC != 37, "PIN_LCD_DC conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_LCD_RST != 37, "PIN_LCD_RST conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_RGB_DATA != 37, "PIN_RGB_DATA conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_SPI_MISO != 37, "PIN_SPI_MISO conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_SPI_MOSI != 37, "PIN_SPI_MOSI conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_SPI_SCK != 37, "PIN_SPI_SCK conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_USB_DET_N != 37, "PIN_USB_DET_N conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_USB_DM != 37, "PIN_USB_DM conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_USB_DP != 37, "PIN_USB_DP conflicts with reserved GPIO37");
DESKPOD_STATIC_ASSERT(PIN_BAT_ADC != 45, "PIN_BAT_ADC conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_BTN_BOOT != 45, "PIN_BTN_BOOT conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_ENC_A != 45, "PIN_ENC_A conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_ENC_B != 45, "PIN_ENC_B conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_ENC_SW != 45, "PIN_ENC_SW conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_EXP_SPI_CS != 45, "PIN_EXP_SPI_CS conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_EXP_UART_RX != 45, "PIN_EXP_UART_RX conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_EXP_UART_TX != 45, "PIN_EXP_UART_TX conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_EXT_PWR_EN_N != 45, "PIN_EXT_PWR_EN_N conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_I2C_SCL != 45, "PIN_I2C_SCL conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_I2C_SDA != 45, "PIN_I2C_SDA conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_I2S_BCLK != 45, "PIN_I2S_BCLK conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_I2S_DIN != 45, "PIN_I2S_DIN conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_I2S_DOUT != 45, "PIN_I2S_DOUT conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_I2S_WS != 45, "PIN_I2S_WS conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_KEY_1 != 45, "PIN_KEY_1 conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_KEY_2 != 45, "PIN_KEY_2 conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_KEY_3 != 45, "PIN_KEY_3 conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_LCD_BL != 45, "PIN_LCD_BL conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_LCD_CS != 45, "PIN_LCD_CS conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_LCD_DC != 45, "PIN_LCD_DC conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_LCD_RST != 45, "PIN_LCD_RST conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_RGB_DATA != 45, "PIN_RGB_DATA conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_SPI_MISO != 45, "PIN_SPI_MISO conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_SPI_MOSI != 45, "PIN_SPI_MOSI conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_SPI_SCK != 45, "PIN_SPI_SCK conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_USB_DET_N != 45, "PIN_USB_DET_N conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_USB_DM != 45, "PIN_USB_DM conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_USB_DP != 45, "PIN_USB_DP conflicts with reserved GPIO45");
DESKPOD_STATIC_ASSERT(PIN_BAT_ADC != 46, "PIN_BAT_ADC conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_BTN_BOOT != 46, "PIN_BTN_BOOT conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_ENC_A != 46, "PIN_ENC_A conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_ENC_B != 46, "PIN_ENC_B conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_ENC_SW != 46, "PIN_ENC_SW conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_EXP_SPI_CS != 46, "PIN_EXP_SPI_CS conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_EXP_UART_RX != 46, "PIN_EXP_UART_RX conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_EXP_UART_TX != 46, "PIN_EXP_UART_TX conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_EXT_PWR_EN_N != 46, "PIN_EXT_PWR_EN_N conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_I2C_SCL != 46, "PIN_I2C_SCL conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_I2C_SDA != 46, "PIN_I2C_SDA conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_I2S_BCLK != 46, "PIN_I2S_BCLK conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_I2S_DIN != 46, "PIN_I2S_DIN conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_I2S_DOUT != 46, "PIN_I2S_DOUT conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_I2S_WS != 46, "PIN_I2S_WS conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_KEY_1 != 46, "PIN_KEY_1 conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_KEY_2 != 46, "PIN_KEY_2 conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_KEY_3 != 46, "PIN_KEY_3 conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_LCD_BL != 46, "PIN_LCD_BL conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_LCD_CS != 46, "PIN_LCD_CS conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_LCD_DC != 46, "PIN_LCD_DC conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_LCD_RST != 46, "PIN_LCD_RST conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_RGB_DATA != 46, "PIN_RGB_DATA conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_SPI_MISO != 46, "PIN_SPI_MISO conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_SPI_MOSI != 46, "PIN_SPI_MOSI conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_SPI_SCK != 46, "PIN_SPI_SCK conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_USB_DET_N != 46, "PIN_USB_DET_N conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_USB_DM != 46, "PIN_USB_DM conflicts with reserved GPIO46");
DESKPOD_STATIC_ASSERT(PIN_USB_DP != 46, "PIN_USB_DP conflicts with reserved GPIO46");
