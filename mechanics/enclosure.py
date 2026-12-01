#!/usr/bin/env python3
"""Parametric 3-piece 30° DeskPod V0.1 enclosure generator (build123d 0.13+).

Driven strictly by mechanics/pcb_dims.json (Single Source of Truth from KiCad PCB)
and verified against build/board.step for zero PCB collision!

Exports ready-to-order files for 嘉立创三维猴 (SLA resin / MJF nylon / FDM) to
both mechanics/export/ and releases/v0.1/enclosure/:
  1. deskpod_v0.1_top_shell.{step,stl}     - Front console bezel + stepped 1.5mm MX switch plate + 4x M2.5 brass-insert bosses
  2. deskpod_v0.1_bottom_shell.{step,stl}  - Portable rear housing + shrouded 16-Pin Backpack dock + 44mm M2.5 lock bosses + SHT40 vent grille
  3. deskpod_v0.1_30deg_stand.{step,stl}   - Detachable 30° ergonomic desktop cradle (rear-open for Backpack & cable routing)
  4. deskpod_v0.1_assembly.step            - Complete 3-piece assembled STEP preview

Also renders 4 shaded multi-angle PNG inspection views (assembled, exploded, rear, side-profile)
to build/enclosure_render/ for visual DFM verification.
"""
from __future__ import annotations

import json
import math
import pathlib
import shutil

import build123d as bd
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import trimesh

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIMS_PATH = ROOT / "mechanics" / "pcb_dims.json"
BOARD_STEP = ROOT / "build" / "board.step"
EXPORT_DIR = ROOT / "mechanics" / "export"
RELEASE_ENC_DIR = ROOT / "releases" / "v0.1" / "enclosure"
RENDER_DIR = ROOT / "build" / "enclosure_render"

# 3D-printing mechanical design constants (AGENTS.md §3.6 — 三维猴 resin/nylon/FDM)
CLEARANCE = 0.30          # Per-side XY assembly clearance around 84x58mm PCB
WALL = 2.0                # Structural outer wall thickness (>= 1.6 mm prevents warp)
LIP_OVERLAP = 1.2         # Alignment step height between top & bottom shells
PCB_T = 1.60              # Nominal 4-layer PCB thickness (B.Cu at Z=0, F.Cu at Z=1.60)
SPLIT_Z = 0.0             # Parting plane between Top Shell and Bottom Shell = B.Cu plane (Z=0.0)

# Vertical stack heights (relative to B.Cu = Z 0.0, F.Cu = Z +1.60):
TOP_DECK_Z = 12.6         # Outer top face of upper console deck (fits 1.69" IPS on 8.5mm J5 + EC11 bushing)
TOP_WALL_T = 2.0          # Top faceplate roof thickness
PLATE_TOP_Z = PCB_T + 5.0 # Exact Cherry/Kailh MX switch plate top = 5.0 mm above F.Cu (Z = 6.60 mm!)
PLATE_T = 1.50            # Standard MX switch clip-in plate thickness (Z = 5.10 .. 6.60 mm)
KEY_WELL_Y_SPLIT = -42.2  # Transition Y (CAD coords) between upper IPS deck (ends -39.55) and MX keycaps (start -43.0)

BOT_INNER_Z = -8.6        # Inner floor of bottom shell (J6 female header ends at Z = -8.59 mm -> flush!)
BOT_OUTER_Z = -10.6       # Outer back face of bottom shell (2.0 mm thick back wall)

# Heat-set brass insert & screw specs (M2.5x4mm OD 3.5mm)
M25_INSERT_DIA = 3.55     # Press/heat-set bore for M2.5 OD 3.5mm brass insert
M25_BOSS_OD = 6.2         # Outer boss diameter (>= 1.3mm wall around brass insert)
M25_CLEAR_DIA = 2.85      # Clearance hole for M2.5 screw shaft
M25_CBORE_DIA = 5.4       # Counterbore for M2.5 socket/pan head screw


def k2c(x: float, y: float) -> tuple[float, float]:
    """Convert KiCad top-left (x, y) coordinates from pcb_dims.json into
    board.step / CAD Cartesian frame (X=x, Y=-y)."""
    return (float(x), -float(y))


