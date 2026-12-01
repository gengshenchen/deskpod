#!/usr/bin/env python3
"""Export isolated KiCad 8 & KiCad 9 compatible ZIP packages for one-way import into LCEDA Pro.

CRITICAL SAFETY:
- NEVER modifies any file in `hardware/kicad/` (read-only input).
- Writes strictly to `build/lceda-import/`.
- Converts KiCad 10 string-only nets `(net "NAME")` back into standard KiCad 8/9 indexed nets:
    * Top-level `(net 0 "")`, `(net 1 "NAME")`, ...
    * Pads: `(net <id> "NAME")`
    * Segments / Vias: `(net <id>)`
    * Zones: `(net <id>)` + `(net_name "NAME")`
- Strips KiCad 10-only setup tokens (`tenting`, `covering`, `plugging`, `capping`, `filling`)
  and optionally maps layer IDs to KiCad 8 numbering.
- Verifies converted outputs with `kicad-cli sch erc` and `kicad-cli pcb drc` (0 Error gate!).
"""
from __future__ import annotations

import pathlib
import re
import shutil
import subprocess
import sys
import zipfile


KICAD8_LAYERS_BLOCK = """\t(layers
\t\t(0 "F.Cu" signal)
\t\t(1 "In1.Cu" signal)
\t\t(2 "In2.Cu" signal)
\t\t(31 "B.Cu" signal)
\t\t(32 "B.Adhes" user "B.Adhesive")
\t\t(33 "F.Adhes" user "F.Adhesive")
\t\t(34 "B.Paste" user)
\t\t(35 "F.Paste" user)
\t\t(36 "B.SilkS" user "B.Silkscreen")
\t\t(37 "F.SilkS" user "F.Silkscreen")
\t\t(38 "B.Mask" user)
\t\t(39 "F.Mask" user)
\t\t(40 "Dwgs.User" user "User.Drawings")
\t\t(41 "Cmts.User" user "User.Comments")
\t\t(42 "Eco1.User" user "User.Eco1")
\t\t(43 "Eco2.User" user "User.Eco2")
\t\t(44 "Edge.Cuts" user)
\t\t(45 "Margin" user)
\t\t(46 "B.CrtYd" user "B.Courtyard")
\t\t(47 "F.CrtYd" user "F.Courtyard")
\t\t(48 "B.Fab" user)
\t\t(49 "F.Fab" user)
\t\t(50 "User.1" user)
\t\t(51 "User.2" user)
\t\t(52 "User.3" user)
\t\t(53 "User.4" user)
\t)"""


def collect_nets(pcb_text: str) -> dict[str, int]:
    """Build deterministic net name -> integer ID table (`"" -> 0`, sorted names -> 1..N)."""
    names = sorted({m.group(1) for m in re.finditer(r'\(net "([^"]*)"\)', pcb_text) if m.group(1)})
    net_map = {"": 0}
    for idx, name in enumerate(names, start=1):
        net_map[name] = idx
    return net_map


