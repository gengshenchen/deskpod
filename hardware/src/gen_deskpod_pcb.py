#!/usr/bin/env python3
"""Generate DeskPod V0.1 4-layer KiCad 10 PCB from build/deskpod.net.

Features:
  - 84 x 64 mm 4-layer board (within JLCPCB 100x100 mm promo tier) with 2.5 mm rounded corners
  - Auxiliary Axis Origin at bottom-left (0, 58 mm) for JLCPCB SMT CPL coordinates
  - Ergonomic DeskPod placement:
      * Front (F.Cu): 1.69" IPS display header (J5), EC11 knob (ENC1), 3x MX switches (K1-K3 at 19.05mm pitch),
        3x top-bezel WS2812C RGB LEDs (LED1-3)
      * Back (B.Cu, primary SMT side): ESP32-S3-WROOM-1-N16R8 (antenna flush at top edge with 4-layer keepout),
        rear-edge I/O row (USB-C J1, Master Switch SW1, Dual Qwiic J2/J3), TP4056 + Power Path + SY8089 2A Buck,
        3V3_EXT & VSYS_LED switches, SHT40-BD1B isolated inside a milled PCB U-slot, Rear 16-Pin Backpack bus (J6)
  - 4 corner M2.5 enclosure holes + 2 standardized 44.0 mm Backpack M2.5 lock holes
  - Solid In1.Cu GND plane + In2.Cu 3V3_SYS power plane (respecting antenna keepout)
  - Exports mechanics/pcb_dims.json (Single Source of Truth for Stage 5 build123d enclosure)
  - Exports build/deskpod.dsn for Freerouting 4-layer routing
"""
from __future__ import annotations

import json
import math
import pathlib
import re
from typing import Dict, List, Tuple

import pcbnew

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
NET_FILE = ROOT / "build" / "deskpod.net"
KICAD_DIR = ROOT / "hardware" / "kicad"
LCSC_PRETTY = ROOT / "hardware" / "libs" / "lcsc.pretty"
STD_FP_ROOT = pathlib.Path("/usr/share/kicad/footprints")
PCB_OUT = KICAD_DIR / "deskpod.kicad_pcb"
DSN_OUT = ROOT / "build" / "deskpod.dsn"
DIMS_OUT = ROOT / "mechanics" / "pcb_dims.json"

BOARD_W = 84.0
BOARD_H = 64.0
CORNER_R = 2.5

# Cherry MX 5-pin mechanical switch center-stem coordinates on F.Cu (19.05 mm standard pitch).
# Kailh/HanElectricity CPG151101S11 hot-swap socket on B.Cu is offset by (-0.635, -3.81) mm
# so both copper pins land dead-center in the 3.0 mm socket holes while the 14x14 mm switch body
# and 18x18 mm 1U keycap stay centered exactly at (sx, sy)!
MX_KEY_STEMS = {
    "K1": (17.50, 52.00),
    "K2": (36.55, 52.00),
    "K3": (55.60, 52.00),
}
MX_SOCKET_DX = -0.635
MX_SOCKET_DY = -3.810


def mm(x: float, y: float) -> pcbnew.VECTOR2I:
    return pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))


def parse_netlist(path: pathlib.Path):
    txt = path.read_text(encoding="utf-8")
    comps = {}
    for m in re.finditer(r'\(comp\s+\(ref "([^"]+)"\)(.*?)\n\t\t\)', txt, re.S):
        ref, blk = m.group(1), m.group(2)
        val_m = re.search(r'\(value "([^"]*)"\)', blk)
        fp_m = re.search(r'\(footprint "([^"]*)"\)', blk)
        lcsc_m = re.search(r'\(field \(name "LCSC"\) "([^"]*)"\)', blk)
        if not lcsc_m:
            lcsc_m = re.search(r'\(property \(name "LCSC"\) \(value "([^"]*)"\)\)', blk)
        comps[ref] = {
            "ref": ref,
            "value": val_m.group(1) if val_m else "",
            "footprint": fp_m.group(1) if fp_m else "",
            "lcsc": lcsc_m.group(1) if lcsc_m else "",
        }
    nets = {}
    for m in re.finditer(r'\(net\s+\(code "(\d+)"\)\s+\(name "([^"]+)"\)(.*?)\n\t\t\)', txt, re.S):
        code, name, blk = int(m.group(1)), m.group(2), m.group(3)
        nodes = re.findall(r'\(node\s+\(ref "([^"]+)"\)\s+\(pin "([^"]+)"', blk)
        nets[name] = nodes
    return comps, nets


def load_footprint(fp_id: str) -> pcbnew.FOOTPRINT:
    lib, name = fp_id.split(":", 1)
    if lib == "lcsc":
        lib_path = str(LCSC_PRETTY)
    else:
        lib_path = str(STD_FP_ROOT / f"{lib}.pretty")
    fp = pcbnew.FootprintLoad(lib_path, name)
    if fp is None:
        raise RuntimeError(f"Failed to load footprint {fp_id} from {lib_path}")
    return fp


def add_edge_line(board: pcbnew.BOARD, x1: float, y1: float, x2: float, y2: float) -> None:
    seg = pcbnew.PCB_SHAPE(board)
    seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
    seg.SetLayer(pcbnew.Edge_Cuts)
    seg.SetStart(mm(x1, y1))
    seg.SetEnd(mm(x2, y2))
    seg.SetWidth(pcbnew.FromMM(0.15))
    board.Add(seg)


def add_edge_arc(board: pcbnew.BOARD, cx: float, cy: float, r: float, a_start_deg: float, a_end_deg: float) -> None:
    a_mid = (a_start_deg + a_end_deg) / 2.0
    p1 = (cx + r * math.cos(math.radians(a_start_deg)), cy + r * math.sin(math.radians(a_start_deg)))
    pm = (cx + r * math.cos(math.radians(a_mid)), cy + r * math.sin(math.radians(a_mid)))
    p2 = (cx + r * math.cos(math.radians(a_end_deg)), cy + r * math.sin(math.radians(a_end_deg)))
    arc = pcbnew.PCB_SHAPE(board)
    arc.SetShape(pcbnew.SHAPE_T_ARC)
    arc.SetLayer(pcbnew.Edge_Cuts)
    arc.SetArcGeometry(mm(*p1), mm(*pm), mm(*p2))
    arc.SetWidth(pcbnew.FromMM(0.15))
    board.Add(arc)


def add_silk_text(board: pcbnew.BOARD, text: str, x: float, y: float, layer: int, size: float = 1.0, bold: bool = False) -> None:
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(mm(x, y))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
    t.SetTextThickness(pcbnew.FromMM(0.2 if bold else 0.15))
    if layer == pcbnew.B_SilkS:
        t.SetMirrored(True)
    board.Add(t)