def build_top_shell(dims: dict) -> bd.Part:
    bw = dims["board"]["width_mm"]
    bh = dims["board"]["height_mm"]
    br = dims["board"]["corner_radius_mm"]

    # Outer & inner shell envelopes centered on PCB center (bw/2, -bh/2)
    cx, cy = bw / 2.0, -bh / 2.0
    in_w, in_h, in_r = bw + 2 * CLEARANCE, bh + 2 * CLEARANCE, br + CLEARANCE
    out_w, out_h, out_r = in_w + 2 * WALL, in_h + 2 * WALL, in_r + WALL

    # Derived feature coordinates (CAD frame)
    ips = dims["front_features"]["ips_169_display"]
    ips_cx, ips_cy = k2c(*ips["window_center_xy_mm"])
    ips_w, ips_h = ips["window_wh_mm"]

    enc = dims["front_features"]["ec11_knob"]
    enc_x, enc_y = k2c(*enc["xy_mm"])
    enc_bore = enc["shaft_clearance_dia_mm"] + 0.4

    keys = dims["front_features"]["mechanical_keys"]
    rgb = dims["front_features"]["rgb_led_bar"]
    rgb_y = -rgb["y_mm"]
    rgb_cx = sum(rgb["xs_mm"]) / len(rgb["xs_mm"])
    rgb_span = (max(rgb["xs_mm"]) - min(rgb["xs_mm"])) + 4.5

    corners = [h for h in dims["mounting_holes_m2_5"] if h["role"].startswith("corner_")]

    with bd.BuildPart() as top:
        # 1. Outer solid shell block from SPLIT_Z (0.0) up to TOP_DECK_Z (12.6)
        with bd.BuildSketch(bd.Plane.XY.offset(SPLIT_Z)):
            with bd.Locations([(cx, cy)]):
                bd.RectangleRounded(out_w, out_h, out_r)
        bd.extrude(amount=TOP_DECK_Z - SPLIT_Z)

        # 2. Carve stepped terrace for the lower MX mechanical key well (Z = PLATE_TOP_Z .. TOP_DECK_Z + 1)
        #    Leaves exact 1.5 mm MX switch plate at Z = 5.10 .. 6.60 mm while preserving sturdy 3+ mm front wall & H3/H4 pillars!
        well_x1, well_x2 = 8.0, 65.2
        well_y1, well_y2 = -62.2, KEY_WELL_Y_SPLIT
        well_cx, well_cy = (well_x1 + well_x2) / 2.0, (well_y1 + well_y2) / 2.0
        well_w, well_h = well_x2 - well_x1, well_y2 - well_y1
        with bd.BuildSketch(bd.Plane.XY.offset(PLATE_TOP_Z)):
            with bd.Locations([(well_cx, well_cy)]):
                bd.RectangleRounded(well_w, well_h, 2.0)
        bd.extrude(amount=(TOP_DECK_Z - PLATE_TOP_Z) + 1.0, mode=bd.Mode.SUBTRACT)

        # 3. Hollow out main interior cavity from SPLIT_Z up to (TOP_DECK_Z - TOP_WALL_T) under upper deck
        #    Step 3a: Full XY cavity from SPLIT_Z (0.0) up to underside of MX switch plate (PLATE_TOP_Z - PLATE_T = 5.10)
        with bd.BuildSketch(bd.Plane.XY.offset(SPLIT_Z - 0.1)):
            with bd.Locations([(cx, cy)]):
                bd.RectangleRounded(in_w, in_h, in_r)
        bd.extrude(amount=(PLATE_TOP_Z - PLATE_T) - SPLIT_Z + 0.1, mode=bd.Mode.SUBTRACT)

        #    Step 3b: Upper deck deep cavity (above key well, Y > KEY_WELL_Y_SPLIT) up to TOP_DECK_Z - TOP_WALL_T (10.6)
        upper_y1, upper_y2 = KEY_WELL_Y_SPLIT + 1.4, CLEARANCE
        upper_cy = (upper_y1 + upper_y2) / 2.0
        upper_h = upper_y2 - upper_y1
        with bd.BuildSketch(bd.Plane.XY.offset(PLATE_TOP_Z - PLATE_T - 0.1)):
            with bd.Locations([(cx, upper_cy)]):
                bd.RectangleRounded(in_w - 0.4, upper_h, 2.0)
        bd.extrude(amount=(TOP_DECK_Z - TOP_WALL_T) - (PLATE_TOP_Z - PLATE_T) + 0.1, mode=bd.Mode.SUBTRACT)

        #    Step 3c: Right-side EC11 & SHT40 interior pocket (X = 65.5 .. bw+CLEARANCE, Y = -46.0 .. -24.0) up to Z=10.6
        #             Clears ENC1 metal body (center 73.0, -36.5) with >1.0mm margin on all sides!
        ec_x1, ec_x2 = 65.5, bw + CLEARANCE
        ec_y1, ec_y2 = -46.0, -24.0
        with bd.BuildSketch(bd.Plane.XY.offset(PLATE_TOP_Z - PLATE_T - 0.1)):
            with bd.Locations([((ec_x1 + ec_x2) / 2.0, (ec_y1 + ec_y2) / 2.0)]):
                bd.RectangleRounded(ec_x2 - ec_x1, ec_y2 - ec_y1, 1.5)
        bd.extrude(amount=(TOP_DECK_Z - TOP_WALL_T) - (PLATE_TOP_Z - PLATE_T) + 0.1, mode=bd.Mode.SUBTRACT)

        #    Step 3d: Bottom-right corner cavity under H3 (X = 66.0 .. bw+CLEARANCE, Y = -bh-CLEARANCE .. -45.0)
        ec2_x1, ec2_x2 = 66.0, bw + CLEARANCE
        ec2_y1, ec2_y2 = -bh - CLEARANCE, -45.0
        with bd.BuildSketch(bd.Plane.XY.offset(PLATE_TOP_Z - PLATE_T - 0.1)):
            with bd.Locations([((ec2_x1 + ec2_x2) / 2.0, (ec2_y1 + ec2_y2) / 2.0)]):
                bd.RectangleRounded(ec2_x2 - ec2_x1, ec2_y2 - ec2_y1, 1.5)
        bd.extrude(amount=(TOP_DECK_Z - TOP_WALL_T) - (PLATE_TOP_Z - PLATE_T) + 0.1, mode=bd.Mode.SUBTRACT)

        # 4. Internal 4x M2.5 corner standoff bosses descending from roof down to F.Cu (Z = PCB_T = 1.60 mm!)
        #    All 4 corners sit outside the key well (well_x1=8.0 > H4_boss_right=7.6) so all 4 get full-height bosses!
        for h in corners:
            hx, hy = k2c(h["x_mm"], h["y_mm"])
            boss_top = TOP_DECK_Z - TOP_WALL_T
            with bd.BuildSketch(bd.Plane.XY.offset(PCB_T)):
                with bd.Locations([(hx, hy)]):
                    bd.Circle(M25_BOSS_OD / 2.0)
            bd.extrude(amount=(boss_top - PCB_T) + 0.4, mode=bd.Mode.ADD)
            # Heat-set M2.5 brass insert hole (depth 4.8 mm upward from F.Cu for M2.5x4mm brass insert)
            insert_depth = 4.8
            with bd.BuildSketch(bd.Plane.XY.offset(PCB_T - 0.1)):
                with bd.Locations([(hx, hy)]):
                    bd.Circle(M25_INSERT_DIA / 2.0)
            bd.extrude(amount=insert_depth + 0.1, mode=bd.Mode.SUBTRACT)

        # 5. Cut 1.69" IPS display window + outer ergonomic bevel recess
        with bd.BuildSketch(bd.Plane.XY.offset(TOP_DECK_Z - TOP_WALL_T - 1.0)):
            with bd.Locations([(ips_cx, ips_cy)]):
                bd.RectangleRounded(ips_w, ips_h, 1.8)
        bd.extrude(amount=TOP_WALL_T + 2.0, mode=bd.Mode.SUBTRACT)
        # Subtle recessed outer screen bezel lip (0.8 mm deep, +1.6 mm wider)
        with bd.BuildSketch(bd.Plane.XY.offset(TOP_DECK_Z - 0.8)):
            with bd.Locations([(ips_cx, ips_cy)]):
                bd.RectangleRounded(ips_w + 1.6, ips_h + 1.6, 2.4)
        bd.extrude(amount=1.2, mode=bd.Mode.SUBTRACT)

        # 6. Cut RGB LED status light-bar pill slot above IPS screen (LED1, LED2, LED3)
        with bd.BuildSketch(bd.Plane.XY.offset(TOP_DECK_Z - TOP_WALL_T - 1.0)):
            with bd.Locations([(rgb_cx, rgb_y)]):
                bd.SlotOverall(rgb_span, 3.0)
        bd.extrude(amount=TOP_WALL_T + 2.0, mode=bd.Mode.SUBTRACT)

        # 7. Cut EC11 rotary encoder bushing bore (Ø 8.4 mm) + knob clearance indicator recess
        with bd.BuildSketch(bd.Plane.XY.offset(TOP_DECK_Z - TOP_WALL_T - 1.0)):
            with bd.Locations([(enc_x, enc_y)]):
                bd.Circle(enc_bore / 2.0)
        bd.extrude(amount=TOP_WALL_T + 2.0, mode=bd.Mode.SUBTRACT)

        # 8. Cut 3x precision 14.0 x 14.0 mm MX mechanical switch sockets through the 1.5mm switch plate
        for k in keys:
            kx, ky = k2c(*k["xy_mm"])
            kw, kh = k["cutout_mm"]
            with bd.BuildSketch(bd.Plane.XY.offset(PLATE_TOP_Z - PLATE_T - 1.0)):
                with bd.Locations([(kx, ky)]):
                    bd.Rectangle(kw + 0.15, kh + 0.15)
            bd.extrude(amount=PLATE_T + 2.5, mode=bd.Mode.SUBTRACT)

        # 9. Rear wall (Y = +CLEARANCE..+CLEARANCE+WALL) upper port reliefs for USB-C overmold, SW1, Qwiic1/2
        #    (Lower halves sit in bottom_shell; USB-C plug overmold needs 7.5 mm total height centered around Z = -1.65 -> Z=[-5.4..+2.1])
        rear_y_mid = CLEARANCE + WALL / 2.0
        rear_outer_y = CLEARANCE + WALL
        ports = dims["rear_edge_ports_y0"]
        port_specs = [
            (ports["usb_c"]["x_mm"], ports["usb_c"]["plug_cutout_wh_mm"][0], 2.4),     # Relief up to Z=+2.4mm for thick USB-C cable boot
            (ports["power_switch"]["x_mm"], ports["power_switch"]["slot_wh_mm"][0], 1.6),
            (ports["qwiic_1"]["x_mm"], ports["qwiic_1"]["cutout_wh_mm"][0], 1.6),
            (ports["qwiic_2"]["x_mm"], ports["qwiic_2"]["cutout_wh_mm"][0], 1.6),
        ]
        for px, pw, z_top in port_specs:
            with bd.BuildSketch(bd.Plane.XY.offset(SPLIT_Z - 0.1)):
                with bd.Locations([(px, rear_y_mid)]):
                    bd.Rectangle(pw, WALL + 2.0)
            bd.extrude(amount=z_top - SPLIT_Z + 0.1, mode=bd.Mode.SUBTRACT)

        # 9b. Matching upper-half outer finger scoop for SW1 & plug-collar relief for Qwiic J2/J3
        for px, pw, depth, z_top in [
            (ports["power_switch"]["x_mm"], 12.0, 1.2, 2.4),
            (ports["qwiic_1"]["x_mm"], 8.6, 1.0, 2.0),
            (ports["qwiic_2"]["x_mm"], 8.6, 1.0, 2.0),
        ]:
            with bd.BuildSketch(bd.Plane.XY.offset(SPLIT_Z - 0.1)):
                with bd.Locations([(px, rear_outer_y - depth / 2.0 + 0.3)]):
                    bd.Rectangle(pw, depth + 0.6)
            bd.extrude(amount=z_top - SPLIT_Z + 0.1, mode=bd.Mode.SUBTRACT)

    return top.part


