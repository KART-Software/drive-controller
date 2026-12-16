#!/usr/bin/env python3
"""README に載せる図を docs/images/ に作る。build_pcb.py のあとに動かす。

    python3 tools/figures.py

  wiring.svg       配線の図 (out/pcb/board.svg の写し)
  3d.jpg           部品面の 3D
  3d-bottom.jpg    裏面の 3D

3D は kicad-cli で描く。KiCad の標準ライブラリに形の無い部品 (Teensy、G2、ADC モジュール、コネクタなど) は、箱を組み合わせた
おおよその形で補う (SHAPES)。kicad/ の基板は変えず、写し (out/3d/) に形を足して描く。
"""
import math
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import pcbnew  # noqa: E402

import pcb  # noqa: E402

WORK = ROOT / "out" / "3d"
IMAGES = ROOT / "docs" / "images"
VIEWS = {"3d": "-50,0,25", "3d-bottom": "130,0,25"}        # 図の名前: 回転 (X, Y, Z)

WHITE, BLACK, GREEN, METAL, GREY = (.93, .92, .86), (.06, .06, .06), (.05, .35, .15), (.75, .75, .75), (.3, .3, .3)
SOCKET, GAP = 8.5, 11.0         # ピンソケットの高さと、挿したときの基板どうしの隙間 (docs/parts.md §1.2)

# 箱は基板座標の (x0, y0, x1, y1, 下の高さ, 上の高さ, 色)


