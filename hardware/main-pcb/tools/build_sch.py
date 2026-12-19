#!/usr/bin/env python3
"""回路図 (kicad/drive_controller.kicad_sch) を作り、ERC と照合をかける。

    python3 tools/gen_lib.py            # 先に記号ライブラリを作る
    python3 tools/build_sch.py          # 作って確かめる (終了コード 0 なら全部通っている)
    python3 tools/build_sch.py --pdf    # さらに out/sch/ に PDF

仕様は docs/spec.md、部品の出どころは docs/parts.md。つながりはラベルで表す (同じ名前のラベル = 同じネット)。

照合:
  1. 線・ラベルから求めたつながりが、ここに書いた意図と一致する (sch.py が書き出す前に調べる)
  2. ERC
  3. KiCad のネットリストが、ここに書いた意図と全ピンで一致する
  4. 別に書いた接続表 (tools/expected_netlist.py。データシートのピン表からネットごとに書いたもの) と一致する
"""
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from sch import G, Project  # noqa: E402

NAME = "drive_controller"
OUT = ROOT / "kicad"
R0603 = "Resistor_SMD:R_0603_1608Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"
LED0603 = "LED_SMD:LED_0603_1608Metric"
N = None
COLS = (20, 175, 330, 485)          # 列の左端 (格子単位)
PASSIVES = []                        # (種類, 値, ネット 1, ネット 2)。接続表との照合に使う