def build_bottom_shell(dims: dict) -> bd.Part:
    bw = dims["board"]["width_mm"]
    bh = dims["board"]["height_mm"]
    br = dims["board"]["corner_radius_mm"]

    cx, cy = bw / 2.0, -bh / 2.0
    in_w, in_h, in_r = bw + 2 * CLEARANCE, bh + 2 * CLEARANCE, br + CLEARANCE
    out_w, out_h, out_r = in_w + 2 * WALL, in_h + 2 * WALL, in_r + WALL

    corners = [h for h in dims["mounting_holes_m2_5"] if h["role"].startswith("corner_")]
    bp_holes = [h for h in dims["mounting_holes_m2_5"] if h["role"].startswith("backpack_")]
    bp = dims["rear_backpack_interface"]
    bp_cx, bp_cy = k2c(*bp["header_xy_mm"])
    btns = dims["rear_face_buttons_bcu"]
    sht = dims["thermal_sensor_vent"]
    sht_x, sht_y = k2c(*sht["xy_mm"])
    ports = dims["rear_edge_ports_y0"]

    with bd.BuildPart() as bot:
        # 1. Outer solid shell from BOT_OUTER_Z (-10.6) up to SPLIT_Z (0.0)
        with bd.BuildSketch(bd.Plane.XY.offset(BOT_OUTER_Z)):
            with bd.Locations([(cx, cy)]):
                bd.RectangleRounded(out_w, out_h, out_r)
        bd.extrude(amount=SPLIT_Z - BOT_OUTER_Z)

        # 2. Hollow interior from BOT_INNER_Z (-8.6) up to SPLIT_Z + 0.1
        with bd.BuildSketch(bd.Plane.XY.offset(BOT_INNER_Z)):
            with bd.Locations([(cx, cy)]):
                bd.RectangleRounded(in_w, in_h, in_r)
        bd.extrude(amount=(SPLIT_Z - BOT_INNER_Z) + 0.1, mode=bd.Mode.SUBTRACT)

        # 3. 4x corner PCB support standoffs (stepped tip Ø4.6mm near B.Cu clears C29 & dense corner passives;
        #    full sturdy Ø6.2mm base pillar below Z=-1.6mm) with M2.5 countersunk screw holes
        for h in corners:
            hx, hy = k2c(h["x_mm"], h["y_mm"])
            # Lower sturdy pillar (BOT_INNER_Z up to Z=-1.6 mm)
            with bd.BuildSketch(bd.Plane.XY.offset(BOT_INNER_Z - 0.1)):
                with bd.Locations([(hx, hy)]):
                    bd.Circle(M25_BOSS_OD / 2.0)
            bd.extrude(amount=(-1.6 - BOT_INNER_Z) + 0.1, mode=bd.Mode.ADD)
            # Upper precision PCB-seat tip (Z=-1.6 up to B.Cu Z=0.0, Ø4.6mm clears C29 at X=77.0 cleanly!)
            with bd.BuildSketch(bd.Plane.XY.offset(-1.6)):
                with bd.Locations([(hx, hy)]):
                    bd.Circle(2.3)
            bd.extrude(amount=1.6, mode=bd.Mode.ADD)

            # Through-hole for M2.5 screw
            with bd.BuildSketch(bd.Plane.XY.offset(BOT_OUTER_Z - 0.5)):
                with bd.Locations([(hx, hy)]):
                    bd.Circle(M25_CLEAR_DIA / 2.0)
            bd.extrude(amount=(SPLIT_Z - BOT_OUTER_Z) + 1.0, mode=bd.Mode.SUBTRACT)

            # Counterbore pocket on outer back face (2.4 mm deep so M2.5 screw head sits flush!)
            with bd.BuildSketch(bd.Plane.XY.offset(BOT_OUTER_Z - 0.1)):
                with bd.Locations([(hx, hy)]):
                    bd.Circle(M25_CBORE_DIA / 2.0)
            bd.extrude(amount=2.5, mode=bd.Mode.SUBTRACT)

        # 4. 2x Standardized 44.0 mm Rear Backpack M2.5 Lock Bosses (H5, H6)
        #    Heat-set brass inserts press in from the OUTSIDE rear face so Backpack modules bolt solidly on!
        for h in bp_holes:
            hx, hy = k2c(h["x_mm"], h["y_mm"])
            # Internal reinforcing boss from BOT_OUTER_Z up to Z = -1.2 mm (clears B.Cu pads/traces cleanly)
            with bd.BuildSketch(bd.Plane.XY.offset(BOT_OUTER_Z)):
                with bd.Locations([(hx, hy)]):
                    bd.Circle(M25_BOSS_OD / 2.0)
            bd.extrude(amount=(-1.2 - BOT_OUTER_Z), mode=bd.Mode.ADD)
            # Rear-facing M2.5 brass insert bore (5.0 mm deep from outer back face)
            with bd.BuildSketch(bd.Plane.XY.offset(BOT_OUTER_Z - 0.1)):
                with bd.Locations([(hx, hy)]):
                    bd.Circle(M25_INSERT_DIA / 2.0)
            bd.extrude(amount=5.1, mode=bd.Mode.SUBTRACT)

        # 5. Shrouded Rear 16-Pin Backpack Bus Cutout (centered exact at J6 = (33.0, -35.0))
        #    J6 outer plastic body is 20.4 x 5.1 mm -> cutout 21.4 x 6.0 mm (+0.5mm per side)
        with bd.BuildSketch(bd.Plane.XY.offset(BOT_OUTER_Z - 0.5)):
            with bd.Locations([(bp_cx, bp_cy)]):
                bd.RectangleRounded(21.4, 6.0, 0.8)
        bd.extrude(amount=(BOT_INNER_Z - BOT_OUTER_Z) + 1.5, mode=bd.Mode.SUBTRACT)

        # 6. Rear-face RST & BOOT pinhole buttons (SW2, SW3 on B.Cu)
        for key in ("rst", "boot"):
            bx, by = k2c(*btns[key]["xy_mm"])
            bdia = btns[key]["pinhole_dia_mm"] + 0.2
            with bd.BuildSketch(bd.Plane.XY.offset(BOT_OUTER_Z - 0.5)):
                with bd.Locations([(bx, by)]):
                    bd.Circle(bdia / 2.0)
            bd.extrude(amount=(BOT_INNER_Z - BOT_OUTER_Z) + 1.5, mode=bd.Mode.SUBTRACT)

        # 7. SHT40 Ambient Air Vent Grille (4 crisp louvered slots directly over U5=(76.5,-53.5), clear of H3=(79.5,-59.5)!)
        for dy in (-2.4, -0.8, 0.8, 2.4):
            with bd.BuildSketch(bd.Plane.XY.offset(BOT_OUTER_Z - 0.5)):
                with bd.Locations([(75.2, sht_y + 0.6 + dy)]):
                    bd.SlotOverall(6.8, 1.0)
            bd.extrude(amount=(BOT_INNER_Z - BOT_OUTER_Z) + 1.5, mode=bd.Mode.SUBTRACT)

        # 8. Rear-edge (Y = +CLEARANCE..+CLEARANCE+WALL) connector cutouts (USB-C, SW1, Qwiic1, Qwiic2)
        rear_y_mid = CLEARANCE + WALL / 2.0
        rear_ports = [
            (ports["usb_c"]["x_mm"], ports["usb_c"]["plug_cutout_wh_mm"][0], -5.5),       # Full overmold clearance down to Z=-5.5
            (ports["power_switch"]["x_mm"], ports["power_switch"]["slot_wh_mm"][0], -4.2), # Generous slider opening for SW1
            (ports["qwiic_1"]["x_mm"], ports["qwiic_1"]["cutout_wh_mm"][0], -4.5),
            (ports["qwiic_2"]["x_mm"], ports["qwiic_2"]["cutout_wh_mm"][0], -4.5),
        ]
        for px, pw, z_bot in rear_ports:
            with bd.BuildSketch(bd.Plane.XY.offset(z_bot)):
                with bd.Locations([(px, rear_y_mid)]):
                    bd.Rectangle(pw, WALL + 2.0)
            bd.extrude(amount=(SPLIT_Z - z_bot) + 0.5, mode=bd.Mode.SUBTRACT)

        # 8b. Outer rear-wall finger scoop for SW1 (1.2 mm deep relief) & plug-collar relief for Qwiic J2/J3 (1.0 mm deep)
        #     Makes MSK12C02 easy to flip with a fingertip and lets SH1.0 Qwiic plugs click home fully!
        rear_outer_y = CLEARANCE + WALL
        for px, pw, depth, z_bot in [
            (ports["power_switch"]["x_mm"], 12.0, 1.2, -5.2),
            (ports["qwiic_1"]["x_mm"], 8.6, 1.0, -5.0),
            (ports["qwiic_2"]["x_mm"], 8.6, 1.0, -5.0),
        ]:
            with bd.BuildSketch(bd.Plane.XY.offset(z_bot)):
                with bd.Locations([(px, rear_outer_y - depth / 2.0 + 0.3)]):
                    bd.Rectangle(pw, depth + 0.6)
            bd.extrude(amount=(SPLIT_Z - z_bot) + 0.5, mode=bd.Mode.SUBTRACT)

    return bot.part


