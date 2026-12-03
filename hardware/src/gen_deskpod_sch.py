#!/usr/bin/env python3
"""Generate DeskPod V0.1 modular KiCad 10 schematics & project file.

Reads real LCSC symbols from hardware/libs/lcsc.kicad_sym and KiCad standard
symbols (power, Connector_Generic), aligns every symbol pin cleanly onto the
standard 1.27 mm / 2.54 mm KiCad schematic grid, and outputs:
  - hardware/kicad/deskpod.kicad_pro
  - hardware/kicad/deskpod.kicad_sch      (Root overview + 3 hierarchical sheets)
  - hardware/kicad/power.kicad_sch        (USB-C, TP4056, Power Path, SY8089, 3V3_EXT, VSYS_LED)
  - hardware/kicad/mcu.kicad_sch          (ESP32-S3-WROOM-1-N16R8 + Reset/Boot + Decoupling)
  - hardware/kicad/peripherals.kicad_sch  (IPS, EC11, Keys, WS2812C, SHT40, Qwiic, 16-Pin Backpack)
"""
from __future__ import annotations

import json
import math
import pathlib
import re
import uuid
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
LCSC_SYM_FILE = ROOT / "hardware" / "libs" / "lcsc.kicad_sym"
KICAD_OUT_DIR = ROOT / "hardware" / "kicad"
KICAD_POWER_SYM = pathlib.Path("/usr/share/kicad/symbols/power.kicad_sym")
KICAD_CONN_SYM = pathlib.Path("/usr/share/kicad/symbols/Connector_Generic.kicad_sym")

NS = uuid.UUID("a3e4d710-9c2f-4e8a-b145-1234567890ab")
GRID = 1.27  # 50 mil KiCad standard connection grid


def uid(tag: str) -> str:
    return str(uuid.uuid5(NS, tag))


def snap(val: float, step: float = GRID) -> float:
    return round(round(val / step) * step, 4)