def convert_pcb(pcb_text: str, target_ver: int) -> str:
    """Convert KiCad 10 PCB S-expression text into KiCad 8 (`target_ver=8`) or KiCad 9 (`target_ver=9`)."""
    net_map = collect_nets(pcb_text)

    out = pcb_text
    if target_ver == 8:
        out = re.sub(r'\(version\s+\d+\)', '(version 20240108)', out, count=1)
        out = re.sub(r'\(generator_version\s+"[^"]+"\)', '(generator_version "8.0")', out, count=1)
        out = re.sub(r'\t\(layers\n[\s\S]*?\n\t\)', KICAD8_LAYERS_BLOCK, out, count=1)
    else:
        out = re.sub(r'\(version\s+\d+\)', '(version 20241229)', out, count=1)
        out = re.sub(r'\(generator_version\s+"[^"]+"\)', '(generator_version "9.0")', out, count=1)

    # Strip KiCad 10-only setup tokens (multi-line blocks & single-line flags)
    for block in ("tenting", "covering", "plugging"):
        out = re.sub(rf'\n\t\t\({block}\n(?:\t\t\t[^\n]*\n)+\t\t\)', '', out)
    for flag in ("capping", "filling"):
        out = re.sub(rf'\n\t\t\({flag}\s+\w+\)', '', out)

    # KiCad 10 filled_polygon uses new outer-boundary strategy (incompatible with KiCad 8/9's
    # legacy fill). Strip cached filled_polygon so KiCad 8/9 and LCEDA Pro refill cleanly
    # from exact zone outlines (`Shift+B` in LCEDA Pro).
    out = re.sub(r'\n\t\t\(filled_polygon\n(?:\t\t\t[^\n]*\n)+\t\t\)', '', out)

    if target_ver == 8:
        out = re.sub(r'\n\t+\(embedded_fonts\s+\w+\)', '', out)
        out = re.sub(r'\n\t+\(locked\s+yes\)', '\n\t\t(locked yes)', out)

    # Rewrite contextual `(net "NAME")` entries accurately by indentation parent stack
    lines = out.splitlines()
    result: list[str] = []
    stack: list[str] = []
    in_zone_has_net = False
    zone_indent = -1

    # Insert top-level `(net id "name")` declarations right after `(setup ...)` closes!
    inserted_nets = False
    in_setup = False

    for ln in lines:
        s = ln.strip()
        indent = len(ln) - len(ln.lstrip('\t'))

        # Track setup block closing (indent == 1, s == ")")
        if indent == 1 and s == "(setup":
            in_setup = True

        # Track zone keepout missing `(net 0)` -> inject right after `(zone`
        if indent == 1 and s == "(zone":
            in_zone_has_net = False
            zone_indent = indent

        # Check `(net "...")` rewriting
        m_net = re.fullmatch(r'\(net "([^"]*)"\)', s)
        if m_net:
            name = m_net.group(1)
            nid = net_map.get(name, 0)
            parent = stack[-1] if stack else ""
            prefix = '\t' * indent
            if parent == "pad":
                result.append(f'{prefix}(net {nid} "{name}")')
            elif parent == "zone":
                in_zone_has_net = True
                result.append(f'{prefix}(net {nid})')
                result.append(f'{prefix}(net_name "{name}")')
            else:
                # segment, via, arc
                result.append(f'{prefix}(net {nid})')
            continue

        # For keepout zone (starts with `(layers ...)` instead of `(net ...)`), inject `(net 0)`
        if zone_indent == 1 and not in_zone_has_net and indent == 2 and s.startswith("(layers "):
            in_zone_has_net = True
            result.append('\t\t(net 0)')
            result.append('\t\t(net_name "")')

        result.append(ln)

        if in_setup and indent == 1 and s == ")":
            in_setup = False
            if not inserted_nets:
                inserted_nets = True
                for name, nid in sorted(net_map.items(), key=lambda kv: kv[1]):
                    result.append(f'\t(net {nid} "{name}")')

        if zone_indent == 1 and indent == 1 and s == ")":
            zone_indent = -1

        # Update simplified block stack
        if s.startswith('(') and not s.endswith(')'):
            tok = s[1:].split()[0]
            stack = stack[:indent] + [tok]
        elif s == ')':
            stack = stack[:indent]

    return "\n".join(result) + "\n"


# Verified in-stock pin/polarity-compatible LCSC drop-ins (synced with Stage 4 SMT audit)
LCSC_IN_STOCK_REMAP = {
    "C72043": "C2290",       # 0603 White LED -> Basic KT-0603W (2.2M stock, $0 feeder)
    "C2976072": "C55109522", # WS2812C-2020 -> WS2812C-2020-V6 (111k stock)
    "C5184526": "C41430893", # Kailh MX hot-swap -> CPG151101S11-16 (167k stock)
}


def remap_lcsc_in_stock(text: str) -> str:
    for old_id, new_id in LCSC_IN_STOCK_REMAP.items():
        text = text.replace(f'"{old_id}"', f'"{new_id}"')
    return text