def build_30deg_stand(dims: dict) -> bd.Part:
    """Build a detachable 30° ergonomic desktop wedge dock that cradles the assembled DeskPod
    at an exact 30° tilt while keeping the rear 16-Pin Backpack port, USB-C/Qwiic cables,
    and SHT40 vent 100% unobstructed."""
    bw = dims["board"]["width_mm"]
    bh = dims["board"]["height_mm"]
    in_w = bw + 2 * CLEARANCE
    out_w = in_w + 2 * WALL               # 88.6 mm DeskPod outer width
    out_h = bh + 2 * CLEARANCE + 2 * WALL # 62.6 mm DeskPod outer height (along tilted face)

    tol = 0.35                            # Slip-fit cradle clearance
    side_w = 3.2                          # Side cradle rail thickness
    stand_w = out_w + 2 * tol + 2 * side_w
    cx = bw / 2.0

    tilt = math.radians(30.0)
    base_d = out_h * math.cos(tilt) + 10.0  # ~64.2 mm desk footprint depth
    front_h = 6.0                           # Front desk support height
    rear_h = front_h + out_h * math.sin(tilt)  # ~37.3 mm rear cradle height

    # Build wedge profile in YZ plane (world desk coordinates: Y_desk=0 front -> Y_desk=base_d rear, Z_desk=0 desk)
    # Then align centered on X = cx
    with bd.BuildPart() as stand:
        # 1. Main 30° ergonomic wedge body with front anti-slip lip
        pts = [
            (0.0, 0.0),
            (base_d, 0.0),
            (base_d, rear_h),
            (base_d - 4.0, rear_h),
            (8.0, front_h),
            (4.5, front_h + 7.5),   # Front retaining lip (catches DeskPod front edge cleanly)
            (1.5, front_h + 7.5),
            (0.0, front_h + 4.0),
        ]
        with bd.BuildSketch(bd.Plane.YZ.offset(cx - stand_w / 2.0)):
            with bd.BuildLine():
                bd.Polyline(*pts, close=True)
            bd.make_face()
        bd.extrude(amount=stand_w)

        # 2. Carve central hollow arch under the stand (lightweight, cable pass-through + unobstructed rear Backpack bay!)
        #    Leaves sturdy 14 mm left/right structural A-frame legs & top/bottom crossbars
        arch_w = out_w - 18.0   # 70.6 mm wide central open pass-through!
        arch_pts = [
            (12.0, -0.5),
            (base_d + 0.5, -0.5),
            (base_d + 0.5, rear_h - 6.0),
            (16.0, front_h - 1.5),
        ]
        with bd.BuildSketch(bd.Plane.YZ.offset(cx - arch_w / 2.0)):
            with bd.BuildLine():
                bd.Polyline(*arch_pts, close=True)
            bd.make_face()
        bd.extrude(amount=arch_w, mode=bd.Mode.SUBTRACT)

        # 3. Carve side-rail cradle slot so DeskPod drops cleanly onto the 30° sloped face with lateral retention
        #    Cradle recess depth = 4.5 mm along the 30° sloped plane between the two side rails
        rail_inner_w = out_w + 2 * tol
        with bd.BuildSketch(bd.Plane.YZ.offset(cx - rail_inner_w / 2.0)):
            with bd.BuildLine():
                bd.Polyline(
                    (7.8, front_h),
                    (base_d - 3.8, rear_h),
                    (base_d - 3.8, rear_h + 8.0),
                    (5.0, front_h + 8.0),
                    close=True,
                )
            bd.make_face()
        bd.extrude(amount=rail_inner_w, mode=bd.Mode.SUBTRACT)

        # 4. Carve large rear Backpack & SHT40 ventilation window right through the sloped cradle deck!
        #    Keeps full access to J6 (16-Pin Backpack), H5/H6, RST/BOOT, and SHT40 vent even while docked!
        with bd.BuildSketch(bd.Plane.XY.offset(-1.0)):
            with bd.Locations([(cx, base_d * 0.52)]):
                bd.RectangleRounded(out_w - 20.0, 26.0, 3.0)
        bd.extrude(amount=rear_h + 5.0, mode=bd.Mode.SUBTRACT)

    return stand.part


