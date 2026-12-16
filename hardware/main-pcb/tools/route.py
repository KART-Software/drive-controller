"""配線を基板に置く。

    r = Router(board)                       # board は pcb.Board。置いてある部品のパッドを障害物として読む
    r.path(net, [p0, p1, ...], 0.3, "F")    # 点を順に結ぶ線
    r.via(net, x, y)                        # 貫通ビア (既定 0.5 / 0.25 mm)
    r.link(net, a, b, 0.15, "B")            # 2 点を、その層の中で経路探索して結ぶ (45° 刻み)

間隔はここでも調べる (違反は RouteError)。パッドは外接長方形、丸いパッドとビアは円として扱う。
最終の判定は KiCad の DRC。座標は基板座標 (mm)。
"""
import heapq
import math

import pcbnew

import pcb

CLEARANCE = 0.2
EDGE = 0.3
HOLE = 0.25                 # 穴の縁から、ほかのネットの銅箔まで
VIA = (0.6, 0.3)
BIG_VIA = (1.0, 0.5)
EPS = 1e-6


class RouteError(Exception):
    pass


# ---------------------------------------------------------------- 図形の距離

def _pt_seg(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0.0 if L < EPS else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def _cross(a, b, c, d):
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    d1, d2, d3, d4 = side(c, d, a), side(c, d, b), side(a, b, c), side(a, b, d)
    return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and abs(d1) > EPS and abs(d2) > EPS and abs(d3) > EPS and abs(d4) > EPS


def _seg_seg(a, b, c, d):
    if _cross(a, b, c, d):
        return 0.0
    return min(_pt_seg(a, c, d), _pt_seg(b, c, d), _pt_seg(c, a, b), _pt_seg(d, a, b))


def _pt_rect(p, r):
    dx = max(r[0] - p[0], 0.0, p[0] - r[2])
    dy = max(r[1] - p[1], 0.0, p[1] - r[3])
    return math.hypot(dx, dy)


def _seg_rect(a, b, r):
    if _pt_rect(a, r) == 0.0 or _pt_rect(b, r) == 0.0:
        return 0.0
    corners = [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])]
    best = min(_pt_rect(a, r), _pt_rect(b, r))
    for i in range(4):
        c, d = corners[i], corners[(i + 1) % 4]
        if _cross(a, b, c, d):
            return 0.0
        best = min(best, _pt_seg(c, a, b))
    return best


def _seg_keep(a, b, k):
    """線分 a-b から禁止域 k (keepouts の 1 行) までの距離。"""
    rect, _, _, circle = k
    if circle:
        return max(0.0, _pt_seg(circle[:2], a, b) - circle[2])
    return _seg_rect(a, b, rect)


class Shape:
    """銅箔 1 つ。kind: rect (x0, y0, x1, y1) / circle (x, y, r) / seg (a, b, r)。layers は層の文字の集合。"""

    __slots__ = ("kind", "geom", "layers", "net", "tag", "hole", "box")

    def __init__(self, kind, geom, layers, net, tag="", hole=0.0):
        self.kind, self.geom, self.layers, self.net, self.tag, self.hole = kind, geom, frozenset(layers), net, tag, hole
        if kind == "rect":
            self.box = geom
        elif kind == "circle":
            x, y, r = geom
            self.box = (x - r, y - r, x + r, y + r)
        else:
            (ax, ay), (bx, by), r = geom
            self.box = (min(ax, bx) - r, min(ay, by) - r, max(ax, bx) + r, max(ay, by) + r)

    def dist_seg(self, a, b):
        """線分 a-b (太さ 0) から、この図形の縁までの距離。"""
        if self.kind == "rect":
            return _seg_rect(a, b, self.geom)
        if self.kind == "circle":
            x, y, r = self.geom
            return max(0.0, _pt_seg((x, y), a, b) - r)
        c, d, r = self.geom
        return max(0.0, _seg_seg(a, b, c, d) - r)

    def contains(self, p):
        return self.dist_seg(p, p) == 0.0


# ---------------------------------------------------------------- 配線