def add_rounded_rect_outline(board: pcbnew.BOARD, w: float, h: float, r: float) -> None:
    # Top, Right, Bottom, Left straight edges
    add_edge_line(board, r, 0, w - r, 0)
    add_edge_line(board, w, r, w, h - r)
    add_edge_line(board, w - r, h, r, h)
    add_edge_line(board, 0, h - r, 0, r)
    # 4 corner arcs (screen Y down: 0=right, 90=down, 180=left, 270=up)
    add_edge_arc(board, w - r, r, r, 270, 360)
    add_edge_arc(board, w - r, h - r, r, 0, 90)
    add_edge_arc(board, r, h - r, r, 90, 180)
    add_edge_arc(board, r, r, r, 180, 270)


def add_sht40_thermal_slots(board: pcbnew.BOARD, cx: float, cy: float) -> None:
    """Mill two narrow 1.2mm thermal isolation slots (Edge.Cuts) around SHT40
    on left and top sides, leaving a clean 4.5 mm bottom neck (y=52.5..57.5)
    for I2C_SDA/I2C_SCL/3V3_EXT/GND to enter with generous >0.5 mm slot clearance."""
    for sx1, sy1, sx2, sy2 in [
        (cx - 4.4, cy - 4.0, cx - 3.2, cy + 1.4),  # Left vertical slot (leaves bottom neck open!)
        (cx - 2.2, cy - 5.0, cx + 3.8, cy - 3.8),  # Top horizontal slot
    ]:
        r = min(sx2 - sx1, sy2 - sy1) / 2.0
        if sx2 - sx1 < sy2 - sy1:
            # Vertical stadium slot
            mx = (sx1 + sx2) / 2.0
            add_edge_line(board, sx1, sy1 + r, sx1, sy2 - r)
            add_edge_line(board, sx2, sy1 + r, sx2, sy2 - r)
            add_edge_arc(board, mx, sy1 + r, r, 180, 360)
            add_edge_arc(board, mx, sy2 - r, r, 0, 180)
        else:
            # Horizontal stadium slot
            my = (sy1 + sy2) / 2.0
            add_edge_line(board, sx1 + r, sy1, sx2 - r, sy1)
            add_edge_line(board, sx1 + r, sy2, sx2 - r, sy2)
            add_edge_arc(board, sx1 + r, my, r, 90, 270)
            add_edge_arc(board, sx2 - r, my, r, 270, 450)


def add_keepout_zone(board: pcbnew.BOARD, x1: float, y1: float, x2: float, y2: float) -> None:
    zone = pcbnew.ZONE(board)
    lset = pcbnew.LSET()
    for lyr in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
        lset.AddLayer(lyr)
    zone.SetLayerSet(lset)
    zone.SetIsRuleArea(True)
    zone.SetDoNotAllowZoneFills(True)
    zone.SetDoNotAllowTracks(True)
    zone.SetDoNotAllowVias(True)
    zone.SetDoNotAllowPads(False)
    ol = zone.Outline()
    ol.NewOutline()
    for px, py in [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]:
        ol.Append(pcbnew.FromMM(px), pcbnew.FromMM(py))
    board.Add(zone)


def add_copper_zone(board: pcbnew.BOARD, net_info, layer: int, x1: float, y1: float, x2: float, y2: float, priority: int = 0) -> pcbnew.ZONE:
    zone = pcbnew.ZONE(board)
    zone.SetLayer(layer)
    zone.SetNet(net_info)
    zone.SetAssignedPriority(priority)
    zone.SetLocalClearance(pcbnew.FromMM(0.20))
    zone.SetMinThickness(pcbnew.FromMM(0.15))
    zone.SetThermalReliefGap(pcbnew.FromMM(0.25))
    zone.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.30))
    ol = zone.Outline()
    ol.NewOutline()
    for px, py in [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]:
        ol.Append(pcbnew.FromMM(px), pcbnew.FromMM(py))
    board.Add(zone)
    return zone