def verify_pcb_fit(top_shell: bd.Part, bottom_shell: bd.Part, dims: dict) -> dict:
    """Verify exact geometric fit & ZERO B-Rep collision against BOTH the 84x58x1.6mm substrate
    AND all 415 real 3D component solids exported in build/board.step!"""
    bw = dims["board"]["width_mm"]
    bh = dims["board"]["height_mm"]
    br = dims["board"]["corner_radius_mm"]

    with bd.BuildPart() as pcb_sub:
        with bd.BuildSketch(bd.Plane.XY.offset(0.0)):
            with bd.Locations([(bw / 2.0, -bh / 2.0)]):
                bd.RectangleRounded(bw, bh, br)
        bd.extrude(amount=PCB_T)
        for h in dims["mounting_holes_m2_5"]:
            hx, hy = k2c(h["x_mm"], h["y_mm"])
            with bd.BuildSketch(bd.Plane.XY.offset(-0.5)):
                with bd.Locations([(hx, hy)]):
                    bd.Circle(h["drill_mm"] / 2.0)
            bd.extrude(amount=PCB_T + 1.0, mode=bd.Mode.SUBTRACT)

    i_top = pcb_sub.part & top_shell
    i_bot = pcb_sub.part & bottom_shell
    i_sh = top_shell & bottom_shell
    inter_top = i_top.volume if i_top is not None else 0.0
    inter_bot = i_bot.volume if i_bot is not None else 0.0
    inter_shells = i_sh.volume if i_sh is not None else 0.0

    # Deep audit against real KiCad 415-solid STEP if available
    comp_top_hits, comp_bot_hits, total_solids = 0, 0, 0
    if BOARD_STEP.exists():
        pcb_real = bd.import_step(str(BOARD_STEP))
        solids = pcb_real.solids()
        total_solids = len(solids)
        for s in solids:
            sb = s.bounding_box()
            if sb.max.Z > 0.05:
                it = s & top_shell
                if it is not None and it.volume > 0.05:
                    comp_top_hits += 1
            if sb.min.Z < -0.05:
                ib = s & bottom_shell
                if ib is not None and ib.volume > 0.05:
                    comp_bot_hits += 1

    tb = top_shell.bounding_box()
    bb = bottom_shell.bounding_box()
    stats = {
        "top_bbox_mm": [round(tb.size.X, 2), round(tb.size.Y, 2), round(tb.size.Z, 2)],
        "bottom_bbox_mm": [round(bb.size.X, 2), round(bb.size.Y, 2), round(bb.size.Z, 2)],
        "assembled_handheld_mm": [round(tb.size.X, 2), round(tb.size.Y, 2), round(tb.max.Z - bb.min.Z, 2)],
        "pcb_vs_top_interference_mm3": round(inter_top, 4),
        "pcb_vs_bottom_interference_mm3": round(inter_bot, 4),
        "top_vs_bottom_interference_mm3": round(inter_shells, 4),
        "board_step_solids_checked": total_solids,
        "board_step_top_collisions": comp_top_hits,
        "board_step_bottom_collisions": comp_bot_hits,
        "top_volume_cm3": round(top_shell.volume / 1000.0, 2),
        "bottom_volume_cm3": round(bottom_shell.volume / 1000.0, 2),
    }
    assert inter_top < 0.01, f"PCB substrate interferes with Top Shell! ({inter_top:.3f} mm^3)"
    assert inter_bot < 0.01, f"PCB substrate interferes with Bottom Shell! ({inter_bot:.3f} mm^3)"
    assert inter_shells < 0.01, f"Top & Bottom shells intersect! ({inter_shells:.3f} mm^3)"
    assert comp_top_hits == 0 and comp_bot_hits == 0, f"Real board.step collisions: top={comp_top_hits}, bot={comp_bot_hits}"
    print(f"[OK] 3D Fit Check PASSED: 0.000 mm³ substrate interference AND 0/{total_solids} real board.step component collisions!")
    return stats


