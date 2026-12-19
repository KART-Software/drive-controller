#!/usr/bin/env python3
"""基板 (kicad/drive_controller.kicad_pcb) を白紙から組み立てる。

    python3 tools/build_pcb.py                    # 全部: 配置 → 配線 → ベタ → 保存 → DRC → 図 (out/pcb/board.svg)
    python3 tools/build_pcb.py --block motor      # そのブロックだけを載せた基板を out/pcb/blocks/ に作り、DRC をかける (複数なら , で区切る)
    オプション: --box x0,y0,x1,y1 (その範囲の拡大図 zoom.svg も出す)、--nets (未接続のネット名を全部出す)

手順: 位置の決まっている部品 (floorplan.FIXED) → 各ブロックの配置と配線 (blocks/*.py を floorplan.ORIGINS の位置に) →
ブロックのあいだ (trunks.py) → GND のベタ → 保存。
図を PNG にするのは tools/to_png.py (AI が図を見るときだけ)。
"""
import collections
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT / "blocks")]

import pcbnew  # noqa: E402

import blocks  # noqa: E402
import check  # noqa: E402
import floorplan  # noqa: E402
import logo  # noqa: E402
import pcb  # noqa: E402
import routes  # noqa: E402

GROUPS = []     # (色, 名前, 部品番号の集まり)。図の色分け。build() がブロックから作る


def build(only=None):
    """基板を組み立てる。only にブロック名の集合を渡すと、そのブロックだけ載せる (ほかの部品は基板の外に並べる)。
    (基板, Ctx, [ブロック], {ブロック名: 失敗した行}, 位置の無い部品)"""
    board = pcb.Board()
    for name, (x, y, rot) in floorplan.FIXED.items():
        (board.place_pad if "." in name else board.place)(name, x, y, rot)
    fixed = sorted(board.placed)
    used = [blocks.Block(n) for n in floorplan.ORIGINS if only is None or n in only]
    trunk = [blocks.Block("trunks")] if only is None else []       # ブロックのあいだ (全部載せたときだけ)
    for blk in used + trunk:
        blk.place(board)
    missing = sorted(set(board.fps) - set(board.placed))
    board.park()
    GROUPS[:] = [(blk.color, blk.title, " ".join(sorted(blk.refs()))) for blk in used + trunk] + [("#555555", "位置の決まっている部品", " ".join(fixed))]
    ctx = routes.Ctx(board)
    for rect, layers in floorplan.KEEPOUT:
        ctx.r.keepout(rect, layers)
    for name, (x, y, rot) in floorplan.FIXED.items():
        if name.startswith("MH"):                                           # 取り付け穴 (ねじの頭の当たる円)
            ctx.r.keepout_circle((x, y), floorplan.MH_CLEAR, "FB")
            ctx.clears.append((x, y, floorplan.MH_CLEAR, f"{name}_CLEAR"))
    failed = {}
    for blk in used + trunk:
        bad = blk.apply_routes(board, ctx)
        if bad:
            failed[blk.name] = bad
    if only is None:
        logo.add(board.board, floorplan.TITLE)
        ctx.relayered = ctx.r.relayer(skip={ctx.net(n) for n in ("GND", "VM_FUSED", "VM_SW")})
        ctx.straightened = ctx.r.straighten(skip={ctx.net(n) for n in ("GND", "VM_FUSED", "VM_SW")})
        ctx.glossed = ctx.r.gloss()
        ctx.guarded = guard(ctx)
        ctx.stitched = stitch(ctx)
    routes.zones(ctx)
    return board, ctx, used, failed, missing


def _in_keepout(r, x, y, margin=0.5):
    return any(math.hypot(x - c[0], y - c[1]) <= c[2] + margin if c else rect[0] - margin <= x <= rect[2] + margin and rect[1] - margin <= y <= rect[3] + margin
               for rect, _, _, c in r.keepouts)


