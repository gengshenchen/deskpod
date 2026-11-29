#!/usr/bin/env python3
"""DeskPod V0.1 Host Companion CLI (Linux / macOS).

Streams live AI Agent / build / system status JSON frames over DeskPod's native
ESP32-S3 USB-C CDC serial port (typically /dev/ttyACM0), or runs hardware bring-up
commands interactively.

Examples:
  python3 scripts/deskpod_bridge.py status --title "Claude / AGY" --msg "Building Stage 6..." --progress 80 --rgb "#f97316"
  python3 scripts/deskpod_bridge.py selftest
  python3 scripts/deskpod_bridge.py telemetry
"""
from __future__ import annotations

import argparse
import glob
import json
import sys
import time

try:
    import serial
except ImportError:
    print("Error: pyserial not installed. Run: uv pip install pyserial", file=sys.stderr)
    sys.exit(1)


def auto_detect_port() -> str:
    candidates = sorted(glob.glob("/dev/ttyACM*") + glob.glob("/dev/cu.usbmodem*"))
    if not candidates:
        raise RuntimeError("No USB-C CDC serial port (/dev/ttyACM* or /dev/cu.usbmodem*) found. Plug in DeskPod first.")
    return candidates[0]


def send_and_read(port: str, payload: str, wait_sec: float = 0.6) -> None:
    with serial.Serial(port, 115200, timeout=0.2) as ser:
        ser.reset_input_buffer()
        ser.write((payload.strip() + "\n").encode("utf-8"))
        ser.flush()
        deadline = time.monotonic() + wait_sec
        while time.monotonic() < deadline:
            line = ser.readline().decode("utf-8", errors="replace").rstrip()
            if line:
                print(line)


def main() -> int:
    parser = argparse.ArgumentParser(description="DeskPod V0.1 USB-C Host Bridge CLI")
    parser.add_argument("-p", "--port", help="Serial port (auto-detects /dev/ttyACM* if omitted)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    st = sub.add_parser("status", help="Push AI / build status card to DeskPod IPS screen & RGB bar")
    st.add_argument("--title", default="AI Console", help="Card title (<=31 chars)")
    st.add_argument("--msg", required=True, help="Status message (<=95 chars)")
    st.add_argument("--progress", type=int, default=-1, help="Progress bar 0..100 (-1 hides)")
    st.add_argument("--rgb", default="", help="Optional hex RGB color, e.g. '#00d4ff'")

    sub.add_parser("selftest", help="Trigger DeskPod on-device hardware bring-up self-test")
    sub.add_parser("telemetry", help="Read live JSON telemetry (SHT40, V_SYS, USB, keys)")

    bl = sub.add_parser("backlight", help="Set IPS backlight brightness (0..100%%)")
    bl.add_argument("pct", type=int)

    args = parser.parse_args()
    port = args.port or auto_detect_port()

    if args.cmd == "status":
        frame: dict[str, object] = {"cmd": "status", "title": args.title, "msg": args.msg, "progress": args.progress}
        if args.rgb:
            frame["rgb"] = args.rgb
        send_and_read(port, json.dumps(frame, ensure_ascii=False))
    elif args.cmd == "selftest":
        send_and_read(port, '{"cmd":"selftest"}', wait_sec=1.5)
    elif args.cmd == "telemetry":
        send_and_read(port, '{"cmd":"telemetry"}', wait_sec=0.6)
    elif args.cmd == "backlight":
        send_and_read(port, json.dumps({"cmd": "backlight", "pct": args.pct}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