def esc_str(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def normalize_project_lcsc_lib() -> str:
    """Normalize easyeda2kicad pin electrical types (`input`/`unspecified` -> `passive`)
    in our project-local hardware/libs/lcsc.kicad_sym so embedded symbols match
    the library 100% with zero `lib_symbol_mismatch` ERC warnings."""
    txt = LCSC_SYM_FILE.read_text(encoding="utf-8")
    fixed = re.sub(r"\(pin (?:input|unspecified) ", "(pin passive ", txt)
    if fixed != txt:
        LCSC_SYM_FILE.write_text(fixed, encoding="utf-8")
    return fixed


def extract_symbol_block(lib_text: str, sym_name: str) -> str:
    """Extract a top-level (symbol "NAME" ...) S-expression block cleanly."""
    pattern = re.compile(rf'(?m)^[ \t]+\(symbol "{re.escape(sym_name)}"\s*$')
    m = pattern.search(lib_text)
    if not m:
        raise KeyError(f'Symbol "{sym_name}" not found in library')
    start = m.start()
    depth = 0
    for i in range(start, len(lib_text)):
        ch = lib_text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return lib_text[start : i + 1]
    raise RuntimeError(f'Unclosed S-expression for symbol "{sym_name}"')


@dataclass
class PinDef:
    number: str
    name: str
    x: float
    y: float
    angle: float
    length: float
    etype: str


@dataclass
class SymDef:
    lib_id: str
    raw_block: str
    footprint: str
    lcsc_part: str
    pins: Dict[str, PinDef]


def load_sym(lib_text: str, lib_prefix: str, sym_name: str) -> SymDef:
    blk = extract_symbol_block(lib_text, sym_name)
    lib_id = f"{lib_prefix}:{sym_name}"
    blk = re.sub(
        rf'^([ \t]*\(symbol )"{re.escape(sym_name)}"',
        rf'\1"{lib_id}"',
        blk,
        count=1,
    )
    fp_m = re.search(r'\(property "Footprint" "([^"]*)"', blk)
    lcsc_m = re.search(r'\(property "LCSC Part" "([^"]*)"', blk)
    fp = fp_m.group(1) if fp_m else ""
    if fp and ":" not in fp and lib_prefix == "lcsc":
        fp = f"lcsc:{fp}"
    lcsc_part = lcsc_m.group(1) if lcsc_m else ""

    pins: Dict[str, PinDef] = {}
    for m in re.finditer(
        r'\(pin (\S+) \S+\s+\(at ([-\d.]+) ([-\d.]+) ([-\d.]+)\)\s+\(length ([-\d.]+)\).*?\(name "([^"]*)".*?\(number "([^"]*)"',
        blk,
        re.S,
    ):
        etype, x, y, ang, length, pname, pnum = m.groups()
        pins[pnum] = PinDef(pnum, pname, float(x), float(y), float(ang), float(length), etype)

    return SymDef(lib_id=lib_id, raw_block=blk, footprint=fp, lcsc_part=lcsc_part, pins=pins)


def pin_world(sym: SymDef, sx: float, sy: float, rot: float, pin_num: str) -> Tuple[float, float, float]:
    p = sym.pins[str(pin_num)]
    rad = math.radians(rot)
    rx = p.x * math.cos(rad) - p.y * math.sin(rad)
    ry = p.x * math.sin(rad) + p.y * math.cos(rad)
    wx = round(sx + rx, 4)
    wy = round(sy - ry, 4)
    out_ang = (p.angle + rot + 180.0) % 360.0
    return wx, wy, out_ang


class SheetBuilder:
    def __init__(self, filename: str, title: str, sheet_uuid: str, root_uuid: str, paper: str = "A3"):
        self.filename = filename
        self.title = title
        self.sheet_uuid = sheet_uuid
        self.root_uuid = root_uuid
        self.paper = paper
        self.used_libs: Dict[str, SymDef] = {}
        self.items: List[str] = []
        self.pwr_counter = 0
        self.item_counter = 0

    def _next_id(self, prefix: str) -> str:
        self.item_counter += 1
        return uid(f"{self.filename}:{prefix}:{self.item_counter}")

    def box(self, x: float, y: float, w: float, h: float, title: str) -> None:
        u1 = self._next_id("box")
        u2 = self._next_id("boxtxt")
        self.items.append(
            f'\t(rectangle (start {snap(x):.2f} {snap(y):.2f}) (end {snap(x+w):.2f} {snap(y+h):.2f})\n'
            f'\t\t(stroke (width 0.25) (type dash) (color 80 110 150 1))\n'
            f'\t\t(fill (type none))\n'
            f'\t\t(uuid "{u1}")\n\t)'
        )
        self.items.append(
            f'\t(text "{esc_str(title)}" (exclude_from_sim no) (at {snap(x)+2.54:.2f} {snap(y)+3.81:.2f} 0)\n'
            f'\t\t(effects (font (size 2.0 2.0) bold) (justify left top))\n'
            f'\t\t(uuid "{u2}")\n\t)'
        )

    def note(self, x: float, y: float, text: str, size: float = 1.4) -> None:
        u = self._next_id("note")
        self.items.append(
            f'\t(text "{esc_str(text)}" (exclude_from_sim no) (at {snap(x):.2f} {snap(y):.2f} 0)\n'
            f'\t\t(effects (font (size {size} {size})) (justify left top))\n'
            f'\t\t(uuid "{u}")\n\t)'
        )

    def wire(self, x1: float, y1: float, x2: float, y2: float) -> None:
        if abs(x1 - x2) < 1e-4 and abs(y1 - y2) < 1e-4:
            return
        u = self._next_id("wire")
        self.items.append(
            f'\t(wire (pts (xy {x1:.4f} {y1:.4f}) (xy {x2:.4f} {y2:.4f}))\n'
            f'\t\t(stroke (width 0) (type default))\n'
            f'\t\t(uuid "{u}")\n\t)'
        )

    def no_connect(self, x: float, y: float) -> None:
        u = self._next_id("nc")
        self.items.append(f'\t(no_connect (at {x:.4f} {y:.4f}) (uuid "{u}"))')

    def glabel(self, name: str, x: float, y: float, ang: float = 0, shape: str = "bidirectional") -> None:
        u = self._next_id(f"gl:{name}")
        just = "left" if ang in (0, 90) else "right"
        self.items.append(
            f'\t(global_label "{esc_str(name)}" (shape {shape}) (at {x:.4f} {y:.4f} {ang:g})\n'
            f'\t\t(fields_autoplaced yes)\n'
            f'\t\t(effects (font (size 1.27 1.27)) (justify {just}))\n'
            f'\t\t(uuid "{u}")\n'
            f'\t\t(property "Intersheetrefs" "${{INTERSHEET_REFS}}" (at {x:.4f} {y:.4f} 0)\n'
            f'\t\t\t(effects (font (size 1.27 1.27)) (hide yes))\n'
            f'\t\t)\n\t)'
        )

    def label(self, name: str, x: float, y: float, ang: float = 0) -> None:
        u = self._next_id(f"lb:{name}")
        just = "left bottom" if ang in (0, 90) else "right bottom"
        self.items.append(
            f'\t(label "{esc_str(name)}" (at {x:.4f} {y:.4f} {ang:g}) (fields_autoplaced yes)\n'
            f'\t\t(effects (font (size 1.27 1.27)) (justify {just}))\n'
            f'\t\t(uuid "{u}")\n\t)'
        )

    def place(
        self,
        sym: SymDef,
        ref: str,
        value: str,
        x: float,
        y: float,
        rot: float = 0,
        footprint: Optional[str] = None,
        lcsc: Optional[str] = None,
        ref_offset: Tuple[float, float] = (0.0, -5.08),
        val_offset: Tuple[float, float] = (0.0, 5.08),
        in_bom: bool = True,
        on_board: bool = True,
        dnp: bool = False,
    ) -> Dict[str, Tuple[float, float, float]]:
        self.used_libs[sym.lib_id] = sym
        sx, sy = snap(x), snap(y)
        u = uid(f"{self.filename}:sym:{ref}")
        fp = footprint if footprint is not None else sym.footprint
        lc = lcsc if lcsc is not None else sym.lcsc_part
        inst_path = f"/{self.root_uuid}" if self.sheet_uuid == self.root_uuid else f"/{self.root_uuid}/{self.sheet_uuid}"

        pin_uuids = "\n".join(
            f'\t\t(pin "{pnum}" (uuid "{uid(f"{self.filename}:{ref}:p:{pnum}")}"))'
            for pnum in sym.pins
        )
        rx, ry = sx + ref_offset[0], sy + ref_offset[1]
        vx, vy = sx + val_offset[0], sy + val_offset[1]
        in_bom_s = "yes" if in_bom else "no"
        on_board_s = "yes" if on_board else "no"
        dnp_s = "yes" if dnp else "no"
        ref_hide = " (hide yes)" if ref.startswith("#") else ""
        val_hide = " (hide yes)" if ref.startswith("#FLG") else ""

        self.items.append(
            f'\t(symbol (lib_id "{sym.lib_id}") (at {sx:.4f} {sy:.4f} {rot:g}) (unit 1)\n'
            f'\t\t(exclude_from_sim no) (in_bom {in_bom_s}) (on_board {on_board_s}) (dnp {dnp_s})\n'
            f'\t\t(uuid "{u}")\n'
            f'\t\t(property "Reference" "{esc_str(ref)}" (at {rx:.4f} {ry:.4f} 0)\n'
            f'\t\t\t(effects (font (size 1.27 1.27)) (justify left){ref_hide})\n\t\t)\n'
            f'\t\t(property "Value" "{esc_str(value)}" (at {vx:.4f} {vy:.4f} 0)\n'
            f'\t\t\t(effects (font (size 1.27 1.27)) (justify left){val_hide})\n\t\t)\n'
            f'\t\t(property "Footprint" "{esc_str(fp)}" (at {sx:.4f} {sy:.4f} 0)\n'
            f'\t\t\t(effects (font (size 1.27 1.27)) (hide yes))\n\t\t)\n'
            f'\t\t(property "Datasheet" "" (at {sx:.4f} {sy:.4f} 0)\n'
            f'\t\t\t(effects (font (size 1.27 1.27)) (hide yes))\n\t\t)\n'
            f'\t\t(property "LCSC" "{esc_str(lc)}" (at {sx:.4f} {sy:.4f} 0)\n'
            f'\t\t\t(effects (font (size 1.27 1.27)) (hide yes))\n\t\t)\n'
            f'{pin_uuids}\n'
            f'\t\t(instances (project "deskpod" (path "{inst_path}" (reference "{esc_str(ref)}") (unit 1))))\n'
            f'\t)'
        )
        return {pnum: pin_world(sym, sx, sy, rot, pnum) for pnum in sym.pins}

    def gnd_at(self, sym_gnd: SymDef, x: float, y: float, rot: float = 0) -> None:
        self.pwr_counter += 1
        ref = f"#PWR{self.sheet_uuid[:4]}{self.pwr_counter:03d}"
        self.place(sym_gnd, ref, "GND", x, y, rot=rot, footprint="", lcsc="", in_bom=False, on_board=False)

    def pwr_flag_at(self, sym_flag: SymDef, x: float, y: float) -> None:
        self.pwr_counter += 1
        ref = f"#FLG{self.sheet_uuid[:4]}{self.pwr_counter:03d}"
        self.place(sym_flag, ref, "PWR_FLAG", x, y, rot=0, footprint="", lcsc="", in_bom=False, on_board=False)

    def stub_global(
        self,
        pin_pos: Tuple[float, float, float],
        net: str,
        length: float = 5.08,
        sym_gnd: Optional[SymDef] = None,
    ) -> Tuple[float, float]:
        px, py, out_ang = pin_pos
        rad = math.radians(out_ang)
        ex = round(px + length * math.cos(rad), 4)
        ey = round(py - length * math.sin(rad), 4)
        self.wire(px, py, ex, ey)
        lang = int(round(out_ang)) % 360
        if net == "GND" and sym_gnd is not None:
            # Orient GND symbol cleanly along outward wire direction so it NEVER drops onto an adjacent 2.54mm pin!
            gnd_rot = {270: 0, 0: 90, 90: 180, 180: 270}.get(lang, 0)
            self.gnd_at(sym_gnd, ex, ey, rot=gnd_rot)
        else:
            self.glabel(net, ex, ey, ang=lang)
        return ex, ey

    def stub_local(self, pin_pos: Tuple[float, float, float], net: str, length: float = 5.08) -> Tuple[float, float]:
        px, py, out_ang = pin_pos
        rad = math.radians(out_ang)
        ex = round(px + length * math.cos(rad), 4)
        ey = round(py - length * math.sin(rad), 4)
        self.wire(px, py, ex, ey)
        lang = int(round(out_ang)) % 360
        self.label(net, ex, ey, ang=lang)
        return ex, ey

    def add_sheet_box(self, x: float, y: float, w: float, h: float, name: str, file_name: str, child_uuid: str) -> None:
        sx, sy, sw, sh = snap(x), snap(y), snap(w), snap(h)
        self.items.append(
            f'\t(sheet (at {sx:.2f} {sy:.2f}) (size {sw:.2f} {sh:.2f})\n'
            f'\t\t(exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)\n'
            f'\t\t(stroke (width 0.25) (type solid))\n'
            f'\t\t(fill (color 240 247 255 1))\n'
            f'\t\t(uuid "{child_uuid}")\n'
            f'\t\t(property "Sheetname" "{esc_str(name)}" (at {sx:.2f} {sy-1.27:.2f} 0)\n'
            f'\t\t\t(effects (font (size 1.8 1.8) bold) (justify left bottom))\n\t\t)\n'
            f'\t\t(property "Sheetfile" "{esc_str(file_name)}" (at {sx:.2f} {sy+sh+1.27:.2f} 0)\n'
            f'\t\t\t(effects (font (size 1.4 1.4)) (justify left top))\n\t\t)\n'
            f'\t\t(instances (project "deskpod" (path "/{self.root_uuid}" (page "{name[:2]}"))))\n'
            f'\t)'
        )

    def render(self) -> str:
        libs_txt = "\n".join(s.raw_block for s in self.used_libs.values())
        body_txt = "\n".join(self.items)
        return (
            f'(kicad_sch\n'
            f'\t(version 20250114)\n'
            f'\t(generator "deskpod-gen")\n'
            f'\t(generator_version "1.0")\n'
            f'\t(uuid "{self.sheet_uuid}")\n'
            f'\t(paper "{self.paper}")\n'
            f'\t(title_block\n'
            f'\t\t(title "DeskPod V0.1 - {esc_str(self.title)}")\n'
            f'\t\t(date "2026-11-28")\n'
            f'\t\t(rev "v0.1")\n'
            f'\t\t(company "gengshenchen/deskpod")\n'
            f'\t\t(comment 1 "KiCad 10 + JLCPCB SMT + Build123d Modular Hardware Platform")\n'
            f'\t)\n'
            f'\t(lib_symbols\n{libs_txt}\n\t)\n'
            f'{body_txt}\n'
            f'\t(sheet_instances\n'
            f'\t\t(path "/" (page "1"))\n'
            f'\t)\n'
            f')\n'
        )


def main() -> None:
    lcsc_txt = normalize_project_lcsc_lib()
    pwr_txt = KICAD_POWER_SYM.read_text(encoding="utf-8")
    conn_txt = KICAD_CONN_SYM.read_text(encoding="utf-8")

    S = {
        "GND": load_sym(pwr_txt, "power", "GND"),
        "PWR_FLAG": load_sym(pwr_txt, "power", "PWR_FLAG"),
        "CONN_1X8": load_sym(conn_txt, "Connector_Generic", "Conn_01x08"),
        "CONN_2X8": load_sym(conn_txt, "Connector_Generic", "Conn_02x08_Odd_Even"),
        "ESP32": load_sym(lcsc_txt, "lcsc", "ESP32-S3-WROOM-1"),
        "SY8089": load_sym(lcsc_txt, "lcsc", "SY8089AAAC"),
        "TP4056": load_sym(lcsc_txt, "lcsc", "TP4056_C725790"),
        "L2U2": load_sym(lcsc_txt, "lcsc", "MWSA0402S-2R2MT"),
        "USBLC6": load_sym(lcsc_txt, "lcsc", "USBLC6-2SC6"),
        "SHT40": load_sym(lcsc_txt, "lcsc", "SHT40-BD1B-R2"),
        "AO3401": load_sym(lcsc_txt, "lcsc", "AO3401A"),
        "2N7002": load_sym(lcsc_txt, "lcsc", "2N7002"),
        "SS34": load_sym(lcsc_txt, "lcsc", "SS34_C8678"),
        "USBC": load_sym(lcsc_txt, "lcsc", "TYPE-C-31-M-12"),
        "QWIIC": load_sym(lcsc_txt, "lcsc", "SM04B-SRSS-TB"),
        "PH2P": load_sym(lcsc_txt, "lcsc", "S2B-PH-SM4-TB"),
        "WS2812": load_sym(lcsc_txt, "lcsc", "WS2812C-2020-V1"),
        "LED_R": load_sym(lcsc_txt, "lcsc", "KT-0603R"),
        "LED_G": load_sym(lcsc_txt, "lcsc", "19-217_GHC-YR1S2_3T"),
        "TACT": load_sym(lcsc_txt, "lcsc", "TS-1187A-B-A-B"),
        "SLIDE": load_sym(lcsc_txt, "lcsc", "MSK12C02"),
        "EC11": load_sym(lcsc_txt, "lcsc", "EC11E18244A5"),
        "KAILH": load_sym(lcsc_txt, "lcsc", "CPG151101S11-1"),
        "R5K1": load_sym(lcsc_txt, "lcsc", "0603WAF5101T5E"),
        "R2K2": load_sym(lcsc_txt, "lcsc", "0603WAF2201T5E"),
        "R1K": load_sym(lcsc_txt, "lcsc", "0603WAF1001T5E"),
        "R4K7": load_sym(lcsc_txt, "lcsc", "0603WAF4701T5E"),
        "R100K": load_sym(lcsc_txt, "lcsc", "0603WAF1003T5E"),
        "R22K": load_sym(lcsc_txt, "lcsc", "0603WAF2202T5E"),
        "R10K": load_sym(lcsc_txt, "lcsc", "0603WAF1002T5E"),
        "C100N": load_sym(lcsc_txt, "lcsc", "CC0603KRX7R9BB104"),
        "C10N": load_sym(lcsc_txt, "lcsc", "0603B103K500NT"),
        "C10U": load_sym(lcsc_txt, "lcsc", "CL21A106KAYNNNE"),
        "C22U": load_sym(lcsc_txt, "lcsc", "CL21A226MAQNNNE"),
        "C22P": load_sym(lcsc_txt, "lcsc", "CL10C220JB8NNNC"),
    }

    root_u = uid("sheet:root")
    pwr_u = uid("sheet:power")
    mcu_u = uid("sheet:mcu")
    per_u = uid("sheet:peripherals")

    # =========================================================================
    # ROOT SHEET: deskpod.kicad_sch (A4 Overview)
    # =========================================================================
    root_sh = SheetBuilder("deskpod.kicad_sch", "System Overview", root_u, root_u, paper="A4")
    root_sh.note(20.32, 20.32, "DeskPod V0.1 - Modular ESP32-S3 Desktop AI Console & Portable Sensor Hub", size=2.4)
    root_sh.note(
        20.32, 30.48,
        "Architecture (4-Layer PCB 84x64 mm, JLCPCB Fab / DIY Hand-Solder):\n"
        "  * 01 Power: USB-C (5.1k CC) + USBLC6 ESD + TP4056 (255mA, R3=4.7k) + Power Path (SS34/AO3401A)\n"
        "              + MSK12C02->Q6(AO3401A 4A) Master Switch + SY8089AAAC 2A Buck + 3V3_EXT & VSYS_LED\n"
        "  * 02 MCU:   ESP32-S3-WROOM-1-N16R8 (16MB Flash, 8MB Octal PSRAM; GPIO35-37/45/46 NC)\n"
        "  * 03 IO:    1.69-inch IPS (ST7789) + EC11 Knob + 3x MX 5-Pin Keys + 3x WS2812C + SHT40 (0x45)\n"
        "              + Dual Qwiic + Rear Standardized 16-Pin Backpack Bus (I2S/SPI/UART/I2C)",
        size=1.45,
    )
    root_sh.add_sheet_box(25.4, 81.28, 71.12, 48.26, "01 Power & Battery", "power.kicad_sch", pwr_u)
    root_sh.add_sheet_box(114.3, 81.28, 71.12, 48.26, "02 ESP32-S3 Core", "mcu.kicad_sch", mcu_u)
    root_sh.add_sheet_box(203.2, 81.28, 71.12, 48.26, "03 Peripherals & Bus", "peripherals.kicad_sch", per_u)
    root_sh.note(
        25.4, 144.78,
        "Inter-sheet nets use Global Labels aligned 100% with spec/pins.yaml -> firmware/include/deskpod_pins.h.\n"
        "Run `make check` (kicad-cli ERC + DRC) and `make sync-pins` before manufacturing.",
        size=1.35,
    )

    # =========================================================================
    # SHEET 1: power.kicad_sch (A3)
    # =========================================================================
    sh1 = SheetBuilder("power.kicad_sch", "01 Power, Battery & Switches", pwr_u, root_u, paper="A3")

    # --- 1A: USB-C Input & USBLC6 ESD Protection ---
    sh1.box(15.24, 17.78, 134.62, 99.06, "1A. USB-C Input (5V Sink) & ESD Protection")
    j1 = sh1.place(S["USBC"], "J1", "TYPE-C-31-M-12", 45.72, 68.58, ref_offset=(0, -19.05), val_offset=(0, 19.05))
    sh1.stub_global(j1["A1B12"], "GND", 5.08, S["GND"])
    sh1.stub_global(j1["B1A12"], "GND", 5.08, S["GND"])
    sh1.stub_global(j1["A4B9"], "VBUS_5V", 6.35)
    sh1.stub_global(j1["B4A9"], "VBUS_5V", 6.35)
    sh1.stub_local(j1["A5"], "USB_CC1", 6.35)
    sh1.stub_local(j1["B5"], "USB_CC2", 6.35)
    sh1.stub_local(j1["A6"], "USB_DP_CON", 6.35)
    sh1.stub_local(j1["B6"], "USB_DP_CON", 6.35)
    sh1.stub_local(j1["A7"], "USB_DM_CON", 6.35)
    sh1.stub_local(j1["B7"], "USB_DM_CON", 6.35)
    sh1.no_connect(j1["A8"][0], j1["A8"][1])
    sh1.no_connect(j1["B8"][0], j1["B8"][1])
    for eh in ("1", "2", "3", "4"):
        sh1.stub_global(j1[eh], "GND", 5.08, S["GND"])

    r1 = sh1.place(S["R5K1"], "R1", "5.1k 1%", 81.28, 38.1, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_local(r1["2"], "USB_CC1", 2.54)
    sh1.stub_global(r1["1"], "GND", 2.54, S["GND"])

    r2 = sh1.place(S["R5K1"], "R2", "5.1k 1%", 99.06, 38.1, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_local(r2["2"], "USB_CC2", 2.54)
    sh1.stub_global(r2["1"], "GND", 2.54, S["GND"])

    c1 = sh1.place(S["C10U"], "C1", "10uF 25V", 116.84, 38.1, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    vx, vy = sh1.stub_global(c1["2"], "VBUS_5V", 2.54)
    gx, gy = sh1.stub_global(c1["1"], "GND", 2.54, S["GND"])
    sh1.pwr_flag_at(S["PWR_FLAG"], vx, vy)
    sh1.pwr_flag_at(S["PWR_FLAG"], gx, gy)

    c2 = sh1.place(S["C100N"], "C2", "100nF", 134.62, 38.1, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(c2["2"], "VBUS_5V", 2.54)
    sh1.stub_global(c2["1"], "GND", 2.54, S["GND"])

    u4 = sh1.place(S["USBLC6"], "U4", "USBLC6-2SC6", 110.49, 86.36, ref_offset=(0, -13.97), val_offset=(0, 13.97))
    sh1.stub_local(u4["1"], "USB_DM_CON", 3.81)
    sh1.stub_global(u4["2"], "GND", 3.81, S["GND"])
    sh1.stub_local(u4["3"], "USB_DP_CON", 3.81)
    sh1.stub_global(u4["4"], "USB_DP", 5.08)
    sh1.stub_global(u4["5"], "VBUS_5V", 5.08)
    sh1.stub_global(u4["6"], "USB_DM", 5.08)

    # --- 1B: TP4056 LiPo Charger (255 mA, 0.51C for 502540 500mAh) & Battery Connector ---
    sh1.box(157.48, 17.78, 132.08, 99.06, "1B. TP4056 1S LiPo Charger (255 mA / 502540) & Battery JST-PH")
    u2 = sh1.place(S["TP4056"], "U2", "TP4056", 203.2, 55.88, ref_offset=(0, -11.43), val_offset=(0, 11.43))
    sh1.stub_global(u2["1"], "GND", 3.81, S["GND"])
    sh1.stub_local(u2["2"], "TP_PROG", 5.08)
    sh1.stub_global(u2["3"], "GND", 3.81, S["GND"])
    sh1.stub_global(u2["4"], "VBUS_5V", 5.08)
    sh1.stub_global(u2["5"], "V_BAT", 5.08)
    sh1.stub_local(u2["6"], "TP_STDBY_N", 5.08)
    sh1.stub_local(u2["7"], "TP_CHRG_N", 5.08)
    sh1.stub_global(u2["8"], "VBUS_5V", 5.08)
    sh1.stub_global(u2["9"], "GND", 3.81, S["GND"])

    r3 = sh1.place(S["R4K7"], "R3", "4.7k (255mA)", 172.72, 91.44, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_local(r3["2"], "TP_PROG", 2.54)
    sh1.stub_global(r3["1"], "GND", 2.54, S["GND"])

    c3 = sh1.place(S["C10U"], "C3", "10uF 25V", 195.58, 91.44, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(c3["2"], "VBUS_5V", 2.54)
    sh1.stub_global(c3["1"], "GND", 2.54, S["GND"])

    c4 = sh1.place(S["C10U"], "C4", "10uF 25V", 215.9, 91.44, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(c4["2"], "V_BAT", 2.54)
    sh1.stub_global(c4["1"], "GND", 2.54, S["GND"])

    # Charge status LEDs (LED_R: 1=A, 2=K; LED_G: 1=C, 2=A)
    r4 = sh1.place(S["R1K"], "R4", "1k", 254.0, 33.02, rot=0, ref_offset=(-2.54, -3.81), val_offset=(-2.54, 3.81))
    sh1.stub_global(r4["1"], "VBUS_5V", 3.81)
    led4 = sh1.place(S["LED_R"], "LED4", "RED CHRG", 274.32, 31.75, rot=180, ref_offset=(-3.81, -4.5), val_offset=(-3.81, 4.5))
    sh1.wire(r4["2"][0], r4["2"][1], led4["1"][0], led4["1"][1])
    sh1.stub_local(led4["2"], "TP_CHRG_N", 3.81)

    r5 = sh1.place(S["R1K"], "R5", "1k", 254.0, 53.34, rot=0, ref_offset=(-2.54, -3.81), val_offset=(-2.54, 3.81))
    sh1.stub_global(r5["1"], "VBUS_5V", 3.81)
    led5 = sh1.place(S["LED_G"], "LED5", "WHITE FULL (KT-0603W Basic)", 274.32, 52.07, rot=0, lcsc="C2290", ref_offset=(-3.81, -4.5), val_offset=(-3.81, 4.5))
    sh1.wire(r5["2"][0], r5["2"][1], led5["2"][0], led5["2"][1])
    sh1.stub_local(led5["1"], "TP_STDBY_N", 3.81)

    j4 = sh1.place(S["PH2P"], "J4", "BAT_JST_PH2", 261.62, 91.44, ref_offset=(-6.35, -11.43), val_offset=(-6.35, 11.43))
    sh1.stub_global(j4["2"], "V_BAT", 5.08)
    sh1.stub_global(j4["1"], "GND", 3.81, S["GND"])
    sh1.stub_global(j4["3"], "GND", 2.54, S["GND"])
    sh1.stub_global(j4["4"], "GND", 2.54, S["GND"])

    # --- 1C: Power Path & Master Power P-MOS Q6 (4A) Gated by Low-Current SW1 (0.04mA) ---
    sh1.box(297.18, 17.78, 111.76, 99.06, "1C. Power Path (0ms Switch) & Q6 4A Master Switch")
    d1 = sh1.place(S["SS34"], "D1", "SS34 (3A)", 327.66, 38.1, rot=180, ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sh1.stub_global(d1["2"], "VBUS_5V", 5.08)
    sh1.stub_local(d1["1"], "V_SYS", 5.08)

    q1 = sh1.place(S["AO3401"], "Q1", "AO3401A", 327.66, 68.58, rot=0, ref_offset=(6.35, -3.81), val_offset=(6.35, 3.81))
    sh1.stub_global(q1["1"], "VBUS_5V", 5.08)
    sh1.stub_global(q1["3"], "V_BAT", 3.81)
    sh1.stub_local(q1["2"], "V_SYS", 3.81)

    r8 = sh1.place(S["R100K"], "R8", "100k", 307.34, 93.98, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(r8["2"], "VBUS_5V", 2.54)
    sh1.stub_global(r8["1"], "GND", 2.54, S["GND"])

    # Q6 (AO3401A, 4A P-MOS): S=V_SYS, D=V_SYS_SW (body diode D->S blocks V_SYS->V_SYS_SW when OFF!)
    # SW1 (MSK12C02, rated 50mA) only switches 42uA gate pull-down to GND; R27=100k holds Q6 OFF at 0uA!
    q6 = sh1.place(S["AO3401"], "Q6", "AO3401A", 378.46, 38.1, rot=0, ref_offset=(6.35, -3.81), val_offset=(6.35, 3.81))
    sh1.stub_local(q6["1"], "Q6_G", 5.08)
    sh1.stub_local(q6["2"], "V_SYS", 3.81)
    sh1.stub_global(q6["3"], "V_SYS_SW", 3.81)

    r27 = sh1.place(S["R100K"], "R27", "100k", 353.06, 93.98, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_local(r27["2"], "V_SYS", 2.54)
    sh1.stub_local(r27["1"], "Q6_G", 2.54)

    sw1 = sh1.place(S["SLIDE"], "SW1", "MSK12C02 PWR", 386.08, 86.36, ref_offset=(0, -11.43), val_offset=(0, 11.43))
    sh1.stub_local(sw1["2"], "Q6_G", 5.08)
    sh1.stub_global(sw1["3"], "GND", 3.81, S["GND"])
    sh1.no_connect(sw1["1"][0], sw1["1"][1])
    sh1.stub_global(sw1["4"], "GND", 3.81, S["GND"])

    # --- 1D: SY8089AAAC 2A Synchronous Buck (3.327V) ---
    sh1.box(15.24, 124.46, 152.4, 111.76, "1D. 3.3V 2A Synchronous Buck (SY8089AAAC, 3.327V)")
    u3 = sh1.place(S["SY8089"], "U3", "SY8089AAAC", 63.5, 170.18, ref_offset=(0, -10.16), val_offset=(0, 10.16))
    sh1.stub_global(u3["4"], "V_SYS_SW", 5.08)
    sh1.stub_global(u3["2"], "GND", 3.81, S["GND"])
    sh1.stub_local(u3["1"], "BUCK_EN", 5.08)
    sh1.stub_local(u3["3"], "BUCK_LX", 5.08)
    sh1.stub_local(u3["5"], "BUCK_FB", 5.08)

    r9 = sh1.place(S["R100K"], "R9", "100k", 33.02, 154.94, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(r9["2"], "V_SYS_SW", 2.54)
    sh1.stub_local(r9["1"], "BUCK_EN", 2.54)

    c5 = sh1.place(S["C10U"], "C5", "10uF 25V", 33.02, 200.66, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(c5["2"], "V_SYS_SW", 2.54)
    sh1.stub_global(c5["1"], "GND", 2.54, S["GND"])

    c6 = sh1.place(S["C100N"], "C6", "100nF", 50.8, 200.66, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(c6["2"], "V_SYS_SW", 2.54)
    sh1.stub_global(c6["1"], "GND", 2.54, S["GND"])

    l1 = sh1.place(S["L2U2"], "L1", "2.2uH 3A+", 101.6, 152.4, rot=0, ref_offset=(0, -4.5), val_offset=(0, 4.5))
    sh1.stub_local(l1["1"], "BUCK_LX", 3.81)
    sh1.stub_global(l1["2"], "3V3_SYS", 5.08)

    r10 = sh1.place(S["R100K"], "R10", "100k 1%", 96.52, 185.42, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(r10["2"], "3V3_SYS", 2.54)
    sh1.stub_local(r10["1"], "BUCK_FB", 2.54)

    cff1 = sh1.place(S["C22P"], "C30", "22pF FF", 114.3, 185.42, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(cff1["2"], "3V3_SYS", 2.54)
    sh1.stub_local(cff1["1"], "BUCK_FB", 2.54)

    r15 = sh1.place(S["R22K"], "R15", "22k 1%", 96.52, 215.9, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_local(r15["2"], "BUCK_FB", 2.54)
    sh1.stub_global(r15["1"], "GND", 2.54, S["GND"])

    for ref, sym_k, val, cx in [
        ("C19", "C22U", "22uF", 132.08),
        ("C20", "C22U", "22uF", 144.78),
        ("C7", "C100N", "100nF", 157.48),
    ]:
        c = sh1.place(S[sym_k], ref, val, cx, 187.96, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
        sh1.stub_global(c["2"], "3V3_SYS", 2.54)
        sh1.stub_global(c["1"], "GND", 2.54, S["GND"])

    # --- 1E: Controllable 3V3_EXT Soft-Start Switch & Auto-Gated VSYS_LED ---
    sh1.box(175.26, 124.46, 124.46, 111.76, "1E. Switchable 3V3_EXT (Soft-Start) & VSYS_LED")
    q2 = sh1.place(S["AO3401"], "Q2", "AO3401A", 210.82, 152.4, rot=0, ref_offset=(6.35, -3.81), val_offset=(6.35, 3.81))
    sh1.stub_global(q2["2"], "3V3_SYS", 3.81)
    sh1.stub_global(q2["3"], "3V3_EXT", 3.81)
    sh1.stub_local(q2["1"], "Q2_G", 5.08)

    r11 = sh1.place(S["R100K"], "R11", "100k", 187.96, 149.86, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(r11["2"], "3V3_SYS", 2.54)
    sh1.stub_local(r11["1"], "Q2_G", 2.54)

    c9 = sh1.place(S["C100N"], "C9", "100nF SS", 187.96, 177.8, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(c9["2"], "3V3_SYS", 2.54)
    sh1.stub_local(c9["1"], "Q2_G", 2.54)

    r16 = sh1.place(S["R10K"], "R16", "10k", 220.98, 177.8, rot=0, ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sh1.stub_local(r16["1"], "Q2_G", 3.81)
    sh1.stub_global(r16["2"], "EXT_PWR_EN_N", 5.08)

    c21 = sh1.place(S["C22U"], "C21", "22uF", 254.0, 152.4, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(c21["2"], "3V3_EXT", 2.54)
    sh1.stub_global(c21["1"], "GND", 2.54, S["GND"])

    c8 = sh1.place(S["C100N"], "C8", "100nF", 271.78, 152.4, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(c8["2"], "3V3_EXT", 2.54)
    sh1.stub_global(c8["1"], "GND", 2.54, S["GND"])

    q5 = sh1.place(S["2N7002"], "Q5", "2N7002", 200.66, 210.82, rot=0, ref_offset=(5.08, -3.81), val_offset=(5.08, 3.81))
    sh1.stub_global(q5["1"], "3V3_EXT", 3.81)
    sh1.stub_global(q5["2"], "GND", 2.54, S["GND"])
    sh1.stub_local(q5["3"], "Q5_D", 2.54)

    r17 = sh1.place(S["R10K"], "R17", "10k", 228.6, 208.28, rot=0, ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sh1.stub_local(r17["1"], "Q5_D", 3.81)
    sh1.stub_local(r17["2"], "Q4_G", 3.81)

    q4 = sh1.place(S["AO3401"], "Q4", "AO3401A", 261.62, 208.28, rot=0, ref_offset=(5.08, -3.81), val_offset=(5.08, 3.81))
    sh1.stub_local(q4["1"], "Q4_G", 3.81)
    sh1.stub_global(q4["2"], "V_SYS_SW", 3.81)
    sh1.stub_global(q4["3"], "VSYS_LED", 3.81)

    r12 = sh1.place(S["R100K"], "R12", "100k", 281.94, 187.96, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(r12["2"], "V_SYS_SW", 2.54)
    sh1.stub_local(r12["1"], "Q4_G", 2.54)

    c10 = sh1.place(S["C100N"], "C10", "100nF", 281.94, 220.98, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(c10["2"], "VSYS_LED", 2.54)
    sh1.stub_global(c10["1"], "GND", 2.54, S["GND"])

    # --- 1F: Zero-Leakage VSYS_ADC & Isolated Digital USB_DET_N ---
    sh1.box(307.34, 124.46, 101.6, 111.76, "1F. Battery ADC & Isolated USB Detect")
    r13 = sh1.place(S["R100K"], "R13", "100k 1%", 330.2, 149.86, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(r13["2"], "V_SYS_SW", 2.54)
    sh1.stub_global(r13["1"], "VSYS_ADC", 2.54)

    r14 = sh1.place(S["R100K"], "R14", "100k 1%", 330.2, 185.42, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(r14["2"], "VSYS_ADC", 2.54)
    sh1.stub_global(r14["1"], "GND", 2.54, S["GND"])

    c11 = sh1.place(S["C100N"], "C11", "100nF", 358.14, 185.42, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(c11["2"], "VSYS_ADC", 2.54)
    sh1.stub_global(c11["1"], "GND", 2.54, S["GND"])

    r23 = sh1.place(S["R100K"], "R23", "100k", 322.58, 210.82, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_global(r23["2"], "VBUS_5V", 2.54)
    sh1.stub_local(r23["1"], "USB_DET_G", 2.54)

    r24 = sh1.place(S["R100K"], "R24", "100k", 345.44, 210.82, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh1.stub_local(r24["2"], "USB_DET_G", 2.54)
    sh1.stub_global(r24["1"], "GND", 2.54, S["GND"])

    q3 = sh1.place(S["2N7002"], "Q3", "2N7002", 381.0, 210.82, rot=0, ref_offset=(5.08, -3.81), val_offset=(5.08, 3.81))
    sh1.stub_local(q3["1"], "USB_DET_G", 3.81)
    sh1.stub_global(q3["2"], "GND", 2.54, S["GND"])
    sh1.stub_global(q3["3"], "USB_DET_N", 3.81)

    # =========================================================================
    # SHEET 2: mcu.kicad_sch (A3)
    # =========================================================================
    sh2 = SheetBuilder("mcu.kicad_sch", "02 ESP32-S3-WROOM-1-N16R8 Core", mcu_u, root_u, paper="A3")
    sh2.box(106.68, 22.86, 165.1, 154.94, "2A. ESP32-S3-WROOM-1-N16R8 Main Controller")
    u1 = sh2.place(S["ESP32"], "U1", "ESP32-S3-WROOM-1-N16R8", 187.96, 86.36, ref_offset=(0, -25.4), val_offset=(0, -20.32))

    mcu_map = {
        "1": "GND", "40": "GND", "41": "GND",
        "2": "3V3_SYS",
        "3": "ESP_EN",
        "4": "KEY1", "5": "KEY2", "6": "KEY3", "7": "ENC_SW",
        "8": "LCD_RST", "9": "LCD_BL", "10": "EXP_UART_TX", "11": "EXP_UART_RX",
        "12": "I2C_SDA", "13": "USB_DM", "14": "USB_DP",
        "15": "I2S_DIN",
        "17": "I2C_SCL", "18": "LCD_CS", "19": "SPI_MOSI", "20": "SPI_SCK",
        "21": "SPI_MISO", "22": "LCD_DC", "23": "EXT_PWR_EN_N",
        "24": "ENC_A", "25": "ENC_B",
        "27": "BTN_BOOT",
        "31": "RGB_DATA", "32": "EXP_SPI_CS", "33": "I2S_BCLK",
        "34": "I2S_WS", "35": "I2S_DOUT",
        "38": "USB_DET_N", "39": "VSYS_ADC",
    }
    nc_pins = ["16", "26", "28", "29", "30", "36", "37"]

    for pnum, net in mcu_map.items():
        if int(pnum) in range(15, 26):
            stub_len = 5.08 if (int(pnum) % 2 == 0) else 15.24
        elif net == "ESP_EN":
            stub_len = 13.97
        else:
            stub_len = 7.62
        if net in ("ESP_EN", "BTN_BOOT"):
            sh2.stub_local(u1[pnum], net, stub_len)
        else:
            sh2.stub_global(u1[pnum], net, stub_len, S["GND"])

    for pnum in nc_pins:
        sh2.no_connect(u1[pnum][0], u1[pnum][1])

    sh2.note(
        111.76, 157.48,
        "RESERVED / NC GUARDRAILS (enforced by spec/pins.yaml):\n"
        "* IO35/36/37 (pins 28-30): Internal 8MB Octal PSRAM - DO NOT CONNECT\n"
        "* IO45/46 (pins 26,16): Boot strapping pins - left NC\n"
        "* Place PCB antenna edge overhanging board outline with 100% copper keepout!",
        size=1.3,
    )

    sh2.box(20.32, 22.86, 76.2, 114.3, "2B. Reset (EN) & Boot Buttons")
    r18 = sh2.place(S["R10K"], "R18", "10k", 45.72, 48.26, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh2.stub_global(r18["2"], "3V3_SYS", 2.54)
    sh2.stub_local(r18["1"], "ESP_EN", 2.54)

    c15 = sh2.place(S["C100N"], "C15", "100nF", 68.58, 48.26, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh2.stub_local(c15["2"], "ESP_EN", 2.54)
    sh2.stub_global(c15["1"], "GND", 2.54, S["GND"])

    sw2 = sh2.place(S["TACT"], "SW2", "RST", 53.34, 81.28, ref_offset=(0, -7.62), val_offset=(0, 8.89))
    sh2.stub_local(sw2["1"], "ESP_EN", 3.81)
    sh2.no_connect(sw2["2"][0], sw2["2"][1])
    sh2.stub_global(sw2["3"], "GND", 3.81, S["GND"])
    sh2.no_connect(sw2["4"][0], sw2["4"][1])

    sw3 = sh2.place(S["TACT"], "SW3", "BOOT (IO0)", 53.34, 114.3, ref_offset=(0, -7.62), val_offset=(0, 8.89))
    sh2.stub_local(sw3["1"], "BTN_BOOT", 3.81)
    sh2.no_connect(sw3["2"][0], sw3["2"][1])
    sh2.stub_global(sw3["3"], "GND", 3.81, S["GND"])
    sh2.no_connect(sw3["4"][0], sw3["4"][1])

    sh2.box(281.94, 22.86, 96.52, 76.2, "2C. ESP32-S3 Local Decoupling")
    for ref, sym_k, val, cx in [
        ("C12", "C10U", "10uF 25V", 304.8),
        ("C13", "C100N", "100nF", 330.2),
        ("C14", "C100N", "100nF", 355.6),
    ]:
        c = sh2.place(S[sym_k], ref, val, cx, 58.42, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
        sh2.stub_global(c["2"], "3V3_SYS", 2.54)
        sh2.stub_global(c["1"], "GND", 2.54, S["GND"])

    # =========================================================================
    # SHEET 3: peripherals.kicad_sch (A3)
    # =========================================================================
    sh3 = SheetBuilder("peripherals.kicad_sch", "03 Display, Input, Sensor & Expansion Bus", per_u, root_u, paper="A3")

    sh3.box(15.24, 17.78, 88.9, 88.9, "3A. 1.69-inch IPS Display (ST7789 SPI)")
    j_lcd = sh3.place(
        S["CONN_1X8"], "J5", "1.69_IPS_ST7789", 58.42, 60.96,
        footprint="Connector_PinSocket_2.54mm:PinSocket_1x08_P2.54mm_Vertical", lcsc="DNP_THT_1x8",
        ref_offset=(-5.08, -13.97), val_offset=(-5.08, 15.24),
    )
    lcd_nets = ["GND", "3V3_EXT", "SPI_SCK", "SPI_MOSI", "LCD_RST", "LCD_DC", "LCD_CS", "LCD_BL"]
    for idx, net in enumerate(lcd_nets, start=1):
        sh3.stub_global(j_lcd[str(idx)], net, 6.35, S["GND"])

    r19 = sh3.place(S["R10K"], "R19", "10k BL_PD", 83.82, 48.26, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh3.stub_global(r19["2"], "LCD_BL", 2.54)
    sh3.stub_global(r19["1"], "GND", 2.54, S["GND"])

    c16 = sh3.place(S["C100N"], "C16", "100nF", 83.82, 81.28, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh3.stub_global(c16["2"], "3V3_EXT", 2.54)
    sh3.stub_global(c16["1"], "GND", 2.54, S["GND"])

    sh3.box(111.76, 17.78, 134.62, 88.9, "3B. EC11 Rotary Encoder & Hardware RC Debounce")
    enc1 = sh3.place(S["EC11"], "ENC1", "EC11E18244A5", 137.16, 63.5, ref_offset=(-12.7, -12.7), val_offset=(-12.7, -8.89))
    sh3.stub_local(enc1["A"], "ENC_A_RAW", 5.08)
    sh3.stub_local(enc1["B"], "ENC_B_RAW", 5.08)
    sh3.stub_global(enc1["C"], "GND", 2.54, S["GND"])
    sh3.stub_global(enc1["D"], "ENC_SW", 3.81)
    sh3.stub_global(enc1["E"], "GND", 2.54, S["GND"])
    sh3.stub_global(enc1["6"], "GND", 2.54, S["GND"])
    sh3.stub_global(enc1["7"], "GND", 2.54, S["GND"])

    c22 = sh3.place(S["C100N"], "C22", "100nF", 157.48, 45.72, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh3.stub_global(c22["2"], "ENC_SW", 2.54)
    sh3.stub_global(c22["1"], "GND", 2.54, S["GND"])

    r20 = sh3.place(S["R10K"], "R20", "10k", 180.34, 43.18, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh3.stub_global(r20["2"], "3V3_SYS", 2.54)
    sh3.stub_local(r20["1"], "ENC_A_RAW", 2.54)
    r21 = sh3.place(S["R10K"], "R21", "10k", 205.74, 45.72, rot=0, ref_offset=(-2.54, -3.81), val_offset=(-2.54, 3.81))
    sh3.stub_local(r21["1"], "ENC_A_RAW", 3.81)
    sh3.stub_global(r21["2"], "ENC_A", 3.81)
    c17 = sh3.place(S["C100N"], "C17", "100nF", 228.6, 45.72, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh3.stub_global(c17["2"], "ENC_A", 2.54)
    sh3.stub_global(c17["1"], "GND", 2.54, S["GND"])

    r22 = sh3.place(S["R10K"], "R22", "10k", 180.34, 81.28, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh3.stub_global(r22["2"], "3V3_SYS", 2.54)
    sh3.stub_local(r22["1"], "ENC_B_RAW", 2.54)
    r25 = sh3.place(S["R10K"], "R25", "10k", 205.74, 83.82, rot=0, ref_offset=(-2.54, -3.81), val_offset=(-2.54, 3.81))
    sh3.stub_local(r25["1"], "ENC_B_RAW", 3.81)
    sh3.stub_global(r25["2"], "ENC_B", 3.81)
    c18 = sh3.place(S["C100N"], "C18", "100nF", 228.6, 83.82, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh3.stub_global(c18["2"], "ENC_B", 2.54)
    sh3.stub_global(c18["1"], "GND", 2.54, S["GND"])

    sh3.box(254.0, 17.78, 149.86, 88.9, "3C. 3x MX 5-Pin Hot-Swap Keys (Active-LOW)")
    for idx, (kx, net, cref) in enumerate([
        (279.4, "KEY1", "C23"),
        (327.66, "KEY2", "C24"),
        (375.92, "KEY3", "C25"),
    ], start=1):
        k = sh3.place(S["KAILH"], f"K{idx}", f"KEY{idx}_MX", kx, 50.8, lcsc="C41430893", ref_offset=(0, -7.62), val_offset=(0, 7.62))
        sh3.stub_global(k["1"], net, 5.08)
        sh3.stub_global(k["2"], "GND", 3.81, S["GND"])
        ck = sh3.place(S["C100N"], cref, "100nF", kx + 10.16, 83.82, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
        sh3.stub_global(ck["2"], net, 2.54)
        sh3.stub_global(ck["1"], "GND", 2.54, S["GND"])

    sh3.box(15.24, 119.38, 144.78, 111.76, "3D. 3x WS2812C-2020-V6 RGB Status Bar (VSYS_LED)")
    led_positions = [
        (40.64, "LED1", "C26", "RGB_DATA", "RGB_D12"),
        (88.90, "LED2", "C27", "RGB_D12", "RGB_D23"),
        (137.16, "LED3", "C28", "RGB_D23", None),
    ]
    for lx, lref, cref, din, dout in led_positions:
        ld = sh3.place(S["WS2812"], lref, "WS2812C-2020-V6", lx, 154.94, lcsc="C55109522", ref_offset=(-5.08, -7.62), val_offset=(-6.35, 7.62))
        sh3.stub_global(ld["4"], "VSYS_LED", 3.81)
        sh3.stub_global(ld["2"], "GND", 2.54, S["GND"])
        if din == "RGB_DATA":
            sh3.stub_global(ld["3"], din, 3.81)
        else:
            sh3.stub_local(ld["3"], din, 3.81)
        if dout:
            sh3.stub_local(ld["1"], dout, 3.81)
        else:
            sh3.no_connect(ld["1"][0], ld["1"][1])
        cl = sh3.place(S["C100N"], cref, "100nF", lx, 200.66, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
        sh3.stub_global(cl["2"], "VSYS_LED", 2.54)
        sh3.stub_global(cl["1"], "GND", 2.54, S["GND"])

    sh3.box(165.1, 119.38, 121.92, 111.76, "3E. SHT40-BD1B (0x45) + I2C Pull-ups + Dual Qwiic")
    u5 = sh3.place(S["SHT40"], "U5", "SHT40-BD1B (0x45)", 198.12, 149.86, ref_offset=(-6.35, -8.89), val_offset=(-6.35, 8.89))
    sh3.stub_global(u5["1"], "I2C_SDA", 5.08)
    sh3.stub_global(u5["2"], "I2C_SCL", 5.08)
    sh3.stub_global(u5["3"], "3V3_EXT", 5.08)
    sh3.stub_global(u5["4"], "GND", 3.81, S["GND"])
    sh3.stub_global(u5["5"], "GND", 3.81, S["GND"])

    c29 = sh3.place(S["C100N"], "C29", "100nF", 236.22, 149.86, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh3.stub_global(c29["2"], "3V3_EXT", 2.54)
    sh3.stub_global(c29["1"], "GND", 2.54, S["GND"])

    r6 = sh3.place(S["R4K7"], "R6", "4.7k SDA", 254.0, 149.86, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh3.stub_global(r6["2"], "3V3_EXT", 2.54)
    sh3.stub_global(r6["1"], "I2C_SDA", 2.54)

    r7 = sh3.place(S["R4K7"], "R7", "4.7k SCL", 271.78, 149.86, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh3.stub_global(r7["2"], "3V3_EXT", 2.54)
    sh3.stub_global(r7["1"], "I2C_SCL", 2.54)

    for jref, jx in [("J2", 195.58), ("J3", 254.0)]:
        jq = sh3.place(S["QWIIC"], jref, "Qwiic_SH1.0", jx, 203.2, ref_offset=(-5.08, 8.89), val_offset=(-5.08, 12.7))
        sh3.stub_global(jq["1"], "GND", 3.81, S["GND"])
        sh3.stub_global(jq["2"], "3V3_EXT", 6.35)
        sh3.stub_global(jq["3"], "I2C_SDA", 13.97)
        sh3.stub_global(jq["4"], "I2C_SCL", 6.35)
        sh3.stub_global(jq["5"], "GND", 3.81, S["GND"])
        sh3.stub_global(jq["6"], "GND", 3.81, S["GND"])

    sh3.box(292.1, 119.38, 111.76, 111.76, "3F. Rear 16-Pin Backpack Bus (2x8 Standard)")
    j_exp = sh3.place(
        S["CONN_2X8"], "J6", "BACKPACK_2x8", 347.98, 167.64,
        footprint="Connector_PinSocket_2.54mm:PinSocket_2x08_P2.54mm_Vertical", lcsc="DNP_THT_2x8",
        ref_offset=(-5.08, -16.51), val_offset=(-5.08, 17.78),
    )
    backpack_nets = {
        "1": "V_SYS_SW", "2": "3V3_EXT",
        "3": "GND",      "4": "GND",
        "5": "I2C_SDA",  "6": "I2C_SCL",
        "7": "EXP_UART_TX", "8": "EXP_UART_RX",
        "9": "SPI_SCK",  "10": "SPI_MOSI",
        "11": "SPI_MISO","12": "EXP_SPI_CS",
        "13": "I2S_BCLK","14": "I2S_WS",
        "15": "I2S_DOUT","16": "I2S_DIN",
    }
    for pnum, net in backpack_nets.items():
        sh3.stub_global(j_exp[pnum], net, 6.35, S["GND"])

    r26 = sh3.place(S["R10K"], "R26", "10k CS_PU", 312.42, 208.28, rot=90, ref_offset=(2.54, -2.54), val_offset=(2.54, 2.54))
    sh3.stub_global(r26["2"], "3V3_EXT", 2.54)
    sh3.stub_global(r26["1"], "EXP_SPI_CS", 2.54)

    KICAD_OUT_DIR.mkdir(parents=True, exist_ok=True)
    for sh in (root_sh, sh1, sh2, sh3):
        out_path = KICAD_OUT_DIR / sh.filename
        out_path.write_text(sh.render(), encoding="utf-8")
        print(f"[OK] Wrote {out_path.relative_to(ROOT)} ({len(sh.used_libs)} lib symbols)")

    pro_data = {
        "board": {
            "design_settings": {
                "rules": {
                    "min_clearance": 0.1,
                    "min_copper_edge_clearance": 0.3,
                    "min_hole_clearance": 0.25,
                    "min_hole_to_hole": 0.45,
                    "min_track_width": 0.15,
                    "min_via_annular_width": 0.125,
                    "min_via_diameter": 0.5,
                    "min_silk_clearance": 0.1,
                    "min_text_height": 0.8,
                    "min_text_thickness": 0.15,
                },
                "track_widths": [0.0, 0.15, 0.2, 0.3, 0.5, 0.8],
                "via_dimensions": [
                    {"diameter": 0.0, "drill": 0.0},
                    {"diameter": 0.6, "drill": 0.3},
                    {"diameter": 0.5, "drill": 0.3},
                ],
            }
        },
        "meta": {"filename": "deskpod.kicad_pro", "version": 3},
        "net_settings": {
            "classes": [
                {"clearance": 0.12, "name": "Default", "track_width": 0.2, "via_diameter": 0.6, "via_drill": 0.3},
                {"clearance": 0.095, "name": "Power", "track_width": 0.5, "via_diameter": 0.6, "via_drill": 0.3},
                {"clearance": 0.12, "diff_pair_gap": 0.15, "diff_pair_width": 0.2, "name": "USB_DIFF", "track_width": 0.2, "via_diameter": 0.6, "via_drill": 0.3},
            ],
            "netclass_assignments": {
                "/01 Power & Battery/BUCK_LX": ["Power"],
                "/01 Power & Battery/V_SYS": ["Power"],
                "3V3_EXT": ["Power"], "3V3_SYS": ["Power"], "GND": ["Power"],
                "VBUS_5V": ["Power"], "VSYS_LED": ["Power"], "V_BAT": ["Power"],
                "V_SYS": ["Power"], "V_SYS_SW": ["Power"],
                "USB_DM": ["USB_DIFF"], "USB_DP": ["USB_DIFF"],
            },
        },
        "schematic": {"drawing": {"default_line_thickness": 6.0, "default_text_size": 50.0}},
        "sheets": [
            [root_u, "Root"],
            [pwr_u, "01 Power & Battery"],
            [mcu_u, "02 ESP32-S3 Core"],
            [per_u, "03 Peripherals & Bus"],
        ],
    }
    pro_path = KICAD_OUT_DIR / "deskpod.kicad_pro"
    pro_path.write_text(json.dumps(pro_data, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] Wrote {pro_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