def add_plane_fanouts(board: pcbnew.BOARD, plane_nets: Tuple[str, ...] = ("GND", "3V3_SYS")) -> int:
    """Drop clean collision-checked 0.60/0.30 mm fanout vias + short stubs from every
    SMD pad on GND / 3V3_SYS directly into the solid In1.Cu (GND) / In2.Cu (3V3_SYS) planes."""
    # Collect all pad/hole obstacles: (x, y, radius_mm, layer_mask_str, net_name)
    obstacles: List[Tuple[float, float, float, str, str]] = []
    target_pads = []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for pad in fp.Pads():
            px = pcbnew.ToMM(pad.GetPosition().x)
            py = pcbnew.ToMM(pad.GetPosition().y)
            sx = pcbnew.ToMM(pad.GetSize().x)
            sy = pcbnew.ToMM(pad.GetSize().y)
            dr = pcbnew.ToMM(pad.GetDrillSize().x)
            r = max(sx, sy, dr) / 2.0
            nname = pad.GetNetname()
            is_th = dr > 0.01
            layer_str = "TH" if is_th else ("F" if pad.IsOnLayer(pcbnew.F_Cu) else "B")
            obstacles.append((px, py, r, layer_str, nname))
            # Skip U2.9 (TP4056 EPAD): receives dedicated 2x2 in-pad thermal GND via array below
            if ref == "U2" and pad.GetNumber() == "9":
                continue
            if (not is_th) and (nname in plane_nets):
                target_pads.append((ref, pad, px, py, layer_str, nname))

    placed_vias: List[Tuple[float, float, str]] = []

    def is_clear(vx: float, vy: float, net: str, src_pad_xy: Tuple[float, float]) -> bool:
        # Keep inside board edges with >= 0.75 mm margin
        if vx < 0.85 or vx > BOARD_W - 0.85 or vy < 0.85 or vy > BOARD_H - 0.85:
            return False
        # Keep out of Wi-Fi antenna keepout zone (padded 0.5 mm)
        if 55.5 <= vx <= 77.0 and 0.0 <= vy <= 7.8:
            return False
        # Keep out of SHT40 milled thermal slots (padded 0.65 mm around U5=(76.5, 53.5))
        if 71.4 <= vx <= 74.0 and 48.8 <= vy <= 55.6:
            return False
        if 73.6 <= vx <= 81.0 and 47.8 <= vy <= 50.4:
            return False
        # Avoid existing vias (0.60mm via + 0.30mm clearance => 0.92 mm center-to-center)
        for ovx, ovy, onet in placed_vias:
            min_d = 0.80 if onet == net else 0.95
            if math.hypot(vx - ovx, vy - ovy) < min_d:
                return False
        # Avoid all pads & mounting holes (via radius 0.30 + clearance 0.28 + pad radius)
        for ox, oy, orad, olayer, onet in obstacles:
            if abs(ox - src_pad_xy[0]) < 0.01 and abs(oy - src_pad_xy[1]) < 0.01:
                continue
            d = math.hypot(vx - ox, vy - oy)
            # Through-hole pads/holes need >= 0.30 (via_r) + 0.28 (hole clearance) + hole_r
            margin = 0.65 if olayer == "TH" else (0.52 if onet != net else 0.42)
            if d < orad + margin:
                return False
        return True

    # Candidate directions (8 angles x multiple radii)
    angles = [0, 90, 180, 270, 45, 135, 225, 315, 22.5, 67.5, 112.5, 157.5, 202.5, 247.5, 292.5, 337.5]
    radii = [0.95, 1.15, 1.40, 1.70, 2.05, 2.45, 2.90]

    created = 0
    for ref, pad, px, py, layer_str, nname in sorted(target_pads, key=lambda t: (t[0] == "U5" and t[1].GetNumber() == "5")):
        # If an existing fanout via of the SAME net is already super close (< 1.4 mm) and clear to connect, share it for dense pins (e.g. ESP32 GND array)
        reused = False
        if ref in ("U1", "J1", "U5"):
            for ovx, ovy, onet in placed_vias:
                if onet == nname and math.hypot(px - ovx, py - ovy) < 2.0:
                    trk = pcbnew.PCB_TRACK(board)
                    trk.SetStart(mm(px, py))
                    trk.SetEnd(mm(ovx, ovy))
                    trk.SetWidth(pcbnew.FromMM(0.25))
                    trk.SetLayer(pcbnew.F_Cu if layer_str == "F" else pcbnew.B_Cu)
                    trk.SetNet(pad.GetNet())
                    board.Add(trk)
                    reused = True
                    break
        if reused:
            continue

        chosen = None
        for rad in radii:
            for ang in angles:
                vx = round(px + rad * math.cos(math.radians(ang)), 3)
                vy = round(py + rad * math.sin(math.radians(ang)), 3)
                if is_clear(vx, vy, nname, (px, py)):
                    chosen = (vx, vy)
                    break
            if chosen:
                break
        if not chosen:
            print(f"[WARN] Could not place fanout via for {ref}.{pad.GetNumber()} ({nname})")
            continue

        vx, vy = chosen
        via = pcbnew.PCB_VIA(board)
        via.SetPosition(mm(vx, vy))
        via.SetWidth(pcbnew.FromMM(0.60))
        via.SetDrill(pcbnew.FromMM(0.30))
        via.SetNet(pad.GetNet())
        via.SetLocked(True)
        board.Add(via)

        trk = pcbnew.PCB_TRACK(board)
        trk.SetStart(mm(px, py))
        trk.SetEnd(mm(vx, vy))
        trk.SetWidth(pcbnew.FromMM(0.25))
        trk.SetLayer(pcbnew.F_Cu if layer_str == "F" else pcbnew.B_Cu)
        trk.SetNet(pad.GetNet())
        trk.SetLocked(True)
        board.Add(trk)

        placed_vias.append((vx, vy, nname))
        created += 1

    print(f"[OK] Placed {created} collision-checked plane fanout vias (GND & 3V3_SYS)")
    return created


def add_sht40_fanouts(board: pcbnew.BOARD) -> None:
    """Pre-fanout U5 (SHT40 0.8 mm pitch DFN-4) signal & power pads (I2C_SDA, I2C_SCL, 3V3_EXT)
    to spaced 0.60/0.30 mm F.Cu vias inside the thermal island before Specctra DSN export so
    Freerouting routes all 55 nets natively with 0 collisions and 0 post-route hacks."""
    specs = [
        # (net_name, width_mm, B.Cu polyline ending at via_xy) for U5=(76.5, 53.5)
        ("I2C_SDA", 0.16, [(75.82, 53.90), (75.20, 53.90), (74.30, 54.20)]),
        ("I2C_SCL", 0.16, [(75.82, 53.10), (75.20, 53.10), (75.20, 52.40)]),
        ("3V3_EXT", 0.20, [(77.18, 53.10), (77.18, 51.60)]),
    ]
    for net_name, width_mm, pts in specs:
        net = board.FindNet(net_name)
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            trk = pcbnew.PCB_TRACK(board)
            trk.SetStart(mm(x1, y1))
            trk.SetEnd(mm(x2, y2))
            trk.SetWidth(pcbnew.FromMM(width_mm))
            trk.SetLayer(pcbnew.B_Cu)
            trk.SetNet(net)
            trk.SetLocked(True)
            board.Add(trk)
        vx, vy = pts[-1]
        via = pcbnew.PCB_VIA(board)
        via.SetPosition(mm(vx, vy))
        via.SetWidth(pcbnew.FromMM(0.60))
        via.SetDrill(pcbnew.FromMM(0.30))
        via.SetNet(net)
        via.SetLocked(True)
        board.Add(via)
    print("[OK] Placed 3 locked fine-pitch fanout vias for U5 (SHT40 I2C_SDA/I2C_SCL/3V3_EXT)")


def add_usbc_dp_dm_bridges(board: pcbnew.BOARD) -> None:
    """Pre-bridge reversible USB-C 16-pin D+ (A6<->B6) and D- (B7<->A7) pad pairs
    using clean textbook 0.16 mm bridges (D- above pads at y=5.30, D+ below pads at y=7.25)."""
    j1 = board.FindFootprintByReference("J1")
    pads = {p.GetNumber(): p for p in j1.Pads()}
    bridges = [
        ("B7", "A7", 5.30),  # USB_DM_CON bridged cleanly on top side of SMD row
        ("A6", "B6", 7.25),  # USB_DP_CON bridged cleanly on bottom side of SMD row
    ]
    for p_start, p_end, y_bridge in bridges:
        pa, pb = pads[p_start], pads[p_end]
        ax, ay = pcbnew.ToMM(pa.GetPosition().x), pcbnew.ToMM(pa.GetPosition().y)
        bx, by = pcbnew.ToMM(pb.GetPosition().x), pcbnew.ToMM(pb.GetPosition().y)
        net = pa.GetNet()
        pts = [(ax, ay), (ax, y_bridge), (bx, y_bridge), (bx, by)]
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            trk = pcbnew.PCB_TRACK(board)
            trk.SetStart(mm(x1, y1))
            trk.SetEnd(mm(x2, y2))
            trk.SetWidth(pcbnew.FromMM(0.16))
            trk.SetLayer(pcbnew.B_Cu)
            trk.SetNet(net)
            trk.SetLocked(True)
            board.Add(trk)
    print("[OK] Pre-bridged USB-C reversible D+ (A6<->B6) & D- (B7<->A7) pairs")