def guard(ctx, reach=2.0):
    """信号のビアごとに、reach [mm] 以内に GND のビアか貫通パッドが無ければ、そばに GND のビアを 1 個打つ (層を移る所の戻り電流の道)。
    (打った数, 置けなかったビア)"""
    import math
    r = ctx.r
    anchors = [(x, y) for net, x, y, d, drill in r.vias if net.lstrip("/") == "GND"]
    for fp in ctx.b.fps.values():
        for pad in fp.Pads():
            if pad.GetNetname() == "GND" and pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                anchors.append(pcb.to_board(pad.GetPosition()))
    n, lacking = 0, []
    for net, x, y, d, drill in list(r.vias):
        name = net.lstrip("/")
        if name == "GND" or name.startswith(("VM_", "Motor 0V", "Motor 12V", "Motor A", "Motor B", "+")):
            continue
        if min(math.dist((x, y), a) for a in anchors) <= reach:
            continue
        spot = None
        for rad in (1.0, 1.25, 1.5, 1.75, 2.0):
            for k in range(16):
                px, py = round(x + rad * math.cos(k * math.pi / 8), 2), round(y + rad * math.sin(k * math.pi / 8), 2)
                if not _in_keepout(r, px, py) and r.via_ok("GND", px, py, routes.VIA, pad_gap=0.3):
                    spot = (px, py)
                    break
            if spot:
                break
        if spot:
            r.via("GND", spot[0], spot[1], routes.VIA)
            anchors.append(spot)
            n += 1
        else:
            lacking.append((name, x, y))
    return n, lacking


def stitch(ctx, pitch=4.0):
    """GND のつなぎのビアを格子で打つ (両面の GND のベタを結ぶ。ベタの島をなくす)。ほかのネットの銅箔・穴・配線禁止の範囲・基板の縁は避ける。"""
    r, n = ctx.r, 0
    x = 2.0
    while x <= pcb.WIDTH - 2.0:
        y = 2.0
        while y <= pcb.HEIGHT - 2.0:
            if not _in_keepout(r, x, y) and r.via_ok("GND", x, y, routes.VIA, pad_gap=0.3):
                try:
                    r.via("GND", x, y, routes.VIA)
                    n += 1
                except Exception:
                    pass
            y += pitch
        x += pitch
    return n


def module_clearance(board, gap=2.0):
    """手はんだする ADC モジュールのまわり (本体とランドの外接長方形) から gap [mm] 以内にある、ほかの部品を返す。
    モジュールどうしは本体の間が gap あればよい (コートヤードで見ている)。"""
    modules = [r for r, fp in board.fps.items() if fp.GetFPIDAsString() == "dc:ADS8688A_Module"]
    out = []
    for m in modules:
        xs = [p[0] for p in board.pads(m).values()]
        ox, oy = pcb.to_board(board.fps[m].GetPosition())
        x0, x1, y0, y1 = ox - 10.16 - gap, ox + 10.16 + gap, oy - 1.4 - gap, oy + 17.78 + 1.4 + gap
        for ref in board.fps:
            if ref in modules:
                continue
            a0, b0, a1, b1 = board.courtyard(ref)
            t = 0.03        # 外接長方形にはコートヤードの線の太さ (片側 0.025) が含まれる
            if a0 + t < x1 and a1 - t > x0 and b0 + t < y1 and b1 - t > y0:
                out.append((m, ref))
    return out