def project():
    pro = Project(OUT, NAME, "KART Drive Controller (KiCad)")
    s = pro.top
    s.paper = "A1"
    s.side_gnd = True
    s.text("KART Drive Controller。仕様は docs/spec.md。同じ名前のラベルがつながる", G(20, 14), 3.0)
    count = Counter()

    class Strip:
        """受動部品を縦に並べる列。"""

        def __init__(self, col, y):
            self.x, self.y = COLS[col] + 108, y

        def _next(self):
            at = G(self.x, self.y)
            self.y += 6
            return at

        def _two(self, lib, prefix, value, fp, n1, n2, kind=None):
            count[prefix] += 1
            PASSIVES.append((kind or prefix, value, n1, n2))
            return s.two(lib, f"{prefix}{count[prefix]}", value, fp, self._next(), "r", n1, n2)

        def R(self, value, n1, n2):
            return self._two("Device:R", "R", value, R0603, n1, n2)

        def C(self, value, n1, n2, fp=C0603):
            return self._two("Device:C", "C", value, fp, n1, n2)

        def gap(self):
            self.y += 4

    def head(col, y, string):
        s.text(string, G(COLS[col], y), 2.5)

    def at(col, dx, y):
        return G(COLS[col] + dx, y)

    # ================================================================ 列 1: コネクタ、電源、USB
    head(0, 24, "コネクタ (JST XA / VH)")
    # J1 = アナログ (16 ピン)、J2 = モーター出力・Shutdown・デジタル・+12 V (22 ピン)。並びは配置で決めた (spec §5.13)
    s.part("Connector_Generic:Conn_02x08_Odd_Even", "J1", "B16B-XADSS-N", "dc:JST_XA_B16B-XADSS-N", at(0, 50, 46), {
        1: "Clutch Pos", 2: "Stroke(RL) SIG", 3: "Stroke(RR) SIG", 4: "GND", 5: "TPS2", 6: "GND",
        7: "APP Target1", 8: "GPS", 9: "BPS", 10: "GND", 11: "APPS1", 12: "APPS1 Out", 13: "APPS2", 14: "APPS2 Out",
        15: "TPS1", 16: "TPS Out"})
    s.part("Connector_Generic:Conn_02x11_Odd_Even", "J2", "B22B-XADSS-N", "dc:JST_XA_B22B-XADSS-N", at(0, 50, 80), {
        1: "Motor B", 2: "Motor B", 3: "Motor A", 4: "Motor A", 5: "Shutdown In", 6: "Shutdown Out", 7: "REF SIG", 8: "GND",
        9: "CAN L", 10: "CAN H", 11: "Starter SIG Out", 12: "BL SIG Out", 13: "UP SIG Out", 14: "DOWN SIG Out",
        15: "WSS(FL) SIG", 16: "WSS(FR) SIG", 17: "WSS(RL) SIG", 18: "WSS(RR) SIG", 19: "RPM(I) SIG", 20: "ETC Shutdown SIG",
        21: "+12V_IN", 22: "GND"})
    s.part("Connector_Generic:Conn_01x02", "J3", "B2P-VH", "Connector_JST:JST_VH_B2P-VH_1x02_P3.96mm_Vertical", at(0, 50, 108),
           {1: "Motor 0V", 2: "Motor 12V In"})
    s.part("Connector_Generic:Conn_02x04_Odd_Even", "J4", "B08B-XADSS-N", "dc:JST_XA_B08B-XADSS-N", at(0, 50, 130),
           {1: "AUX1", 2: "+5V_AUX", 3: "AUX2", 4: "GND", 5: "AUX3", 6: "AUX4", 7: "AUX5", 8: "GND"})
    p = Strip(0, 30)
    p.R("47k", "BPS", "+5V")                      # 断線を検出できるように範囲外へ引く (spec §5.16)。APPS・TPS の 4 本は最後

    head(0, 156, "電源: +12 V → ヒューズ → TVS → 降圧 (5 V) → 理想ダイオード → +5V")
    s.two("Device:Fuse", "F1", "0451003.MRL + 01550900M", "Fuse:Fuseholder_Littelfuse_Nano2_154x", at(0, 30, 166), "r", "+12V_IN", "+12V")
    s.two("Device:D_Zener", "D1", "SMBJ16A-TR", "Diode_SMD:D_SMB", at(0, 30, 176), "r", "+12V", "GND")
    s.part("dc:AP63205", "U1", "AP63205WU-7", "Package_TO_SOT_SMD:TSOT-23-6", at(0, 50, 194),
           {1: "+5V_BUCK", 2: "+12V", 3: "+12V", 4: "GND", 5: "BUCK_SW", 6: "BUCK_BST"})
    s.two("Device:L", "L1", "4.7uH FTC404030S4R7MGCA", "Inductor_SMD:L_Changjiang_FTC404030S", at(0, 30, 210), "r", "BUCK_SW", "+5V_BUCK")
    s.part("dc:LM66100", "U2", "LM66100DCKR", "Package_TO_SOT_SMD:SOT-363_SC-70-6", at(0, 50, 228),
           {1: "+5V_BUCK", 2: "GND", 3: "+5V", 4: "GND", 5: N, 6: "+5V"})
    p = Strip(0, 166)
    p.C("10uF 50V", "+12V", "GND", C1206)
    p.C("100nF 50V", "+12V", "GND")
    p.C("100nF", "BUCK_BST", "BUCK_SW")
    p.C("22uF 25V", "+5V_BUCK", "GND", C1206)
    p.C("22uF 25V", "+5V_BUCK", "GND", C1206)
    p.C("22uF 25V", "+5V", "GND", C1206)
    p.C("1uF", "+5V", "GND")
    p.gap()
    p.R("1k", "+5V", "LED_5V")
    s.two("Device:LED", "LED1", "KT-0603G (5 V)", LED0603, at(0, 30, 244), "r", "GND", "LED_5V")
    for i, net in enumerate(("+12V", "+5V", "+3V3", "GND")):
        pt = at(0, 10 + 12 * i, 258)
        s.power(net, pt)
        s.flag(pt, "d" if net != "GND" else "u")

    head(0, 272, "USB-C (基板に垂直)。D+ / D- はポゴピンで Teensy 裏面のパッドへ")
    s.part("Connector:USB_C_Receptacle_USB2.0_16P", "J5", "GT-USB-7051A", "Connector_USB:USB_C_Receptacle_G-Switch_GT-USB-7051x", at(0, 40, 296), {
        "A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "SH": "GND",
        "A4": "VBUS", "A9": "VBUS", "B4": "VBUS", "B9": "VBUS", "A5": "USB_CC1", "B5": "USB_CC2",
        "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DM", "B7": "USB_DM", "A8": N, "B8": N})
    s.part("Connector_Generic:Conn_01x01", "TP1", "YTC1P-8535-01 (D+)", "dc:PogoPin_YTC1P", at(0, 86, 292), {1: "USB_DP"})
    s.part("Connector_Generic:Conn_01x01", "TP2", "YTC1P-8535-01 (D-)", "dc:PogoPin_YTC1P", at(0, 86, 300), {1: "USB_DM"})
    p = Strip(0, 284)
    p.R("5.1k", "USB_CC1", "GND")
    p.R("5.1k", "USB_CC2", "GND")
    s.two("Device:D_Schottky", "D2", "SS14", "Diode_SMD:D_SMA", at(0, 108, 300), "r", "+5V", "VBUS")

    # ================================================================ 列 2: パルス入力、Teensy、5 V 出力、アナログ出力
    head(1, 24, "パルス入力のバッファ (5 V → 3.3 V)")
    s.part("dc:CD74HC4050", "U7", "CD74HC4050PWR", "Package_SO:TSSOP-16_4.4x5mm_P0.65mm", at(1, 50, 42), {
        1: "+3V3", 8: "GND", 13: N, 16: N,
        3: "WSS(FL) SIG", 2: "WSS(FL)_buf", 5: "WSS(FR) SIG", 4: "WSS(FR)_buf", 7: "WSS(RL) SIG", 6: "WSS(RL)_buf",
        9: "WSS(RR) SIG", 10: "WSS(RR)_buf", 11: "RPM(I) SIG", 12: "RPM(I)_buf", 14: "ETC Shutdown SIG", 15: "ETC Shutdown SIG_buf"})
    p = Strip(1, 30)
    p.C("100nF", "+3V3", "GND")
    for name in ("WSS(FL) SIG", "WSS(FR) SIG", "WSS(RL) SIG", "WSS(RR) SIG", "RPM(I) SIG"):
        p.R("4.7k", name, "+5V")                # オープンコレクタのセンサーでも動き、線が抜けても入力が浮かない (spec §5.17)
    p.R("100k", "ETC Shutdown SIG", "GND")

    head(1, 78, "Teensy 4.1 (ピンソケット)")
    s.part("dc:Teensy4.1", "U3", "Teensy4.1", "dc:Teensy41_Socket", at(1, 50, 118), {
        # SPI の割り当ては配線で決めた: IMU = LPSPI4 (10〜13)、ADC = LPSPI3 (CS 38 / MISO 39 / MOSI 26 / SCK 27)
        0: N, 1: N, 2: N, 3: N, 4: N, 5: N,
        6: N, 7: N, 8: "IMU_INT", 9: "IMU_CLKIN", 10: "IMU_CS", 11: "IMU_MOSI", 12: "IMU_MISO", 13: "IMU_SCK",
        14: "REF_COUT", 15: "RPM(I)_buf", 16: "ETC Shutdown SIG_buf", 17: "Motor FLT", 18: N, 19: N,
        20: N, 21: N, 22: "Motor PWM", 23: N, 24: "WSS(FL)_buf", 25: "WSS(FR)_buf",
        26: "ADC_MOSI", 27: "ADC_SCK", 28: "WSS(RL)_buf", 29: "Shutdown Relay", 30: "CRX", 31: "CTX", 32: "Motor Power EN", 33: "Starter_buf", 34: "BL_buf", 35: "UP SIG Out_buf",
        36: "DOWN SIG Out_buf", 37: "WSS(RR)_buf", 38: "ADC_CS", 39: "ADC_MISO", 40: "Motor DIR", 41: "Motor SLP",
        42: "+5V", 43: "GND", 44: "+3V3", 45: "GND", 46: "GND", 47: "+3V3", "VBAT": "VBAT"})
    s.two("Device:Battery_Cell", "BT1", "XDCR-2032-603 (CR2032)", "dc:BatteryHolder_XDCR-2032-603", at(1, 20, 160), "d", "VBAT", "GND")
    p = Strip(1, 90)
    p.C("10uF", "+3V3", "GND", C0805)

    head(1, 176, "5 V ロジック出力 (シフト UP / DOWN、セル、BL)")
    s.part("dc:SN74AHCT125", "U8", "SN74AHCT125PWR", "Package_SO:TSSOP-14_4.4x5mm_P0.65mm", at(1, 50, 192), {
        1: "GND", 4: "GND", 10: "GND", 13: "GND", 14: "+5V", 7: "GND",
        12: "UP SIG Out_buf", 11: "UP_5V", 9: "DOWN SIG Out_buf", 8: "DOWN_5V",
        2: "Starter_buf", 3: "STARTER_5V", 5: "BL_buf", 6: "BL_5V"})
    p = Strip(1, 180)
    p.C("100nF", "+5V", "GND")
    for a, b in (("UP SIG Out_buf", "UP_5V"), ("DOWN SIG Out_buf", "DOWN_5V"), ("Starter_buf", "STARTER_5V"), ("BL_buf", "BL_5V")):
        p.R("10k", a, "GND")                      # Teensy の起動中 (ピンが浮く間) に出力を出さない
    for a, b in (("UP_5V", "UP SIG Out"), ("DOWN_5V", "DOWN SIG Out"), ("STARTER_5V", "Starter SIG Out"), ("BL_5V", "BL SIG Out")):
        p.R("100", a, b)

    head(1, 240, "アナログのバッファ (APPS1 / APPS2 / TPS の写しとモーター電流)")
    s.part("dc:TLV9004", "U9", "TLV9004IPWR", "Package_SO:TSSOP-14_4.4x5mm_P0.65mm", at(1, 50, 258), {
        4: "+5V", 11: "GND",
        # 回路の割り当ては配線で決めた (1 = APPS2、2 = TPS1、3 = APPS1、4 = モーター電流)
        3: "APPS2_IN", 2: "APPS2_buf", 1: "APPS2_buf", 5: "TPS1_IN", 6: "TPS_buf", 7: "TPS_buf",
        10: "APPS1_IN", 9: "APPS1_buf", 8: "APPS1_buf", 12: "Motor CS", 13: "Motor CS_buf", 14: "Motor CS_buf"})
    p = Strip(1, 246)
    p.C("100nF", "+5V", "GND")
    p.R("100", "APPS1_buf", "APPS1 Out")
    p.R("100", "APPS2_buf", "APPS2 Out")
    p.R("100", "TPS_buf", "TPS Out")

    # ================================================================ 列 3: VR、IMU、モーター、Shutdown
    head(2, 24, "VR センサ (エンジン回転) インターフェース")
    s.part("dc:MAX9924", "U14", "MAX9924UAUB+T", "Package_SO:MSOP-10_3x3mm_P0.5mm", at(2, 50, 46),
           {1: "VR_INP", 2: "VR_INN", 3: N, 4: "VR_BIAS", 5: "GND", 6: "+5V", 7: "REF_COUT", 8: N, 9: "+5V", 10: "+5V"})
    p = Strip(2, 30)
    p.R("10k", "REF SIG", "VR_INP")
    p.R("10k", "GND", "VR_INN")
    p.C("1nF", "VR_INN", "VR_INP")
    p.R("1k", "+5V", "VR_BIAS")
    p.R("1k", "VR_BIAS", "GND")
    p.C("10uF", "VR_BIAS", "GND", C0805)
    p.C("100nF", "VR_BIAS", "GND")
    p.R("10k", "REF_COUT", "+3V3")
    p.C("10nF", "+5V", "GND")
    p.C("100nF", "+5V", "GND")
    p.C("1uF", "+5V", "GND")

    head(2, 104, "IMU")
    # 2, 3, 10, 11 は「未接続か GND」(Table 9)。2, 3 は GND、10, 11 は未接続にした。7 は GND 指定
    s.part("dc:ICM-42688-P", "U12", "ICM-42688-P", "Package_LGA:LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y", at(2, 50, 130), {
        1: "IMU_MISO", 2: "GND", 3: "GND", 4: "IMU_INT", 5: "+3V3", 6: "GND", 7: "GND", 8: "+3V3",
        9: "IMU_CLKIN", 10: N, 11: N, 12: "IMU_CS", 13: "IMU_SCK", 14: "IMU_MOSI"})
    p = Strip(2, 112)
    p.C("100nF", "+3V3", "GND")
    p.C("2.2uF", "+3V3", "GND")
    p.C("10nF", "+3V3", "GND")

    head(2, 160, "モーター電源のハイサイドスイッチ (spec §5.7)")
    s.two("Device:Fuse", "F2", "5x20 mm (PTF-77)", "dc:Fuseholder_XFCN_PTF-77", at(2, 30, 170), "r", "Motor 12V In", "VM_FUSED")
    s.two("Device:D_Zener", "D3", "SMDJ16A", "Diode_SMD:D_SMC", at(2, 30, 180), "r", "VM_FUSED", "Motor 0V")
    s.part("dc:BTS7008-1EPP", "U4", "BTS7008-1EPP", "Package_SO:Infineon_PG-TSDSO-14-22", at(2, 50, 200), {
        15: "VM_FUSED", 1: "HSS_GND", 2: "HSS_IN", 3: "HSS_DEN", 4: N, 5: N, 6: N, 7: N, 11: N,
        8: "VM_SW", 9: "VM_SW", 10: "VM_SW", 12: "VM_SW", 13: "VM_SW", 14: "VM_SW"})
    p = Strip(2, 168)
    p.R("47", "HSS_GND", "GND")
    p.R("4.7k", "Motor Power EN", "HSS_IN")
    p.R("4.7k", "HSS_DEN", "GND")
    p.C("100nF 50V", "VM_FUSED", "GND")
    p.C("47nF 50V", "VM_FUSED", "HSS_GND")
    p.C("10nF 50V", "VM_SW", "GND")
    p.R("4.7k", "VM_SW", "LED_VM")
    s.two("Device:LED", "LED2", "KT-0603R (モーター電源)", LED0603, at(2, 30, 222), "r", "GND", "LED_VM")

    head(2, 232, "モータードライバ (Pololu G2 18v17)")
    s.part("dc:G2_MotorDriver_18v17", "U5", "G2 18v17", "dc:G2_MotorDriver_18v17", at(2, 50, 252), {
        1: "GND", 2: "GND", 3: N, 4: "Motor DIR", 5: "Motor PWM", 6: "Motor SLP", 7: "Motor FLT", 8: "Motor CS", 9: N, 10: N,
        11: "Motor 0V", 12: "Motor B", 13: "Motor A", 14: "VM_SW"})
    p = Strip(2, 240)
    p.R("10k", "Motor FLT", "+3V3")

    head(2, 276, "Shutdown のフォトリレー")
    s.part("dc:AQY212GS", "K1", "AQY212GSX", "dc:Panasonic_SOP-4_AQY212GS", at(2, 50, 290),
           {1: "SDR_A", 2: "SDR_K", 3: "Shutdown In", 4: "Shutdown Out"})
    p = Strip(2, 284)
    p.R("470", "+5V", "SDR_A")                    # LED に約 8 mA。Teensy のピンでは直接引かず、Q1 で GND 側を切る (spec §5.17)
    p.R("10k", "Shutdown Relay", "GND")
    s.part("Transistor_FET:AO3400A", "Q1", "AO3400A", "Package_TO_SOT_SMD:SOT-23", at(2, 20, 306), {1: "Shutdown Relay", 2: "GND", 3: "SDR_K"})

    # ================================================================ 列 4: ADC、CAN、予備の 5 V、取り付け穴
    head(3, 24, "ADC (自作 ADS8688A モジュール 2 枚、デイジーチェーン。U10 → U11 → MISO)")
    digital = {"D1": "+5V", "D2": "+5V", "D3": "GND", "D4": "GND", "D5": "GND", "D7": "ADC_MOSI_R", "D8": "ADC_RST",
               "D9": "ADC_SCK_R", "D10": "ADC_CS_R", "D12": N, "D13": "GND", "D14": "GND", "D15": "+3V3", "D16": "+3V3", "G": "GND"}
    sense = {f"A{n}": "GND" for n in (2, 4, 6, 7, 10, 11, 13, 15)}     # AIN_xGND
    s.part("dc:ADS8688A_Module", "U10", "ADS8688A Module", "dc:ADS8688A_Module", at(3, 50, 50), {
        **digital, **sense, "D6": "GND", "D11": "ADC_DAISY",
        "A1": "TPS2", "A3": "APP Target1", "A5": "GPS", "A8": "BPS", "A9": "APPS1", "A12": "APPS2", "A14": "TPS1", "A16": "Motor CS_buf"})
    s.part("dc:ADS8688A_Module", "U11", "ADS8688A Module", "dc:ADS8688A_Module", at(3, 50, 100), {
        **digital, **sense, "D6": "ADC_DAISY", "D11": "ADC_MISO",
        "A1": "AUX1", "A3": "AUX2", "A5": "AUX3", "A8": "AUX4", "A9": "AUX5", "A12": "Clutch Pos", "A14": "Stroke(RL) SIG", "A16": "Stroke(RR) SIG"})
    p = Strip(3, 30)
    p.R("33", "ADC_SCK", "ADC_SCK_R")
    p.R("33", "ADC_MOSI", "ADC_MOSI_R")
    p.R("33", "ADC_CS", "ADC_CS_R")
    p.R("10k", "ADC_RST", "+3V3")
    p.C("10uF", "+5V", "GND", C0805)
    p.C("10uF", "+5V", "GND", C0805)

    head(3, 136, "CAN (終端はジャンパ JP1。既定は切断)")
    s.part("dc:TJA1044GT3", "U13", "TJA1044GT/3", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", at(3, 50, 150),
           {1: "CTX", 2: "GND", 3: "+5V", 4: "CRX", 5: "+3V3", 6: "CAN L", 7: "CAN H", 8: "GND"})
    s.part("dc:NUP2105L", "D4", "TPNUP2105LT1G", "Package_TO_SOT_SMD:SOT-23", at(3, 50, 168), {1: "CAN L", 2: "CAN H", 3: "GND"})
    s.part("Connector_Generic:Conn_01x02", "JP1", "CAN 終端", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", at(3, 50, 180),
           {1: "CAN H", 2: "CAN_TERM"})
    p = Strip(3, 144)
    p.C("100nF", "+5V", "GND")
    p.C("100nF", "+3V3", "GND")
    p.R("120", "CAN_TERM", "CAN L")

    head(3, 196, "予備コネクタ (J4) の +5 V。電流制限 約 130 mA")
    s.part("dc:TPS2553", "U15", "TPS2553DBVR", "Package_TO_SOT_SMD:SOT-23-6", at(3, 50, 208),
           {1: "+5V", 2: "GND", 3: "+5V", 4: N, 5: "AUX_ILIM", 6: "+5V_AUX"})
    p = Strip(3, 202)
    p.R("210k", "AUX_ILIM", "GND")
    p.C("100nF", "+5V", "GND")
    p.C("1uF", "+5V_AUX", "GND")

    head(3, 232, "取り付け穴 (4 つとも GND につながない)、実装用の基準マークと位置決め穴")
    for i in range(4):
        s.part("Mechanical:MountingHole", f"MH{i + 1}", "5.1mm", "dc:MountingHole_5.1mm", at(3, 10 + 12 * i, 244), {})
    for i in range(3):          # 実装機の位置合わせ用の基準マーク (部品面)
        s.part("Mechanical:Fiducial", f"FID{i + 1}", "Fiducial", "Fiducial:Fiducial_1mm_Mask2mm", at(3, 70 + 12 * i, 244), {})
    for i in range(3):          # JLC の実装で基板を固定する位置決め穴
        s.part("Mechanical:MountingHole", f"TH{i + 1}", "1.152mm", "MountingHole:ToolingHole_1.152mm", at(3, 115 + 14 * i, 244), {})

    # ================================================================ APPS・TPS の断線の検出 (spec §5.16)。図では J1 の右、R1 の下。
    # ほかの抵抗の番号 (R1〜R39) が動かないように最後に作る
    p = Strip(0, 36)
    for name, to in (("APPS1", "GND"), ("APPS2", "+5V"), ("TPS1", "+5V"), ("TPS2", "GND")):
        p.R("47k", name, to)
    # ================================================================ 2026-12-18 のレビューで足したもの (spec §5.17)。番号がずれないように最後に作る
    for name in ("APPS1", "APPS2", "TPS1"):       # この基板だけ電源が落ちたとき、センサーから U9 へ流れ込む電流を抑える
        p.R("10k", name, f"{name}_IN")
    p = Strip(2, 218)
    p._two("Device:C_Polarized", "C", "220uF 35V", "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm", "VM_FUSED", "Motor 0V")    # G2 の電源。U4 の手前
    return pro


