"""この基板専用のフットプリントの定義 (gen_lib.py が lib/dc.pretty にする)。

座標はフットプリントの原点から [mm]、**Y は上向き** (部品面から見た向き)。寸法の出どころは docs/parts.md §1。
パッド: (番号, x, y, 種類, 穴, (幅, 高さ))。種類は "c" 丸の挿入 / "r" 四角の挿入 / "smd" 四角 / "smdc" 丸 / "land" 四角でペーストなし (手はんだ) / "np" めっきなしの穴。
"""


def th(num, x, y, drill, dia, square=False):
    return (str(num), x, y, "r" if square else "c", drill, (dia, dia))


def teensy():
    """Teensy 4.1 のピンソケット。原点 = 1 番ピンの穴 (GND、USB 側、ピン 0〜12 の列)。+X は SD 側、+Y は VIN の列。"""
    low = [46] + list(range(0, 13)) + [47] + list(range(24, 33))                 # GND, 0..12, 3.3V, 24..32
    high = [42, 43, 44] + list(range(23, 12, -1)) + [45] + list(range(41, 32, -1))  # VIN, GND, 3.3V, 23..13, GND, 41..33
    assert len(low) == len(high) == 24
    pads = [th(n, 2.54 * i, 0.0, 1.0, 1.7, i == 0) for i, n in enumerate(low)]
    pads += [th(n, 2.54 * i, 15.24, 1.0, 1.7) for i, n in enumerate(high)]
    pads.append(th("VBAT", 45.72, 2.54, 1.0, 1.7))
    return pads


def g2():
    """Pololu G2 18v17。原点 = 1 番 (GND、角)。穴の位置は docs/parts.md §1.5。"""
    pads = [th(1, 0, 0, 1.016, 1.7, True), th(2, 2.54, 0, 1.016, 1.7), th(3, 5.08, 0, 1.016, 1.7)]
    pads += [th(n, 0, -2.54 * (n - 3), 1.016, 1.7) for n in range(4, 11)]
    for i, n in enumerate((11, 12, 13, 14)):
        pads.append(th(n, 29.464, (-1.397, -6.401, -11.405, -16.408)[i], 2.184, 3.6))
        pads += [th(n, 27.94, -2.54 * (2 * i + k), 1.016, 1.778) for k in (0, 1)]
    pads += [("", 6.985, -16.764, "np", 2.2, (2.2, 2.2)), ("", 22.86, -1.016, "np", 2.2, (2.2, 2.2))]
    return pads


def ads_module():
    """自作 ADS8688A モジュール (20.32 × 17.78 mm、キャステレーション 1.27 ピッチ × 16 × 2 辺)。
    原点 = アナログ辺の中央。アナログ辺 (A1〜A16) が Y = 0、デジタル辺 (D1〜D16) が Y = 17.78。どちらも 1 番が左。
    ランドは幅 0.9、長さ 2.6 (辺の内側 1.2、外側 1.4。外側にこてを当てる)。
    裏面の GND パッド (3 × 3 mm × 4) の所は穴あきのパッドにして、基板の裏からはんだを流せるようにする。"""
    pads = []
    for n in range(1, 17):
        x = round(-9.525 + 1.27 * (n - 1), 4)
        pads.append((f"A{n}", x, -0.1, "land", 0, (0.9, 2.6)))
        pads.append((f"D{n}", x, 17.88, "land", 0, (0.9, 2.6)))
    for x in (-5.08, 5.08):
        for y in (5.08, 12.70):
            pads.append(("G", x, y, "r", 2.0, (3.0, 3.0)))
    return pads