def draw(board, path, ctx=None, box=None, scale=12.0):
    """図 (SVG)。部品の外接長方形・部品番号・パッド。ctx (routes.Ctx) があれば線 (部品面 = 赤、裏面 = 青) とビアも描く。
    box = (x0, y0, x1, y1) でその範囲だけを拡大する。"""
    W, H = pcb.WIDTH, pcb.HEIGHT
    bx0, by0, bx1, by1 = box or (-4, -14, W + 4, H + 4)
    w, h, s = bx1 - bx0, by1 - by0, scale
    Y = lambda y: H - y                                   # SVG は Y が下向き
    color = {ref: c for c, _, refs in GROUPS for ref in refs.split()}
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w * s:.0f}" height="{h * s:.0f}" '
           f'viewBox="{bx0} {Y(by1)} {w} {h}" font-family="sans-serif">',
           f'<rect x="{bx0}" y="{Y(by1)}" width="{w}" height="{h}" fill="white"/>',
           f'<rect x="0" y="0" width="{W}" height="{H}" fill="#f7f7f2" stroke="black" stroke-width="0.25"/>']
    step = 10 if w > 60 else (5 if w > 25 else 1)
    fs = 1.6 if w > 60 else (1.0 if w > 25 else 0.5)
    for x in range(0, int(W) + 1, step):
        out.append(f'<line x1="{x}" y1="0" x2="{x}" y2="{H}" stroke="#ddd" stroke-width="{0.08 if w > 25 else 0.03}"/>')
        out.append(f'<text x="{x}" y="{min(H + 2.2, Y(by0) - 0.3)}" font-size="{fs}" text-anchor="middle" fill="#666">{x}</text>')
    for y in range(0, int(H) + 1, step):
        out.append(f'<line x1="0" y1="{Y(y)}" x2="{W}" y2="{Y(y)}" stroke="#ddd" stroke-width="{0.08 if w > 25 else 0.03}"/>')
        out.append(f'<text x="{max(-0.6, bx0 + fs * 1.6)}" y="{Y(y) + fs * 0.3}" font-size="{fs}" text-anchor="end" fill="#666">{y}</text>')
    routed = ctx is not None
    if routed:
        for net, layer, points, name, priority, clearance, solid in ctx.zones:
            if name.startswith("GND_"):
                continue
            pts = " ".join(f"{x:.2f},{Y(y):.2f}" for x, y in points)
            c = "#d33" if layer == "F" else "#36c"
            out.append(f'<polygon points="{pts}" fill="{c}" fill-opacity="0.13" stroke="{c}" stroke-width="0.1" stroke-dasharray="0.6,0.3"/>')
    for ref in sorted(board.fps, key=lambda r: -(board.courtyard(r)[2] - board.courtyard(r)[0])):
        fp = board.fps[ref]
        c = color.get(ref, "#888888")
        x0, y0, x1, y1 = board.courtyard(ref)
        big = (x1 - x0) * (y1 - y0) > 60
        out.append(f'<rect x="{x0:.2f}" y="{Y(y1):.2f}" width="{x1 - x0:.2f}" height="{y1 - y0:.2f}" fill="{c}" '
                   f'fill-opacity="{(0.04 if big else 0.10) if routed else (0.10 if big else 0.25)}" stroke="{c}" stroke-width="{0.05 if routed else 0.12}"/>')
        for pad in fp.Pads():
            px, py = pcb.to_board(pad.GetPosition())
            pb = pad.GetBoundingBox()
            pw, ph = pcbnew.ToMM(pb.GetWidth()), pcbnew.ToMM(pb.GetHeight())
            first = pad.GetNumber() in ("1", "A1", "46")
            fill = "#000" if first else c
            op = 0.45 if routed else 0.7
            if pad.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                out.append(f'<circle cx="{px:.2f}" cy="{Y(py):.2f}" r="{min(pw, ph) / 2:.2f}" fill="{fill}" fill-opacity="{op}"/>')
            else:
                out.append(f'<rect x="{px - pw / 2:.2f}" y="{Y(py) - ph / 2:.2f}" width="{pw:.2f}" height="{ph:.2f}" fill="{fill}" fill-opacity="{op}"/>')
            if w <= 25 and pad.GetNumber():
                out.append(f'<text x="{px:.2f}" y="{Y(py) + 0.12:.2f}" font-size="0.32" text-anchor="middle" fill="#222">{pad.GetNumber()}</text>')
        size = (2.2 if big else 0.85) if w > 60 else (1.2 if big else 0.55)
        out.append(f'<text x="{(x0 + x1) / 2:.2f}" y="{Y((y0 + y1) / 2) + size * 0.35:.2f}" font-size="{size}" text-anchor="middle" '
                   f'fill="black" fill-opacity="{0.55 if routed else 1}">{ref}</text>')
    if routed:
        for layer, c in (("B", "#2255cc"), ("F", "#dd2222")):
            for net, a, b, width, l in ctx.r.tracks:
                if l == layer:
                    out.append(f'<line x1="{a[0]:.3f}" y1="{Y(a[1]):.3f}" x2="{b[0]:.3f}" y2="{Y(b[1]):.3f}" stroke="{c}" '
                               f'stroke-width="{width}" stroke-linecap="round" stroke-opacity="0.75"/>')
        for net, x, y, d, drill in ctx.r.vias:
            out.append(f'<circle cx="{x:.3f}" cy="{Y(y):.3f}" r="{d / 2}" fill="#222" fill-opacity="0.8"/>')
            out.append(f'<circle cx="{x:.3f}" cy="{Y(y):.3f}" r="{drill / 2}" fill="#eee"/>')
    if box is None:
        lx, ly = 0.0, H + 3.6
        tracks = [("#dd2222", "線 (部品面)", 0.9), ("#2255cc", "線 (裏面)", 0.9)] if routed else []
        for c, name, opacity in tracks + [(c, name, 0.5) for c, name, _ in GROUPS]:
            width = 5 + sum(1.0 if ch.isascii() else 1.8 for ch in name)
            if lx + width > W:
                lx, ly = 0.0, ly + 2.8
            out.append(f'<rect x="{lx:.1f}" y="{ly:.1f}" width="2.4" height="1.8" fill="{c}" fill-opacity="{opacity}"/>')
            out.append(f'<text x="{lx + 3:.1f}" y="{ly + 1.5:.1f}" font-size="1.8">{name}</text>')
            lx += width
    out.append('</svg>')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out))
    return path


