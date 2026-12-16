"""ブロックの定義 (blocks/*.py) を基板に当てはめる。

ブロックのファイルには次を書く。座標はブロックの中の相対座標 (mm)。基準点 BASE (省くと (0, 0)) が、
floorplan.ORIGINS の位置 (x, y[, 回転]) に来る。回転は 90° 刻みで、ブロックごと回る。

    TITLE  = "降圧 5 V"                       # 図の凡例
    COLOR  = "#1e8449"
    PLACE  = {"U1": (x, y, 回転), "J3.1": (x, y, 回転), ...}     # 名前が「J3.1」の形なら、そのパッドを置く位置
    ROUTES = [("path", ネット, [点, ...], 幅, 層, {"keep": True}),   # 幅は省くと 0.25、層は省くと "F"。keep は仕上げで動かさない
              ("via", ネット, 点) または ("via", ネット, 点, "big"),
              ("tap", "REF.pad", (dx, dy), 幅),                  # パッドから (dx, dy) の所にビアを打ち、線で結ぶ (GND など)
              ("link", ネット, 点, 点, 幅, 層),                  # 1 層の経路探索
              ("auto", ネット, 点, 点, 幅, {オプション}),        # 2 層とビアの経路探索 (routes.Ctx.A)
              ("zone", ネット, 層, [点, ...], 名前, 優先度, True / False (ベタ接続)),
              ("clearance", 0.15) / ("clearance", None),         # 以降の行の間隔 (ピッチの細かい足の引き出し)。None で元に戻す
              ("keepout", (x0, y0, x1, y1), "F" / "B" / "FB"),   # 以降の経路探索を入れない範囲
              ("clear", 点, 半径)]                               # ねじ・スペーサーの当たる円。以降の線・ビアと、両面のベタを入れない
    DEFER  = {ネット, ...}                    # ブロックの中ではつなぎ切らないネット (ブロックのあいだの線に任せる)

点は (x, y)、"REF.pad" (パッドの中心)、("REF.pad", dx, dy) (パッドの中心からのずれ)、("abs", x, y) (基板座標) のどれか。
PLACE の値も ("abs", x, y, 回転) と書けば基板座標。
"""
import importlib
import math

import floorplan
import route
import routes

SIG = routes.SIG


class Block:
    def __init__(self, name):
        self.name = name
        self.mod = importlib.import_module(name)
        origin = floorplan.ORIGINS.get(name, (0.0, 0.0)) if name == "trunks" else floorplan.ORIGINS[name]
        self.ox, self.oy = origin[0], origin[1]
        self.rot = (origin[2] if len(origin) > 2 else 0) % 360
        self.base = getattr(self.mod, "BASE", (0.0, 0.0))
        self.title = getattr(self.mod, "TITLE", name)
        self.color = getattr(self.mod, "COLOR", "#888888")
        self.place_table = self.mod.PLACE
        self.routes = list(self.mod.ROUTES)
        self.defer = set(getattr(self.mod, "DEFER", ()))

    # ---- 座標

    def turn(self, dx, dy):
        return {0: (dx, dy), 90: (-dy, dx), 180: (-dx, -dy), 270: (dy, -dx)}[self.rot]

    def xy(self, x, y):
        dx, dy = self.turn(x - self.base[0], y - self.base[1])
        return (round(self.ox + dx, 4), round(self.oy + dy, 4))

    def point(self, board, p):
        if isinstance(p, str):
            ref, num = p.split(".", 1)
            return board.pad(ref, num)
        if p[0] == "abs":
            return (round(p[1], 4), round(p[2], 4))
        if isinstance(p[0], str):
            ref, num = p[0].split(".", 1)
            x, y = board.pad(ref, num)
            dx, dy = self.turn(p[1], p[2])
            return (round(x + dx, 4), round(y + dy, 4))
        return self.xy(p[0], p[1])

    def rect(self, r):
        (ax, ay), (bx, by) = self.xy(r[0], r[1]), self.xy(r[2], r[3])
        return (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))

    # ---- 配置

    def refs(self):
        return {name.split(".")[0] for name in self.place_table}

    def place(self, board):
        for name, row in self.place_table.items():
            if row[0] == "abs":
                x, y, rot = row[1], row[2], row[3]
            else:
                (x, y), rot = self.xy(row[0], row[1]), (row[2] + self.rot) % 360
            if "." in name:
                board.place_pad(name, x, y, rot)
            else:
                board.place(name, x, y, rot)

    # ---- 配線

    def apply_routes(self, board, c, stop_on_error=False):
        """ROUTES を順に置く。失敗した行を [(行番号, 行, 理由)] で返す。"""
        failed = []
        normal = c.r.clearance
        for i, row in enumerate(self.routes):
            try:
                self._apply(board, c, row, normal)
            except (route.RouteError, KeyError) as e:
                failed.append((i, row, str(e)))
                if stop_on_error:
                    break
        c.r.clearance = normal
        return failed

    def _apply(self, board, c, row, normal):
        kind = row[0]
        P = lambda p: self.point(board, p)
        if kind == "path":
            net, pts = row[1], row[2]
            width = row[3] if len(row) > 3 else SIG
            layer = row[4] if len(row) > 4 else "F"
            c.T(net, [P(p) for p in pts], width, layer, keep=bool(row[5].get("keep")) if len(row) > 5 else False)
        elif kind == "via":
            x, y = P(row[2])
            c.V(row[1], x, y, routes.BIG if len(row) > 3 and row[3] == "big" else routes.VIA)
        elif kind == "tap":
            pad, (dx, dy) = row[1], row[2]
            width = row[3] if len(row) > 3 else 0.3
            size = routes.BIG if len(row) > 4 and row[4] == "big" else routes.VIA
            ref, num = pad.split(".", 1)
            net = board.pad_net[(ref, num)].lstrip("/")
            x, y = board.pad(ref, num)
            dx, dy = self.turn(dx, dy)
            end = (round(x + dx, 4), round(y + dy, 4))
            # パッドからビアへ: 縦横か 45° にそろわないときは、まっすぐ出てから斜めに入る
            d = min(abs(dx), abs(dy))
            mid = (round(end[0] - math.copysign(d, dx), 4), round(end[1] - math.copysign(d, dy), 4))
            c.T(net, [(x, y), mid, end], width)
            c.V(net, end[0], end[1], size)
        elif kind == "link":
            net, a, b = row[1], row[2], row[3]
            width = row[4] if len(row) > 4 else SIG
            layer = row[5] if len(row) > 5 else "F"
            c.L(net, P(a), P(b), width, layer, **(row[6] if len(row) > 6 else {}))
        elif kind == "auto":
            net, a, b = row[1], row[2], row[3]
            width = row[4] if len(row) > 4 else SIG
            c.A(net, P(a), P(b), width, **(row[5] if len(row) > 5 else {}))
        elif kind == "zone":
            net, layer, pts, name = row[1], row[2], row[3], row[4]
            c.zone(net, layer, [P(p) for p in pts], name, row[5] if len(row) > 5 else 0, solid=row[6] if len(row) > 6 else False)
        elif kind == "clearance":
            c.r.clearance = normal if row[1] is None else row[1]
        elif kind == "keepout":
            c.r.keepout(self.rect(row[1]), row[2] if len(row) > 2 else "FB")
        elif kind == "clear":
            (x, y), radius = P(row[1]), row[2]
            c.r.keepout((x - radius, y - radius, x + radius, y + radius), "FB")
            c.clears.append((x, y, radius, None))
        else:
            raise KeyError(f"行の種類 {kind} が分からない")