def xad(circuits):
    """JST XA 2 列 (B##B-XADSS-N、上から挿す形)。JST の図面: 穴 0.9、2.5 ピッチ、列の間 2.5。
    原点 = 1 番。奇数の列が Y = 0、偶数の列が Y = +2.5。番号は -X の向きに増える。"""
    pads = []
    for k in range(circuits // 2):
        pads.append(th(1 + 2 * k, -2.5 * k, 0.0, 0.9, 1.5, k == 0))
        pads.append(th(2 + 2 * k, -2.5 * k, 2.5, 0.9, 1.5))
    return pads


# name: (パッド, 外形の長方形 [(x0, y0, x1, y1), ...] 1 つ目がシルクと Fab、コートヤードの長方形 (無ければ外形 + 0.25), 属性, 説明)
FOOTPRINTS = {
    "Teensy41_Socket": (teensy(), [(-1.27, -1.27, 59.69, 16.51)],
                        [(-1.6, -1.6, 60.0, 1.6), (-1.6, 13.64, 60.0, 16.84), (44.4, 1.85, 47.05, 3.9)], "through_hole",
                        "Teensy 4.1 をピンソケットに挿す。コートヤードはソケットの 2 列と VBAT のピンだけ (下に面実装部品を置ける)"),
    "G2_MotorDriver_18v17": (g2(), [(-1.427, -19.249, 31.673, 1.451)], None, "through_hole", "Pololu G2 High-Power Motor Driver 18v17"),
    "ADS8688A_Module": (ads_module(), [(-10.16, 0.0, 10.16, 17.78)], [(-11.16, -3.4, 11.16, 21.18)], "smd exclude_from_pos_files",
                        "自作 ADS8688A モジュール v1.0 (手はんだ)。コートヤードはランドの先から 2 mm、左右は 1 mm (モジュールどうしは 2 mm あく。ほかの部品との左右 2 mm は build_pcb.py が確かめる)"),
    "JST_XA_B22B-XADSS-N": (xad(22), [(-28.75, -3.8, 3.75, 6.3)], None, "through_hole", "JST XA 2 列 22 ピン (B = 32.5、幅 10.1)"),
    "JST_XA_B16B-XADSS-N": (xad(16), [(-21.25, -3.8, 3.75, 6.3)], None, "through_hole", "JST XA 2 列 16 ピン (B = 25.0、幅 10.1)"),
    "JST_XA_B08B-XADSS-N": (xad(8), [(-11.25, -3.8, 3.75, 6.3)], None, "through_hole", "JST XA 2 列 8 ピン (B = 15.0、幅 10.1)"),
    "Fuseholder_XFCN_PTF-77": ([th(1, 0, 0, 1.6, 2.8), th(2, 22.5, 0, 1.6, 2.8)], [(-0.95, -4.7, 23.45, 4.7)], None,
                               "through_hole", "XFCN PTF-77 (5 × 20 mm、ピン間 22.5、ふた付き)。Würth 696108003002 (ピン間 22.6) も入る"),
    "Panasonic_SOP-4_AQY212GS": ([("1", -3.0, 1.27, "smd", 0, (1.2, 0.8)), ("2", -3.0, -1.27, "smd", 0, (1.2, 0.8)),
                                  ("3", 3.0, -1.27, "smd", 0, (1.2, 0.8)), ("4", 3.0, 1.27, "smd", 0, (1.2, 0.8))],
                                 [(-2.2, -2.15, 2.2, 2.15), (-1.9, 1.35, -1.4, 1.85)], [(-3.85, -2.4, 3.85, 2.4)], "smd",
                                 "Panasonic AQY212GS (SOP 4 ピン、足の間隔 2.54)。ランドはデータシートの推奨 (0.8 × 1.2、列の間 6.0)。小さい四角が 1 番の印"),
    "PogoPin_YTC1P": ([("1", 0, 0, "smdc", 0, (2.2, 2.2))], [(-1.0, -1.0, 1.0, 1.0)], [(-1.2, -1.2, 1.2, 1.2)], "smd",
                      "YIYUAN YTC1P ポゴピン (台座 2.0 mm)。LCSC の登録ランドは 2.3 mm だが、2.54 mm 間隔で 2 本並べるので 2.2 mm にした"),
    "BatteryHolder_XDCR-2032-603": ([("1", -14.5, 0, "smd", 0, (3.0, 4.2)), ("2", 14.5, 0, "smd", 0, (3.0, 4.2))],
                                    [(-11.0, -8.0, 11.0, 8.0)],
                                    [(-16.25, -8.25, 16.25, 8.25), (-5.7, 8.3, 5.7, 10.2), (-5.7, -10.2, 5.7, -8.3)], "smd",
                                    "CR2032 ホルダー XDCR-2032-603 (LCSC の登録ランド。電池 (直径 20 mm) が上下にはみ出すぶんもコートヤードに入れた。1 = +、2 = − は登録データのシルクから。実物で要確認。1 番の内側に + の印)",
                                    [((-10.15, 0), (-8.65, 0)), ((-9.4, -0.75), (-9.4, 0.75))]),
    "MountingHole_5.1mm": ([("", 0, 0, "np", 5.1, (5.1, 5.1))], [(-3.5, -3.5, 3.5, 3.5)], None,
                           "exclude_from_pos_files exclude_from_bom", "取り付け穴 5.1 mm"),
}


def footprint(name, spec):
    pads, boxes, courtyards, attr, descr, *rest = spec
    lines = rest[0] if rest else []         # シルクの線 ((x0, y0), (x1, y1)) (極性の印など)
    x0, y0, x1, y1 = boxes[0]
    font = "(effects (font (size 1 1) (thickness 0.15)))"
    out = [f'(footprint "{name}"\n\t(version 20241229)\n\t(generator "dc_gen_lib")\n\t(layer "F.Cu")\n\t(descr "{descr}")\n',
           f'\t(property "Reference" "REF**" (at {x0:.2f} {-y1 - 1.2:.2f} 0) (layer "F.SilkS") {font})\n',
           f'\t(property "Value" "{name}" (at {(x0 + x1) / 2:.2f} {-y0 + 1.2:.2f} 0) (layer "F.Fab") {font})\n',
           f'\t(attr {attr})\n']

    def rect(box, layer, width):
        a, b, c, d = box
        out.append(f'\t(fp_rect (start {a:.3f} {-d:.3f}) (end {c:.3f} {-b:.3f}) '
                   f'(stroke (width {width}) (type solid)) (fill no) (layer "{layer}"))\n')

    for box in boxes:
        rect(box, "F.SilkS", 0.15)
        rect(box, "F.Fab", 0.1)
    for box in courtyards or [(x0 - 0.25, y0 - 0.25, x1 + 0.25, y1 + 0.25)]:
        rect(box, "F.CrtYd", 0.05)
    for (a, b), (c, d) in lines:
        out.append(f'\t(fp_line (start {a:.3f} {-b:.3f}) (end {c:.3f} {-d:.3f}) (stroke (width 0.2) (type solid)) (layer "F.SilkS"))\n')
    for num, x, y, kind, drill, (w, h) in pads:
        at = f"(at {x + 0.0:.4f} {-y + 0.0:.4f})"
        if kind == "smd":
            out.append(f'\t(pad "{num}" smd rect {at} (size {w} {h}) (layers "F.Cu" "F.Mask" "F.Paste"))\n')
        elif kind == "land":
            out.append(f'\t(pad "{num}" smd rect {at} (size {w} {h}) (layers "F.Cu" "F.Mask"))\n')
        elif kind == "smdc":
            out.append(f'\t(pad "{num}" smd circle {at} (size {w} {h}) (layers "F.Cu" "F.Mask" "F.Paste"))\n')
        elif kind == "np":
            out.append(f'\t(pad "{num}" np_thru_hole circle {at} (size {w} {h}) (drill {drill}) (layers "*.Cu" "*.Mask"))\n')
        else:
            shape = "rect" if kind == "r" else "circle"
            out.append(f'\t(pad "{num}" thru_hole {shape} {at} (size {w} {h}) (drill {drill}) (layers "*.Cu" "*.Mask"))\n')
    out.append(')\n')
    return "".join(out)