def write_support():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "sym-lib-table").write_text(
        '(sym_lib_table\n\t(version 7)\n'
        '\t(lib (name "dc")(type "KiCad")(uri "${KIPRJMOD}/../lib/dc.kicad_sym")(options "")(descr "Drive Controller symbols"))\n)\n')
    (OUT / "fp-lib-table").write_text(
        '(fp_lib_table\n\t(version 7)\n'
        '\t(lib (name "dc")(type "KiCad")(uri "${KIPRJMOD}/../lib/dc.pretty")(options "")(descr "Drive Controller footprints"))\n)\n')
    pro = OUT / f"{NAME}.kicad_pro"
    if not pro.exists():
        pro.write_text(json.dumps({"meta": {"filename": pro.name, "version": 3}}, indent=2) + "\n")


def erc():
    report = ROOT / "out" / "erc.rpt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.unlink(missing_ok=True)      # 前回の結果を読まないように
    subprocess.run(["kicad-cli", "sch", "erc", str(OUT / f"{NAME}.kicad_sch"), "-o", str(report), "--severity-all"],
                   capture_output=True, text=True)
    text = report.read_text()
    lines = [l for l in text.splitlines() if l.startswith("[") or l.strip().startswith("@")]
    count = sum(int(n) for n in re.findall(r"ERC messages: (\d+)", text))
    return count, lines