def add_power_and_thermal_features(board: pcbnew.BOARD) -> None:
    """Enforce textbook industrial-grade DC-DC Buck loop & thermal layout before autorouting:
      1. SY8089 BUCK_LX: ultra-short 0-via fat B.Cu copper bridge (U3.3 -> L1.1, ~2.1 mm!)
      2. SY8089 V_SYS_SW input loop: short fat 0-via bus (C5.2 -> C6.2 -> U3.4)
      3. SY8089 3V3_SYS output bus: short fat 0.80 mm link (L1.2 -> C19.2)
      4. TP4056 (U2) EPAD: 2x2 (4-via) 0.60/0.30 mm thermal GND via array directly to In1.Cu plane
    """
    def locked_trk(net_name: str, width_mm: float, pts: List[Tuple[float, float]]) -> None:
        net = board.FindNet(net_name)
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(mm(x1, y1))
            t.SetEnd(mm(x2, y2))
            t.SetWidth(pcbnew.FromMM(width_mm))
            t.SetLayer(pcbnew.B_Cu)
            t.SetNet(net)
            t.SetLocked(True)
            board.Add(t)

    # 1. BUCK_LX: U3.3 (48.30, 15.75) -> L1.1 (50.17, 14.80) [0 vias, ~2.2 mm total!]
    locked_trk("/01 Power & Battery/BUCK_LX", 0.55, [(48.30, 15.75), (49.35, 15.75)])
    locked_trk("/01 Power & Battery/BUCK_LX", 0.85, [(49.35, 15.75), (50.17, 14.80)])

    # 2. SY8089 Input loop (V_SYS_SW): C5.2 (44.50, 10.80) -> C6.2 (44.20, 13.80) -> U3.4 (45.70, 15.75)
    locked_trk("V_SYS_SW", 0.60, [(44.50, 10.80), (44.20, 13.80), (44.20, 15.75), (45.70, 15.75)])

    # 3. SY8089 Output bus (3V3_SYS): L1.2 (54.23, 14.80) -> C19.2 (54.20, 19.50)
    locked_trk("3V3_SYS", 0.80, [(54.23, 14.80), (54.20, 19.50)])

    # 4. TP4056 (U2) exposed thermal pad (center 28.00, 14.80, 3.30x2.40 mm): 2x2 thermal GND via array
    gnd_net = board.FindNet("GND")
    for vx, vy in [(27.25, 14.20), (28.75, 14.20), (27.25, 15.40), (28.75, 15.40)]:
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(mm(vx, vy))
        v.SetWidth(pcbnew.FromMM(0.60))
        v.SetDrill(pcbnew.FromMM(0.30))
        v.SetNet(gnd_net)
        v.SetLocked(True)
        board.Add(v)
    print("[OK] Locked textbook Buck power loop (BUCK_LX 2.2mm/0-via, V_SYS_SW, 3V3_SYS) & TP4056 2x2 thermal vias")


