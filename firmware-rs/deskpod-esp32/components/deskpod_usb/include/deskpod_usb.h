#pragma once
#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

// Initialize TinyUSB Composite Device: USB CDC-ACM Serial + USB HID (Keyboard + Consumer + Mouse).
int deskpod_usb_init(void);

// Returns true when enumerated and ready to accept HID reports.
bool deskpod_usb_hid_ready(void);

// Tap a single keyboard shortcut (modifier bitmask + HID usage keycode).
bool deskpod_usb_hid_key_tap(uint8_t modifier, uint8_t keycode);

// Tap a USB HID Consumer Control usage code (e.g. Volume Up 0x00E9, Play/Pause 0x00CD).
bool deskpod_usb_hid_consumer_tap(uint16_t usage_code);

// Send a mouse wheel scroll tick (positive=up, negative=down); optionally hold Left Ctrl for Zoom.
bool deskpod_usb_hid_wheel(int8_t wheel_delta, bool with_ctrl);

// Non-blocking read of a single newline-terminated command line from USB CDC-ACM (returns length or 0).
int deskpod_usb_cdc_poll_line(char *out_buf, int max_len);

// Write a short UTF-8 string back to USB CDC-ACM.
void deskpod_usb_cdc_write(const char *data, int len);

#ifdef __cplusplus
}
#endif
