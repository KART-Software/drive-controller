"""配線を置くための道具 (Ctx) と、GND のベタ。

配線そのものは blocks/*.py (ブロックの中) と trunks.py (ブロックのあいだ) に表で書き、tools/blocks.py がここの Ctx で置く。
座標は基板座標 (左下が原点、mm)。層は "F" (部品面) / "B" (裏面)。
"""
import pcbnew

import pcb
import route

SIG = 0.25          # 信号線の幅
PWR = 0.5           # 電源の枝
VIA = route.VIA     # 0.6 / 0.3
BIG = route.BIG_VIA  # 1.0 / 0.5


class Ctx:
    """配線を書くための短い名前。"""

    def __init__(self, board):
        self.b = board
        self.r = route.Router(board)
        self.zones = []
        self.failed = []
        self.clears = []            # (x, y, 半径, 名前 or None): ねじ・スペーサーの当たる円 (両面とも銅箔を入れない)
        for ref, fp in board.fps.items():           # フットプリントが持つ配線禁止の範囲 (USB-C の足のまわりなど)
            for z in fp.Zones():
                if z.GetIsRuleArea() and z.GetDoNotAllowTracks():
                    box = z.GetBoundingBox()
                    (x0, y1), (x1, y0) = (pcb.to_board(pcbnew.VECTOR2I(box.GetLeft(), box.GetTop())),
                                          pcb.to_board(pcbnew.VECTOR2I(box.GetRight(), box.GetBottom())))
                    layers = "".join(l for l in "FB" if z.GetLayerSet().Contains(pcb.LAYERS[l]))
                    self.r.keepout((x0, y0, x1, y1), layers)

    def net(self, name):
        for n in (name, "/" + name):
            if n in self.b.nets:
                return n
        raise KeyError(name)

    def pt(self, p):
        if isinstance(p, str):
            ref, num = p.split(".", 1)
            return self.b.pad(ref, num)
        return (float(p[0]), float(p[1]))

    def T(self, net, points, width=SIG, layer="F", keep=False):
        n0 = len(self.r.tracks)
        self.r.path(self.net(net), [self.pt(p) for p in points], width, layer)
        if keep:            # 決め打ち: 仕上げの straighten で動かさない
            self.r.keep_ids.update(id(self.r._objs[k][0]) for k in range(n0, len(self.r.tracks)))

    def V(self, net, x, y, size=VIA):
        self.r.via(self.net(net), x, y, size)

    def L(self, net, a, b, width=SIG, layer="F", **kw):
        return self.r.link(self.net(net), self.pt(a), self.pt(b), width, layer, **kw)

    def A(self, net, a, b, width=SIG, grid=0.25, margin=8.0, via_cost=20.0, layers="FB", bounds=None, prefer=None, clearance=None):
        """a から b まで、2 層とビアを使って経路探索して線を置く (45° 刻み)。prefer = {"B": 2.0} のように層ごとの
        長さの重みを変えられる (裏面を避けたいとき)。見つからなければ RouteError。
        重み (2026-12-07): ビア 1 個 = 線 20 mm、裏面 = 部品面の 1.4 倍。ビア 5 mm・裏面 2.2 倍のときより、ビアが 115 → 97 個に減った
        (短い区間だけ裏面へ潜って戻る線が減る)。"""
        import heapq
        import math
        r, net = self.r, self.net(net)
        a, b = self.pt(a), self.pt(b)
        half = width / 2
        if clearance is not None:
            old = r.clearance
            r.clearance = clearance
            try:
                return self.A(net.lstrip("/"), a, b, width, grid, margin, via_cost, layers, bounds, prefer)
            finally:
                r.clearance = old
        x0, y0 = min(a[0], b[0]) - margin, min(a[1], b[1]) - margin
        x1, y1 = max(a[0], b[0]) + margin, max(a[1], b[1]) + margin
        if bounds:
            x0, y0, x1, y1 = bounds
        weight = {"F": 1.0, "B": 1.4}
        weight.update(prefer or {})
        dirs = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
        gi, gj = round((b[0] - a[0]) / grid), round((b[1] - a[1]) / grid)
        pos = lambda i, j: (a[0] + i * grid, a[1] + j * grid)

        def pad_layers(p):
            ls = set()
            for s in r._near((p[0], p[1], p[0], p[1]), 0.1):
                if s.net == net and s.contains(p):
                    ls |= set(s.layers) & set("FB")
            return ls or set("FB")

        start_layers, goal_layers = pad_layers(a) & set(layers), pad_layers(b) & set(layers)
        ok_cache, via_cache = {}, {}

        def ok(i, j, l):
            key = (i, j, l)
            if key not in ok_cache:
                p = pos(i, j)
                if (i, j) == (0, 0) or (i, j) == (gi, gj):
                    ok_cache[key] = True
                else:
                    ok_cache[key] = x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and r.blocked(p, p, half + 0.01, l, net) is None
            return ok_cache[key]

        def via_ok(i, j):
            key = (i, j)
            if key not in via_cache:
                p = pos(i, j)
                via_cache[key] = (i, j) not in ((0, 0), (gi, gj)) and r.via_ok(net, p[0], p[1], VIA, pad_gap=0.0)
            return via_cache[key]

        def h(i, j):
            dx, dy = abs(gi - i), abs(gj - j)
            return grid * (max(dx, dy) + (math.sqrt(2) - 1) * min(dx, dy))

        heap, best, came = [], {}, {}
        for l in start_layers:
            best[(0, 0, l, -1)] = 0.0
            heapq.heappush(heap, (h(0, 0), 0.0, 0, 0, l, -1))
        end = None
        while heap:
            f, g, i, j, l, d = heapq.heappop(heap)
            if (i, j) == (gi, gj) and l in goal_layers:
                end = (i, j, l, d)
                break
            if best.get((i, j, l, d), 1e9) < g - 1e-9:
                continue
            for nd, (di, dj) in enumerate(dirs):
                bend = 0 if d < 0 else min((nd - d) % 8, (d - nd) % 8)
                if bend > 2:
                    continue
                ni, nj = i + di, j + dj
                if not ok(ni, nj, l) or (di and dj and not (ok(i + di, j, l) and ok(i, j + dj, l))):
                    continue
                ng = g + weight[l] * grid * (math.sqrt(2) if di and dj else 1.0) + 0.3 * bend
                key = (ni, nj, l, nd)
                if ng < best.get(key, 1e9) - 1e-9:
                    best[key] = ng
                    came[key] = (i, j, l, d)
                    heapq.heappush(heap, (ng + h(ni, nj), ng, ni, nj, l, nd))
            other = "B" if l == "F" else "F"
            if other in layers and ok(i, j, other) and via_ok(i, j):
                key = (i, j, other, -1)
                ng = g + via_cost
                if ng < best.get(key, 1e9) - 1e-9:
                    best[key] = ng
                    came[key] = (i, j, l, d)
                    heapq.heappush(heap, (ng + h(i, j), ng, i, j, other, -1))
        if end is None:
            raise route.RouteError(f"{net}: {a} → {b} の経路が無い")
        nodes, key = [], end
        while True:
            nodes.append((pos(key[0], key[1]), key[2]))
            if key not in came:
                break
            key = came[key]
        nodes.reverse()
        if math.dist(nodes[-1][0], b) > 1e-4:
            nodes.append((b, nodes[-1][1]))
        run, layer_now = [nodes[0][0]], nodes[0][1]
        for p, l in nodes[1:]:
            if l != layer_now:
                r.path(net, route._simplify(run), width, layer_now)
                r.via(net, round(run[-1][0], 4), round(run[-1][1], 4), VIA)
                run, layer_now = [run[-1]], l
            else:
                run.append(p)
        r.path(net, route._simplify(run), width, layer_now)

    def zone(self, net, layer, points, name, priority=0, clearance=0.3, solid=False):
        self.zones.append((self.net(net), layer, points, name, priority, clearance, solid))