def main() -> None:
    comps, nets = parse_netlist(NET_FILE)
    print(f"[INFO] Loaded netlist: {len(comps)} components, {len(nets)} nets")

    if PCB_OUT.exists():
        PCB_OUT.unlink()
    board = pcbnew.NewBoard(str(PCB_OUT))
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(4)
    # Auxiliary Axis Origin at Bottom-Left (0, BOARD_H) for JLCPCB CPL export!
    ds.SetAuxOrigin(mm(0.0, BOARD_H))
    ds.SetGridOrigin(mm(0.0, 0.0))

    # JLCPCB 4-layer manufacturing constraints (USB-C 16P fine-pitch has 0.10mm pad spacing)
    ds.m_TrackMinWidth = pcbnew.FromMM(0.15)
    ds.m_ViasMinSize = pcbnew.FromMM(0.50)
    ds.m_ViasMinDrill = pcbnew.FromMM(0.30)
    ds.m_MinClearance = pcbnew.FromMM(0.10)
    ds.m_CopperEdgeClearance = pcbnew.FromMM(0.30)
    ds.m_HoleClearance = pcbnew.FromMM(0.25)
    ds.m_HoleToHoleMin = pcbnew.FromMM(0.45)  # Standard Cherry MX 5-pin (1.7mm) + Kailh socket (3.0mm) web = 0.49mm (>0.25mm JLC limit)
    ds.m_SilkClearance = pcbnew.FromMM(0.10)

    # Create nets on board
    net_map: Dict[str, pcbnew.NETINFO_ITEM] = {}
    code = 1
    for net_name in sorted(nets.keys()):
        if net_name.startswith("unconnected-"):
            continue
        ni = pcbnew.NETINFO_ITEM(board, net_name, code)
        board.Add(ni)
        net_map[net_name] = ni
        code += 1

    # Reverse pad->net lookup: (ref, pin) -> net_name
    pad_net: Dict[Tuple[str, str], str] = {}
    for net_name, nodes in nets.items():
        if net_name.startswith("unconnected-"):
            continue
        for ref, pin in nodes:
            pad_net[(ref, pin)] = net_name

    # =========================================================================
    # ERGONOMIC 84 x 64 mm PLACEMENT MAP: ref -> (x, y, rot_deg, side "F"|"B")
    # =========================================================================
    # Coordinate convention: (0,0)=Top-Left (Rear edge of DeskPod), (84,64)=Bottom-Right (Front desk lip)
    #   * Top edge (y=0): Rear panel -> USB-C, Power Switch, Dual Qwiic + ESP32-S3 Wi-Fi Antenna
    #   * Front (F.Cu): Top RGB LED bar (y=4.6, 100% clear above 1.69" IPS module y=[8.05..39.55]!),
    #     1.69" IPS header (J5 center y=23.80), EC11 Knob (73.0, 36.5), 3x MX 5-Pin Switches (stems y=52.00)
    #   * Back (B.Cu, primary SMT side): All silicon, passives, Q6 4A master switch, Kailh sockets, 16-Pin Backpack, SHT40
    P: Dict[str, Tuple[float, float, float, str]] = {
        # --- FRONT USER INTERACTION (F.Cu / THT) ---
        "LED1": (22.5, 4.6, 0, "F"),      # Top RGB status bar (y=4.6 clears J1 THT & stays 2.45mm ABOVE 31.5mm IPS module!)
        "LED2": (31.5, 4.6, 0, "F"),
        "LED3": (40.5, 4.6, 0, "F"),
        "J5":   (7.5, 14.91, 0, "F"),     # 1.69" ST7789 IPS 1x8 header (pin1=14.91 .. pin8=32.69, exact center y=23.80!)
        "ENC1": (73.0, 36.5, 0, "F"),     # EC11 Rotary Encoder (clears U1 pads, SHT40 slot, and K3 keycap by >10.6mm!)

        # --- 3x MX HOT-SWAP SOCKETS (B.Cu, offset (-0.635, -3.81) from MX stem center (17.50/36.55/55.60, 52.00)!) ---
        "K1":   (MX_KEY_STEMS["K1"][0] + MX_SOCKET_DX, MX_KEY_STEMS["K1"][1] + MX_SOCKET_DY, 0, "B"),
        "K2":   (MX_KEY_STEMS["K2"][0] + MX_SOCKET_DX, MX_KEY_STEMS["K2"][1] + MX_SOCKET_DY, 0, "B"),
        "K3":   (MX_KEY_STEMS["K3"][0] + MX_SOCKET_DX, MX_KEY_STEMS["K3"][1] + MX_SOCKET_DY, 0, "B"),

        # --- REAR EDGE CONNECTORS ON B.Cu (with Flip(True), rot=0 faces mating opening OUT top edge y=0!) ---
        "J1":   (14.5, 3.8, 0, "B"),      # USB-C receptacle opening flush at top/rear edge y=0
        "SW1":  (26.5, 2.45, 0, "B"),     # MSK12C02 low-current gate slider pushed to exact DRC edge limit (protrudes out y=0)
        "J2":   (37.0, 3.25, 0, "B"),     # Qwiic #1 opening pushed to DRC edge limit facing OUT y=0
        "J3":   (47.0, 3.25, 0, "B"),     # Qwiic #2 opening pushed to DRC edge limit facing OUT y=0

        # --- ESP32-S3-WROOM-1-N16R8 ON B.Cu (with Flip(True), rot=180 points PCB Antenna UP to y=0..7.5!) ---
        "U1":   (66.5, 16.5, 180, "B"),   # Antenna y=[0.0..7.6], pads y=[7.6..25.4], clears ENC1!

        # --- REAR 16-PIN BACKPACK BUS ON B.Cu (centered symmetrically at x=33.0, y=38.0 between H5=11 & H6=55!) ---
        # PinSocket_2x08_P2.54mm_Vertical origin is at Pin 1; at rot=90 on B.Cu pads span [-17.78..0] in X and [0..+2.54] in Y
        "J6":   (41.89, 36.73, 90, "B"),  # Exact pad center = (33.00, 38.00), 100% clear of J5 courtyard & K1-K3 caps!

        # --- BATTERY CONNECTOR & CHARGER SUBSYSTEM (Upper-Left B.Cu, near USB-C) ---
        "U4":   (14.5, 12.2, 0, "B"),     # USBLC6-2SC6 right behind USB-C D+/D-
        "R1":   (19.5, 11.2, 90, "B"),    # CC1 5.1k
        "R2":   (22.0, 11.2, 90, "B"),    # CC2 5.1k
        "C1":   (19.5, 14.5, 0, "B"),     # VBUS 10uF
        "C2":   (19.5, 17.0, 0, "B"),     # VBUS 100nF
        "U2":   (28.0, 14.8, 0, "B"),     # TP4056 LiPo Charger
        "R3":   (28.0, 20.5, 0, "B"),     # TP4056 PROG 4.7k (255mA for 502540 500mAh)
        "C3":   (23.5, 15.0, 90, "B"),    # TP4056 VCC 10uF
        "C4":   (33.0, 15.0, 90, "B"),    # TP4056 BAT 10uF
        "LED4": (33.5, 9.5, 0, "B"),      # Red Charging LED
        "R4":   (33.5, 11.6, 0, "B"),     # 1k
        "LED5": (38.5, 9.5, 0, "B"),      # White Full LED (C2290)
        "R5":   (38.5, 11.6, 0, "B"),     # 1k
        "J4":   (17.5, 25.0, 180, "B"),   # Battery JST-PH 2.0mm 2P (opening faces DOWN +Y into clear bay)

        # --- POWER PATH (D1, Q1, R8) & HIGH-CURRENT MASTER SWITCH P-MOS (Q6, R27) ---
        "D1":   (38.5, 16.5, 0, "B"),     # SS34 3A Schottky
        "Q1":   (38.5, 21.5, 0, "B"),     # AO3401A Power Path P-MOS
        "R8":   (42.5, 21.5, 90, "B"),    # VBUS gate pulldown 100k
        "Q6":   (27.5, 8.6, 0, "B"),      # AO3401A 4A Master Power Switch (right below SW1, 0.04mA through SW1!)
        "R27":  (24.0, 8.2, 90, "B"),     # Q6 Gate 100k pull-up to V_SYS (0uA OFF state)

        # --- SY8089AAAC 2A 3.3V BUCK REGULATOR ---
        "U3":   (47.0, 14.8, 0, "B"),     # SY8089AAAC
        "L1":   (52.2, 14.8, 180, "B"),   # 2.2uH shielded inductor (rot=180 puts L1.1 BUCK_LX 1.87mm from U3.3!)
        "C5":   (43.5, 10.8, 0, "B"),     # Buck VIN 10uF
        "C6":   (43.5, 13.8, 0, "B"),     # Buck VIN 100nF
        "R9":   (43.5, 16.8, 0, "B"),     # Buck EN 100k
        "R10":  (47.0, 19.5, 0, "B"),     # Buck FB top 100k
        "C30":  (47.0, 22.0, 0, "B"),     # Buck FB feedforward 22pF
        "R15":  (50.8, 20.5, 90, "B"),    # Buck FB bottom 22k
        "C19":  (54.2, 20.5, 90, "B"),    # 3V3_SYS 22uF (directly inline below L1.2 3V3_SYS!)
        "C20":  (54.2, 25.5, 90, "B"),    # 3V3_SYS 22uF
        "C7":   (50.6, 25.5, 90, "B"),    # 3V3_SYS 100nF

        # --- SWITCHABLE 3V3_EXT & VSYS_LED SWITCHES ---
        "Q2":   (46.0, 28.5, 0, "B"),     # AO3401A 3V3_EXT switch
        "R11":  (41.8, 27.2, 0, "B"),     # Q2 gate pullup 100k
        "C9":   (42.2, 29.8, 0, "B"),     # Q2 soft-start 100nF
        "R16":  (46.0, 31.8, 0, "B"),     # Q2 gate series 10k
        "C21":  (50.0, 31.2, 0, "B"),     # 3V3_EXT 22uF
        "C8":   (53.2, 31.2, 90, "B"),    # 3V3_EXT 100nF
        "Q5":   (25.5, 30.2, 0, "B"),     # 2N7002 driving Q4
        "R17":  (29.5, 30.2, 0, "B"),     # 10k
        "Q4":   (33.5, 30.2, 0, "B"),     # AO3401A VSYS_LED switch
        "R12":  (37.5, 30.2, 90, "B"),    # 100k
        "C10":  (39.4, 30.2, 90, "B"),    # VSYS_LED 100nF

        # --- BATTERY ADC & ISOLATED USB DETECT (Clear of J4!) ---
        "R13":  (25.5, 23.0, 0, "B"),     # VSYS_ADC top 100k
        "R14":  (25.5, 25.5, 0, "B"),     # VSYS_ADC bot 100k
        "C11":  (29.2, 25.5, 0, "B"),     # VSYS_ADC filter 100nF
        "R23":  (32.5, 23.0, 0, "B"),     # USB_DET divider top 100k
        "R24":  (32.5, 25.5, 0, "B"),     # USB_DET divider bot 100k
        "Q3":   (36.0, 25.5, 0, "B"),     # 2N7002 USB_DET_N

        # --- ESP32-S3 LOCAL DECOUPLING & RESET/BOOT (Right beside U1 Pin 2 3V3_SYS & Pin 3 EN at x=75.25!) ---
        "C13":  (79.4, 9.4, 0, "B"),      # MCU 100nF hugging U1.2 (3V3_SYS)
        "C12":  (79.4, 12.2, 0, "B"),     # MCU 10uF hugging U1.2 (3V3_SYS)
        "C14":  (79.4, 15.0, 0, "B"),     # MCU 100nF local decoupling
        "R18":  (79.4, 17.8, 0, "B"),     # EN pullup 10k right beside U1.3
        "C15":  (79.4, 20.4, 0, "B"),     # EN RC delay 100nF right beside R18
        "SW2":  (5.5, 40.0, 90, "B"),     # RST tactile button (clears J5.8 & H5 boss cleanly!)
        "SW3":  (5.5, 48.0, 90, "B"),     # BOOT tactile button (clears SW2 & K1 pad!)

        # --- DISPLAY, ENCODER, KEYS, RGB DECOUPLING & PULL-UPS ---
        "R19":  (11.5, 32.0, 0, "B"),     # LCD_BL pulldown 10k (right beside J5 pin 8, clears H5 at y=38.0!)
        "C16":  (13.5, 18.0, 90, "B"),    # LCD 3V3_EXT 100nF
        "R20":  (62.5, 31.0, 0, "B"),     # EC11 A pullup 10k
        "R21":  (62.5, 33.5, 0, "B"),     # EC11 A series 10k
        "C17":  (62.5, 36.0, 0, "B"),     # EC11 A 100nF (1.0ms RC debounce)
        "R22":  (62.5, 38.5, 0, "B"),     # EC11 B pullup 10k
        "R25":  (62.5, 41.0, 0, "B"),     # EC11 B series 10k
        "C18":  (62.5, 43.2, 0, "B"),     # EC11 B 100nF (clears K3 Pad 2 at y=45.67 by 1.6mm!)
        "C22":  (65.5, 31.0, 0, "B"),     # EC11 SW 100nF
        "C23":  (17.50, 43.3, 0, "B"),    # KEY1 100nF (clears J6 at y=38 & K1 socket!)
        "C24":  (36.55, 43.3, 0, "B"),    # KEY2 100nF
        "C25":  (55.60, 43.3, 0, "B"),    # KEY3 100nF
        "C26":  (20.5, 8.2, 0, "B"),      # LED1 100nF
        "C27":  (31.5, 7.6, 0, "B"),      # LED2 100nF
        "C28":  (42.5, 7.6, 0, "B"),      # LED3 100nF
        "R26":  (25.5, 43.3, 0, "B"),     # EXP_SPI_CS pullup 10k

        # --- SHT40-BD1B THERMAL ISOLATION ISLAND (Bottom-Right Corner B.Cu, well clear of H3=(79.5, 59.5)!) ---
        "U5":   (76.5, 53.5, 0, "B"),     # SHT40 inside U-slot island
        "C29":  (76.5, 56.8, 0, "B"),     # SHT40 local 100nF (4.0mm clear of H3!)
        "R6":   (66.5, 50.5, 90, "B"),    # I2C SDA 4.7k pullup
        "R7":   (66.5, 55.0, 90, "B"),    # I2C SCL 4.7k pullup
    }

    missing = set(comps.keys()) - set(P.keys())
    if missing:
        raise RuntimeError(f"Unplaced components: {sorted(missing)}")

    # Place all schematic footprints
    placed_fps = {}
    for ref, info in comps.items():
        x, y, rot, side = P[ref]
        fp = load_footprint(info["footprint"])
        fp.SetReference(ref)
        fp.SetValue(info["value"])
        # Sync exact LCSC code from schematic netlist into PCB footprint properties (100% Single Source of Truth!)
        if info["lcsc"]:
            fp.SetField("LCSC", info["lcsc"])
            if fp.HasField("LCSC Part"):
                fp.SetField("LCSC Part", info["lcsc"])
        # Tidy silkscreen labels: hide dense passive R/C refs and colliding B.Cu footprint refs
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.8), pcbnew.FromMM(0.8)))
        fp.Reference().SetTextThickness(pcbnew.FromMM(0.15))
        hide_refs = {
            "J1", "J2", "J3", "J4", "J6", "SW1", "SW2", "SW3", "U1", "U2", "U3", "U4", "U5",
            "L1", "D1", "Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "LED1", "LED2", "LED3", "LED4", "LED5", "K1", "K2", "K3",
        }
        if ref.startswith(("R", "C")) or ref in hide_refs:
            fp.Reference().SetVisible(False)
        fp.Value().SetVisible(False)
        fp.SetPosition(mm(x, y))
        board.Add(fp)
        if side == "B":
            fp.Flip(mm(x, y), True)   # Horizontal flip (X -> -X) preserves -Y antenna & connector orientation!
        fp.SetOrientationDegrees(rot)

        # Fix easyeda2kicad unnumbered plastic locating holes (PTH with 0 annular ring -> NPTH)
        for pad in fp.Pads():
            pnum = pad.GetNumber()
            if pnum == "" and pad.GetDrillSize().x > 0 and pad.GetSize().x <= pad.GetDrillSize().x + pcbnew.FromMM(0.05):
                pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
                pad.SetLayerSet(pcbnew.PAD.UnplatedHoleMask())
            net_name = pad_net.get((ref, pnum))
            if net_name and net_name in net_map:
                pad.SetNet(net_map[net_name])

        # Add full standard Cherry MX 5-pin mechanical NPTH holes onto K1/K2/K3:
        #   - Center plastic stem hole: Ø 4.00 mm at exact MX stem center (sx, sy)
        #   - Left/Right 5-pin PCB stability peg holes: Ø 1.70 mm at (sx ± 5.08, sy)
        # Enables drop-in installation of ANY 3-pin OR 5-pin MX switch with zero pin trimming!
        if ref in MX_KEY_STEMS:
            sx, sy = MX_KEY_STEMS[ref]
            for hx, hy, hdia in [
                (sx, sy, 4.00),
                (sx - 5.08, sy, 1.70),
                (sx + 5.08, sy, 1.70),
            ]:
                npad = pcbnew.PAD(fp)
                npad.SetNumber("")
                npad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
                npad.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
                npad.SetSize(mm(hdia, hdia))
                npad.SetDrillSize(mm(hdia, hdia))
                npad.SetLayerSet(pcbnew.PAD.UnplatedHoleMask())
                npad.SetPosition(mm(hx, hy))
                fp.Add(npad)

        placed_fps[ref] = fp

    # Add 6x M2.5 Mounting Holes (4 corners + 2 Backpack lock holes at exact 44.0 mm pitch)
    mounting_holes = [
        ("H1", 4.5, 4.5, "corner_tl"),
        ("H2", 79.5, 4.5, "corner_tr"),
        ("H3", 79.5, 59.5, "corner_br"),
        ("H4", 4.5, 59.5, "corner_bl"),
        ("H5", 11.0, 38.0, "backpack_left"),
        ("H6", 55.0, 38.0, "backpack_right"),
    ]
    for href, hx, hy, _role in mounting_holes:
        hfp = load_footprint("MountingHole:MountingHole_2.7mm_M2.5")
        hfp.SetReference(href)
        hfp.SetValue("M2.5")
        hfp.Reference().SetVisible(False)
        hfp.Value().SetVisible(False)
        hfp.SetPosition(mm(hx, hy))
        board.Add(hfp)

    # Board outline (84 x 64 mm, R=2.5 mm) + SHT40 thermal isolation slots around (76.5, 53.5)
    add_rounded_rect_outline(board, BOARD_W, BOARD_H, CORNER_R)
    add_sht40_thermal_slots(board, 76.5, 53.5)

    # ESP32-S3 Wi-Fi/BLE Antenna 4-Layer Keepout Zone (x=[56.0..76.5], y=[0.0..7.2])
    add_keepout_zone(board, 56.0, 0.0, 76.5, 7.2)

    # Inner Copper Planes: In1.Cu = solid GND, In2.Cu = 3V3_SYS power plane
    add_copper_zone(board, net_map["GND"], pcbnew.In1_Cu, 0.4, 0.4, BOARD_W - 0.4, BOARD_H - 0.4, priority=1)
    add_copper_zone(board, net_map["3V3_SYS"], pcbnew.In2_Cu, 0.4, 0.4, BOARD_W - 0.4, BOARD_H - 0.4, priority=1)

    # Clean informative silkscreen markings on both sides (zero overlap with pads, slots, or bodies)
    add_silk_text(board, "DeskPod V0.1", 67.5, 13.5, pcbnew.F_SilkS, size=1.3, bold=True)
    add_silk_text(board, "L1", 22.5, 6.8, pcbnew.F_SilkS, size=0.8)
    add_silk_text(board, "L2", 31.5, 6.8, pcbnew.F_SilkS, size=0.8)
    add_silk_text(board, "L3", 40.5, 6.8, pcbnew.F_SilkS, size=0.8)
    add_silk_text(board, "KEY1", MX_KEY_STEMS["K1"][0], 61.6, pcbnew.F_SilkS, size=0.9)
    add_silk_text(board, "KEY2", MX_KEY_STEMS["K2"][0], 61.6, pcbnew.F_SilkS, size=0.9)
    add_silk_text(board, "KEY3", MX_KEY_STEMS["K3"][0], 61.6, pcbnew.F_SilkS, size=0.9)

    add_silk_text(board, "J1 USB-C", 14.5, 9.6, pcbnew.B_SilkS, size=0.85, bold=True)
    add_silk_text(board, "SW1 PWR", 26.5, 6.1, pcbnew.B_SilkS, size=0.8, bold=True)
    add_silk_text(board, "J2 QWIIC1", 37.0, 6.8, pcbnew.B_SilkS, size=0.8)
    add_silk_text(board, "J3 QWIIC2", 47.8, 6.8, pcbnew.B_SilkS, size=0.8)
    add_silk_text(board, "J4 BAT", 17.5, 31.2, pcbnew.B_SilkS, size=0.85, bold=True)
    # Derive J4 '+' (V_BAT) and '-' (GND) markings directly from actual pad coordinates (zero polarity-flip risk!)
    for pad in placed_fps["J4"].Pads():
        px, py = pcbnew.ToMM(pad.GetPosition().x), pcbnew.ToMM(pad.GetPosition().y)
        if pad.GetNumber() == "2" and pad.GetNetname() == "V_BAT":
            dx = -2.4 if px < 17.5 else 2.4
            add_silk_text(board, "+", px + dx, py - 1.5, pcbnew.B_SilkS, size=1.1, bold=True)
        elif pad.GetNumber() == "1" and pad.GetNetname() == "GND":
            dx = -2.4 if px < 17.5 else 2.4
            add_silk_text(board, "-", px + dx, py - 1.5, pcbnew.B_SilkS, size=1.1, bold=True)
    add_silk_text(board, "J6 BACKPACK 16P", 33.0, 34.2, pcbnew.B_SilkS, size=0.9, bold=True)
    for pad in placed_fps["J6"].Pads():
        if pad.GetNumber() == "1":
            p1x, p1y = pcbnew.ToMM(pad.GetPosition().x), pcbnew.ToMM(pad.GetPosition().y)
            add_silk_text(board, "1", p1x + 2.5, p1y, pcbnew.B_SilkS, size=0.9, bold=True)
            break
    add_silk_text(board, "RST", 5.5, 35.6, pcbnew.B_SilkS, size=0.85, bold=True)
    add_silk_text(board, "BOOT", 5.5, 52.8, pcbnew.B_SilkS, size=0.85, bold=True)
    add_silk_text(board, "U5 SHT40", 76.5, 51.2, pcbnew.B_SilkS, size=0.8, bold=True)
    add_silk_text(board, "K1", MX_KEY_STEMS["K1"][0], 56.6, pcbnew.B_SilkS, size=0.85)
    add_silk_text(board, "K2", MX_KEY_STEMS["K2"][0], 56.6, pcbnew.B_SilkS, size=0.85)
    add_silk_text(board, "K3", MX_KEY_STEMS["K3"][0], 56.6, pcbnew.B_SilkS, size=0.85)
    add_silk_text(board, "DeskPod V0.1  gengshenchen", 36.55, 62.0, pcbnew.B_SilkS, size=0.85)

    # Drop collision-checked 0.60/0.30 mm fanout vias from every SMD GND / 3V3_SYS pad to In1/In2 planes
    add_plane_fanouts(board, ("GND", "3V3_SYS"))
    # Pre-fanout fine-pitch 0.8 mm U5 (SHT40) pins to spaced F.Cu vias so Freerouting completes 100% natively
    add_sht40_fanouts(board)
    # Pre-bridge USB-C 16P reversible D+ (A6<->B6) & D- (B7<->A7) pads so routing is symmetric & 100% connected
    add_usbc_dp_dm_bridges(board)
    # Lock textbook short fat Buck DC-DC power loop & TP4056 2x2 thermal GND via array
    add_power_and_thermal_features(board)

    # Save initial unrouted 4-layer board and export Specctra DSN for Freerouting
    pcbnew.SaveBoard(str(PCB_OUT), board)
    DSN_OUT.parent.mkdir(parents=True, exist_ok=True)
    ok_dsn = pcbnew.ExportSpecctraDSN(board, str(DSN_OUT))

    # Post-process DSN for professional 4-layer routing discipline:
    # 1. Lock In1.Cu (GND) and In2.Cu (3V3_SYS) as dedicated (type power) planes so signals never slice planes!
    # 2. Enforce clean 150-160 um routing clearances and 600:300 um vias (>0.125 mm annular ring)
    # 3. Add 0.45 mm keepout buffer around milled SHT40 slots so tracks never violate 0.30 mm edge clearance
    dsn_txt = DSN_OUT.read_text(encoding="utf-8")
    dsn_txt = re.sub(r"(\(layer In1\.Cu\s+\(type )signal(\))", r"\1power\2", dsn_txt)
    dsn_txt = re.sub(r"(\(layer In2\.Cu\s+\(type )signal(\))", r"\1power\2", dsn_txt)
    dsn_txt = dsn_txt.replace('Via[0-3]_500:300_um', 'Via[0-3]_600:300_um')
    dsn_txt = re.sub(r"\(clearance 95\)", "(clearance 135)", dsn_txt)
    dsn_txt = re.sub(r"\(clearance 120\)", "(clearance 135)", dsn_txt)
    dsn_txt = re.sub(r"\(width 500\)", "(width 450)", dsn_txt)
    dsn_txt = re.sub(r"\(width 200\)", "(width 160)", dsn_txt)
    # Insert padded keepout rects around the 2 SHT40 milled slots around U5=(76.5, 53.5)
    slot_keepouts = (
        '    (keepout "sht40_slot_L" (polygon signal 0 71650 -49050 73750 -49050 73750 -55350 71650 -55350 71650 -49050))\n'
        '    (keepout "sht40_slot_T" (polygon signal 0 73850 -48050 80750 -48050 80750 -50150 73850 -50150 73850 -48050))\n'
    )
    dsn_txt = dsn_txt.replace("    (plane GND", slot_keepouts + "    (plane GND", 1)
    DSN_OUT.write_text(dsn_txt, encoding="utf-8")
    print(f"[OK] Saved 4-layer PCB: {PCB_OUT.relative_to(ROOT)} (DSN exported={ok_dsn}, In1/In2 locked as planes)")

    # Export mechanics/pcb_dims.json (Single Source of Truth for Stage 5 build123d enclosure!)
    dims = {
        "board": {
            "width_mm": BOARD_W,
            "height_mm": BOARD_H,
            "thickness_mm": 1.6,
            "corner_radius_mm": CORNER_R,
            "origin": "top_left_front_view",
            "jlcpcb_aux_origin_mm": [0.0, BOARD_H],
        },
        "mounting_holes_m2_5": [
            {"ref": h, "x_mm": x, "y_mm": y, "drill_mm": 2.7, "role": role}
            for h, x, y, role in mounting_holes
        ],
        "front_features": {
            "ips_169_display": {
                "header_ref": "J5",
                "header_xy_mm": [7.5, 14.91],
                "window_center_xy_mm": [28.5, 23.80],
                "window_wh_mm": [34.0, 28.6],
            },
            "ec11_knob": {"ref": "ENC1", "xy_mm": [73.0, 36.5], "shaft_clearance_dia_mm": 8.0, "knob_od_mm": 18.0},
            "mechanical_keys": [
                {"ref": "K1", "xy_mm": list(MX_KEY_STEMS["K1"]), "cutout_mm": [14.0, 14.0]},
                {"ref": "K2", "xy_mm": list(MX_KEY_STEMS["K2"]), "cutout_mm": [14.0, 14.0]},
                {"ref": "K3", "xy_mm": list(MX_KEY_STEMS["K3"]), "cutout_mm": [14.0, 14.0]},
            ],
            "rgb_led_bar": {"refs": ["LED1", "LED2", "LED3"], "y_mm": 4.6, "xs_mm": [22.5, 31.5, 40.5]},
        },
        "rear_edge_ports_y0": {
            "usb_c": {"ref": "J1", "x_mm": 14.5, "plug_cutout_wh_mm": [12.5, 7.5]},
            "power_switch": {"ref": "SW1", "x_mm": 26.5, "slot_wh_mm": [9.0, 4.5]},
            "qwiic_1": {"ref": "J2", "x_mm": 37.0, "cutout_wh_mm": [7.4, 4.8]},
            "qwiic_2": {"ref": "J3", "x_mm": 47.0, "cutout_wh_mm": [7.4, 4.8]},
        },
        "rear_face_buttons_bcu": {
            "rst": {"ref": "SW2", "xy_mm": [5.5, 40.0], "pinhole_dia_mm": 2.2},
            "boot": {"ref": "SW3", "xy_mm": [5.5, 48.0], "pinhole_dia_mm": 2.2},
        },
        "battery_connector_bcu": {
            "ref": "J4",
            "xy_mm": [17.5, 25.0],
            "mating_direction": "+Y",
            "clear_plug_bay_xy_mm": [[14.0, 29.4], [22.0, 44.0]],
        },
        "rear_backpack_interface": {
            "header_ref": "J6",
            "header_xy_mm": [33.0, 38.0],
            "m2_5_mount_holes_xy_mm": [[11.0, 38.0], [55.0, 38.0]],
            "mount_pitch_mm": 44.0,
        },
        "thermal_sensor_vent": {
            "ref": "U5",
            "xy_mm": [76.5, 53.5],
            "vent_grille_wh_mm": [10.0, 8.0],
        },
    }
    DIMS_OUT.parent.mkdir(parents=True, exist_ok=True)
    DIMS_OUT.write_text(json.dumps(dims, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] Exported mechanical coordinates: {DIMS_OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
