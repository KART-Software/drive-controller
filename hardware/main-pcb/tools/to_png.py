#!/usr/bin/env python3
"""図 (SVG / PDF) を PNG にする。AI (Claude など) が図を見るときだけ使う。回路図・基板の生成と確認には関係しない。

    python3 tools/to_png.py out/pcb/board.svg                 # → out/pcb/board.png
    python3 tools/to_png.py out/sch/drive_controller.pdf      # → out/sch/drive_controller-1.png, -2.png, ... (ページごと)

SVG はヘッドレスの Google Chrome で撮り、PDF は pdftoppm (poppler-utils) で変換する。
変換の道具は何でもよいので、手元に無ければ別のもの (rsvg-convert、Inkscape など) に替えてよい。
"""
import re
import subprocess
import sys
from pathlib import Path


def svg(path):
    head = path.read_text()[:500]
    w, h = (int(float(re.search(rf'\s{k}="([\d.]+)"', head).group(1))) for k in ("width", "height"))
    png = path.with_suffix(".png")
    subprocess.run(["google-chrome", "--headless=new", "--no-sandbox", "--hide-scrollbars",
                    f"--window-size={w},{h}", f"--screenshot={png}", f"file://{path.resolve()}"],
                   capture_output=True, text=True, check=True)
    return [png]


def pdf(path):
    for old in path.parent.glob(f"{path.stem}-*.png"):
        old.unlink()
    subprocess.run(["pdftoppm", "-png", "-r", "110", str(path), str(path.with_suffix(""))],
                   capture_output=True, text=True, check=True)
    return sorted(path.parent.glob(f"{path.stem}-*.png"))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    convert = {".svg": svg, ".pdf": pdf}
    for arg in sys.argv[1:]:
        path = Path(arg)
        if path.suffix.lower() not in convert:
            print(f"SVG か PDF を渡す: {path}")
            return 2
        for png in convert[path.suffix.lower()](path):
            print(png)
    return 0


if __name__ == "__main__":
    sys.exit(main())
