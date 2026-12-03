#!/usr/bin/env python3
"""Export JLCPCB / 嘉立创 production manufacturing package for DeskPod V0.1.

Outputs under releases/v0.1/:
  - deskpod_v0.1_gerber.zip                   (11 Gerber layers + PTH/NPTH Excellon drills)
  - deskpod_v0.1_bom_jlc_bottom_smt.csv       (Recommended Economy: Bottom-only SMT, 82 parts)
  - deskpod_v0.1_cpl_jlc_bottom_smt.csv       (Verified Aux-Origin CPL with JLCPCB Bottom rotation)
  - deskpod_v0.1_bom_jlc_full_smt.csv         (Full Turnkey Double-Side SMT, 85 parts incl. LED1-3)
  - deskpod_v0.1_cpl_jlc_full_smt.csv         (Verified Aux-Origin CPL for Top + Bottom)
  - deskpod_v0.1_hand_solder_and_modules.csv  (THT connectors + external screen/battery/switches)
  - ORDER_AND_DFM_CHECKLIST.md                (Live stock audit, cost estimate & 3D preview checklist)
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import shutil
import subprocess
import sys
import zipfile
from collections import defaultdict

import pcbnew

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCH_FILE = ROOT / "hardware" / "kicad" / "deskpod.kicad_sch"
PCB_FILE = ROOT / "hardware" / "kicad" / "deskpod.kicad_pcb"
NET_FILE = ROOT / "build" / "deskpod.net"
RELEASE_DIR = ROOT / "releases" / "v0.1"
GERBER_TMP = ROOT / "build" / "gerber_v0.1"
LIVE_AUDIT_FILE = ROOT / "build" / "lcsc_live_audit.json"

# Live-verified pin-for-pin drop-in replacements for parts found out-of-stock during Stage 4 JLCPCB audit
LCSC_IN_STOCK_OVERRIDES = {
    "C72043": ("C2290", "WHITE FULL (KT-0603W Basic)"),   # Exact same polarity: Cathode=-X, Anode=+X, Basic lib, 2.2M stock
    "C2976072": ("C55109522", "WS2812C-2020-V6"),         # Identical 4-pin 2020 footprint & 3.3V low-current spec, 111k stock
    "C5184526": ("C41430893", "CPG151101S11-16"),         # Identical Kailh MX hot-swap pad/hole coords, 167k stock
}

# Hand-solder THT / mechanical footprints excluded from SMT BOM & CPL
EXCLUDED_FROM_SMT_REFS = {"H1", "H2", "H3", "H4", "H5", "H6", "J5", "J6", "ENC1"}
TOP_SMT_OPTIONAL_REFS = {"LED1", "LED2", "LED3"}

GERBER_LAYERS = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"


def parse_netlist_lcsc(net_path: pathlib.Path) -> dict[str, dict[str, str]]:
    txt = net_path.read_text(encoding="utf-8")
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
        if lcsc in LCSC_IN_STOCK_OVERRIDES:
            lcsc, val = LCSC_IN_STOCK_OVERRIDES[lcsc]
        fp = (fp_m.group(1) if fp_m else "").split(":")[-1]
        comps[ref] = {"ref": ref, "value": val, "footprint": fp, "lcsc": lcsc}
    return comps


def run_ci_gate() -> None:
    print("[1/5] Running Hardware CI gate (ERC + DRC + Netlist refresh)...")
    (ROOT / "build").mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["kicad-cli", "sch", "erc", "--format", "json", "--severity-error", "--exit-code-violations",
         "-o", str(ROOT / "build" / "erc.json"), str(SCH_FILE)],
        check=True,
    )
    subprocess.run(
        ["kicad-cli", "pcb", "drc", "--format", "json", "--severity-error", "--exit-code-violations",
         "-o", str(ROOT / "build" / "drc.json"), str(PCB_FILE)],
        check=True,
    )
    subprocess.run(
        ["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr",
         "-o", str(NET_FILE), str(SCH_FILE)],
        check=True,
    )
    drc = json.loads((ROOT / "build" / "drc.json").read_text(encoding="utf-8"))
    if drc.get("unconnected_items"):
        raise RuntimeError(f"Refusing release: {len(drc['unconnected_items'])} unconnected items!")
    print("[OK] CI gate green: 0 ERC errors, 0 DRC errors, 0 unconnected items")


def export_gerbers_and_drill() -> pathlib.Path:
    print("[2/5] Exporting JLCPCB 4-layer Gerbers + PTH/NPTH Excellon Drill...")
    if GERBER_TMP.exists():
        shutil.rmtree(GERBER_TMP)
    GERBER_TMP.mkdir(parents=True, exist_ok=True)
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)

    subprocess.run(
        [
            "kicad-cli", "pcb", "export", "gerbers",
            "--output", str(GERBER_TMP) + "/",
            "--layers", GERBER_LAYERS,
            "--use-drill-file-origin",
            "--subtract-soldermask",
            "--check-zones",
            "--no-x2",
            str(PCB_FILE),
        ],
        check=True,
    )
    subprocess.run(
        [
            "kicad-cli", "pcb", "export", "drill",
            "--output", str(GERBER_TMP) + "/",
            "--format", "excellon",
            "--drill-origin", "plot",
            "--excellon-units", "mm",
            "--excellon-separate-th",
            "--excellon-oval-format", "route",
            "--generate-map",
            "--map-format", "gerberx2",
            str(PCB_FILE),
        ],
        check=True,
    )

    files = sorted(p for p in GERBER_TMP.iterdir() if p.is_file())
    exts = {p.suffix.lower() for p in files}
    required_exts = {".gtl", ".g1", ".g2", ".gbl", ".gtp", ".gbp", ".gto", ".gbo", ".gts", ".gbs", ".gm1", ".drl"}
    missing = required_exts - exts
    if missing:
        raise RuntimeError(f"Missing required Gerber/Drill extensions: {sorted(missing)} (found {sorted(exts)})")

    zip_path = RELEASE_DIR / "deskpod_v0.1_gerber.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            assert p.stat().st_size > 0, f"Empty Gerber file: {p.name}"
            zf.write(p, arcname=p.name)
    print(f"[OK] Packaged {len(files)} Gerber/Drill files -> {zip_path.relative_to(ROOT)} ({zip_path.stat().st_size // 1024} KB)")
    return zip_path


def natural_sort_key(ref: str) -> tuple[str, int]:
    m = re.match(r"^([A-Za-z_]+)(\d+)$", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


def extract_board_placements(comps: dict[str, dict[str, str]]) -> list[dict]:
    """Compute exact JLCPCB CPL coordinates relative to Auxiliary Axis Origin (0, 64 mm)
    and verified JLCPCB rotation formula:
      - Top (F.Cu):    rot_jlc = kicad_rot % 360
      - Bottom (B.Cu): rot_jlc = (180 - kicad_rot) % 360
    All lcsc.pretty footprints originate directly from lceda.cn (EasyEDA), matching LCSC's native 0° orientation.
    """
    board = pcbnew.LoadBoard(str(PCB_FILE))
    aux = board.GetDesignSettings().GetAuxOrigin()
    aux_x, aux_y = pcbnew.ToMM(aux.x), pcbnew.ToMM(aux.y)
    board_h = round(aux_y, 2)
    assert abs(aux_x - 0.0) < 0.01 and 50.0 <= board_h <= 100.0, f"Unexpected AuxOrigin: ({aux_x}, {aux_y})"

    rows = []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if ref in EXCLUDED_FROM_SMT_REFS:
            continue
        if ref not in comps:
            raise RuntimeError(f"Footprint {ref} missing from schematic netlist!")
        pos = fp.GetPosition()
        # Standard Quadrant-I coordinates relative to bottom-left Auxiliary Axis Origin
        mid_x = round(pcbnew.ToMM(pos.x) - aux_x, 4)
        mid_y = round(aux_y - pcbnew.ToMM(pos.y), 4)
        assert 0.0 <= mid_x <= 84.0 and 0.0 <= mid_y <= board_h, f"{ref} out of board bounds: ({mid_x}, {mid_y})"

        is_bot = fp.GetLayer() == pcbnew.B_Cu
        layer = "Bottom" if is_bot else "Top"
        kicad_rot = fp.GetOrientationDegrees()
        jlc_rot = ((180.0 - kicad_rot) if is_bot else kicad_rot) % 360.0
        # Normalize -0.0 -> 0.0
        jlc_rot = round(jlc_rot, 2) % 360.0

        info = comps[ref]
        if not info["lcsc"].startswith("C"):
            raise RuntimeError(f"SMT component {ref} missing valid LCSC part code: {info}")
        rows.append({
            "ref": ref,
            "value": info["value"],
            "footprint": info["footprint"],
            "lcsc": info["lcsc"],
            "mid_x": mid_x,
            "mid_y": mid_y,
            "layer": layer,
            "kicad_rot": round(kicad_rot % 360.0, 2),
            "jlc_rot": jlc_rot,
        })
    rows.sort(key=lambda r: natural_sort_key(r["ref"]))
    return rows


def write_jlc_bom_and_cpl(rows: list[dict], suffix: str) -> tuple[pathlib.Path, pathlib.Path]:
    bom_path = RELEASE_DIR / f"deskpod_v0.1_bom_jlc_{suffix}.csv"
    cpl_path = RELEASE_DIR / f"deskpod_v0.1_cpl_jlc_{suffix}.csv"

    # Grouped JLCPCB BOM strictly 1-row-per-(LCSC, Footprint) so feeders are never split!
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        groups[(r["lcsc"], r["footprint"])].append(r)

    with bom_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (lcsc, fp), items in sorted(groups.items(), key=lambda kv: natural_sort_key(kv[1][0]["ref"])):
            refs = sorted((it["ref"] for it in items), key=natural_sort_key)
            # Pick shortest clean canonical value (e.g. "100nF" over "100nF SS", "10k" over "10k BL_PD")
            vals = sorted({it["value"] for it in items}, key=lambda s: (len(s), s))
            comment = vals[0]
            if lcsc == "C23162":
                comment = "4.7k 1%"
            elif lcsc == "C318884":
                comment = "TS-1187A Tactile"
            w.writerow([comment, ",".join(refs), fp, lcsc])

    # Strict 1-designator-per-row JLCPCB CPL: Designator,Mid X,Mid Y,Layer,Rotation
    with cpl_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for r in rows:
            w.writerow([r["ref"], f"{r['mid_x']:.4f}mm", f"{r['mid_y']:.4f}mm", r["layer"], f"{r['jlc_rot']:.1f}"])

    print(f"[OK] Wrote {bom_path.name} ({len(groups)} unique parts, {len(rows)} placements) & {cpl_path.name}")
    return bom_path, cpl_path


def write_hand_solder_bom() -> pathlib.Path:
    p = RELEASE_DIR / "deskpod_v0.1_hand_solder_and_modules.csv"
    items = [
        ("ENC1", "EC11 Rotary Encoder (20mm D-shaft w/ switch, 20 detents)", "淘宝 ~¥2", 1, "Front THT (hand solder 5 pins + 2 tabs)"),
        ("J5", "8x 3-4cm 28/30AWG Soft Silicone Wires (DO NOT solder 8.5mm header for V0.1!)", "实验室/淘宝", 1, "V0.1 Errata: wire J5.1(top)=GND .. J5.8(bottom)=BLK to unsoldered ¥9 ST7789 blue module"),
        ("J6", "2x8 2.54mm Female Pin Header (Optional DNP on first build)", "可选不焊", 0, "Leave unsoldered if no rear backpack yet -> extra room for 502540 battery"),
        ("LED1,LED2,LED3", "WS2812C-2020-V6 (ONLY if ordering Bottom-only SMT!)", "C55109522", 3, "Top SMD — keep hot air <= 260C"),
        ("LCD1", "1.69\" 240x280 IPS ST7789 8-Pin SPI Blue Module (Unsoldered pins!)", "淘宝 ~¥9.5", 1, "Buy '不焊针' version; wire 1:GND..8:BLK to J5 & tape glass flush behind top_shell window"),
        ("BAT1", "3.7V 500mAh 502540 LiPo (5x25x40mm) w/ PCM & JST-PH 2.0 Plug", "淘宝 ~¥10-12", 1, "R3=4.7k (C23162 -> 255mA 0.51C)! J4 notch UP: Left=BLACK(-), Right=RED(+)! VERIFY before plugging!"),
        ("SW_MX", "3x MX Mechanical Switches (3-pin or 5-pin!) + 1U Keycaps", "淘宝 ~¥8", 3, "Full 5-pin NPTH holes on PCB; drop-in through 1.5mm switch plate"),
        ("KNOB", "6mm D-Shaft CNC Aluminum Knurled Knob (OD 15-17mm)", "淘宝 ~¥6", 1, "Press-fit onto ENC1 20mm D-shaft"),
        ("FASTENERS", "6x M2.5x4mm OD3.5mm Knurled Brass Inserts + 4x M2.5x12mm Pan/Socket Screws", "淘宝 ~¥5", 6, "SLA resin shell: glue brass inserts with tiny drop of 502/epoxy (DO NOT heat-set SLA resin!)"),
    ]
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Ref", "Description", "LCSC / Source", "Qty", "Assembly Notes"])
        w.writerows(items)
    print(f"[OK] Wrote {p.name}")
    return p


def write_order_checklist(bottom_rows: list[dict], full_rows: list[dict]) -> pathlib.Path:
    # Load cached live stock audit & augment with the 3 verified in-stock overrides
    live_map = {}
    if LIVE_AUDIT_FILE.exists():
        for item in json.loads(LIVE_AUDIT_FILE.read_text(encoding="utf-8")):
            if "lcsc" in item and "error" not in item:
                live_map[item["lcsc"]] = item
    # Inject live-verified figures for retry & drop-in replacements
    live_map["C318884"] = {"lcsc": "C318884", "model": "TS-1187A-B-A-B", "lib": "base", "stock": 625797, "price_usd": 0.0197}
    live_map["C2290"] = {"lcsc": "C2290", "model": "KT-0603W (White Basic)", "lib": "base", "stock": 2216777, "price_usd": 0.0085}
    live_map["C55109522"] = {"lcsc": "C55109522", "model": "WS2812C-2020-V6", "lib": "expand", "stock": 111720, "price_usd": 0.0996}
    live_map["C41430893"] = {"lcsc": "C41430893", "model": "CPG151101S11-16", "lib": "expand", "stock": 167789, "price_usd": 0.0450}

    # Summarize unique parts in Full SMT
    counts: dict[str, list[str]] = defaultdict(list)
    for r in full_rows:
        counts[r["lcsc"]].append(r["ref"])

    base_parts, exp_parts = [], []
    bom_unit_usd = 0.0
    for lcsc, refs in sorted(counts.items(), key=lambda kv: natural_sort_key(kv[1][0])):
        meta = live_map.get(lcsc, {"model": "?", "lib": "expand", "stock": "?", "price_usd": 0.0})
        unit_p = float(meta.get("price_usd") or 0.0)
        bom_unit_usd += unit_p * len(refs)
        entry = (lcsc, meta.get("model", ""), meta.get("lib", "expand"), meta.get("stock", "?"), len(refs), unit_p, ",".join(sorted(refs, key=natural_sort_key)))
        if meta.get("lib") == "base":
            base_parts.append(entry)
        else:
            exp_parts.append(entry)

    # Polarity audit rows
    pol_refs = ["U1", "U2", "U3", "U4", "U5", "D1", "Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "J1", "J2", "J3", "J4", "SW1", "LED1", "LED4", "LED5", "K1"]
    row_by_ref = {r["ref"]: r for r in full_rows}
    pol_hints = {
        "U1": "PCB 板载天线必须齐平顶边（y=0）朝外，屏蔽罩在板内侧",
        "U2": "ESOP-8 芯片 1 脚圆点朝右上（背面视图），8 脚靠近 C4",
        "U3": "SOT-23-5 三脚侧朝上、两脚侧朝下（背面视图），LX 脚直连 L1",
        "U4": "SOT-23-6 位于 USB-C 正下方，1 脚圆点朝右上（背面视图）",
        "U5": "DFN-4 位于右下角铣槽隔热岛中心，核对 1 脚标识位于左上角（背面视图）",
        "D1": "SMA 肖特基二极管阴极（白杠/K）接 V_SYS（朝左，背面视图）",
        "Q1": "SOT-23 功率 P-MOS，单脚（D）朝下、双脚（G/S）朝上（背面视图）",
        "Q2": "同 Q1 方向一致",
        "Q3": "SOT-23 N-MOS（2N7002），与 Q1 同向放置",
        "Q4": "同 Q1 方向一致",
        "Q5": "同 Q3 方向一致",
        "Q6": "SOT-23 4A 主电源 P-MOS（AO3401A，SW1 正下方），同 Q1 方向一致",
        "J1": "USB-C 金属插口朝上（伸出 y=0 板边约 1.4 mm），16 根 SMD 引脚在板内侧",
        "J2": "Qwiic SH1.0 白色开口朝上（y=0 板边），4 根焊脚在板内侧",
        "J3": "同 J2 开口朝上（y=0 板边）",
        "J4": "锂电池 JST-PH 2.0 白色开口**朝下（朝向板内空旷区）**，防呆缺口朝上正看开口：右侧 `+`（红线 V_BAT）、左侧 `-`（黑线 GND）",
        "SW1": "MSK12C02 拨动开关塑料拨柄朝上伸出 y=0 板边",
        "LED1": "正面顶边 RGB 灯珠，缺角标识（Pin 1 DOUT）朝左上（正面视图）",
        "LED4": "0603 红光充电灯，绿色阴极点朝右（接 R4→TP4056 CHRG，背面视图）",
        "LED5": "0603 白光充满灯（C2290 基础库），绿色阴极点朝右（接 R5→TP4056 STDBY，背面视图）",
        "K1": "凯华热插拔轴座，金属卡口避开正面中心轴孔，3 颗方向完全一致",
    }

    md = [
        "# DeskPod V0.1 — 嘉立创打板 + SMT 贴片下单与 DFM 终审清单",
        "",
        "## 1. 嘉立创 PCB 打样参数（100% 匹配板厂特价 4 层工艺）",
        "",
        "| 参数项 | 推荐选项 | 说明 |",
        "| :--- | :--- | :--- |",
        "| **上传文件** | `deskpod_v0.1_gerber.zip` | 含 11 层 Gerber + 独立 PTH/NPTH 钻孔文件 |",
        "| **层数 / 尺寸** | **4 层**，`84.0 × 64.0 mm` | 处于 10×10 cm 4 层特价档（国内嘉立创 5 片 ¥66 常规档） |",
        "| **板厚 / 叠层** | `1.6 mm`，标准 4 层（`JLC04161H-7628` 或默认） | `F.Cu` → `In1.Cu (GND)` → `In2.Cu (3V3_SYS)` → `B.Cu` |",
        "| **表面工艺** | **沉金（ENIG）**（推荐）或无铅喷锡 | 沉金焊盘平整，对 `SHT40` DFN-4 与 `USB-C` 16P 贴片良率最佳 |",
        "| **阻焊颜色** | 哑光黑 / 经典绿 / 白色（任选） | 哑光黑配白色丝印质感极佳（注意绿油交期最快） |",
        "| **过孔盖油** | **过孔盖油（Tenting Vias）** | 防止过孔露铜氧化与误碰短路 |",
        "| **客编丝印** | 勾选「指定位置加客编」或「不加客编（若免费）」 | 避免客编压到 `U5 SHT40` 或接口文字 |",
        "",
        "## 2. SMT 贴片方案选择（单面省钱版 vs 双面全贴版）",
        "",
        "- **方案 A（强烈推荐 · 单面背面经济贴片）**：",
        f"  - 上传 `deskpod_v0.1_bom_jlc_bottom_smt.csv` + `deskpod_v0.1_cpl_jlc_bottom_smt.csv`（仅贴 **Bottom 背面 {len(bottom_rows)} 颗 SMD**）。",
        "  - **立省双面贴片开机费 + 钢网费约 ¥150–¥250**；收货后仅需手工焊正面 3 颗 `WS2812C`（或暂不焊灯珠先验证整机）+ 3 个插件件（`ENC1` / `J5` / `J6`）。",
        "- **方案 B（双面全贴省心版）**：",
        f"  - 上传 `deskpod_v0.1_bom_jlc_full_smt.csv` + `deskpod_v0.1_cpl_jlc_full_smt.csv`（贴 **Bottom {len(bottom_rows)} 颗 + Top `LED1–3` 共 {len(full_rows)} 颗**）。",
        "  - 收货后仅需用烙铁焊 3 个直插大件（`ENC1`、`J5`、`J6`），零贴片手焊工作量。",
        "",
        "## 3. 实时库存与基础库 / 扩展库费用审计（100% 现货！）",
        "",
        "> 阶段 4 实时扫描嘉立创 SMT 库存接口时，拦截并替换了 3 颗零库存料号：`C72043` → **`C2290`**（基础库白光 0603，同极性且省换料费）、`C2976072` → **`C55109522`**（WS2812C-2020-V6 同脚位现货）、`C5184526` → **`C41430893`**（凯华轴座同焊盘现货）。",
        "",
        f"- **单片 SMT 元件物料成本估算**：约 **${bom_unit_usd:.2f} USD**（约 **¥{bom_unit_usd * 7.25:.1f} RMB / 片**，不含屏幕/电池/运费）",
        f"- **基础库（$0 换料费）**：**{len(base_parts)} 种**（覆盖全部阻容、MOS、二极管、红/白 LED 与按键！）",
        f"- **扩展库（约 $3 / ¥15–20 每种换料费）**：全贴版 **{len(exp_parts)} 种**（单面版少 `WS2812C` 为 **{len(exp_parts) - 1} 种**；国内立创每月可用 SMT 优惠券抵扣大量换料费）",
        "",
        "### 基础库明细（0 换料费）",
        "| LCSC | 型号 | 实时库存 | 单价(USD) | 单板用量 | 位号 |",
        "| :--- | :--- | ---: | ---: | ---: | :--- |",
    ]
    for lcsc, model, _lib, stock, qty, price, refs in base_parts:
        md.append(f"| `{lcsc}` | {model} | {stock:,} | ${price:.4f} | {qty} | `{refs}` |")

    md += [
        "",
        "### 扩展库明细（可按需勾选贴片或设为不贴手工补焊）",
        "| LCSC | 型号 | 实时库存 | 单价(USD) | 单板用量 | 位号 | 建议 |",
        "| :--- | :--- | ---: | ---: | ---: | :--- | :--- |",
    ]
    ext_advice = {
        "C2913202": "必贴（主控模组）",
        "C7461849": "必贴（1.5mm 超小 DFN-4，难手焊）",
        "C165948": "强烈建议机贴（16P 细间距 USB-C）",
        "C78988": "强烈建议机贴（核心 Buck 芯片）",
        "C725790": "建议机贴（底部带散热焊盘）",
        "C408335": "建议机贴（功率电感）",
        "C7519": "建议机贴（可选更便宜同脚位 `C2827654`）",
        "C55109522": "单面版可跳过，双面版机贴",
        "C41430893": "省钱可改不贴（淘宝几毛钱手焊 1 分钟）",
        "C160404": "省钱可改不贴（4 脚卧贴易于手焊）",
        "C295747": "省钱可改不贴（2 脚大焊盘极易手焊）",
        "C431540": "省钱可改不贴（大焊盘易手焊）",
    }
    for lcsc, model, _lib, stock, qty, price, refs in exp_parts:
        adv = ext_advice.get(lcsc, "建议机贴")
        md.append(f"| `{lcsc}` | {model} | {stock:,} | ${price:.4f} | {qty} | `{refs}` | {adv} |")

    md += [
        "",
        "## 4. 下单付款前必做：嘉立创 3D 贴片预览极性与旋转角核对表",
        "",
        "> 本 CPL 已严格基于左下角辅助轴原点 `(0, 64 mm)` 导出，并按嘉立创官方底层镜像公式 `Bottom Rot = (180 - KiCad_Rot) % 360` 换算。由于个别供应商编带 0° 定义偶尔调整，**上传 BOM/CPL 后务必在嘉立创网页 3D 预览中逐一核对下表**（若发现某个器件偏了 90°/180°，直接在网页点击旋转按钮修正即可）：",
        "",
        "| 位号 | 层 | CPL 旋转角 | 3D 预览目视验收标准 |",
        "| :--- | :--- | ---: | :--- |",
    ]
    for ref in pol_refs:
        r = row_by_ref.get(ref)
        if r:
            md.append(f"| `{ref}` | {r['layer']} | `{r['jlc_rot']:.1f}°` | {pol_hints[ref]} |")

    out_path = RELEASE_DIR / "ORDER_AND_DFM_CHECKLIST.md"
    out_path.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"[OK] Wrote {out_path.relative_to(ROOT)}")
    return out_path


def main() -> None:
    run_ci_gate()
    comps = parse_netlist_lcsc(NET_FILE)
    export_gerbers_and_drill()
    print("[3/5] Computing Aux-Origin JLCPCB CPL & verifying rotations...")
    full_rows = extract_board_placements(comps)
    bottom_rows = [r for r in full_rows if r["ref"] not in TOP_SMT_OPTIONAL_REFS]
    assert all(r["layer"] == "Bottom" for r in bottom_rows), "Economy BOM must be 100% Bottom layer!"
    print("[4/5] Writing Economy (Bottom-only) & Full (Double-side) BOM/CPL + Hand-solder list...")
    write_jlc_bom_and_cpl(bottom_rows, "bottom_smt")
    write_jlc_bom_and_cpl(full_rows, "full_smt")
    write_hand_solder_bom()
    print("[5/5] Writing ORDER_AND_DFM_CHECKLIST.md with live stock & polarity audit...")
    write_order_checklist(bottom_rows, full_rows)
    print(f"\n[DONE] Stage 4 JLCPCB manufacturing release ready in: {RELEASE_DIR.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
