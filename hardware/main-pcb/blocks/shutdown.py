"""Shutdown 回路の接点: フォトリレー K1 と、LED 側の抵抗 (R32 = 直列、R33 = プルダウン)。

接点 (3・4 番) は右。コネクタからの 2 本は右下から上がってきて、そのまま足へ入る。抵抗は K1 のすぐ上。基準点は K1 の中心。
"""
TITLE = "Shutdown の接点"
COLOR = "#7d3c98"

PLACE = {"K1": (0.0, 0.0, 0), "R32": (-1.6, 2.6, 180), "R33": (1.6, 2.6, 0)}

ROUTES = [
    ("path", "Shutdown Relay", ["R32.1", "R33.1"]),
    ("path", "SDR_A", ["R32.2", (-3.188, 2.6), "K1.1"]),
    ("tap", "K1.2", (0, -1.15)), ("tap", "R33.2", (1.2, 0)),
]

DEFER = {"GND", "Shutdown Relay", "Shutdown In", "Shutdown Out"}
