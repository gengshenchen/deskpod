#!/usr/bin/env python3
"""Reproducible Stage 3 PCB build & 4-layer routing pipeline for DeskPod V0.1.

Steps:
  1. Generate clean unrouted 4-layer board + DSN + mechanics/pcb_dims.json (gen_deskpod_pcb.py)
  2. Verify critical mechanical geometry (J6 centered between H5/H6, J4 plug bay open, rear ports out y=0)
  3. Run Freerouting 1.9.0 with In1.Cu (GND) & In2.Cu (3V3_SYS) locked as unbroken power planes
  4. Import Specctra SES back into deskpod.kicad_pcb and fill inner copper zones
  5. Complete deterministic U5 (SHT40 0.8mm-pitch DFN-4) escape routing if left unconnected by autorouter
  6. Run kicad-cli DRC gate (require 0 errors, 0 unconnected items)
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys

import pcbnew

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
GEN_SCRIPT = ROOT / "hardware" / "src" / "gen_deskpod_pcb.py"
PCB_FILE = ROOT / "hardware" / "kicad" / "deskpod.kicad_pcb"
DSN_FILE = ROOT / "build" / "deskpod.dsn"
SES_FILE = ROOT / "build" / "deskpod.ses"
DRC_FILE = ROOT / "build" / "drc.json"
FREEROUTING_JAR = pathlib.Path.home() / "work" / "hardware" / "tools" / "freerouting-1.9.0.jar"


def mm(x: float, y: float) -> pcbnew.VECTOR2I:
    return pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))


def add_track(board: pcbnew.BOARD, net_name: str, layer: int, width_mm: float, pts: list[tuple[float, float]]) -> None:
    net = board.FindNet(net_name)
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        trk = pcbnew.PCB_TRACK(board)
        trk.SetStart(mm(x1, y1))
        trk.SetEnd(mm(x2, y2))
        trk.SetWidth(pcbnew.FromMM(width_mm))
        trk.SetLayer(layer)
        trk.SetNet(net)
        board.Add(trk)


def add_via(board: pcbnew.BOARD, net_name: str, x: float, y: float, dia_mm: float = 0.60, drill_mm: float = 0.30) -> None:
    via = pcbnew.PCB_VIA(board)
    via.SetPosition(mm(x, y))
    via.SetWidth(pcbnew.FromMM(dia_mm))
    via.SetDrill(pcbnew.FromMM(drill_mm))
    via.SetNet(board.FindNet(net_name))
    board.Add(via)


def verify_mechanical_geometry(board: pcbnew.BOARD) -> None:
    j6 = board.FindFootprintByReference("J6")
    pxs = [pcbnew.ToMM(p.GetPosition().x) for p in j6.Pads()]
    pys = [pcbnew.ToMM(p.GetPosition().y) for p in j6.Pads()]
    cx, cy = (min(pxs) + max(pxs)) / 2.0, (min(pys) + max(pys)) / 2.0
    assert abs(cx - 33.0) < 0.05 and abs(cy - 35.0) < 0.05, f"J6 off-center: ({cx:.2f}, {cy:.2f})"

    j4 = board.FindFootprintByReference("J4")
    p1 = [p for p in j4.Pads() if p.GetNumber() == "1"][0]
    p3 = [p for p in j4.Pads() if p.GetNumber() == "3"][0]
    assert pcbnew.ToMM(p3.GetPosition().y) > pcbnew.ToMM(p1.GetPosition().y), "J4 opening does not face +Y!"

    for ref in ("J1", "J2", "J3"):
        fp = board.FindFootprintByReference(ref)
        # Signal pins must be further inside (+Y) than front mechanical anchor/shield pins
        ys = [pcbnew.ToMM(p.GetPosition().y) for p in fp.Pads()]
        assert min(ys) >= 0.9, f"{ref} front pad too close to edge: {min(ys):.2f}"
    print(f"[OK] Mechanical checks passed: J6 centered at ({cx:.2f}, {cy:.2f}), J4 opens +Y, J1-J3 face -Y")


def run_drc() -> dict:
    DRC_FILE.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["kicad-cli", "pcb", "drc", "--format", "json", "--severity-all", "-o", str(DRC_FILE), str(PCB_FILE)],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return json.loads(DRC_FILE.read_text(encoding="utf-8"))


def finish_sht40_escape(board: pcbnew.BOARD, unconn_nets: set[str]) -> bool:
    """Complete fine-pitch 0.8mm U5 (SHT40) escape through the 4.5mm bottom thermal neck
    on F.Cu (avoiding B.Cu pads & milled slots) when Freerouting leaves U5 pads open."""
    changed = False
    if "3V3_EXT" in unconn_nets:
        # C29.2 (76.90, 54.00) -> F.Cu hop above U5 -> U5.3 (77.18, 50.10)
        add_via(board, "3V3_EXT", 76.90, 52.80)
        add_via(board, "3V3_EXT", 77.18, 48.60)
        add_track(board, "3V3_EXT", pcbnew.B_Cu, 0.25, [(76.90, 54.00), (76.90, 52.80)])
        add_track(board, "3V3_EXT", pcbnew.F_Cu, 0.25, [(76.90, 52.80), (76.90, 48.60), (77.18, 48.60)])
        add_track(board, "3V3_EXT", pcbnew.B_Cu, 0.20, [(77.18, 48.60), (77.18, 50.10)])
        changed = True
        print("[FIX] Completed U5.3 (3V3_EXT) escape via F.Cu hop")

    if "I2C_SDA" in unconn_nets:
        # R6.1 (66.50, 48.75) -> F.Cu through bottom neck -> U5.1 (75.82, 50.90)
        add_via(board, "I2C_SDA", 68.20, 48.75)
        add_via(board, "I2C_SDA", 74.30, 51.20)
        add_track(board, "I2C_SDA", pcbnew.B_Cu, 0.18, [(66.50, 48.75), (68.20, 48.75)])
        add_track(board, "I2C_SDA", pcbnew.F_Cu, 0.18, [(68.20, 48.75), (68.20, 52.80), (74.30, 52.80), (74.30, 51.20)])
        add_track(board, "I2C_SDA", pcbnew.B_Cu, 0.16, [(74.30, 51.20), (75.20, 50.90), (75.82, 50.90)])
        changed = True
        print("[FIX] Completed U5.1 (I2C_SDA) escape via F.Cu bottom neck")

    if "I2C_SCL" in unconn_nets:
        # R7.1 (66.50, 53.25) -> F.Cu outer arc around C29 -> U5.2 (75.82, 50.10)
        add_via(board, "I2C_SCL", 68.20, 53.80)
        add_via(board, "I2C_SCL", 75.20, 49.40)
        add_track(board, "I2C_SCL", pcbnew.B_Cu, 0.18, [(66.50, 53.25), (68.20, 53.80)])
        add_track(
            board,
            "I2C_SCL",
            pcbnew.F_Cu,
            0.18,
            [(68.20, 53.80), (68.20, 56.10), (76.10, 56.10), (76.10, 53.80), (75.50, 53.20), (75.50, 51.90), (75.20, 51.60), (75.20, 49.40)],
        )
        add_track(board, "I2C_SCL", pcbnew.B_Cu, 0.16, [(75.20, 49.40), (75.20, 50.10), (75.82, 50.10)])
        changed = True
        print("[FIX] Completed U5.2 (I2C_SCL) escape via F.Cu bottom neck")

    return changed


def main() -> None:
    if not FREEROUTING_JAR.exists():
        raise FileNotFoundError(f"Missing Freerouting JAR: {FREEROUTING_JAR}")

    print("[1/5] Generating 4-layer board & Specctra DSN...")
    subprocess.run([sys.executable, str(GEN_SCRIPT)], check=True)

    board = pcbnew.LoadBoard(str(PCB_FILE))
    verify_mechanical_geometry(board)

    print("[2/5] Running Freerouting 1.9.0 (In1/In2 locked as unbroken planes)...")
    if SES_FILE.exists():
        SES_FILE.unlink()
    cmd = ["java", "-jar", str(FREEROUTING_JAR), "-de", str(DSN_FILE), "-do", str(SES_FILE), "-mp", "65", "-mt", "0", "-da"]
    if not os.environ.get("DISPLAY") and shutil.which("xvfb-run"):
        cmd = ["xvfb-run", "-a"] + cmd
    subprocess.run(cmd, check=True)
    if not SES_FILE.exists():
        raise RuntimeError(f"Freerouting did not produce {SES_FILE}")

    print("[3/5] Importing Specctra SES & filling In1.Cu (GND) / In2.Cu (3V3_SYS) planes...")
    board = pcbnew.LoadBoard(str(PCB_FILE))
    ok = pcbnew.ImportSpecctraSES(board, str(SES_FILE))
    if not ok:
        raise RuntimeError("ImportSpecctraSES returned False")
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(PCB_FILE), board)

    print("[4/5] Running post-route DRC & completing SHT40 fine-pitch escape if needed...")
    drc = run_drc()
    unconn = drc.get("unconnected_items", [])
    unconn_nets = set()
    for item in unconn:
        for it in item.get("items", []):
            desc = it.get("description", "")
            for net_candidate in ("3V3_EXT", "I2C_SDA", "I2C_SCL"):
                if f"[{net_candidate}]" in desc:
                    unconn_nets.add(net_candidate)
    if unconn_nets:
        board = pcbnew.LoadBoard(str(PCB_FILE))
        if finish_sht40_escape(board, unconn_nets):
            pcbnew.ZONE_FILLER(board).Fill(board.Zones())
            pcbnew.SaveBoard(str(PCB_FILE), board)
            drc = run_drc()

    print("[5/5] Final DRC verification...")
    errors = [v for v in drc.get("violations", []) if v.get("severity") == "error"]
    warns = [v for v in drc.get("violations", []) if v.get("severity") == "warning"]
    unconn = drc.get("unconnected_items", [])
    print(f"[RESULT] DRC Errors={len(errors)}, Unconnected={len(unconn)}, Warnings={len(warns)}")
    if errors or unconn:
        for e in errors[:15]:
            print(f"  ERROR [{e['type']}]: {e['description']}")
        for u in unconn[:15]:
            print(f"  UNCONN: {u['description']} -> {[x.get('description') for x in u.get('items', [])]}")
        sys.exit(1)
    print("[OK] DeskPod 4-layer PCB routed cleanly with 0 DRC errors and 0 unconnected items!")


if __name__ == "__main__":
    main()