def zones(c):
    """GND のベタ (両面、基板全体) と、ブロックが足したベタ。"""
    b = c.b
    for side in "FB":
        c.zones.append(("GND", side, [(0, 0), (pcb.WIDTH, 0), (pcb.WIDTH, pcb.HEIGHT), (0, pcb.HEIGHT)], f"GND_{side}", 0, 0.3, False))
    for net, layer, points, name, priority, clearance, solid in c.zones:
        z = pcbnew.ZONE(b.board)
        z.SetLayer(pcb.LAYERS[layer])
        z.SetNet(b.nets[net])
        z.SetZoneName(name)
        z.SetAssignedPriority(priority)
        z.SetLocalClearance(pcb.mm(clearance))
        z.SetMinThickness(pcb.mm(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if solid else pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(pcb.mm(0.3))
        z.SetThermalReliefSpokeWidth(pcb.mm(0.5))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        poly = z.Outline()
        poly.NewOutline()
        for x, y in points:
            poly.Append(pcb.to_kicad(x, y))
        b.board.Add(z)
    import math
    unnamed = 0
    for x, y, radius, name in c.clears:                    # ねじ・スペーサーの当たる円: 両面とも銅箔を入れない範囲 (ルールエリア)
        if name is None:
            unnamed += 1
            name = f"CLEAR_{unnamed}"
        z = pcbnew.ZONE(b.board)
        z.SetIsRuleArea(True)
        ls = pcbnew.LSET()
        ls.AddLayer(pcbnew.F_Cu)
        ls.AddLayer(pcbnew.B_Cu)
        z.SetLayerSet(ls)
        z.SetZoneName(name)
        for setter in ("SetDoNotAllowZoneFills", "SetDoNotAllowCopperPour"):
            if hasattr(z, setter):
                getattr(z, setter)(True)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(True)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
        poly = z.Outline()
        poly.NewOutline()
        outer = radius / math.cos(math.pi / 32)              # 32 角形の辺が円の外になるように (円の中に銅箔を入れない)
        for k in range(32):
            a = 2 * math.pi * k / 32
            poly.Append(pcb.to_kicad(x + outer * math.cos(a), y + outer * math.sin(a)))
        b.board.Add(z)