class Router:
    def __init__(self, board, clearance=CLEARANCE):
        self.b, self.clearance = board, clearance
        self.shapes = []
        self.cells = {}
        self.keepouts = []          # (外接長方形, 層の集合 or None, 対象 "all" / "via", 円 (x, y, 半径) or None)
        self.tracks, self.vias = [], []
        self._via_objs = []         # vias と同じ順の (PCB_VIA, Shape)。relayer() が外すのに使う
        self.keep_ids = set()       # 決め打ちの線 (PCB_TRACK の id)。straighten() は動かさない
        self._objs = []             # tracks と同じ順の (PCB_TRACK, Shape)。gloss() が端を動かすのに使う
        for ref in board.placed:
            self._read_pads(ref)

    # ---- 障害物

    def _read_pads(self, ref):
        fp = self.b.fps[ref]
        for pad in fp.Pads():
            x, y = pcb.to_board(pad.GetPosition())
            box = pad.GetBoundingBox()
            (x0, y1), (x1, y0) = pcb.to_board(pcbnew.VECTOR2I(box.GetLeft(), box.GetTop())), pcb.to_board(pcbnew.VECTOR2I(box.GetRight(), box.GetBottom()))
            attr = pad.GetAttribute()
            net = pad.GetNetname() or None
            tag = f"{ref}.{pad.GetNumber()}"
            drill = pcbnew.ToMM(pad.GetDrillSize().x) if attr in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) else 0.0
            if attr == pcbnew.PAD_ATTRIB_NPTH:
                r = max(x1 - x0, y1 - y0) / 2
                self._add(Shape("circle", (x, y, r), "FGIB", "__hole__", tag, hole=r) if abs((x1 - x0) - (y1 - y0)) < 0.01
                          else Shape("rect", (x0, y0, x1, y1), "FGIB", "__hole__", tag, hole=1.0))
                continue
            # 面実装のパッドは、実際に銅箔のある面で見る (基板の縁に挟む SMA は、裏返さなくても裏面にパッドがある)
            layers = "FGIB" if attr == pcbnew.PAD_ATTRIB_PTH else "".join(l for l in "FB" if pad.IsOnLayer(pcb.LAYERS[l]))
            if not layers:
                continue            # ペーストだけのパッドなど
            round_pad = pad.GetShape(pcbnew.F_Cu if "F" in layers else pcbnew.B_Cu) == pcbnew.PAD_SHAPE_CIRCLE
            if round_pad:
                self._add(Shape("circle", (x, y, (x1 - x0) / 2), layers, net, tag, hole=drill / 2))
            else:
                self._add(Shape("rect", (x0, y0, x1, y1), layers, net, tag, hole=drill / 2))

    def _add(self, shape):
        self.shapes.append(shape)
        x0, y0, x1, y1 = shape.box
        for i in range(int(math.floor(x0)), int(math.floor(x1)) + 1):
            for j in range(int(math.floor(y0)), int(math.floor(y1)) + 1):
                self.cells.setdefault((i, j), []).append(shape)

    def _near(self, box, margin):
        seen, out = set(), []
        for i in range(int(math.floor(box[0] - margin)), int(math.floor(box[2] + margin)) + 1):
            for j in range(int(math.floor(box[1] - margin)), int(math.floor(box[3] + margin)) + 1):
                for s in self.cells.get((i, j), ()):
                    if id(s) not in seen:
                        seen.add(id(s))
                        out.append(s)
        return out

    def keepout(self, rect, layers=None, what="all"):
        self.keepouts.append((rect, frozenset(layers) if layers else None, what, None))

    def keepout_circle(self, center, radius, layers=None, what="all"):
        x, y = center
        self.keepouts.append(((x - radius, y - radius, x + radius, y + radius), frozenset(layers) if layers else None, what, (x, y, radius)))

    def _gap(self, net, other):
        return self.clearance

    # ---- 調べる

    def blocked(self, a, b, half, layers, net, via=False):
        """線分 a-b (半分の幅 half) を layers に置けない理由。置ければ None。"""
        for p in (a, b):
            if not (EDGE + half <= p[0] <= pcb.WIDTH - EDGE - half and EDGE + half <= p[1] <= pcb.HEIGHT - EDGE - half):
                return "基板の縁"
            for cx, cy in ((pcb.CORNER, pcb.CORNER), (pcb.WIDTH - pcb.CORNER, pcb.CORNER),
                           (pcb.CORNER, pcb.HEIGHT - pcb.CORNER), (pcb.WIDTH - pcb.CORNER, pcb.HEIGHT - pcb.CORNER)):
                if (p[0] - cx) * (cx - pcb.WIDTH / 2) > 0 and (p[1] - cy) * (cy - pcb.HEIGHT / 2) > 0 \
                        and math.hypot(p[0] - cx, p[1] - cy) > pcb.CORNER - EDGE - half:
                    return "基板の角"
        for k in self.keepouts:
            rect, klayers, what, circle = k
            if (klayers is None or klayers & set(layers)) and (what == "all" or via) and _seg_keep(a, b, k) < half:
                return f"禁止域 {circle or rect}"
        box = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
        for s in self._near(box, half + 0.6):
            if not (s.layers & set(layers)):
                continue
            d = s.dist_seg(a, b)
            if s.net == net and net is not None:
                continue
            if s.net == "__hole__":
                need = half + HOLE
            else:
                need = half + self._gap(net, s.net)
            if d < need - 1e-4:
                return f"{s.tag or s.kind} ({s.net}) まで {d - half:.3f} mm"
            if s.hole and s.net != net and s.net != "__hole__":   # ほかのネットの穴: 穴の縁からも離す (めっき無しの穴は上で見た)
                cx, cy = (s.geom[0], s.geom[1]) if s.kind == "circle" else ((s.geom[0] + s.geom[2]) / 2, (s.geom[1] + s.geom[3]) / 2)
                if _pt_seg((cx, cy), a, b) - s.hole < half + HOLE - 1e-4:
                    return f"{s.tag} の穴"
        return None

    # ---- 置く

    def path(self, net, points, width, layer):
        """点を順に結ぶ線を置く。"""
        for a, b in zip(points, points[1:]):
            if math.dist(a, b) < 1e-4:
                continue
            why = self.blocked(a, b, width / 2, layer, net)
            if why:
                raise RouteError(f"{net}: {layer} の線 {a} → {b} が置けない: {why}")
            self._track(net, a, b, width, layer)

    def _track(self, net, a, b, width, layer):
        t = pcbnew.PCB_TRACK(self.b.board)
        t.SetStart(pcb.to_kicad(*a))
        t.SetEnd(pcb.to_kicad(*b))
        t.SetWidth(pcb.mm(width))
        t.SetLayer(pcb.LAYERS[layer])
        t.SetNet(self.b.nets[net])
        self.b.board.Add(t)
        self.tracks.append((net, a, b, width, layer))
        shape = Shape("seg", (a, b, width / 2), layer, net, f"線 {net}")
        self._objs.append((t, shape))
        self._add(shape)

    # ---- 仕上げ

    def gloss(self, size=0.3):
        """直角の角を 45° で面取りする (仕上げ。全部の線を置いたあとで呼ぶ)。(面取りした数, 残した角 [(ネット, 層, 点, 理由)])

        対象: 同じネット・同じ層・同じ幅の線がちょうど 2 本出会う点で、曲がりが 90° のもの。パッドとビアの中の角、
        短い足 (0.3 mm 未満) の角はそのまま。面取りの足は max(size, 幅 × 0.6) で、短いほうの線の半分まで。
        面取りの線がほかのネットに近すぎるときは、角を残す (表の経由点は変えない。線を消さずに、端を動かして 1 本足す)。"""
        key = lambda p: (round(p[0], 3), round(p[1], 3))
        ends = {}
        for i, (net, a, b, _w, layer) in enumerate(self.tracks):
            for p in (a, b):
                ends.setdefault((net, layer, key(p)), []).append(i)
        done, kept = 0, []
        for (net, layer, o), idx in sorted(ends.items(), key=lambda kv: (kv[0][0] or "", kv[0][1], kv[0][2])):
            if len(idx) != 2 or idx[0] == idx[1]:
                continue
            ti, tj = self.tracks[idx[0]], self.tracks[idx[1]]
            if abs(ti[3] - tj[3]) > 1e-6:
                continue
            w = ti[3]
            far = [t[2] if key(t[1]) == o else t[1] for t in (ti, tj)]
            vec = [(f[0] - o[0], f[1] - o[1]) for f in far]
            length = [math.hypot(*v) for v in vec]
            if min(length) < 0.3:
                continue
            unit = [(v[0] / n, v[1] / n) for v, n in zip(vec, length)]
            if abs(unit[0][0] * unit[1][0] + unit[0][1] * unit[1][1]) > 0.02:
                continue
            if any(s.net == net and s.kind != "seg" and layer in s.layers and s.contains(o)
                   for s in self._near((o[0], o[1], o[0], o[1]), 0.1)):
                continue
            cut = min(max(size, 0.6 * w), length[0] / 2, length[1] / 2)
            p = [(round(o[0] + cut * u[0], 4), round(o[1] + cut * u[1], 4)) for u in unit]
            saved = (self.keepouts, self.clearance)
            self.keepouts = [k for k in self.keepouts if not _pt_rect(o, k[0]) < 1e-6]
            if w <= 0.2 + 1e-6:
                self.clearance = min(self.clearance, 0.15)       # ピッチの細かい足の引き出し (0.15 mm で引いたもの)
            why = self.blocked(p[0], p[1], w / 2, layer, net)
            self.keepouts, self.clearance = saved
            if why:
                kept.append((net, layer, o, why))
                continue
            for k, new in zip(idx, p):
                n_, a, b, w_, l_ = self.tracks[k]
                track, shape = self._objs[k]
                if key(a) == o:
                    a = new
                    track.SetStart(pcb.to_kicad(*new))
                else:
                    b = new
                    track.SetEnd(pcb.to_kicad(*new))
                self.tracks[k] = (n_, a, b, w_, l_)
                shape.geom = (a, b, w_ / 2)
            self._track(net, p[0], p[1], w, layer)
            done += 1
        return done, kept

    def via(self, net, x, y, size=VIA):
        diameter, drill = size
        why = self.blocked((x, y), (x, y), diameter / 2, "FGIB", net, via=True)
        if why:
            raise RouteError(f"{net}: ビア ({x}, {y}) が置けない: {why}")
        for s in self._near((x, y, x, y), 1.5):       # 穴どうしの間隔 (同じネットの穴とも離す。KiCad の DRC が見る)
            if s.hole:
                cx, cy = (s.geom[0], s.geom[1]) if s.kind == "circle" else ((s.geom[0] + s.geom[2]) / 2, (s.geom[1] + s.geom[3]) / 2)
                if math.hypot(cx - x, cy - y) - s.hole - drill / 2 < 0.25:
                    raise RouteError(f"{net}: ビア ({x}, {y}) の穴が {s.tag} の穴に近い")
        v = pcbnew.PCB_VIA(self.b.board)
        v.SetPosition(pcb.to_kicad(x, y))
        v.SetWidth(pcbnew.F_Cu, pcb.mm(diameter))
        v.SetDrill(pcb.mm(drill))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetNet(self.b.nets[net])
        self.b.board.Add(v)
        self.vias.append((net, x, y, diameter, drill))
        shape = Shape("circle", (x, y, diameter / 2), "FGIB", net, f"ビア {net}", hole=drill / 2)
        self._via_objs.append((v, shape))
        self._add(shape)

    def relayer(self, skip=()):
        """仕上げ: 要らないビアを外す。ビアから始まって同じ層の線をたどり、次のビアか貫通パッドで終わる区間
        (途中で分かれず、面実装のパッドにも触れないもの) を、反対の層へ移せるなら移し、要らなくなったビアを外す。
        ビア 2 個にはさまれた区間を先に見る。skip のネット (ベタにつながるもの) は触らない。外したビアの数を返す。"""
        key = lambda p: (round(p[0], 3), round(p[1], 3))
        removed = 0
        while True:
            live = [i for i, t in enumerate(self.tracks) if t is not None]
            ends = {}
            for i in live:
                net, a, b, _w, layer = self.tracks[i]
                for p in (a, b):
                    ends.setdefault((net, layer, key(p)), []).append(i)
            vias = {(v[0], key(v[1:3])): k for k, v in enumerate(self.vias) if v is not None}
            pads = {}
            for s in self.shapes:
                if s.kind != "seg" and "." in s.tag and s.net and s.layers:
                    pads.setdefault(s.net, []).append(s)

            def pad_at(net, p):
                for s in pads.get(net, ()):
                    if s.contains(p):
                        return s
                return None

            best = None
            for (vnet, vk), k in vias.items():
                if vnet in skip:
                    continue
                for side in "FB":
                    first = ends.get((vnet, side, vk), [])
                    if len(first) != 1:
                        continue
                    run, at, came = [], vk, None
                    terminal = None
                    while True:
                        nxt = [i for i in ends.get((vnet, side, at), []) if i != came]
                        if came is not None and (vnet, at) in vias:
                            terminal = ("via", vias[(vnet, at)]) if len(nxt) == 0 else None
                            break
                        if came is not None:
                            s = pad_at(vnet, at)
                            if s is not None:
                                # パッドの中で終わる短い線 (パッドの中心へのつなぎ) は区間に含める
                                inner = [i for i in nxt if all(s.contains(p) for p in self.tracks[i][1:3])]
                                run.extend(inner)
                                rest = [i for i in nxt if i not in inner]
                                terminal = ("pad", s) if not rest and s.layers >= {"F", "B"} else None
                                break
                        if len(nxt) != 1:
                            break
                        i = nxt[0]
                        run.append(i)
                        _n, a, b, _w, _l = self.tracks[i]
                        came, at = i, key(b) if key(a) == at else key(a)
                    if terminal is None or not run:
                        continue
                    if terminal[0] == "via" and terminal[1] == k:
                        continue
                    # 区間の途中にほかの線がつながっていないか (線の途中から分かれる枝)
                    seg_ids = set(run)
                    joined = False
                    for i in live:
                        if i in seg_ids:
                            continue
                        n2, a2, b2, _w2, l2 = self.tracks[i]
                        if n2 != vnet or l2 != side:
                            continue
                        for p in (a2, b2):
                            for j in run:
                                _n, a, b, w, _l = self.tracks[j]
                                if _pt_seg(p, a, b) < 0.01 and key(p) not in (key(a), key(b)):
                                    joined = True
                    if joined:
                        continue
                    # 途中に面実装のパッドや貫通パッドが無いか (終わりのパッドの中は除く)
                    end_pad = terminal[1] if terminal[0] == "pad" else None
                    mids = [p for j in run for p in self.tracks[j][1:3]
                            if not (end_pad is not None and end_pad.contains(p))]
                    if any(pad_at(vnet, p) for p in mids):
                        continue
                    other = "B" if side == "F" else "F"
                    # 移した先に置けるか (自分のネットの物は無視される。外すビアも同じネット)
                    if any(self.blocked(self.tracks[j][1], self.tracks[j][2], self.tracks[j][3] / 2, other, vnet) for j in run):
                        continue
                    drop = [k] + ([terminal[1]] if terminal[0] == "via" else [])
                    # 外すビアの反対の層に、つながる線があること (ビアがその層の唯一のつなぎ)
                    if any(not ends.get((vnet, other, key(self.vias[v][1:3]))) and not pad_at(vnet, self.vias[v][1:3]) for v in drop):
                        continue
                    score = (len(drop), -sum(math.dist(self.tracks[j][1], self.tracks[j][2]) for j in run))
                    if best is None or score > best[0]:
                        best = (score, run, other, drop)
            if best is None:
                break
            _score, run, other, drop = best
            for j in run:
                net, a, b, w, _l = self.tracks[j]
                track, shape = self._objs[j]
                track.SetLayer(pcb.LAYERS[other])
                shape.layers = frozenset(other)
                self.tracks[j] = (net, a, b, w, other)
            for v in drop:
                obj, shape = self._via_objs[v]
                self.b.board.Remove(obj)
                shape.layers, shape.hole = frozenset(), 0.0
                self.vias[v] = None
                removed += 1
        keep = [k for k, v in enumerate(self.vias) if v is not None]
        self.vias = [self.vias[k] for k in keep]
        self._via_objs = [self._via_objs[k] for k in keep]
        return removed

    def _compact(self):
        """消した線 (None) を詰める。tracks と _objs は同じ順。"""
        keep = [i for i, t in enumerate(self.tracks) if t is not None]
        self.tracks = [self.tracks[i] for i in keep]
        self._objs = [self._objs[i] for i in keep]

    def _drop_track(self, i):
        track, shape = self._objs[i]
        self.b.board.Remove(track)
        shape.layers = frozenset()
        self.tracks[i] = None

    def straighten(self, skip=(), max_width=1.0):
        """仕上げ: 線の折れを減らす。同じネット・同じ層・同じ幅の線が 1 本道でつながる所 (途中にパッド・ビア・分かれ道が無い) を
        ひとつの鎖として見て、鎖の点 i から先の点 j へ、0°・45°・90° の線 1 本か 2 本 (45° と縦横の L 字) で今より短く結べて、
        ほかのネットや禁止域にぶつからなければ、間の線を置き換える。skip のネットと、幅が max_width を超える線は触らない。
        (置き換えた鎖の数, 減った点の数)"""
        key = lambda p: (round(p[0], 3), round(p[1], 3))
        octo = lambda a, b: abs(a[0] - b[0]) < 1e-3 or abs(a[1] - b[1]) < 1e-3 or abs(abs(a[0] - b[0]) - abs(a[1] - b[1])) < 1e-3

        def options(a, b):
            """a から b への 0°・45°・90° の道 (点の列) の候補。短い順。"""
            if octo(a, b):
                return [[a, b]]
            dx, dy = b[0] - a[0], b[1] - a[1]
            sx, sy = math.copysign(1, dx), math.copysign(1, dy)
            d = min(abs(dx), abs(dy))
            c1 = (round(a[0] + sx * d, 4), round(a[1] + sy * d, 4))          # 斜めが先
            c2 = (round(b[0] - sx * d, 4), round(b[1] - sy * d, 4))          # 縦横が先
            return [[a, c1, b], [a, c2, b]]

        length = lambda pts: sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))
        chains = dropped = 0
        # 線の途中に乗っている同じネットのビア・パッドの中心・ほかの線の端で、線を切っておく (その点が鎖の節になり、動かない)
        stops = {}
        for v in self.vias:
            if v is not None:
                stops.setdefault((v[0], None), []).append(v[1:3])
        for s in self.shapes:
            if s.kind != "seg" and "." in s.tag and s.net and s.layers:
                cx, cy = (s.geom[0], s.geom[1]) if s.kind == "circle" else ((s.geom[0] + s.geom[2]) / 2, (s.geom[1] + s.geom[3]) / 2)
                stops.setdefault((s.net, None), []).append((cx, cy))
        for t in self.tracks:
            if t is not None:
                stops.setdefault((t[0], t[4]), []).extend([t[1], t[2]])
        kept = lambda i: id(self._objs[i][0]) in self.keep_ids
        for i in range(len(self.tracks)):
            t = self.tracks[i]
            if t is None or t[0] in skip or t[3] > max_width or kept(i):
                continue
            net, a, b, w, layer = t
            cut = sorted({key(q) for q in stops.get((net, None), []) + stops.get((net, layer), [])
                          if _pt_seg(q, a, b) < 0.005 and math.dist(q, a) > 0.01 and math.dist(q, b) > 0.01},
                         key=lambda q: math.dist(a, q))
            if not cut:
                continue
            self._drop_track(i)
            pts = [a] + [(q[0], q[1]) for q in cut] + [b]
            for p, q in zip(pts, pts[1:]):
                self._track(net, p, q, w, layer)
        for _round in range(4):
            changed = False
            live = [i for i, t in enumerate(self.tracks) if t is not None]
            ends = {}
            for i in live:
                net, a, b, _w, layer = self.tracks[i]
                for p in (a, b):
                    ends.setdefault((net, layer, key(p)), []).append(i)
            vias = {(v[0], key(v[1:3])) for v in self.vias if v is not None}
            pads = {}
            for s in self.shapes:
                if s.kind != "seg" and "." in s.tag and s.net and s.layers:
                    pads.setdefault(s.net, []).append(s)
            pad_at = lambda net, p: any(s.contains(p) for s in pads.get(net, ()))

            def fixed(net, layer, p):
                return (net, key(p)) in vias or pad_at(net, p) or len(ends.get((net, layer, key(p)), [])) != 2

            seen = set()
            for i0 in live:
                if i0 in seen or self.tracks[i0] is None or kept(i0):
                    continue
                net, a0, b0, w, layer = self.tracks[i0]
                if net in skip or w > max_width:
                    continue
                # 鎖を両側へたどる
                ids, pts = [i0], [a0, b0]
                for forward in (True, False):
                    while True:
                        tip = pts[-1] if forward else pts[0]
                        if fixed(net, layer, tip):
                            break
                        nxt = [k for k in ends[(net, layer, key(tip))] if k not in ids]
                        if len(nxt) != 1:
                            break
                        k = nxt[0]
                        _n, a, b, w2, _l = self.tracks[k]
                        if abs(w2 - w) > 1e-6 or kept(k):
                            break
                        far = b if key(a) == key(tip) else a
                        if forward:
                            ids.append(k)
                            pts.append(far)
                        else:
                            ids.insert(0, k)
                            pts.insert(0, far)
                seen.update(ids)
                if len(ids) < 2 or key(pts[0]) == key(pts[-1]):
                    continue
                # 鎖の途中に、ほかの線 (同じネット・同じ層) が線の途中からつながっていないか
                chain_ids = set(ids)
                tee = False
                for k in live:
                    if k in chain_ids or self.tracks[k] is None:
                        continue
                    n2, a2, b2, _w2, l2 = self.tracks[k]
                    if n2 != net or l2 != layer:
                        continue
                    for p in (a2, b2):
                        if key(p) in (key(pts[0]), key(pts[-1])):
                            continue
                        if any(_pt_seg(p, pts[m], pts[m + 1]) < 0.01 for m in range(len(pts) - 1)):
                            tee = True
                # 鎖の途中 (点の上でなく線の途中) に、同じネットのビアやパッドが乗っていないか
                segs = list(zip(pts, pts[1:]))
                on_seg = lambda q: any(_pt_seg(q, s0, s1) < 0.01 for s0, s1 in segs) and key(q) not in {key(x) for x in pts}
                if any(v is not None and v[0] == net and on_seg(v[1:3]) for v in self.vias):
                    tee = True
                for s in pads.get(net, ()):
                    if s.contains(pts[0]) or s.contains(pts[-1]):
                        continue
                    if any(s.dist_seg(s0, s1) < 0.01 for s0, s1 in segs):
                        tee = True
                if tee:
                    continue
                def acute(p0, p, p1):
                    """p で p0 と p1 へ向かう 2 本が鋭角 (90° 未満) になるか。"""
                    v0, v1 = (p0[0] - p[0], p0[1] - p[1]), (p1[0] - p[0], p1[1] - p[1])
                    l0, l1 = math.hypot(*v0), math.hypot(*v1)
                    return l0 > 1e-6 and l1 > 1e-6 and (v0[0] * v1[0] + v0[1] * v1[1]) / (l0 * l1) > 0.02

                def outside(p):
                    """鎖の端 p につながる、鎖の外の線の向こう側の点 (パッドの中の端は見ない)。"""
                    if pad_at(net, p):
                        return []
                    out = []
                    for k in ends.get((net, layer, key(p)), []):
                        if k in chain_ids or self.tracks[k] is None:
                            continue
                        _n, a, b, _w, _l = self.tracks[k]
                        out.append(b if key(a) == key(p) else a)
                    return out

                # 先の点から順に、近道を探す
                new, i, n = [pts[0]], 0, len(pts) - 1
                while i < n:
                    best = None
                    for j in range(n, i + 1, -1):
                        old_len = length(pts[i:j + 1])
                        for cand in options(pts[i], pts[j]):
                            if length(cand) > old_len - 1e-3 and len(cand) >= j - i + 1:
                                continue
                            if any(self.blocked(p, q, w / 2, layer, net) for p, q in zip(cand, cand[1:])):
                                continue
                            # 近道の途中で、同じネットのほかのパッドやビアの上を通らない (つながりが変わる)
                            if any(pad_at(net, p) and key(p) not in (key(pts[i]), key(pts[j])) for p in cand[1:-1]):
                                continue
                            # 継ぎ目に鋭角を作らない: 前の線との継ぎ目、後ろの線との継ぎ目、近道の中の折れ、鎖の外の線との継ぎ目
                            before = [new[-2]] if len(new) >= 2 else outside(pts[0])
                            after = [pts[j + 1]] if j < n else outside(pts[n])
                            if any(acute(q, cand[0], cand[1]) for q in before) or any(acute(cand[-2], cand[-1], q) for q in after) \
                                    or any(acute(cand[m - 1], cand[m], cand[m + 1]) for m in range(1, len(cand) - 1)):
                                continue
                            best = (j, cand)
                            break
                        if best:
                            break
                    if best:
                        new += best[1][1:]
                        i = best[0]
                    else:
                        new.append(pts[i + 1])
                        i += 1
                if len(new) >= len(pts) and abs(length(new) - length(pts)) < 1e-3:
                    continue
                for k in ids:
                    _n, a, b, _w, _l = self.tracks[k]
                    for p in (a, b):
                        lst = ends.get((net, layer, key(p)), [])
                        if k in lst:
                            lst.remove(k)
                    self._drop_track(k)
                for p, q in zip(new, new[1:]):
                    if math.dist(p, q) > 1e-4:
                        self._track(net, p, q, w, layer)
                        k = len(self.tracks) - 1
                        seen.add(k)
                        for x in (p, q):
                            ends.setdefault((net, layer, key(x)), []).append(k)
                chains += 1
                dropped += len(pts) - len(new)
                changed = True
            if not changed:
                break
        self._compact()
        return chains, dropped

    def via_ok(self, net, x, y, size=VIA, pad_gap=0.1, hole_gap=0.25):
        """仕上げで足すビアを (x, y) に置けるか。via() の条件に加えて、同じネットのパッドからも pad_gap 離し
        (パッドの中のビアははんだを吸う)、同じネットの穴とも hole_gap 離す。"""
        diameter, drill = size
        if self.blocked((x, y), (x, y), diameter / 2, "FGIB", net, via=True):
            return False
        for s in self._near((x, y, x, y), 1.5):
            if s.hole:
                cx, cy = (s.geom[0], s.geom[1]) if s.kind == "circle" else ((s.geom[0] + s.geom[2]) / 2, (s.geom[1] + s.geom[3]) / 2)
                if math.hypot(cx - x, cy - y) - s.hole - drill / 2 < hole_gap - 1e-4:
                    return False
            if s.net == net and "." in s.tag and s.dist_seg((x, y), (x, y)) < diameter / 2 + pad_gap - 1e-4:
                return False
        return True

    def link(self, net, start, goal, width, layer, grid=0.1, margin=2.5, bounds=None, turn=0.25):
        """start から goal まで、layer の中を 45° 刻みで経路探索して線を置く。bounds は探す範囲 (既定は 2 点の外接長方形 + margin)。"""
        pts = self.search(net, start, goal, width, layer, grid, margin, bounds, turn)
        if pts is None:
            raise RouteError(f"{net}: {layer} で {start} → {goal} の経路が無い")
        self.path(net, pts, width, layer)
        return pts

    def search(self, net, start, goal, width, layer, grid=0.1, margin=2.5, bounds=None, turn=0.25):
        half = width / 2
        x0, y0 = min(start[0], goal[0]) - margin, min(start[1], goal[1]) - margin
        x1, y1 = max(start[0], goal[0]) + margin, max(start[1], goal[1]) + margin
        if bounds:
            x0, y0, x1, y1 = bounds
        dirs = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
        gi, gj = round((goal[0] - start[0]) / grid), round((goal[1] - start[1]) / grid)
        goal_node = (start[0] + gi * grid, start[1] + gj * grid)
        pos = lambda i, j: (start[0] + i * grid, start[1] + j * grid)
        ok_cache = {}

        def ok(i, j):
            key = (i, j)
            if key not in ok_cache:
                p = pos(i, j)
                ok_cache[key] = x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and self.blocked(p, p, half + 0.01, layer, net) is None
            return ok_cache[key]

        def h(i, j):
            dx, dy = abs(gi - i), abs(gj - j)
            return grid * (max(dx, dy) + (math.sqrt(2) - 1) * min(dx, dy))

        # 始点・終点は自分のパッドやビアの中にあるので、そこは通れるとみなす
        ok_cache[(0, 0)] = True
        ok_cache[(gi, gj)] = True
        heap = [(h(0, 0), 0.0, 0, 0, -1)]
        best = {(0, 0, -1): 0.0}
        came = {}
        while heap:
            f, g, i, j, d = heapq.heappop(heap)
            if (i, j) == (gi, gj):
                nodes, key = [], (i, j, d)
                while key in came:
                    nodes.append(pos(key[0], key[1]))
                    key = came[key]
                nodes.append(start)
                nodes.reverse()
                if math.dist(goal_node, goal) > 1e-4:
                    nodes.append(goal)
                return _simplify(nodes)
            if best.get((i, j, d), 1e9) < g - 1e-9:
                continue
            for nd, (di, dj) in enumerate(dirs):
                if d >= 0:
                    bend = min((nd - d) % 8, (d - nd) % 8)
                    if bend > 2:
                        continue                # 90° より鋭い折れ返しは作らない
                else:
                    bend = 0
                ni, nj = i + di, j + dj
                if not ok(ni, nj):
                    continue
                if di and dj and not (ok(i + di, j) and ok(i, j + dj)):
                    continue                    # 斜めに角をかすめない
                ng = g + grid * (math.sqrt(2) if di and dj else 1.0) + turn * bend
                key = (ni, nj, nd)
                if ng < best.get(key, 1e9) - 1e-9:
                    best[key] = ng
                    came[key] = (i, j, d)
                    heapq.heappush(heap, (ng + h(ni, nj), ng, ni, nj, nd))
        return None


def _simplify(points):
    """一直線に並ぶ点をまとめる。"""
    out = [points[0]]
    for p in points[1:]:
        if len(out) >= 2:
            (ax, ay), (bx, by) = out[-2], out[-1]
            if abs((bx - ax) * (p[1] - by) - (by - ay) * (p[0] - bx)) < 1e-6 and (bx - ax) * (p[0] - bx) + (by - ay) * (p[1] - by) > 0:
                out[-1] = p
                continue
        if math.dist(out[-1], p) > 1e-6:
            out.append(p)
    return [(round(x, 4), round(y, 4)) for x, y in out]