def short(net):
    return net.rsplit("/", 1)[-1] if net.startswith("/") else net


def check_intent(pro, pad_net):
    problems = []
    intent = pro.top.nets()
    for key, net in sorted(intent.items(), key=str):
        got = pad_net.get(key)
        if net is None:
            if got and not got.startswith("unconnected-"):
                problems.append(f"{key}: 未接続のはずが {got}")
        elif got is None or short(got) != net:
            problems.append(f"{key}: 意図 {net}、ネットリスト {got}")
    for key in pad_net:
        if key not in intent:
            problems.append(f"{key}: 意図に無いピン")
    return problems


def is_passive(ref):
    return re.fullmatch(r"[RC]\d+", ref) is not None


def check_expected(pad_net):
    """IC・コネクタはピンごとに、抵抗とコンデンサは (種類, 値, 両端のネット) の組の集まりとして突き合わせる。"""
    import expected_netlist as exp
    problems = []
    seen = set()
    for net, pins in exp.NETS.items():
        for pin in pins:
            ref, num = pin.split(".", 1)
            if (ref, num) in seen:
                problems.append(f"{pin}: 接続表に 2 回出てくる")
            seen.add((ref, num))
            got = pad_net.get((ref, num))
            if got is None or short(got) != net:
                problems.append(f"{pin}: 接続表 {net}、ネットリスト {got}")
    for pin in exp.NC:
        ref, num = pin.split(".", 1)
        seen.add((ref, num))
        got = pad_net.get((ref, num))
        if got and not got.startswith("unconnected-"):
            problems.append(f"{pin}: 接続表では未接続、ネットリスト {got}")
    for key, net in pad_net.items():
        if key not in seen and not is_passive(key[0]):
            problems.append(f"{key[0]}.{key[1]}: 接続表に無い (ネットリスト {net})")
    have = Counter((kind, value.split()[0], frozenset((a, b))) for kind, value, a, b in PASSIVES)
    want = Counter((kind, value, frozenset((a, b))) for kind, value, a, b in exp.PASSIVES)
    for item in (want - have):
        problems.append(f"受動部品: 接続表にあって回路図に無い {item[0]} {item[1]} {sorted(item[2])} ×{(want - have)[item]}")
    for item in (have - want):
        problems.append(f"受動部品: 回路図にあって接続表に無い {item[0]} {item[1]} {sorted(item[2])} ×{(have - want)[item]}")
    return problems


def pdf():
    out = ROOT / "out" / "sch"
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{NAME}.pdf"
    subprocess.run(["kicad-cli", "sch", "export", "pdf", str(OUT / f"{NAME}.kicad_sch"), "-o", str(target)], capture_output=True, text=True)
    return target


def main():
    import sch_netlist
    write_support()
    pro = project()
    pro.write()
    count, lines = erc()
    print(f"ERC: {count} 件")
    for l in lines[:60]:
        print("   ", l)
    comps, pad_net = sch_netlist.read(OUT / f"{NAME}.kicad_sch")
    print(f"部品 {len(comps)} 個、ピン {len(pad_net)} 本")
    p2 = check_intent(pro, pad_net)
    print(f"照合 (意図とネットリスト): {len(p2)} 件")
    for l in p2[:30]:
        print("   ", l)
    p3 = check_expected(pad_net)
    print(f"照合 (データシートから書いた接続表): {len(p3)} 件")
    for l in p3[:60]:
        print("   ", l)
    if "--pdf" in sys.argv:
        print(pdf())
    return 1 if count or p2 or p3 else 0


if __name__ == "__main__":
    sys.exit(main())