def render_meshes(
    parts_info: list[tuple[str, str, tuple[float, float, float, float], tuple[float, float, float], tuple[float, float, float] | None]],
    out_png: pathlib.Path,
    elev: float,
    azim: float,
    title: str,
    width: int = 1280,
    height: int = 920,
) -> None:
    """True Z-buffered studio CAD renderer (vectorized NumPy + PIL, 2x SSAA).
    Eliminates matplotlib painter's-algorithm artifacts completely: exact per-pixel depth buffer,
    backface culling, key/fill/specular lighting, and crisp dihedral crease lines."""
    W, H = width * 2, height * 2  # 2x supersampling for razor-sharp anti-aliased CAD edges

    # Build camera basis from (elev, azim) looking toward scene center
    el, az = math.radians(elev), math.radians(azim)
    cam_dir = np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)], dtype=np.float64)
    world_up = np.array([0.0, 0.0, 1.0], dtype=np.float64)
    if abs(np.dot(cam_dir, world_up)) > 0.99:
        world_up = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    cam_right = np.cross(world_up, cam_dir)
    cam_right /= np.linalg.norm(cam_right)
    cam_up = np.cross(cam_dir, cam_right)
    cam_up /= np.linalg.norm(cam_up)

    # Studio 3-point lighting in camera-relative world space
    key_l = cam_dir * 0.55 + cam_right * 0.45 + cam_up * 0.70
    key_l /= np.linalg.norm(key_l)
    fill_l = cam_dir * 0.35 - cam_right * 0.75 + cam_up * 0.25
    fill_l /= np.linalg.norm(fill_l)
    rim_l = -cam_dir * 0.40 + cam_up * 0.85
    rim_l /= np.linalg.norm(rim_l)

    loaded = []
    all_pts = []
    for item in parts_info:
        _name, stl_path, rgba, offset = item[:4]
        rot_x_deg = item[4] if len(item) > 4 and item[4] is not None else 0.0
        mesh = trimesh.load_mesh(stl_path)
        verts = np.asarray(mesh.vertices, dtype=np.float64)
        faces = np.asarray(mesh.faces, dtype=np.int32)
        if abs(rot_x_deg) > 1e-6:
            r = math.radians(rot_x_deg)
            c, s = math.cos(r), math.sin(r)
            rmat = np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]])
            verts = verts @ rmat.T
        verts = verts + np.asarray(offset, dtype=np.float64)
        loaded.append((verts, faces, np.asarray(rgba[:3], dtype=np.float64)))
        all_pts.append(verts)

    pts = np.vstack(all_pts)
    center = 0.5 * (pts.min(axis=0) + pts.max(axis=0))

    # Project all vertices orthogonally to compute tight bounding framing
    proj_x = (pts - center) @ cam_right
    proj_y = (pts - center) @ cam_up
    span_x = max(proj_x.max() - proj_x.min(), 1e-3)
    span_y = max(proj_y.max() - proj_y.min(), 1e-3)
    cx_p = 0.5 * (proj_x.max() + proj_x.min())
    cy_p = 0.5 * (proj_y.max() + proj_y.min())
    scale = min((W * 0.80) / span_x, (H * 0.76) / span_y)

    # Framebuffer (soft studio gradient background) & Z-buffer
    bg_top = np.array([244, 247, 251], dtype=np.float64)
    bg_bot = np.array([228, 234, 242], dtype=np.float64)
    grad = np.linspace(0.0, 1.0, H)[:, None, None]
    img = (bg_top * (1.0 - grad) + bg_bot * grad).repeat(W, axis=1).astype(np.uint8)
    zbuf = np.full((H, W), -1e18, dtype=np.float64)

    for verts, faces, base_rgb in loaded:
        rel = verts - center
        sx = (rel @ cam_right - cx_p) * scale + W * 0.5
        sy = H * 0.53 - (rel @ cam_up - cy_p) * scale
        sz = rel @ cam_dir  # Higher = closer to camera!

        v0, v1, v2 = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
        fn = np.cross(v1 - v0, v2 - v0)
        fn_len = np.linalg.norm(fn, axis=1, keepdims=True)
        valid = fn_len[:, 0] > 1e-10
        fn[valid] /= fn_len[valid]

        # Backface cull (only keep front-facing triangles!)
        ndotv = fn @ cam_dir
        vis = valid & (ndotv > 1e-4)
        vis_idx = np.nonzero(vis)[0]

        # Compute crisp CAD Phong/Lambert shade per visible triangle
        fn_v = fn[vis_idx]
        d_key = np.clip(fn_v @ key_l, 0.0, 1.0)
        d_fill = np.clip(fn_v @ fill_l, 0.0, 1.0)
        d_rim = np.clip(fn_v @ rim_l, 0.0, 1.0)
        h_vec = key_l + cam_dir
        h_vec /= np.linalg.norm(h_vec)
        spec = np.power(np.clip(fn_v @ h_vec, 0.0, 1.0), 28.0) * 0.16
        intensity = np.clip(0.28 + 0.58 * d_key + 0.22 * d_fill + 0.10 * d_rim, 0.22, 1.05)
        tri_colors = np.clip(base_rgb[None, :] * intensity[:, None] + spec[:, None], 0.0, 1.0)
        tri_rgb_u8 = (tri_colors * 255.0).astype(np.uint8)

        # Rasterize every front-facing triangle into the Z-buffer
        f_vis = faces[vis_idx]
        x0, y0, z0 = sx[f_vis[:, 0]], sy[f_vis[:, 0]], sz[f_vis[:, 0]]
        x1, y1, z1 = sx[f_vis[:, 1]], sy[f_vis[:, 1]], sz[f_vis[:, 1]]
        x2, y2, z2 = sx[f_vis[:, 2]], sy[f_vis[:, 2]], sz[f_vis[:, 2]]

        area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
        for i in range(len(vis_idx)):
            a = area[i]
            if abs(a) < 0.05:
                continue
            bx0 = max(0, int(math.floor(min(x0[i], x1[i], x2[i]))))
            bx1 = min(W - 1, int(math.ceil(max(x0[i], x1[i], x2[i]))))
            by0 = max(0, int(math.floor(min(y0[i], y1[i], y2[i]))))
            by1 = min(H - 1, int(math.ceil(max(y0[i], y1[i], y2[i]))))
            if bx0 > bx1 or by0 > by1:
                continue
            px = np.arange(bx0, bx1 + 1, dtype=np.float64)[None, :] + 0.5
            py = np.arange(by0, by1 + 1, dtype=np.float64)[:, None] + 0.5
            w0 = ((x1[i] - px) * (y2[i] - py) - (y1[i] - py) * (x2[i] - px)) / a
            w1 = ((x2[i] - px) * (y0[i] - py) - (y2[i] - py) * (x0[i] - px)) / a
            w2 = 1.0 - w0 - w1
            inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
            if not np.any(inside):
                continue
            zp = w0 * z0[i] + w1 * z1[i] + w2 * z2[i]
            sub_z = zbuf[by0 : by1 + 1, bx0 : bx1 + 1]
            mask = inside & (zp > sub_z)
            if np.any(mask):
                sub_z[mask] = zp[mask]
                img[by0 : by1 + 1, bx0 : bx1 + 1][mask] = tri_rgb_u8[i]

        # Draw crisp subtle technical crease lines where adjacent faces meet at > 35° (respecting Z-buffer!)
        edge_map: dict[tuple[int, int], list[int]] = {}
        for fi in range(len(faces)):
            if not valid[fi]:
                continue
            a_v, b_v, c_v = int(faces[fi, 0]), int(faces[fi, 1]), int(faces[fi, 2])
            for u, v in ((a_v, b_v), (b_v, c_v), (c_v, a_v)):
                key = (u, v) if u < v else (v, u)
                edge_map.setdefault(key, []).append(fi)
        crease_rgb = np.clip(base_rgb * 0.32 * 255.0, 20, 140).astype(np.uint8)
        for (u, v), flist in edge_map.items():
            is_crease = len(flist) == 1 or (len(flist) == 2 and float(np.dot(fn[flist[0]], fn[flist[1]])) < 0.80)
            if not is_crease:
                continue
            if not any(vis[fi] for fi in flist):
                continue
            p0x, p0y, p0z = sx[u], sy[u], sz[u]
            p1x, p1y, p1z = sx[v], sy[v], sz[v]
            steps = int(max(abs(p1x - p0x), abs(p1y - p0y))) + 1
            if steps < 2:
                continue
            ts = np.linspace(0.0, 1.0, steps)
            lx = np.clip((p0x + (p1x - p0x) * ts).astype(np.int32), 0, W - 1)
            ly = np.clip((p0y + (p1y - p0y) * ts).astype(np.int32), 0, H - 1)
            lz = p0z + (p1z - p0z) * ts + 0.35
            hit = lz >= zbuf[ly, lx]
            if np.any(hit):
                img[ly[hit], lx[hit]] = crease_rgb

    # Downsample 2x -> 1x Lanczos for silky-smooth studio anti-aliasing and add clean header bar
    pil_img = Image.fromarray(img).resize((width, height), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(pil_img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
    except Exception:
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), title, font=font)
    tw = bbox[2] - bbox[0]
    draw.text(((width - tw) // 2, 22), title, fill=(15, 23, 42), font=font)
    pil_img.save(out_png)


def main() -> None:
    dims = json.loads(DIMS_PATH.read_text(encoding="utf-8"))
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    RELEASE_ENC_DIR.mkdir(parents=True, exist_ok=True)
    RENDER_DIR.mkdir(parents=True, exist_ok=True)

    print("[1/5] Generating DeskPod V0.1 Top Shell (Faceplate + Stepped 1.5mm MX Switch Plate)...")
    top_shell = build_top_shell(dims)
    print("[2/5] Generating DeskPod V0.1 Bottom Shell (Portable Back + 16-Pin Backpack Dock + SHT40 Vent)...")
    bottom_shell = build_bottom_shell(dims)
    print("[3/5] Generating Detachable 30° Ergonomic Desktop Stand...")
    stand = build_30deg_stand(dims)

    print("[4/5] Running 3D interference & clearance verification against 84x58x1.6mm PCB...")
    stats = verify_pcb_fit(top_shell, bottom_shell, dims)
    sb = stand.bounding_box()
    stats["stand_bbox_mm"] = [round(sb.size.X, 2), round(sb.size.Y, 2), round(sb.size.Z, 2)]
    stats["stand_volume_cm3"] = round(stand.volume / 1000.0, 2)
    stats["total_resin_volume_cm3"] = round(stats["top_volume_cm3"] + stats["bottom_volume_cm3"] + stats["stand_volume_cm3"], 2)

    # Export individual STEP & STL files for 嘉立创三维猴
    exports = [
        ("deskpod_v0.1_top_shell", top_shell),
        ("deskpod_v0.1_bottom_shell", bottom_shell),
        ("deskpod_v0.1_30deg_stand", stand),
    ]
    stl_paths = {}
    for stem, part in exports:
        step_p = EXPORT_DIR / f"{stem}.step"
        stl_p = EXPORT_DIR / f"{stem}.stl"
        bd.export_step(part, str(step_p))
        bd.export_stl(part, str(stl_p), tolerance=0.05, angular_tolerance=0.15)
        shutil.copy2(step_p, RELEASE_ENC_DIR / step_p.name)
        shutil.copy2(stl_p, RELEASE_ENC_DIR / stl_p.name)
        stl_paths[stem] = str(stl_p)
        print(f"  [OK] Exported {step_p.name} ({step_p.stat().st_size // 1024} KB) & {stl_p.name} ({stl_p.stat().st_size // 1024} KB)")

    # Also build & export PCB mock STL (just board substrate + key placeholders) for visual exploded assembly render
    bw, bh, br = dims["board"]["width_mm"], dims["board"]["height_mm"], dims["board"]["corner_radius_mm"]
    with bd.BuildPart() as pcb_vis:
        with bd.BuildSketch(bd.Plane.XY.offset(0.0)):
            with bd.Locations([(bw / 2.0, -bh / 2.0)]):
                bd.RectangleRounded(bw, bh, br)
        bd.extrude(amount=PCB_T)
        # Add J6 & EC11 visual stand-ins so alignment is unmistakable in exploded view
        bp_cx, bp_cy = k2c(*dims["rear_backpack_interface"]["header_xy_mm"])
        with bd.BuildSketch(bd.Plane.XY.offset(-8.5)):
            with bd.Locations([(bp_cx, bp_cy)]):
                bd.Rectangle(20.4, 5.1)
        bd.extrude(amount=8.5, mode=bd.Mode.ADD)
        enc_x, enc_y = k2c(*dims["front_features"]["ec11_knob"]["xy_mm"])
        with bd.BuildSketch(bd.Plane.XY.offset(PCB_T)):
            with bd.Locations([(enc_x, enc_y)]):
                bd.Circle(3.0)
        bd.extrude(amount=22.0, mode=bd.Mode.ADD)

    pcb_vis_stl = str(RENDER_DIR / "_pcb_vis.stl")
    bd.export_stl(pcb_vis.part, pcb_vis_stl, tolerance=0.1, angular_tolerance=0.2)

    # Export combined handheld assembly STEP
    asm_step = EXPORT_DIR / "deskpod_v0.1_handheld_assembly.step"
    bd.export_step(bd.Compound(children=[top_shell, bottom_shell]), str(asm_step))
    shutil.copy2(asm_step, RELEASE_ENC_DIR / asm_step.name)

    # Save fit stats JSON
    (EXPORT_DIR / "enclosure_stats.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")

    print("[5/5] Rendering 5 Z-buffered studio-lit multi-angle 3D CAD inspection views...")
    c_top = (0.86, 0.88, 0.91, 1.0)     # Matte warm off-white resin (三维猴 9000R)
    c_bot = (0.36, 0.42, 0.50, 1.0)     # Matte slate-graphite rear case
    c_pcb = (0.14, 0.56, 0.32, 1.0)     # Classic green 4-layer PCB
    c_stand = (0.93, 0.43, 0.16, 1.0)   # Teenage Engineering warm accent orange!

    # View 1: Front 3/4 Isometric Assembled Handheld Console
    render_meshes(
        [("top", stl_paths["deskpod_v0.1_top_shell"], c_top, (0, 0, 0), 0.0),
         ("bot", stl_paths["deskpod_v0.1_bottom_shell"], c_bot, (0, 0, 0), 0.0),
         ("pcb", pcb_vis_stl, c_pcb, (0, 0, 0), 0.0)],
        RENDER_DIR / "enc_01_front_iso.png",
        elev=38, azim=-56,
        title="DeskPod V0.1 — Front Console (Stepped MX Plate + 1.69\" IPS + RGB Bar + EC11)",
    )
    # View 2: Rear 3/4 Isometric (Backpack 16-Pin Dock, 44mm M2.5 Bosses, SHT40 4-Slot Vent, Rear Ports)
    render_meshes(
        [("top", stl_paths["deskpod_v0.1_top_shell"], c_top, (0, 0, 0), 0.0),
         ("bot", stl_paths["deskpod_v0.1_bottom_shell"], c_bot, (0, 0, 0), 0.0),
         ("pcb", pcb_vis_stl, c_pcb, (0, 0, 0), 0.0)],
        RENDER_DIR / "enc_02_rear_iso.png",
        elev=-40, azim=122,
        title="DeskPod V0.1 — Rear Face (16-Pin Backpack Dock + 44mm M2.5 + SHT40 Vent + Rear Ports)",
    )
    # View 3: Exploded Assembly (Top Shell + PCB + Bottom Shell)
    render_meshes(
        [("top", stl_paths["deskpod_v0.1_top_shell"], c_top, (0, 0, 26.0), 0.0),
         ("pcb", pcb_vis_stl, c_pcb, (0, 0, 0.0), 0.0),
         ("bot", stl_paths["deskpod_v0.1_bottom_shell"], c_bot, (0, 0, -24.0), 0.0)],
        RENDER_DIR / "enc_03_exploded.png",
        elev=26, azim=-52,
        title="DeskPod V0.1 — Exploded Assembly (Top Shell / 4-Layer PCB / Bottom Shell)",
    )
    # View 4: Detachable 30° Ergonomic Desktop Dock Stand (Standalone)
    render_meshes(
        [("stand", stl_paths["deskpod_v0.1_30deg_stand"], c_stand, (0, 0, 0), 0.0)],
        RENDER_DIR / "enc_04_30deg_stand.png",
        elev=24, azim=-48,
        title="DeskPod V0.1 — Detachable 30° Ergonomic Desktop Stand (Open Rear Backpack Bay)",
    )
    # View 5: Hero Docked View — DeskPod Resting at 30° Inside the Orange Desktop Stand!
    # Map bottom shell's front-bottom edge (y=-(bh+CLEARANCE+WALL), z=BOT_OUTER_Z) rotated +30° around X onto stand cradle (y=8.0, z=6.0)
    t30 = math.radians(30.0)
    front_y = -(bh + CLEARANCE + WALL)
    y_rot_front = front_y * math.cos(t30) - BOT_OUTER_Z * math.sin(t30)
    z_rot_front = front_y * math.sin(t30) + BOT_OUTER_Z * math.cos(t30)
    dock_off = (0.0, 8.2 - y_rot_front, 6.2 - z_rot_front)
    render_meshes(
        [("stand", stl_paths["deskpod_v0.1_30deg_stand"], c_stand, (0, 0, 0), 0.0),
         ("top", stl_paths["deskpod_v0.1_top_shell"], c_top, dock_off, 30.0),
         ("bot", stl_paths["deskpod_v0.1_bottom_shell"], c_bot, dock_off, 30.0),
         ("pcb", pcb_vis_stl, c_pcb, dock_off, 30.0)],
        RENDER_DIR / "enc_05_docked_30deg.png",
        elev=24, azim=-54,
        title="DeskPod V0.1 — Full 30° Desktop Mode (Console Docked in Detachable Stand)",
    )

    print(json.dumps(stats, indent=2))
    print(f"[DONE] Stage 5 CAD & 4 renders complete -> {EXPORT_DIR.relative_to(ROOT)}/ & {RELEASE_ENC_DIR.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
