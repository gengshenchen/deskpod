#include "deskpod_usb.h"

#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "tinyusb.h"
#include "tusb_cdc_acm.h"
#include "class/hid/hid_device.h"

#define REPORT_ID_KEYBOARD  1
#define REPORT_ID_CONSUMER  2
#define REPORT_ID_MOUSE     3

#define TUSB_DESC_TOTAL_LEN (TUD_CONFIG_DESC_LEN + TUD_CDC_DESC_LEN + TUD_HID_DESC_LEN)

static const uint8_t s_hid_report_desc[] = {
    TUD_HID_REPORT_DESC_KEYBOARD(HID_REPORT_ID(REPORT_ID_KEYBOARD)),
    TUD_HID_REPORT_DESC_CONSUMER(HID_REPORT_ID(REPORT_ID_CONSUMER)),
    TUD_HID_REPORT_DESC_MOUSE(HID_REPORT_ID(REPORT_ID_MOUSE)),
};

enum {
    ITF_NUM_CDC = 0,
    ITF_NUM_CDC_DATA,
    ITF_NUM_HID,
    ITF_NUM_TOTAL
};

static const uint8_t s_cfg_desc[] = {
    TUD_CONFIG_DESCRIPTOR(1, ITF_NUM_TOTAL, 0, TUSB_DESC_TOTAL_LEN, TUSB_DESC_CONFIG_ATT_REMOTE_WAKEUP, 250),
    TUD_CDC_DESCRIPTOR(ITF_NUM_CDC, 4, 0x81, 8, 0x02, 0x82, 64),
    TUD_HID_DESCRIPTOR(ITF_NUM_HID, 5, HID_ITF_PROTOCOL_NONE, sizeof(s_hid_report_desc), 0x83, 16, 10),
};

static const char *s_str_desc[] = {
    (const char[]){0x09, 0x04}, // English
    "DeskPod Hardware",
    "DeskPod V0.1 Console",
    "DESKPOD-S3-V01",
    "DeskPod CDC Serial",
    "DeskPod HID Deck",
};

// TinyUSB HID callbacks required by esp_tinyusb
uint8_t const *tud_hid_descriptor_report_cb(uint8_t instance) {
    (void)instance;
    return s_hid_report_desc;
}

uint16_t tud_hid_get_report_cb(uint8_t instance, uint8_t report_id, hid_report_type_t report_type,
                               uint8_t *buffer, uint16_t reqlen) {
    (void)instance; (void)report_id; (void)report_type; (void)buffer; (void)reqlen;
    return 0;
}

void tud_hid_set_report_cb(uint8_t instance, uint8_t report_id, hid_report_type_t report_type,
                           uint8_t const *buffer, uint16_t bufsize) {
    (void)instance; (void)report_id; (void)report_type; (void)buffer; (void)bufsize;
}

static char s_cdc_line[384];
static int s_cdc_len = 0;
static volatile bool s_cdc_ready_line = false;
static char s_cdc_done[384];

static void cdc_rx_callback(int itf, cdcacm_event_t *event) {
    (void)event;
    uint8_t rx[64];
    size_t rx_len = 0;
    if (tinyusb_cdcacm_read((tinyusb_cdcacm_itf_t)itf, rx, sizeof(rx), &rx_len) != ESP_OK) {
        return;
    }
    for (size_t i = 0; i < rx_len; ++i) {
        char c = (char)rx[i];
        if (c == '\n') {
            if (!s_cdc_ready_line && s_cdc_len > 0) {
                s_cdc_line[s_cdc_len] = '\0';
                memcpy(s_cdc_done, s_cdc_line, (size_t)s_cdc_len + 1);
                s_cdc_ready_line = true;
            }
            s_cdc_len = 0;
        } else if (c != '\r' && s_cdc_len + 1 < (int)sizeof(s_cdc_line)) {
            s_cdc_line[s_cdc_len++] = c;
        }
    }
}

int deskpod_usb_init(void) {
    const tinyusb_config_t tusb_cfg = {
        .device_descriptor = NULL,
        .string_descriptor = s_str_desc,
        .string_descriptor_count = sizeof(s_str_desc) / sizeof(s_str_desc[0]),
        .external_phy = false,
        .configuration_descriptor = s_cfg_desc,
    };
    esp_err_t err = tinyusb_driver_install(&tusb_cfg);
    if (err != ESP_OK) {
        return (int)err;
    }
    const tinyusb_config_cdcacm_t acm_cfg = {
        .usb_dev = TINYUSB_USBDEV_0,
        .cdc_port = TINYUSB_CDC_ACM_0,
        .rx_unread_buf_sz = 256,
        .callback_rx = &cdc_rx_callback,
        .callback_rx_wanted_char = NULL,
        .callback_line_state_changed = NULL,
        .callback_line_coding_changed = NULL,
    };
    err = tusb_cdc_acm_init(&acm_cfg);
    return (int)err;
}

bool deskpod_usb_hid_ready(void) {
    return tud_mounted() && tud_hid_ready();
}

bool deskpod_usb_hid_key_tap(uint8_t modifier, uint8_t keycode) {
    if (!deskpod_usb_hid_ready()) return false;
    uint8_t keys[6] = { keycode, 0, 0, 0, 0, 0 };
    tud_hid_keyboard_report(REPORT_ID_KEYBOARD, modifier, keys);
    vTaskDelay(pdMS_TO_TICKS(18));
    tud_hid_keyboard_report(REPORT_ID_KEYBOARD, 0, NULL);
    return true;
}

bool deskpod_usb_hid_consumer_tap(uint16_t usage_code) {
    if (!deskpod_usb_hid_ready()) return false;
    uint16_t code = usage_code;
    tud_hid_report(REPORT_ID_CONSUMER, &code, sizeof(code));
    vTaskDelay(pdMS_TO_TICKS(18));
    uint16_t zero = 0;
    tud_hid_report(REPORT_ID_CONSUMER, &zero, sizeof(zero));
    return true;
}

bool deskpod_usb_hid_wheel(int8_t wheel_delta, bool with_ctrl) {
    if (!deskpod_usb_hid_ready()) return false;
    if (with_ctrl) {
        uint8_t empty[6] = {0};
        tud_hid_keyboard_report(REPORT_ID_KEYBOARD, KEYBOARD_MODIFIER_LEFTCTRL, empty);
        vTaskDelay(pdMS_TO_TICKS(8));
    }
    tud_hid_mouse_report(REPORT_ID_MOUSE, 0, 0, 0, wheel_delta, 0);
    if (with_ctrl) {
        vTaskDelay(pdMS_TO_TICKS(12));
        tud_hid_keyboard_report(REPORT_ID_KEYBOARD, 0, NULL);
    }
    return true;
}

int deskpod_usb_cdc_poll_line(char *out_buf, int max_len) {
    if (!s_cdc_ready_line || max_len <= 1) return 0;
    int len = (int)strlen(s_cdc_done);
    if (len >= max_len) len = max_len - 1;
    memcpy(out_buf, s_cdc_done, (size_t)len);
    out_buf[len] = '\0';
    s_cdc_ready_line = false;
    return len;
}

void deskpod_usb_cdc_write(const char *data, int len) {
    if (!tud_mounted() || len <= 0) return;
    tinyusb_cdcacm_write_queue(TINYUSB_CDC_ACM_0, (const uint8_t *)data, (size_t)len);
    tinyusb_cdcacm_write_flush(TINYUSB_CDC_ACM_0, pdMS_TO_TICKS(20));
}