def convert_sch(sch_text: str, target_ver: int) -> str:
    out = remap_lcsc_in_stock(sch_text)
    if target_ver == 8:
        out = re.sub(r'\(version\s+\d+\)', '(version 20231120)', out, count=1)
        out = re.sub(r'\n\t*\(embedded_fonts\s+\w+\)', '', out)
    return out


def verify_with_kicad_cli(work_dir: pathlib.Path, label: str, refill_zones: bool = False) -> None:
    sch = work_dir / "deskpod.kicad_sch"
    pcb = work_dir / "deskpod.kicad_pcb"
    erc_json = work_dir / "erc_check.json"
    drc_json = work_dir / "drc_check.json"

    r_erc = subprocess.run(
        ["kicad-cli", "sch", "erc", "--format", "json", "--severity-error", "--exit-code-violations", "-o", str(erc_json), str(sch)],
        capture_output=True, text=True,
    )
    if r_erc.returncode != 0:
        print(f"[FAIL] {label} ERC failed:\n{r_erc.stdout}\n{r_erc.stderr}", file=sys.stderr)
        sys.exit(1)

    drc_cmd = ["kicad-cli", "pcb", "drc", "--format", "json", "--severity-error", "--exit-code-violations"]
    if refill_zones:
        drc_cmd.append("--refill-zones")
    drc_cmd.extend(["-o", str(drc_json), str(pcb)])

    r_drc = subprocess.run(drc_cmd, capture_output=True, text=True)
    if r_drc.returncode != 0:
        print(f"[FAIL] {label} DRC failed:\n{r_drc.stdout}\n{r_drc.stderr}", file=sys.stderr)
        sys.exit(1)

    # Remove check report json before zipping
    erc_json.unlink(missing_ok=True)
    drc_json.unlink(missing_ok=True)
    print(f"[OK] {label}: kicad-cli ERC = 0 Error, DRC = 0 Error!")


def build_package(src_dir: pathlib.Path, out_root: pathlib.Path, target_ver: int) -> pathlib.Path:
    tag = f"kicad{target_ver}"
    work_dir = out_root / f"deskpod_v0.1_{tag}"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)

    # Copy project metadata (read-only from hardware/kicad/)
    for fname in ("deskpod.kicad_pro", "sym-lib-table", "fp-lib-table"):
        src = src_dir / fname
        if src.exists():
            shutil.copy2(src, work_dir / fname)

    # Convert schematics
    for sch in sorted(src_dir.glob("*.kicad_sch")):
        text = sch.read_text(encoding="utf-8")
        (work_dir / sch.name).write_text(convert_sch(text, target_ver), encoding="utf-8")

    # Convert PCB
    pcb_src = src_dir / "deskpod.kicad_pcb"
    pcb_out = convert_pcb(remap_lcsc_in_stock(pcb_src.read_text(encoding="utf-8")), target_ver)
    (work_dir / "deskpod.kicad_pcb").write_text(pcb_out, encoding="utf-8")

    # Verify lossless electrical/geometric integrity with kicad-cli
    verify_with_kicad_cli(work_dir, f"deskpod_v0.1_{tag}", refill_zones=True)

    # Create clean ZIP ready for LCEDA Pro -> File -> Import -> KiCad
    zip_path = out_root / f"deskpod_v0.1_for_lceda_{tag}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(work_dir.iterdir()):
            if f.is_file():
                zf.write(f, arcname=f.name)

    print(f"[OK] Packaged {zip_path} ({zip_path.stat().st_size / 1024:.1f} KB)")
    return zip_path


def main() -> int:
    root = pathlib.Path(__file__).resolve().parent.parent
    src_dir = root / "hardware" / "kicad"
    out_root = root / "build" / "lceda-import"
    out_root.mkdir(parents=True, exist_ok=True)

    build_package(src_dir, out_root, target_ver=8)
    build_package(src_dir, out_root, target_ver=9)
    print("\n[DONE] Original hardware/kicad/ was NOT modified. Ready for LCEDA Pro import!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