def report(result, limit=40):
    print(check.summary(result))
    kinds = {}
    for kind, text, items in check.violations(result):
        kinds.setdefault(kind, []).append((text, items))
    for kind, rows in kinds.items():
        for text, items in rows[:limit]:
            print("   ", kind, [f"{d[:60]} {p}" for d, p in items])
    for item in result.get("schematic_parity", [])[:20]:
        print("    食い違い:", item.get("description"), [i.get("description") for i in item.get("items", [])])


def main():
    args = sys.argv[1:]
    opt = lambda name: args[args.index(name) + 1] if name in args else None
    only = set(opt("--block").split(",")) if opt("--block") else None
    board, ctx, used, failed, missing = build(only)
    if only is None:
        near = module_clearance(board)
        print(f"ADC モジュールの周囲 2 mm に入っている部品: {len(near)} {near if near else ''}")
        print(f"位置の無い部品 {len(missing)}: {' '.join(missing)}")
        print(f"仕上げで外したビア {ctx.relayered} 個 (区間を反対の層へ移した)")
        print(f"折れを減らした鎖 {ctx.straightened[0]} 本 (点 {ctx.straightened[1]} 個)、面取りした角 {ctx.glossed[0]} か所 (残した直角 {len(ctx.glossed[1])})")
        print(f"GND のビア: 信号のビアのそば {ctx.guarded[0]} 個 (2 mm 以内に置けなかった信号のビア {len(ctx.guarded[1])}: {ctx.guarded[1]})、格子 {ctx.stitched} 個")
    for name, rows in failed.items():
        for i, row, why in rows:
            print(f"    {name} 行 {i} が置けない: {why}\n        {row}")
    out = ROOT / "out" / "pcb"
    if only is None:
        path = board.save()
    else:
        out = out / "blocks" / "_".join(sorted(only))
        out.mkdir(parents=True, exist_ok=True)
        path = board.save(out / f"{pcb.NAME}.kicad_pcb")
    result = check.drc(path, refill=True)
    if only is None:
        for _ in range(3):
            spots = set()
            for net, texts, _refs in check.open_items(result):
                if net == "GND":
                    for text in texts:
                        m = re.match(r"Via \[GND\].*\((-?[\d.]+), (-?[\d.]+)\)", text)
                        if m:
                            spots.add((float(m.group(1)), float(m.group(2))))
            doomed = [t for t in board.board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == "GND"
                      and any(abs(pcb.to_board(t.GetPosition())[0] - x) < 0.02 and abs(pcb.to_board(t.GetPosition())[1] - y) < 0.02 for x, y in spots)]
            if not doomed:
                break
            for t in doomed:
                board.board.Remove(t)
            ctx.r.vias[:] = [v for v in ctx.r.vias if not (v[0].lstrip("/") == "GND" and any(abs(v[1] - x) < 0.02 and abs(v[2] - y) < 0.02 for x, y in spots))]
            print(f"ベタにつながらない GND のビアを外した: {sorted(spots)}")
            path = board.save()
            result = check.drc(path, refill=True)
    report(result)
    if only is None:
        opens = check.open_items(result)
        nets = collections.Counter(n for n, _, _ in opens)
        names = ", ".join(f"{n.lstrip('/')}×{k}" if k > 1 else n.lstrip('/') for n, k in sorted(nets.items()))
        print(f"線 {len(ctx.r.tracks)} 本、ビア {len(ctx.r.vias)} 個。未接続のネット {len(nets)} 本" + (f": {names}" if len(nets) <= 40 or "--nets" in args else ""))
        if "--nets" in args:
            for net, texts, _ in opens:
                print("     ", net, "|", " ↔ ".join(x[:70] for x in texts))
        ok = check.clean(result) and not (near or missing or any(failed.values()))
    else:
        refs = set().union(*(blk.refs() for blk in used))
        defer = {d for blk in used for d in blk.defer} | {"/" + d for blk in used for d in blk.defer}
        inner = check.internal_open(result, refs, defer)
        print(f"線 {len(ctx.r.tracks)} 本、ビア {len(ctx.r.vias)} 個。ブロックの中の未接続 {len(inner)}")
        for net, texts in inner[:40]:
            print("     ", net, "|", " ↔ ".join(t[:60] for t in texts))
        ok = not (result.get("violations") or inner or any(failed.values()))
    print(draw(board, out / "board.svg", ctx))
    if opt("--box"):
        box = tuple(float(v) for v in opt("--box").split(","))
        print(draw(board, out / "zoom.svg", ctx, box=box, scale=min(45.0, 900 / (box[2] - box[0]), 1100 / (box[3] - box[1]))))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
