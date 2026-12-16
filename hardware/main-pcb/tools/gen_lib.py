#!/usr/bin/env python3
"""lib/dc.kicad_sym (この基板専用の記号) と lib/dc.pretty (フットプリント) を作る。

    python3 tools/gen_lib.py

記号の定義は tools/symbols.py、フットプリントの定義は tools/footprints.py (lib/dc.pretty に書く)。
"""
import subprocess
from pathlib import Path

from footprints import FOOTPRINTS, footprint
from symbols import SYMBOLS

ROOT = Path(__file__).resolve().parents[1]
GRID = 2.54
PIN_LEN = 2.54
FONT = "(effects (font (size 1.27 1.27)))"



def prop(key, value, x, y, hide=False):
    hidden = " (hide yes)" if hide else ""
    return f'\t\t(property "{key}" "{value}" (at {x:.2f} {y:.2f} 0){hidden} {FONT})\n'


def pin(number, name, etype, x, y, angle):
    return (f'\t\t\t(pin {etype} line (at {x:.2f} {y:.2f} {angle}) (length {PIN_LEN})\n'
            f'\t\t\t\t(name "{name}" {FONT})\n\t\t\t\t(number "{number}" {FONT})\n\t\t\t)\n')


def symbol(part):
    left, right = part.get("left", []), part.get("right", [])
    top, bottom = part.get("top", []), part.get("bottom", [])
    rows = max(len(left), len(right), 1)
    cols = max(len(top), len(bottom), 1)
    longest = max(len(p[1]) for side in (left, right) for p in side if p)
    half_w = GRID * max(3, round((longest * 2 * 1.1 + 4) / GRID / 2 + 0.5), (cols + 1) // 2 + 1)

    def pad_rows(side):
        names = [p[1].replace("~{", "").replace("}", "") for p in side if p]
        return round((max(len(n) for n in names) * 1.1 + 1.0) / GRID + 0.5) if names else 0

    y_first = GRID * ((rows - 1) // 2)
    y_last = y_first - GRID * (rows - 1)
    y_top = y_first + GRID * (1 + pad_rows(top))
    y_bot = y_last - GRID * (1 + pad_rows(bottom))
    out = [f'\t(symbol "{part["name"]}"\n', '\t\t(pin_names (offset 1.016))\n',
           '\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n\t\t(on_board yes)\n',
           prop("Reference", part["ref"], -half_w, y_top + 3 * GRID), prop("Value", part["name"], -half_w, y_top + 2 * GRID),
           prop("Footprint", part["footprint"], 0, 0, hide=True), prop("Datasheet", "", 0, 0, hide=True),
           prop("Description", part["description"], 0, 0, hide=True),
           f'\t\t(symbol "{part["name"]}_0_1"\n',
           f'\t\t\t(rectangle (start {-half_w:.2f} {y_top:.2f}) (end {half_w:.2f} {y_bot:.2f})\n',
           '\t\t\t\t(stroke (width 0.254) (type default)) (fill (type background)))\n\t\t)\n',
           f'\t\t(symbol "{part["name"]}_1_1"\n']

    def column(side, x, angle):
        for i, p in enumerate(side):
            if p:
                out.append(pin(*p, x, y_first - i * GRID, angle))

    def row(side, y, angle):
        x0 = GRID * round(-(len(side) - 1) / 2)
        for i, p in enumerate(side):
            if p:
                out.append(pin(*p, x0 + i * GRID, y, angle))

    column(left, -(half_w + PIN_LEN), 0)
    column(right, half_w + PIN_LEN, 180)
    row(top, y_top + PIN_LEN, 270)
    row(bottom, y_bot - PIN_LEN, 90)
    out.append('\t\t)\n\t)\n')
    return "".join(out)


def write_symbols():
    body = ['(kicad_symbol_lib\n\t(version 20241209)\n\t(generator "dc_gen_lib")\n\t(generator_version "1")\n']
    for part in SYMBOLS:
        nums = [p[0] for side in ("left", "right", "top", "bottom") for p in part.get(side, []) if p]
        assert len(nums) == len(set(nums)), part["name"]
        body.append(symbol(part))
    body.append(')\n')
    path = ROOT / "lib" / "dc.kicad_sym"
    path.parent.mkdir(exist_ok=True)
    path.write_text("".join(body))
    subprocess.run(["kicad-cli", "sym", "upgrade", str(path)], capture_output=True, check=True)
    print(f"wrote {path} ({len(SYMBOLS)} symbols)")


def write_footprints():
    directory = ROOT / "lib" / "dc.pretty"
    directory.mkdir(parents=True, exist_ok=True)
    for old in directory.glob("*.kicad_mod"):
        old.unlink()
    for name, spec in FOOTPRINTS.items():
        (directory / f"{name}.kicad_mod").write_text(footprint(name, spec))
    print(f"wrote {directory} ({len(FOOTPRINTS)} footprints)")


if __name__ == "__main__":
    write_symbols()
    write_footprints()