def body(fp):
    """フットプリントの Fab の外形 (x0, y0, x1, y1)。"""
    boxes = []
    for g in fp.GraphicalItems():
        if g.GetLayer() == pcbnew.F_Fab and g.GetClass() == "PCB_SHAPE":
            r, w = g.GetBoundingBox(), pcbnew.ToMM(g.GetWidth()) / 2
            (x0, y0), (x1, y1) = pcb.to_board(pcbnew.VECTOR2I(r.GetLeft(), r.GetBottom())), pcb.to_board(pcbnew.VECTOR2I(r.GetRight(), r.GetTop()))
            boxes.append((x0 + w, y0 + w, x1 - w, y1 - w))
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def pins(fp, z0, z1, half=0.32, color=METAL):
    """挿入のピンの位置に立てる角柱。"""
    spots = [pcb.to_board(p.GetPosition()) for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
    return [(x - half, y - half, x + half, y + half, z0, z1, color) for x, y in spots]


def header(fp):
    """コネクタ: 上の開いた箱とピン。"""
    x0, y0, x1, y1 = body(fp)
    walls = [(x0, y0, x1, y0 + 1), (x0, y1 - 1, x1, y1), (x0, y0, x0 + 1, y1), (x1 - 1, y0, x1, y1)]
    return [(x0, y0, x1, y1, 0, 2, WHITE)] + [(*w, 2, 9.5, WHITE) for w in walls] + pins(fp, 0, 8)


def socketed(fp):
    """ピンソケットに挿したモジュール: ソケット、ピンヘッダの樹脂、基板、基板の上に出るピン。"""
    return (pins(fp, 0, SOCKET, 1.2, BLACK) + pins(fp, SOCKET, GAP, 1.2, GREY)
            + [(*body(fp), GAP, GAP + 1.57, GREEN)] + pins(fp, GAP, GAP + 2.2))


def teensy(fp):
    x0, y0, x1, y1 = body(fp)
    top = GAP + 1.57
    return socketed(fp) + [(x0 + 25, y0 + 4, x0 + 35, y0 + 14, top, top + 1.3, BLACK),          # マイコン
                           (x1 - 5, y0 + 5, x1 + 0.9, y0 + 12.6, top, top + 2.5, METAL),         # micro USB
                           (x0 - 0.7, y0 + 2.8, x0 + 13.7, y0 + 15, top, top + 1.8, METAL)]      # SD


def g2(fp):
    x0, y0, x1, y1 = body(fp)
    top = GAP + 1.57
    return socketed(fp) + [(x0 + 9, y0 + 5, x0 + 15, y0 + 11, top, top + 1, BLACK), (x0 + 9, y1 - 10, x0 + 15, y1 - 4, top, top + 1, BLACK),
                           (x0 + 19, (y0 + y1) / 2 - 3, x0 + 24, (y0 + y1) / 2 + 3, top, top + 1, BLACK)]


def adc(fp):
    x0, y0, x1, y1 = body(fp)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return [(x0, y0, x1, y1, 0, 1.6, GREEN), (cx - 2.2, cy - 4.9, cx + 2.2, cy + 4.9, 1.6, 2.8, BLACK)]


def motor_fuse(fp):
    x0, y0, x1, y1 = body(fp)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return [(x0, y0, x1, y1, 0, 4, BLACK), (cx - 2.6, cy - 10, cx + 2.6, cy + 10, 4, 9, METAL)]


def battery(fp):
    x0, y0, x1, y1 = body(fp)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return [(x0, y0, x1, y1, 0, 1.2, WHITE)] + [(cx - a, cy - b, cx + a, cy + b, 1.2, 4.4, METAL) for a, b in ((10, 4.1), (7.1, 7.1), (4.1, 10))]


def usb_c(fp):
    x0, y0, x1, y1 = body(fp)
    cy = (y0 + y1) / 2
    return [(x0, y0, x1, y1, 0, 10.5, METAL), (x0 + 1.2, cy - 0.5, x1 - 1.2, cy + 0.5, 10.5, 10.6, BLACK)]


def pogo(fp):
    x, y = pcb.to_board(fp.GetPosition())
    return [(x - 0.75, y - 0.75, x + 0.75, y + 0.75, 0, 8.5, METAL), (x - 0.45, y - 0.45, x + 0.45, y + 0.45, 8.5, GAP, METAL)]


SHAPES = {
    "J1": header, "J2": header, "J3": header, "J4": header, "U3": teensy, "U5": g2, "U10": adc, "U11": adc, "F2": motor_fuse,
    "BT1": battery, "J5": usb_c, "TP1": pogo, "TP2": pogo,
    "F1": lambda fp: [(*body(fp), 0, 3.8, BLACK)], "U4": lambda fp: [(*body(fp), 0.05, 1.1, BLACK)],
}


def write_shape(path, fp, boxes):
    """箱を VRML で書く。基板座標を、フットプリントの座標 (0.1 インチ単位) に直す。"""
    px, py = pcb.to_board(fp.GetPosition())
    t = -math.radians(fp.GetOrientationDegrees())
    out = ["#VRML V2.0 utf8"]
    for x0, y0, x1, y1, z0, z1, color in boxes:
        corners = [((x - px) * math.cos(t) - (y - py) * math.sin(t), (x - px) * math.sin(t) + (y - py) * math.cos(t)) for x, y in ((x0, y0), (x1, y1))]
        (ax, bx), (ay, by) = (sorted(c[i] for c in corners) for i in (0, 1))
        center = " ".join(f"{v / 2 / 2.54:.5f}" for v in (ax + bx, ay + by, z0 + z1))
        size = " ".join(f"{v / 2.54:.5f}" for v in (bx - ax, by - ay, z1 - z0))
        out.append(f"Transform {{ translation {center} children Shape {{ appearance Appearance {{ material Material {{ "
                   f"diffuseColor {' '.join(map(str, color))} }} }} geometry Box {{ size {size} }} }} }}")
    path.write_text("\n".join(out) + "\n")


def main():
    wiring = ROOT / "out" / "pcb" / "board.svg"
    if not wiring.exists():
        print("先に build_pcb.py を動かす")
        return 1
    WORK.mkdir(parents=True, exist_ok=True)
    IMAGES.mkdir(parents=True, exist_ok=True)
    shutil.copy(wiring, IMAGES / "wiring.svg")
    board = pcbnew.LoadBoard(str(pcb.OUT / f"{pcb.NAME}.kicad_pcb"))
    for fp in board.GetFootprints():
        shape = SHAPES.get(fp.GetReference())
        if shape:
            path = WORK / f"{fp.GetReference()}.wrl"
            write_shape(path, fp, shape(fp))
            model = pcbnew.FP_3DMODEL()
            model.m_Filename = str(path)
            fp.Models().clear()
            fp.Add3DModel(model)
    copy = WORK / "view.kicad_pcb"
    pcbnew.SaveBoard(str(copy), board, True)
    for name, rotate in VIEWS.items():
        subprocess.run(["kicad-cli", "pcb", "render", "--rotate", rotate, "--perspective", "--quality", "high", "--background", "opaque",
                        "--width", "1600", "--height", "1200", "--zoom", "0.9", "-o", str(IMAGES / f"{name}.jpg"), str(copy)],
                       capture_output=True, text=True, check=True)
    print(*sorted(IMAGES.iterdir()), sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
