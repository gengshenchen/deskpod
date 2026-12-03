#!/usr/bin/env python3
"""Generate DeskPod V0.1 DIY Soldering Kit:
  1. releases/v0.1/deskpod_v0.1_ibom.html            (Interactive self-contained HTML Soldering Map)
  2. releases/v0.1/deskpod_v0.1_lcsc_diy_buy_2sets.csv (LCSC BOM-order CSV for 2 full boards + spares)

Reads exact geometry directly from hardware/kicad/deskpod.kicad_pcb via KiCad pcbnew API.
Never modifies hardware/kicad/.
"""
from __future__ import annotations

import csv
import json
import math
import pathlib
import re
from collections import defaultdict

import pcbnew

ROOT = pathlib.Path(__file__).resolve().parent.parent
PCB_FILE = ROOT / "hardware" / "kicad" / "deskpod.kicad_pcb"
NET_FILE = ROOT / "build" / "deskpod.net"
RELEASE_DIR = ROOT / "releases" / "v0.1"
LIVE_AUDIT_FILE = ROOT / "build" / "lcsc_live_audit.json"

LCSC_OVERRIDES = {
    "C72043": ("C2290", "WHITE FULL (KT-0603W Basic)"),
    "C2976072": ("C55109522", "WS2812C-2020-V6"),
    "C5184526": ("C41430893", "CPG151101S11-16"),
}

HOLE_REFS = {"H1", "H2", "H3", "H4", "H5", "H6"}

# Clear Chinese polarity & hand-soldering notes shown when clicking a part in iBOM
POLARITY_NOTES = {
    "U1": "【方向】PCB 天线伸出顶边外侧，屏蔽罩朝内。用加热台/热风枪或烙铁逐脚焊外圈 41 个邮票孔即可。",
    "U2": "【极性】ESOP-8 芯片 1 脚圆点对准红色标记焊盘（底部带散热 EPAD，建议刷锡膏热风吹焊）。",
    "U3": "【极性】SOT-23-5 芯片 1 脚对准红色标记焊盘（3 脚侧与 2 脚侧防呆不可反）。",
    "U4": "【极性】SOT-23-6 芯片 1 脚圆点对准红色标记焊盘（贴在 USB-C 正下方）。",
    "U5": "【极性·最精细】1.5×1.5mm DFN-4 温湿度传感器！1 脚标记对准红点，务必涂薄锡膏+热风枪轻吹自对准（勿吹过热或进助焊剂污染感应窗）。",
    "D1": "【极性】肖特基二极管 SS34，管身白色阴极杠（K）朝向红色标记焊盘（接 V_SYS）。",
    "Q1": "【防呆】SOT-23 3 脚单双侧防呆，直接对准焊盘即可。",
    "Q2": "【防呆】SOT-23 3 脚单双侧防呆，直接对准焊盘即可。",
    "Q3": "【防呆】SOT-23 3 脚单双侧防呆，直接对准焊盘即可。",
    "Q4": "【防呆】SOT-23 3 脚单双侧防呆，直接对准焊盘即可。",
    "Q5": "【防呆】SOT-23 3 脚单双侧防呆，直接对准焊盘即可。",
    "Q6": "【防呆·主电源开关MOS】SOT-23 AO3401A（4A P-MOS），配合 SW1 实现 0.04mA 信号切换 4A 主电源，单双侧防呆直接对准焊盘。",
    "LED1": "【极性·顶层】WS2812C-2020-V6，缺角 1 脚（DOUT）对准红点！热风温度控制 ≤ 260°C 轻吹防烫坏塑料体。",
    "LED2": "【极性·顶层】同 LED1，缺角 1 脚对准红点。",
    "LED3": "【极性·顶层】同 LED1，缺角 1 脚对准红点。",
    "LED4": "【极性】0603 红色充电灯，灯珠背面绿色 T/三角箭头尖端（阴极）对准红色标记焊盘。",
    "LED5": "【极性】0603 白色充满灯（C2290），背面绿色阴极标记对准红色标记焊盘。",
    "J1": "【重点】16 脚 USB-C 插座，金属外壳定位脚先卡入通孔，插口朝顶边伸出；用钢网刷锡膏或针筒锡膏+热风吹焊最防连锡。",
    "J2": "【防呆】Qwiic SH1.0 卧贴座，白色插口朝向顶边板外，4 根细脚在板内侧。",
    "J3": "【防呆】同 J2，白色插口朝顶边板外。",
    "J4": "【极性·防呆】锂电池 JST-PH 2.0 卧贴座，白色开口朝向板内空旷区（背离顶边），红点处为正极 + (V_BAT)。防呆缺口朝上正看开口时：左黑(- GND)、右红(+ V_BAT)！淘宝电池常见反接，插前必核对！",
    "SW1": "【防呆】电源拨动开关（仅切 Q6 0.04mA 栅极信号），黑色拨柄朝顶边伸出板外，定位柱卡入孔内。",
    "K1": "【防呆】瀚源 CPG151101S11-16（1:1 兼容凯华 MX 轴座），对准背面 3.0mm 孔定位柱烙铁焊两端大焊盘；PCB 已自带 5 脚孔，3/5 脚轴免剪脚直插。",
    "K2": "【防呆】同 K1。",
    "K3": "【防呆】同 K1。",
    "L1": "【无极性】2.2uH 功率电感，大电流焊盘建议多吃锡。",
    "R3": "【⚠️ 重要·实焊改值】适配 502540 (500mAh) 锂电池，请改焊 4.7kΩ (C23162) 使充电电流=255mA (0.51C 黄金慢充，不发热)！仅改用 1200mAh 大电池时才焊 2.2kΩ (C4190)。",
    "C17": "【⚠️ 重要·实焊替代】原 10nF (C57112) 已取消，直接用立创本单 100nF (C14663) 焊上即可（1.0ms 滤波更稳），或用公司实验室 0603 10nF 亦可。",
    "C18": "【⚠️ 重要·实焊替代】同 C17，直接用 100nF (C14663) 焊上即可。",
    "ENC1": "【顶层直插·淘宝现货】EC11 20mm 半圆柄（5 脚带开关）从顶面插入，背面烙铁焊 5 脚 + 2 个固定大脚。",
    "J5": "【⚠️ 重要·V0.1 屏幕软线接法】不焊 8.5mm 排母！淘宝 ¥9 蓝板（不焊针款）横放后与 J5 首尾相反，请用 8 根 3~4cm 细软线按丝印一一对焊：J5.1(最上方孔)=GND, J5.2=VCC, J5.3=SCL, J5.4=SDA, J5.5=RES, J5.6=DC, J5.7=CS, J5.8(最下)=BLK；屏幕正面贴齐上壳视窗内侧。",
    "J6": "【可选不焊】背面 2×8 16-Pin 扩展背夹槽；首台暂不接背夹建议空着不焊，让底壳内部给 502540 电池留足空间！",
}

