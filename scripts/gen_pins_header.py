#!/usr/bin/env python3
"""Generate firmware/include/deskpod_pins.h from spec/pins.yaml (Single Source of Truth).

Also enforces hardware pin guardrails (no duplicate GPIOs, no forbidden N16R8 PSRAM
or boot-strapping hazard pins).
"""
from __future__ import annotations

import pathlib
import sys

try:
    import yaml
except ImportError:
    print("Error: PyYAML not installed. Run with python3 that has pyyaml or install it.", file=sys.stderr)
    sys.exit(1)


def main() -> int:
    root = pathlib.Path(__file__).resolve().parent.parent
    pins_yaml = root / "spec" / "pins.yaml"
    out_h = root / "firmware" / "include" / "deskpod_pins.h"

    data = yaml.safe_load(pins_yaml.read_text(encoding="utf-8"))
    reserved = {item["gpio"]: item["reason"] for item in data.get("reserved_pins", [])}

    seen_gpios: dict[int, str] = {}
    seen_macros: set[str] = set()
    lines = [
        "// AUTO-GENERATED FILE — DO NOT EDIT MANUALLY!",
        "// Source of truth: spec/pins.yaml (regenerate via `make sync-pins`)",
        "#pragma once",
        "",
        f'#define DESKPOD_HW_REV "{data["project"]["hw_revision"]}"',
        f'#define DESKPOD_MCU    "{data["project"]["mcu"]}"',
        "",
        "// --- GPIO Pin Definitions ---",
    ]

    for pin in data.get("pins", []):
        gpio = int(pin["gpio"])
        macro = pin["macro"]
        net = pin["net"]
        notes = pin.get("notes", "")

        if gpio in reserved:
            print(f"[FAIL] GPIO{gpio} ({macro}) is RESERVED: {reserved[gpio]}", file=sys.stderr)
            return 1
        if gpio in seen_gpios:
            print(f"[FAIL] Duplicate GPIO{gpio}: {seen_gpios[gpio]} vs {macro}", file=sys.stderr)
            return 1
        if macro in seen_macros:
            print(f"[FAIL] Duplicate macro name: {macro}", file=sys.stderr)
            return 1

        seen_gpios[gpio] = macro
        seen_macros.add(macro)
        lines.append(f"#define {macro:<20s} {gpio:<2d}  // {net}: {notes}")

    lines.append("")
    lines.append("// --- I2C Device Addresses ---")
    for dev in data.get("buses", {}).get("i2c0", {}).get("devices", []):
        addr = str(dev.get("addr_hex", ""))
        if addr.startswith("0x"):
            cname = dev["name"].upper().replace("-", "_")
            lines.append(f"#define I2C_ADDR_{cname:<20s} {addr}  // {dev.get('notes', '')}")

    lines.append("")
    lines.append("// --- Compile-Time Safety Guardrails (ESP32-S3-WROOM-1-N16R8) ---")
    lines.append("#ifdef __cplusplus")
    lines.append("#define DESKPOD_STATIC_ASSERT static_assert")
    lines.append("#else")
    lines.append("#define DESKPOD_STATIC_ASSERT _Static_assert")
    lines.append("#endif")
    for rgpio in sorted(reserved):
        for macro in sorted(seen_macros):
            lines.append(f"DESKPOD_STATIC_ASSERT({macro} != {rgpio}, \"{macro} conflicts with reserved GPIO{rgpio}\");")
    lines.append("")

    out_h.parent.mkdir(parents=True, exist_ok=True)
    out_h.write_text("\n".join(lines), encoding="utf-8")
    print(f"[OK] Generated {out_h.relative_to(root)} ({len(seen_gpios)} pins verified, 0 conflicts)")

    # Also generate Rust Single Source of Truth pin contract for firmware-rs/
    out_rs = root / "firmware-rs" / "deskpod-core" / "src" / "pins.rs"
    rs_lines = [
        "// AUTO-GENERATED FILE — DO NOT EDIT MANUALLY!",
        "// Source of truth: spec/pins.yaml (regenerate via `make sync-pins`)",
        "#![allow(dead_code)]",
        "",
        f'pub const DESKPOD_HW_REV: &str = "{data["project"]["hw_revision"]}";',
        f'pub const DESKPOD_MCU: &str = "{data["project"]["mcu"]}";',
        "",
        "// --- GPIO Pin Definitions ---",
    ]
    for pin in data.get("pins", []):
        gpio = int(pin["gpio"])
        macro = pin["macro"]
        net = pin["net"]
        notes = pin.get("notes", "")
        rs_lines.append(f"pub const {macro}: u8 = {gpio}; // {net}: {notes}")

    rs_lines.append("")
    rs_lines.append("// --- I2C Device Addresses ---")
    for dev in data.get("buses", {}).get("i2c0", {}).get("devices", []):
        addr = str(dev.get("addr_hex", ""))
        if addr.startswith("0x"):
            cname = dev["name"].upper().replace("-", "_")
            rs_lines.append(f"pub const I2C_ADDR_{cname}: u8 = {addr}; // {dev.get('notes', '')}")

    rs_lines.append("")
    rs_lines.append("// --- Compile-Time Safety Guardrails (ESP32-S3-WROOM-1-N16R8) ---")
    rs_lines.append("const _: () = {")
    for rgpio in sorted(reserved):
        for macro in sorted(seen_macros):
            rs_lines.append(f"    assert!({macro} != {rgpio});")
    rs_lines.append("};")
    rs_lines.append("")

    out_rs.parent.mkdir(parents=True, exist_ok=True)
    out_rs.write_text("\n".join(rs_lines), encoding="utf-8")
    print(f"[OK] Generated {out_rs.relative_to(root)} ({len(seen_gpios)} pins verified, 0 conflicts)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
