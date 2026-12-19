"""部品面のシルクの表題 (ロゴの画像と文字)。build_pcb.py が呼ぶ。位置と大きさは floorplan.TITLE。

ロゴは PNG の黒い画素 (透明な所は白とみなす) を行ごとの長方形にして合わせ、シルクの塗りの図形にする。PNG は標準ライブラリで読む
(8 ビットの RGB / RGBA、インターレースなしだけ)。炎の輪郭のように細い線は 3 画素 (高さ 4.8 mm で約 0.1 mm) しかないので、
JLC のシルクの最小の線幅 0.15 mm に届くよう、外側へ GROW ずつ太らせる。
"""
import struct
import zlib

import pcbnew

import pcb

GROW = 0.025            # ロゴの外側を太らせる量 [mm] (片側)
TEXT_GAP = 1.5          # ロゴと文字のあいだ [mm]
TEXT_LINE = 0.15        # 文字の線幅 [mm] (JLC の最小)


def read_png(path):
    """(幅, 高さ, 1 画素のバイト数, 行ごとの bytearray)。フィルタを戻した生の画素。"""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path} は PNG ではない")
    pos, idat = 8, b""
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if kind == b"IHDR":
            w, h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat += body
    if depth != 8 or ctype not in (2, 6) or interlace:
        raise ValueError(f"{path}: 8 ビットの RGB / RGBA (インターレースなし) だけ読める")
    bpp = 4 if ctype == 6 else 3
    raw, stride, rows, prev, i = zlib.decompress(idat), w * bpp, [], bytearray(w * bpp), 0
    for _ in range(h):
        kind, line = raw[i], bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b, c = prev[x], (prev[x - bpp] if x >= bpp else 0)
            if kind == 1:
                line[x] = (line[x] + a) & 255
            elif kind == 2:
                line[x] = (line[x] + b) & 255
            elif kind == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line
    return w, h, bpp, rows


def ink(path):
    """黒い画素の行ごとの連なり [(行, 始め, 終わり)] と、絵の範囲 (左, 上, 右, 下) [画素]。"""
    w, h, bpp, rows = read_png(path)
    runs = []
    for y, row in enumerate(rows):
        dark = [(bpp == 3 or row[x * bpp + 3] >= 128) and sum(row[x * bpp:x * bpp + 3]) < 3 * 128 for x in range(w)]
        x = 0
        while x < w:
            if dark[x]:
                end = x
                while end < w and dark[end]:
                    end += 1
                runs.append((y, x, end))
                x = end
            else:
                x += 1
    return runs, (min(r[1] for r in runs), min(r[0] for r in runs), max(r[2] for r in runs), max(r[0] for r in runs) + 1)


def add(board, spec):
    """ロゴを左下 spec["at"]、高さ spec["height"] [mm] で置き、その右に文字を置く。"""
    runs, (left, top, right, bottom) = ink(pcb.ROOT / spec["logo"])
    x0, y0 = spec["at"]
    s = spec["height"] / (bottom - top)
    poly = pcbnew.SHAPE_POLY_SET()
    for y, a, b in runs:
        poly.NewOutline()
        for px, py in ((a, y), (b, y), (b, y + 1), (a, y + 1)):
            poly.Append(pcb.to_kicad(x0 + (px - left) * s, y0 + (bottom - py) * s))
    poly.Simplify()
    poly.Inflate(pcb.mm(GROW), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, pcb.mm(0.005), True)
    poly.Fracture()
    for k in range(poly.OutlineCount()):        # 1 つの図形には外形が 1 本しか保存されないので、塊ごとに分ける
        piece = pcbnew.SHAPE_POLY_SET()
        piece.AddOutline(poly.Outline(k))
        shape = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_POLY)
        shape.SetPolyShape(piece)
        shape.SetFilled(True)
        shape.SetWidth(0)
        shape.SetLayer(pcbnew.F_SilkS)
        board.Add(shape)
    text = pcbnew.PCB_TEXT(board)
    text.SetText(spec["text"])
    text.SetLayer(pcbnew.F_SilkS)
    size = pcb.mm(spec["text_height"])
    text.SetTextSize(pcbnew.VECTOR2I(size, size))
    text.SetTextThickness(pcb.mm(TEXT_LINE))
    text.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    text.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_BOTTOM)
    text.SetPosition(pcb.to_kicad(x0 + (right - left) * s + TEXT_GAP, y0))
    board.Add(text)