# Actual DIY hand-solder part overrides for V0.1 500mAh build (sync with paid LCSC order SO26120210220)
DIY_REF_OVERRIDES = {
    "R3": ("C23162", "4.7k 实焊替代2.2k (255mA·500mAh)"),
    "C17": ("C14663", "100nF 实焊替代10nF (EC11消抖)"),
    "C18": ("C14663", "100nF 实焊替代10nF (EC11消抖)"),
}

# Recommended hand-soldering order (lower = solder earlier)
def stage_for_group(layer: str, refs: list[str], lcsc: str) -> tuple[int, str]:
    r0 = refs[0]
    if layer == "Top":
        if r0.startswith("LED"):
            return (4, "④ 顶面 RGB 灯珠 (最后吹焊)")
        return (5, "⑤ 直插大件 (电烙铁收尾)")
    if r0 == "J6":
        return (5, "⑤ 直插大件 (电烙铁收尾)")
    if r0 in ("U5", "J1", "U2", "U3", "U4", "U1", "L1"):
        return (1, "① 背面核心 IC / Type-C / 电感")
    if r0[0] in ("R", "C", "Q", "D") or r0.startswith("LED"):
        return (2, "② 背面阻容 / MOS / 二极管 / 指示灯")
    return (3, "③ 背面开关 / 插座 / 凯华轴座")


def parse_netlist_meta() -> dict[str, dict[str, str]]:
    if not NET_FILE.exists():
        return {}
    txt = NET_FILE.read_text(encoding="utf-8")
    comps = {}
    for m in re.finditer(r'\(comp\s+\(ref "([^"]+)"\)(.*?)\n\t\t\)', txt, re.S):
        ref, blk = m.group(1), m.group(2)
        val_m = re.search(r'\(value "([^"]*)"\)', blk)
        fp_m = re.search(r'\(footprint "([^"]*)"\)', blk)
        lcsc_m = re.search(r'\(field\s+\(name "LCSC"\)\s+"([^"]*)"', blk)
        if not lcsc_m:
            lcsc_m = re.search(r'\(property\s+\(name "LCSC"\)\s+\(value "([^"]*)"\)', blk)
        lcsc = lcsc_m.group(1) if lcsc_m else ""
        val = val_m.group(1) if val_m else ""
        if lcsc in LCSC_OVERRIDES:
            lcsc, val = LCSC_OVERRIDES[lcsc]
        fp = (fp_m.group(1) if fp_m else "").split(":")[-1]
        comps[ref] = {"value": val, "footprint": fp, "lcsc": lcsc}
    return comps


def to_mm(iu: int) -> float:
    return round(pcbnew.ToMM(iu), 3)


