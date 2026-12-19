#!/usr/bin/env python3
"""発注ファイル (JLCPCB 向け) を out/fab/ に作る。build_pcb.py のあとに動かす。GitHub Actions (.github/workflows/main-pcb.yml) も同じものを出す。

    python3 tools/fab.py

  drive_controller-gerbers.zip  ガーバー (2 層の銅箔・ペースト・シルク・レジスト・外形) とドリル (Excellon) と穴の図
  drive_controller-bom.csv      BOM (Comment, Designator, Footprint, LCSC PN)。JLC が付ける部品だけ
  drive_controller-cpl.csv      実装位置 (Designator, Mid X, Mid Y, Layer, Rotation)。BOM と同じ部品だけ

JLC が付ける部品 = 面実装だけの実装位置に出て、BOM にも載る部品 (docs/spec.md §2「実装の分担」)。挿入部品・ADC モジュール・
基準マークは入らない。設定は JLCPCB の KiCad 8 の案内に合わせた (Protel の拡張子、シルクからレジストの抜きを引く、ゾーンを確かめる。
ドリルは絶対座標・mm・小数・長穴は alternate)。回路図に LCSC の番号 (フィールド LCSC) がまだ無い部品は、その列が空になる。
JLC の回転の補正は発注のときに確かめる (docs/spec.md §10)。
"""
import csv
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "drive_controller"
PCB = ROOT / "kicad" / f"{NAME}.kicad_pcb"
SCH = ROOT / "kicad" / f"{NAME}.kicad_sch"
OUT = ROOT / "out" / "fab"
LAYERS = "F.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"


def cli(*args):
    subprocess.run(["kicad-cli", *args], check=True, capture_output=True, text=True)


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    gerbers = OUT / "gerbers"
    gerbers.mkdir(parents=True)
    cli("pcb", "export", "gerbers", "-o", str(gerbers), "--layers", LAYERS, "--subtract-soldermask", "--check-zones", str(PCB))
    cli("pcb", "export", "drill", "-o", str(gerbers), "--format", "excellon", "--drill-origin", "absolute", "--excellon-units", "mm",
        "--excellon-zeros-format", "decimal", "--excellon-oval-format", "alternate", "--generate-map", "--map-format", "gerberx2", str(PCB))
    archive = OUT / f"{NAME}-gerbers.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(gerbers.iterdir()):
            z.write(path, path.name)

    with tempfile.TemporaryDirectory() as tmp:
        pos_csv, bom_csv = Path(tmp) / "pos.csv", Path(tmp) / "bom.csv"
        cli("pcb", "export", "pos", "-o", str(pos_csv), "--format", "csv", "--units", "mm", "--smd-only", "--side", "both", str(PCB))
        cli("sch", "export", "bom", "-o", str(bom_csv), "--fields", "Reference,Value,Footprint,LCSC",
            "--labels", "Reference,Value,Footprint,LCSC", "--exclude-dnp", str(SCH))
        pos = {row["Ref"]: row for row in read_csv(pos_csv)}
        bom = {row["Reference"]: row for row in read_csv(bom_csv)}

    placed = sorted(set(pos) & set(bom), key=ref_key)
    groups = {}
    for ref in placed:
        row = bom[ref]
        key = (row["Value"], row["Footprint"].split(":")[-1], row["LCSC"])
        groups.setdefault(key, []).append(ref)
    write_csv(OUT / f"{NAME}-bom.csv", ["Comment", "Designator", "Footprint", "LCSC PN"],
              [[value, ",".join(refs), footprint, lcsc] for (value, footprint, lcsc), refs in sorted(groups.items(), key=lambda g: ref_key(g[1][0]))])
    write_csv(OUT / f"{NAME}-cpl.csv", ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"],
              [[ref, pos[ref]["PosX"], pos[ref]["PosY"], pos[ref]["Side"].capitalize(), pos[ref]["Rot"]] for ref in placed])

    missing = [ref for ref in placed if not bom[ref]["LCSC"]]
    print(f"{archive.relative_to(ROOT)}: {len(list(gerbers.iterdir()))} 個のファイル")
    print(f"JLC が付ける部品 {len(placed)} 個 ({len(groups)} 種類)。LCSC の番号が無い部品 {len(missing)} 個")
    print("実装位置だけにある (BOM に無い):", " ".join(sorted(set(pos) - set(bom), key=ref_key)) or "なし")
    print("BOM だけにある (自分で付ける):", " ".join(sorted(set(bom) - set(pos), key=ref_key)) or "なし")
    return 0


def ref_key(ref):
    """C2 < C10 の順に並べる。"""
    head = ref.rstrip("0123456789")
    return head, int(ref[len(head):] or 0)


if __name__ == "__main__":
    sys.exit(main())