def extract_board_data(board: pcbnew.BOARD, meta: dict[str, dict[str, str]]) -> dict:
    # Board bounding box from Edge.Cuts
    edges = []
    silks_f = []
    silks_b = []

    for d in board.GetDrawings():
        if not isinstance(d, pcbnew.PCB_SHAPE):
            continue
        lname = board.GetLayerName(d.GetLayer())
        if lname not in ("Edge.Cuts", "F.SilkS", "B.SilkS"):
            continue
        st = d.GetShape()
        item = None
        if st == pcbnew.SHAPE_T_SEGMENT:
            s, e = d.GetStart(), d.GetEnd()
            item = {"t": "l", "x1": to_mm(s.x), "y1": to_mm(s.y), "x2": to_mm(e.x), "y2": to_mm(e.y)}
        elif st == pcbnew.SHAPE_T_RECT:
            s, e = d.GetStart(), d.GetEnd()
            item = {"t": "r", "x1": to_mm(s.x), "y1": to_mm(s.y), "x2": to_mm(e.x), "y2": to_mm(e.y)}
        elif st == pcbnew.SHAPE_T_CIRCLE:
            c = d.GetCenter()
            item = {"t": "c", "cx": to_mm(c.x), "cy": to_mm(c.y), "r": to_mm(d.GetRadius())}
        elif st == pcbnew.SHAPE_T_ARC:
            s, m, e = d.GetStart(), d.GetArcMid(), d.GetEnd()
            # Approximate small corner arc with 2 chords (crisp at PCB zoom scale)
            item = {"t": "a", "pts": [[to_mm(s.x), to_mm(s.y)], [to_mm(m.x), to_mm(m.y)], [to_mm(e.x), to_mm(e.y)]]}
        if item:
            if lname == "Edge.Cuts":
                edges.append(item)
            elif lname == "F.SilkS":
                silks_f.append(item)
            else:
                silks_b.append(item)

    holes = []
    parts = []

    for fp in sorted(board.GetFootprints(), key=lambda f: f.GetReference()):
        ref = fp.GetReference()
        pos = fp.GetPosition()
        cx, cy = to_mm(pos.x), to_mm(pos.y)
        layer = "Bottom" if fp.GetLayerName() == "B.Cu" else "Top"

        if ref in HOLE_REFS:
            drill = 2.7
            for pad in fp.Pads():
                d = to_mm(pad.GetDrillSize().x)
                if d > 0:
                    drill = d
            holes.append({"ref": ref, "x": cx, "y": cy, "d": drill})
            continue

        # Also extract footprint silkscreen graphics for clear visual outline
        for item in fp.GraphicalItems():
            if not isinstance(item, pcbnew.PCB_SHAPE):
                continue
            lname = board.GetLayerName(item.GetLayer())
            if lname not in ("F.SilkS", "B.SilkS"):
                continue
            st = item.GetShape()
            g = None
            if st == pcbnew.SHAPE_T_SEGMENT:
                s, e = item.GetStart(), item.GetEnd()
                g = {"t": "l", "x1": to_mm(s.x), "y1": to_mm(s.y), "x2": to_mm(e.x), "y2": to_mm(e.y)}
            elif st == pcbnew.SHAPE_T_RECT:
                s, e = item.GetStart(), item.GetEnd()
                g = {"t": "r", "x1": to_mm(s.x), "y1": to_mm(s.y), "x2": to_mm(e.x), "y2": to_mm(e.y)}
            elif st == pcbnew.SHAPE_T_CIRCLE:
                c = item.GetCenter()
                g = {"t": "c", "cx": to_mm(c.x), "cy": to_mm(c.y), "r": to_mm(item.GetRadius())}
            if g:
                (silks_f if lname == "F.SilkS" else silks_b).append(g)

        info = meta.get(ref, {})
        val = info.get("value") or fp.GetValue()
        lcsc = info.get("lcsc") or ""
        if not lcsc and fp.HasField("LCSC"):
            lcsc = fp.GetFieldText("LCSC")
        if lcsc in LCSC_OVERRIDES:
            lcsc, val = LCSC_OVERRIDES[lcsc]
        if ref in DIY_REF_OVERRIDES:
            lcsc, val = DIY_REF_OVERRIDES[ref]
        fp_name = info.get("footprint") or str(fp.GetFPID().GetLibItemName())

        pads = []
        min_x, min_y = 1e9, 1e9
        max_x, max_y = -1e9, -1e9
        for pad in fp.Pads():
            pp = pad.GetPosition()
            px, py = to_mm(pp.x), to_mm(pp.y)
            pw, ph = to_mm(pad.GetSize().x), to_mm(pad.GetSize().y)
            if pw <= 0 or ph <= 0:
                continue
            prot = round(pad.GetOrientationDegrees(), 1)
            pnum = pad.GetNumber()
            pnet = pad.GetNetname()
            is_tht = pad.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)
            sh = "c" if pad.GetShape() in (pcbnew.PAD_SHAPE_CIRCLE, pcbnew.PAD_SHAPE_OVAL) else "r"

            # Mark Pin 1 / Cathode / Positive clearly for polarized parts
            is_pin1 = False
            if ref in ("U1", "U2", "U3", "U4", "U5", "LED1", "LED2", "LED3", "J5", "J6", "ENC1") and pnum == "1":
                is_pin1 = True
            elif ref == "D1" and pnum == "1":  # SMA cathode is Pin 1 (V_SYS)
                is_pin1 = True
            elif ref in ("LED4", "LED5") and ("CHRG" in pnet or "STDBY" in pnet):  # True cathode pad (LED4=Pin2, LED5=Pin1)
                is_pin1 = True
            elif ref == "J4" and "V_BAT" in pnet:  # Only mark positive + (Pin 2 V_BAT)
                is_pin1 = True

            pads.append({
                "x": px, "y": py, "w": pw, "h": ph, "rot": prot,
                "sh": sh, "n": pnum, "net": pnet, "tht": is_tht, "p1": is_pin1,
            })
            rad = max(pw, ph) / 2.0
            min_x = min(min_x, px - rad)
            min_y = min(min_y, py - rad)
            max_x = max(max_x, px + rad)
            max_y = max(max_y, py + rad)

        if min_x > max_x:
            min_x, min_y, max_x, max_y = cx - 1, cy - 1, cx + 1, cy + 1

        # Determine display assembly side (J6 is mounted on Bottom for rear Backpack!)
        assy_layer = "Bottom" if ref == "J6" else layer

        parts.append({
            "ref": ref,
            "val": val,
            "fp": fp_name,
            "lcsc": lcsc,
            "layer": assy_layer,
            "cx": cx,
            "cy": cy,
            "bbox": [round(min_x, 2), round(min_y, 2), round(max_x, 2), round(max_y, 2)],
            "note": POLARITY_NOTES.get(ref, ""),
            "pads": pads,
        })

    # Group into BOM rows by (layer, lcsc or val, fp); keep special DIY substitute refs (R3, C17/C18) visually distinct!
    grouped: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for p in parts:
        grp_k = f"{p['lcsc']}__{p['val']}" if p["ref"] in DIY_REF_OVERRIDES else (p["lcsc"] or p["val"])
        key = (p["layer"], grp_k, p["fp"])
        grouped[key].append(p)

    groups = []
    for (layer, _k, fp_name), plist in grouped.items():
        plist.sort(key=lambda x: (re.sub(r'\d+', '', x["ref"]), int(re.search(r'\d+', x["ref"]).group()) if re.search(r'\d+', x["ref"]) else 0))
        refs = [x["ref"] for x in plist]
        stage_id, stage_name = stage_for_group(layer, refs, plist[0]["lcsc"])
        note = next((x["note"] for x in plist if x["note"]), "")
        groups.append({
            "id": f"{layer}_{_k or refs[0]}_{fp_name}",
            "stage_id": stage_id,
            "stage": stage_name,
            "layer": layer,
            "val": plist[0]["val"],
            "lcsc": plist[0]["lcsc"],
            "fp": fp_name,
            "refs": refs,
            "qty": len(refs),
            "note": note,
        })

    groups.sort(key=lambda g: (g["stage_id"], g["refs"][0]))

    aux = board.GetDesignSettings().GetAuxOrigin()
    board_h = round(pcbnew.ToMM(aux.y), 2) if pcbnew.ToMM(aux.y) > 40.0 else 64.0
    return {
        "board_w": 84.0,
        "board_h": board_h,
        "edges": edges,
        "silks_f": silks_f,
        "silks_b": silks_b,
        "holes": holes,
        "parts": {p["ref"]: p for p in parts},
        "groups": groups,
    }


def export_lcsc_diy_csv(data: dict) -> tuple[pathlib.Path, int, float]:
    """Generate LCSC BOM-upload CSV for 2 full DIY boards + generous small-part spares."""
    prices_usd = {}
    if LIVE_AUDIT_FILE.exists():
        audit = json.loads(LIVE_AUDIT_FILE.read_text(encoding="utf-8"))
        if isinstance(audit, list):
            for rec in audit:
                if "lcsc" in rec:
                    prices_usd[rec["lcsc"]] = float(rec.get("price_usd", 0.0))
        elif isinstance(audit, dict):
            for lcsc, rec in audit.items():
                prices_usd[lcsc] = float(rec.get("price_usd", 0.0))
    # Verified real LCSC unit prices (USD) for newly remapped SKUs & fallback items
    for k, v in (
        ("C2290", 0.0085),
        ("C55109522", 0.0996),
        ("C41430893", 0.0450),
        ("C318884", 0.0197),
        ("C255515", 0.70),
    ):
        if prices_usd.get(k, 0.0) <= 0.0:
            prices_usd[k] = v

    # Aggregate across all layers strictly for valid LCSC Cxxxxxx part numbers
    by_lcsc: dict[str, dict] = {}
    for g in data["groups"]:
        lcsc = g["lcsc"].strip()
        if not re.fullmatch(r"C\d+", lcsc):
            continue
        if lcsc not in by_lcsc:
            csv_val = g["val"]
            if lcsc == "C23162":
                csv_val = "4.7k 1% (R3=255mA·500mAh + I2C上拉)"
            elif lcsc == "C14663":
                csv_val = "100nF (含C17/C18替代10nF)"
            by_lcsc[lcsc] = {
                "lcsc": lcsc,
                "val": csv_val,
                "fp": g["fp"],
                "refs": [],
                "layer": g["layer"],
                "stage_id": g["stage_id"],
            }
        by_lcsc[lcsc]["refs"].extend(g["refs"])

    def diy_qty_2sets(lcsc: str, per_board: int, refs: list[str]) -> tuple[int, str]:
        r0 = refs[0]
        if r0[0] in ("R", "C"):
            # 0603/0805 passives cost ~¥0.01-0.05 each; buy 20-50 so tweezers never stall you
            q = max(20, int(math.ceil((per_board * 2 * 1.5) / 10.0) * 10))
            return q, "阻容极便宜，含防镊子崩飞备料"
        if r0 in ("U1", "U5", "ENC1"):
            return 2, "核心件，按 2 台实需采购（ENC1 也可在淘宝 2-3 元/颗顺手买）"
        if r0.startswith("LED"):
            return max(10, per_board * 3), "灯珠含备损（吹焊防烫损）"
        if r0[0] in ("Q", "D"):
            return max(5, per_board * 3), "MOS/二极管便宜，多备几颗"
        if r0 == "K1":
            return 10, "凯华热插拔轴座（2 台需 6 颗，凑整 10 颗）"
        if r0 in ("J1", "U2", "U3", "U4", "L1", "SW1", "SW2", "J2", "J4"):
            return max(3, per_board * 2 + 1), "2 台实需 + 1 颗备损"
        return max(3, per_board * 2), "2 套含备料"

    rows = []
    est_rmb_total = 0.0
    for rec in sorted(by_lcsc.values(), key=lambda x: (x["stage_id"], x["refs"][0])):
        per_board = len(rec["refs"])
        buy_qty, note = diy_qty_2sets(rec["lcsc"], per_board, rec["refs"])
        unit_rmb = prices_usd.get(rec["lcsc"], 0.15) * 7.25
        sub_rmb = unit_rmb * buy_qty
        est_rmb_total += sub_rmb
        rows.append({
            "商品编号": rec["lcsc"],
            "型号/参数": rec["val"],
            "封装": rec["fp"],
            "单板用量": per_board,
            "采购数量(2套含备料)": buy_qty,
            "贴片面": rec["layer"],
            "位号": ",".join(rec["refs"]),
            "预估小计(元)": f"{sub_rmb:.2f}",
            "采购说明": note,
        })

    out_csv = RELEASE_DIR / "deskpod_v0.1_lcsc_diy_buy_2sets.csv"
    # UTF-8 with BOM so Excel/WPS and szlcsc.com BOM tool read Chinese headers cleanly
    with out_csv.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return out_csv, len(rows), est_rmb_total


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>DeskPod V0.1 — 交互式手焊导航图 (iBOM)</title>
<style>
  :root{--bg:#0b0e14;--panel:#131822;--hi:#1b2230;--bd:#273142;--fg:#f1f5f9;--mut:#8b99af;--org:#ff5a1f;--cyn:#38bdf8;--grn:#22c55e;--amb:#f59e0b;--red:#ef4444}
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--fg);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",ui-monospace,Menlo,sans-serif;height:100vh;display:flex;flex-direction:column;overflow:hidden}
  header{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;padding:10px 16px;background:var(--panel);border-bottom:1px solid var(--bd)}
  .brand{display:flex;align-items:center;gap:10px;font-weight:700;font-size:15px}
  .dot{width:10px;height:10px;border-radius:2px;background:var(--org)}
  .controls{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
  button{background:var(--hi);color:var(--fg);border:1px solid var(--bd);border-radius:6px;padding:6px 12px;font-size:12px;font-weight:600;cursor:pointer}
  button.active{background:var(--org);border-color:var(--org);color:#fff}
  button:hover{filter:brightness(1.12)}
  .prog-wrap{display:flex;align-items:center;gap:8px;font-size:12px;font-family:ui-monospace,monospace;color:var(--cyn)}
  .prog-bar{width:110px;height:8px;background:var(--bg);border:1px solid var(--bd);border-radius:99px;overflow:hidden}
  .prog-fill{height:100%;background:var(--grn);width:0%;transition:width .2s}
  main{flex:1;display:flex;min-height:0}
  aside{width:460px;min-width:340px;max-width:48vw;background:var(--panel);border-right:1px solid var(--bd);display:flex;flex-direction:column;min-height:0}
  .search-bar{padding:10px;border-bottom:1px solid var(--bd);display:flex;gap:8px}
  .search-bar input{flex:1;padding:7px 10px;border-radius:6px;border:1px solid var(--bd);background:var(--bg);color:var(--fg);font-size:12px}
  .bom-list{flex:1;overflow-y:auto;padding:8px}
  .stage-hdr{font-size:11px;font-weight:700;color:var(--org);padding:8px 8px 4px;letter-spacing:.5px;border-bottom:1px solid var(--bd);margin-top:6px}
  .row{display:grid;grid-template-columns:24px 1fr auto;gap:8px;align-items:start;padding:8px;border-radius:7px;border:1px solid transparent;margin-top:4px;cursor:pointer;background:rgba(255,255,255,.015)}
  .row:hover{background:var(--hi);border-color:var(--bd)}
  .row.sel{background:#231814;border-color:var(--org)}
  .row.done{opacity:.48}
  .row input[type=checkbox]{width:16px;height:16px;margin-top:2px;accent-color:var(--grn);cursor:pointer}
  .val{font-weight:700;font-size:13px;color:var(--fg)}
  .sub{font-size:11px;color:var(--mut);font-family:ui-monospace,monospace;margin-top:2px}
  .lcsc{color:var(--cyn);font-weight:600}
  .qty{font-family:ui-monospace,monospace;font-size:12px;padding:2px 7px;border-radius:99px;background:var(--bg);border:1px solid var(--bd);color:var(--amb)}
  .refs{display:flex;flex-wrap:wrap;gap:4px;margin-top:5px}
  .ref-chip{font-family:ui-monospace,monospace;font-size:11px;padding:1px 6px;border-radius:4px;background:var(--bg);border:1px solid var(--bd);color:#cbd5e1}
  .ref-chip.one{border-color:var(--cyn);color:var(--cyn);background:#0c2231}
  .canvas-col{flex:1;display:flex;flex-direction:column;min-width:0;position:relative;background:#080a0f}
  .banner{padding:10px 16px;background:var(--panel);border-bottom:1px solid var(--bd);font-size:12px;display:flex;justify-content:space-between;align-items:center;gap:12px;min-height:42px}
  .banner .note{color:var(--amb);font-weight:600}
  .banner .mirror-tag{font-family:ui-monospace,monospace;font-size:11px;padding:3px 8px;border-radius:99px;border:1px solid var(--cyn);color:var(--cyn);white-space:nowrap}
  .svg-wrap{flex:1;position:relative;overflow:hidden;cursor:grab;user-select:none}
  .svg-wrap:active{cursor:grabbing}
  svg{width:100%;height:100%;display:block}
  .legend{position:absolute;right:14px;bottom:14px;background:rgba(19,24,34,.92);border:1px solid var(--bd);border-radius:8px;padding:8px 12px;font-size:11px;color:var(--mut);display:flex;gap:12px;align-items:center}
  .sw{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px;vertical-align:middle}
</style>
</head>
<body>
<header>
  <div class="brand"><span class="dot"></span>DeskPod V0.1 交互式手焊导航图 <span style="color:var(--mut);font-weight:400;font-size:12px">84×64mm 4层板</span></div>
  <div class="controls">
    <button id="btnBottom" class="active" onclick="setSide('Bottom')">背面 Bottom (83颗·镜像实景)</button>
    <button id="btnTop" onclick="setSide('Top')">正面 Top (RGB + 直插)</button>
    <button onclick="resetView()">重置缩放</button>
    <button onclick="clearChecks()">清空打勾</button>
    <div class="prog-wrap">
      <div class="prog-bar"><div class="prog-fill" id="progFill"></div></div>
      <span id="progTxt">0/0</span>
    </div>
  </div>
</header>

<main>
  <aside>
    <div style="padding:8px 10px;background:#231814;border-bottom:1px solid #5c3318;font-size:11.5px;line-height:1.55;color:#fed7aa">
      <b style="color:#fb923c">⚠️ V0.1 实焊必看 4 条变更备忘（已同步立创实单）：</b><br>
      ① <b>R3</b> 改焊 <b>4.7kΩ (C23162)</b>（255mA 完美适配 500mAh 电池，别焊 2.2k）<br>
      ② <b>C17, C18</b> 直接用 <b>100nF (C14663)</b> 替代已取消的 10nF<br>
      ③ <b>J5</b> <b>不焊排母</b>，用 8 根 3~4cm 细软线按 <code>1:GND→8:BLK</code> 对焊不焊针蓝板<br>
      ④ <b>J6</b> 背面 16P 排母首台可<b>空着不焊</b>，方便底壳放 502540 锂电池
    </div>
    <div class="search-bar">
      <input id="q" placeholder="搜索位号 (如 U5 / R3 / Q6) 或料号 (如 C14663 / 100nF)..." oninput="renderList()">
    </div>
    <div class="bom-list" id="bomList"></div>
  </aside>

  <section class="canvas-col">
    <div class="banner">
      <div id="infoBanner">👆 点击左侧任意元件，右侧焊盘立刻高亮（红点 = 1 脚 / 阴极 / 正极）</div>
      <div class="mirror-tag" id="mirrorTag">背面实景镜像（与翻面放桌上一致）</div>
    </div>
    <div class="svg-wrap" id="svgWrap">
      <svg id="pcbSvg" viewBox="-4 -4 92 72"></svg>
      <div class="legend">
        <span><i class="sw" style="background:#ff5a1f"></i>选中焊盘</span>
        <span><i class="sw" style="background:#ef4444;border-radius:50%"></i>1脚/阴极/正极</span>
        <span><i class="sw" style="background:#22c55e"></i>已焊完</span>
        <span>滚轮缩放 · 拖拽平移</span>
      </div>
    </div>
  </section>
</main>

<script>
const DATA = __DATA_JSON__;
const STORAGE_KEY = 'deskpod_v01_ibom_done_v1';

let activeSide = 'Bottom';
let selectedGroupId = null;
let selectedSingleRef = null;
let doneGroups = new Set(JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]'));

// Pan & zoom state in SVG viewBox coordinates
let vb = { x: -5, y: -5, w: DATA.board_w + 10, h: DATA.board_h + 10 };
let dragging = false, dragStart = null;

function mx(x){ return activeSide === 'Bottom' ? (DATA.board_w - x) : x; }
function saveDone(){ localStorage.setItem(STORAGE_KEY, JSON.stringify([...doneGroups])); }

function setSide(side){
  activeSide = side;
  selectedGroupId = null;
  selectedSingleRef = null;
  document.getElementById('btnBottom').classList.toggle('active', side === 'Bottom');
  document.getElementById('btnTop').classList.toggle('active', side === 'Top');
  document.getElementById('mirrorTag').textContent = side === 'Bottom'
    ? '背面实景镜像（翻面放桌上 · USB-C 在右上）'
    : '正面实景视角（正放桌上 · USB-C 在左上）';
  updateBanner(null);
  renderList();
  renderBoard();
}

function resetView(){
  vb = { x: -5, y: -5, w: DATA.board_w + 10, h: DATA.board_h + 10 };
  applyViewBox();
}
function applyViewBox(){
  document.getElementById('pcbSvg').setAttribute('viewBox', `${vb.x} ${vb.y} ${vb.w} ${vb.h}`);
}

function clearChecks(){
  if(!confirm('确定清空所有已焊打勾进度？')) return;
  doneGroups.clear(); saveDone(); renderList(); renderBoard();
}

function updateProgress(){
  let total = 0, done = 0;
  DATA.groups.forEach(g => {
    total += g.qty;
    if(doneGroups.has(g.id)) done += g.qty;
  });
  const pct = total ? Math.round((done / total) * 100) : 0;
  document.getElementById('progFill').style.width = pct + '%';
  document.getElementById('progTxt').textContent = `${done}/${total} (${pct}%)`;
}

function updateBanner(group, singleRef=null){
  const el = document.getElementById('infoBanner');
  if(!group){
    el.innerHTML = '👆 点击左侧任意元件，右侧焊盘立刻高亮（<span style="color:var(--red)">红点 = 1脚 / 阴极 / 正极</span>）';
    return;
  }
  const focus = singleRef ? `${singleRef} (${group.val})` : `${group.val} × ${group.qty}`;
  const lcsc = group.lcsc ? ` · <span style="color:var(--cyn)">${group.lcsc}</span>` : '';
  const note = group.note ? ` <span class="note">— ${group.note}</span>` : ' — 无极性，正反均可焊';
  el.innerHTML = `<b>${focus}</b>${lcsc}${note}`;
}

function renderList(){
  updateProgress();
  const q = document.getElementById('q').value.trim().toLowerCase();
  const box = document.getElementById('bomList');
  box.innerHTML = '';

  const filtered = DATA.groups.filter(g => {
    if(g.layer !== activeSide) return false;
    if(!q) return true;
    return g.val.toLowerCase().includes(q)
      || g.lcsc.toLowerCase().includes(q)
      || g.fp.toLowerCase().includes(q)
      || g.refs.some(r => r.toLowerCase().includes(q));
  });

  let lastStage = '';
  filtered.forEach(g => {
    if(g.stage !== lastStage){
      lastStage = g.stage;
      const sh = document.createElement('div');
      sh.className = 'stage-hdr';
      sh.textContent = g.stage;
      box.appendChild(sh);
    }
    const isDone = doneGroups.has(g.id);
    const isSel = selectedGroupId === g.id;
    const row = document.createElement('div');
    row.className = 'row' + (isSel ? ' sel' : '') + (isDone ? ' done' : '');

    const chk = document.createElement('input');
    chk.type = 'checkbox';
    chk.checked = isDone;
    chk.onclick = (e) => {
      e.stopPropagation();
      if(chk.checked) doneGroups.add(g.id); else doneGroups.delete(g.id);
      saveDone(); renderList(); renderBoard();
    };

    const mid = document.createElement('div');
    const v = document.createElement('div'); v.className = 'val'; v.textContent = g.val;
    const sub = document.createElement('div'); sub.className = 'sub';
    sub.innerHTML = `${g.lcsc ? `<span class="lcsc">${g.lcsc}</span> · ` : ''}${g.fp}`;

    const refsDiv = document.createElement('div'); refsDiv.className = 'refs';
    g.refs.forEach(r => {
      const chip = document.createElement('span');
      chip.className = 'ref-chip' + (selectedSingleRef === r ? ' one' : '');
      chip.textContent = r;
      chip.onclick = (e) => {
        e.stopPropagation();
        selectedGroupId = g.id;
        selectedSingleRef = (selectedSingleRef === r) ? null : r;
        updateBanner(g, selectedSingleRef);
        renderList(); renderBoard();
      };
      refsDiv.appendChild(chip);
    });

    mid.append(v, sub, refsDiv);
    const qty = document.createElement('div'); qty.className = 'qty'; qty.textContent = `×${g.qty}`;

    row.onclick = () => {
      selectedGroupId = (selectedGroupId === g.id && !selectedSingleRef) ? null : g.id;
      selectedSingleRef = null;
      updateBanner(selectedGroupId ? g : null);
      renderList(); renderBoard();
    };
    row.append(chk, mid, qty);
    box.appendChild(row);
  });
}

function svgEl(tag, attrs){
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for(const [k,v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
}

function drawShapeList(parent, items, stroke, sw){
  items.forEach(it => {
    if(it.t === 'l'){
      parent.appendChild(svgEl('line', {x1:mx(it.x1), y1:it.y1, x2:mx(it.x2), y2:it.y2, stroke, 'stroke-width':sw, 'stroke-linecap':'round'}));
    } else if(it.t === 'r'){
      const x1 = mx(it.x1), x2 = mx(it.x2);
      const x = Math.min(x1, x2), y = Math.min(it.y1, it.y2);
      parent.appendChild(svgEl('rect', {x, y, width:Math.abs(x2-x1), height:Math.abs(it.y2-it.y1), fill:'none', stroke, 'stroke-width':sw}));
    } else if(it.t === 'c'){
      parent.appendChild(svgEl('circle', {cx:mx(it.cx), cy:it.cy, r:it.r, fill:'none', stroke, 'stroke-width':sw}));
    } else if(it.t === 'a'){
      const d = it.pts.map((p,i) => `${i===0?'M':'L'}${mx(p[0])} ${p[1]}`).join(' ');
      parent.appendChild(svgEl('path', {d, fill:'none', stroke, 'stroke-width':sw}));
    }
  });
}

function renderBoard(){
  const svg = document.getElementById('pcbSvg');
  svg.innerHTML = '';
  applyViewBox();

  // Board substrate background
  svg.appendChild(svgEl('rect', {x:0, y:0, width:DATA.board_w, height:DATA.board_h, rx:3, ry:3, fill:'#111c18', stroke:'#2d4d3e', 'stroke-width':0.25}));

  // Silkscreen (current side)
  const silks = activeSide === 'Bottom' ? DATA.silks_b : DATA.silks_f;
  const gSilk = svgEl('g', {opacity:'0.35'});
  drawShapeList(gSilk, silks, '#cbd5e1', 0.14);
  svg.appendChild(gSilk);

  // Edge cuts (including SHT40 U-slot!)
  const gEdge = svgEl('g', {});
  drawShapeList(gEdge, DATA.edges, '#f59e0b', 0.3);
  svg.appendChild(gEdge);

  // Mounting holes
  DATA.holes.forEach(h => {
    svg.appendChild(svgEl('circle', {cx:mx(h.x), cy:h.y, r:h.d/2, fill:'#080a0f', stroke:'#64748b', 'stroke-width':0.25}));
    const t = svgEl('text', {x:mx(h.x), y:h.y+0.4, fill:'#64748b', 'font-size':1.2, 'text-anchor':'middle', 'font-family':'monospace'});
    t.textContent = h.ref;
    svg.appendChild(t);
  });

  // Determine highlighted refs
  const selGroup = DATA.groups.find(g => g.id === selectedGroupId);
  const hlRefs = new Set(selectedSingleRef ? [selectedSingleRef] : (selGroup ? selGroup.refs : []));
  const hasSelection = hlRefs.size > 0;

  // Map ref -> done state
  const refDone = new Set();
  DATA.groups.forEach(g => { if(doneGroups.has(g.id)) g.refs.forEach(r => refDone.add(r)); });

  // Draw all parts on current side (non-highlighted first, then highlighted on top)
  const sideParts = Object.values(DATA.parts).filter(p => p.layer === activeSide);
  const ordered = [
    ...sideParts.filter(p => !hlRefs.has(p.ref)),
    ...sideParts.filter(p => hlRefs.has(p.ref)),
  ];

  ordered.forEach(p => {
    const isHl = hlRefs.has(p.ref);
    const isDone = refDone.has(p.ref);
    const g = svgEl('g', {opacity: hasSelection ? (isHl ? '1' : '0.22') : '0.92'});

    // Subtle bounding box for selected parts
    const [x1, y1, x2, y2] = p.bbox;
    const bx = Math.min(mx(x1), mx(x2)) - 0.35;
    const by = Math.min(y1, y2) - 0.35;
    const bw = Math.abs(x2 - x1) + 0.7;
    const bh = Math.abs(y2 - y1) + 0.7;
    if(isHl){
      g.appendChild(svgEl('rect', {x:bx, y:by, width:bw, height:bh, rx:0.4, fill:'rgba(255,90,31,0.16)', stroke:'#ff5a1f', 'stroke-width':0.35}));
    }

    // Pads
    p.pads.forEach(pd => {
      const px = mx(pd.x), py = pd.y;
      const rot = activeSide === 'Bottom' ? (-pd.rot) : pd.rot;
      let fill = isDone ? '#1e6b3c' : '#64748b';
      if(isHl) fill = pd.p1 ? '#ef4444' : '#ff5a1f';
      else if(pd.p1 && !isDone) fill = '#94a3b8';

      if(pd.sh === 'c' && Math.abs(pd.w - pd.h) < 0.05){
        g.appendChild(svgEl('circle', {cx:px, cy:py, r:pd.w/2, fill}));
      } else {
        const rect = svgEl('rect', {
          x: px - pd.w/2, y: py - pd.h/2, width: pd.w, height: pd.h,
          rx: pd.sh === 'c' ? Math.min(pd.w, pd.h)/2 : 0.12,
          fill,
          transform: rot ? `rotate(${rot} ${px} ${py})` : ''
        });
        g.appendChild(rect);
      }
      if(isHl && pd.p1){
        // Bright polarity beacon on Pin 1 / Cathode / Positive
        g.appendChild(svgEl('circle', {cx:px, cy:py, r:Math.max(0.55, Math.min(pd.w,pd.h)*0.42), fill:'#ef4444', stroke:'#ffffff', 'stroke-width':0.22}));
      }
    });

    // Crisp reference label
    const lblX = mx(p.cx), lblY = p.cy + 0.45;
    if(isHl){
      // Pill label above/center
      const t = svgEl('text', {x:lblX, y:by - 0.6, fill:'#ffffff', stroke:'#080a0f', 'stroke-width':0.45, 'paint-order':'stroke', 'font-size':2.2, 'font-weight':'700', 'text-anchor':'middle', 'font-family':'monospace'});
      t.textContent = p.ref;
      g.appendChild(t);
    } else {
      const t = svgEl('text', {x:lblX, y:lblY, fill:isDone ? '#22c55e' : '#94a3b8', 'font-size':1.35, 'text-anchor':'middle', 'font-family':'monospace'});
      t.textContent = p.ref;
      g.appendChild(t);
    }

    // Click pad on board directly to select its group!
    g.style.cursor = 'pointer';
    g.onclick = () => {
      const grp = DATA.groups.find(gr => gr.refs.includes(p.ref));
      if(grp){
        selectedGroupId = grp.id;
        selectedSingleRef = p.ref;
        updateBanner(grp, p.ref);
        renderList(); renderBoard();
      }
    };
    svg.appendChild(g);
  });
}

// Mouse wheel zoom & drag pan
const wrap = document.getElementById('svgWrap');
wrap.addEventListener('wheel', e => {
  e.preventDefault();
  const factor = e.deltaY > 0 ? 1.14 : 0.88;
  const r = wrap.getBoundingClientRect();
  const rx = (e.clientX - r.left) / r.width;
  const ry = (e.clientY - r.top) / r.height;
  const nw = Math.max(12, Math.min(180, vb.w * factor));
  const nh = nw * (vb.h / vb.w);
  vb.x += (vb.w - nw) * rx;
  vb.y += (vb.h - nh) * ry;
  vb.w = nw; vb.h = nh;
  applyViewBox();
}, {passive:false});

wrap.addEventListener('mousedown', e => { dragging = true; dragStart = {x:e.clientX, y:e.clientY, vx:vb.x, vy:vb.y}; });
window.addEventListener('mousemove', e => {
  if(!dragging) return;
  const r = wrap.getBoundingClientRect();
  vb.x = dragStart.vx - (e.clientX - dragStart.x) * (vb.w / r.width);
  vb.y = dragStart.vy - (e.clientY - dragStart.y) * (vb.h / r.height);
  applyViewBox();
});
window.addEventListener('mouseup', () => { dragging = false; });

renderList();
renderBoard();
</script>
</body>
</html>
"""


def main() -> int:
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    board = pcbnew.LoadBoard(str(PCB_FILE))
    meta = parse_netlist_meta()
    data = extract_board_data(board, meta)

    # 1. Write Interactive HTML BOM
    ibom_path = RELEASE_DIR / "deskpod_v0.1_ibom.html"
    html = HTML_TEMPLATE.replace("__DATA_JSON__", json.dumps(data, ensure_ascii=False))
    ibom_path.write_text(html, encoding="utf-8")
    total_parts = sum(g["qty"] for g in data["groups"])
    print(f"[OK] Generated Interactive Soldering Map: {ibom_path.relative_to(ROOT)} ({ibom_path.stat().st_size / 1024:.1f} KB, {len(data['groups'])} groups / {total_parts} parts)")

    # 2. Write LCSC DIY 2-set procurement CSV
    csv_path, sku_cnt, est_rmb = export_lcsc_diy_csv(data)
    print(f"[OK] Generated LCSC 2-Set Buy List:     {csv_path.relative_to(ROOT)} ({sku_cnt} LCSC SKUs, est. ¥{est_rmb:.1f} for 2 full sets + spares)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
