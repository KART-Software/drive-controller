"""この基板専用の記号の定義 (gen_lib.py が lib/dc.kicad_sym にする)。

ピン番号と名前はデータシートの表から (出どころは docs/parts.md)。
"""
P = "passive"


def pins(*items):
    return [None if i is None else (str(i[0]), i[1], P) for i in items]


def _ads_side(prefix, names):
    return pins(*[(f"{prefix}{i + 1}", n) for i, n in enumerate(names)])


SYMBOLS = [
    {"name": "Teensy4.1", "ref": "U", "footprint": "dc:Teensy41_Socket", "description": "Teensy 4.1 (ピンソケット実装)。42 VIN / 43, 45, 46 GND / 44, 47 3.3V",
     "left": pins((0, "0_CS1"), (1, "1_MISO1"), (2, "2"), (3, "3"), (4, "4"), (5, "5"), (6, "6"), (7, "7"), (8, "8"), (9, "9"),
                  (10, "10_CS"), (11, "11_MOSI"), (12, "12_MISO"), None,
                  (24, "24"), (25, "25"), (26, "26_MOSI1"), (27, "27_SCK1"), (28, "28"), (29, "29"), (30, "30_CRX3"), (31, "31_CTX3"),
                  (32, "32"), None, (42, "VIN"), (44, "3.3V"), (47, "3.3V"), ("VBAT", "VBAT")),
     "right": pins((23, "23"), (22, "22"), (21, "21"), (20, "20"), (19, "19"), (18, "18"), (17, "17"), (16, "16"), (15, "15"),
                   (14, "14"), (13, "13_SCK"), None, None, None,
                   (41, "41"), (40, "40"), (39, "39"), (38, "38"), (37, "37"), (36, "36"), (35, "35"), (34, "34"), (33, "33"), None,
                   (43, "GND"), (45, "GND"), (46, "GND"))},
    {"name": "G2_MotorDriver_18v17", "ref": "U", "footprint": "dc:G2_MotorDriver_18v17", "description": "Pololu G2 High-Power Motor Driver 18v17 (#2991)",
     "left": pins((1, "GND"), (4, "DIR"), (5, "PWM"), (6, "~{SLP}"), (7, "~{FLT}"), (8, "CS"), (9, "3V3(OUT)"), (10, "VM")),
     "top": pins((2, "GND"), (3, "VREF")),
     "right": pins((11, "GND"), None, (12, "OUTB"), None, (13, "OUTA"), None, (14, "VIN"))},
    {"name": "ADS8688A_Module", "ref": "U", "footprint": "dc:ADS8688A_Module",
     "description": "自作 ADS8688A モジュール (https://github.com/ORyomei/ads8688a-module v1.0)。A = アナログ辺、D = デジタル辺、G = 裏面の GND パッド",
     "left": _ads_side("A", ["AIN_6P", "AIN_6GND", "AIN_7P", "AIN_7GND", "AIN_0P", "AIN_0GND", "AIN_1GND", "AIN_1P",
                              "AIN_2P", "AIN_2GND", "AIN_3GND", "AIN_3P", "AIN_4GND", "AIN_4P", "AIN_5GND", "AIN_5P"]),
     "right": _ads_side("D", ["5V", "5V", "GND", "GND", "GND", "DAISY", "SDI", "~{RST}/PD", "SCLK", "~{CS}", "SDO", "ALARM",
                               "GND", "GND", "3V3", "3V3"]) + pins(("G", "GND_BOTTOM"))},
    {"name": "AP63205", "ref": "U", "footprint": "Package_TO_SOT_SMD:TSOT-23-6", "description": "Diodes AP63205WU-7 降圧 5 V 固定 2 A (DS41326)",
     "left": pins((3, "VIN"), (2, "EN"), (4, "GND")), "right": pins((6, "BST"), (5, "SW"), (1, "FB"))},
    {"name": "BTS7008-1EPP", "ref": "U", "footprint": "Package_SO:Infineon_PG-TSDSO-14-22", "description": "Infineon BTS7008-1EPP ハイサイドスイッチ (Rev 1.11)。15 = 裏のパッド (VS)",
     "left": pins((15, "VS"), None, (2, "IN"), (3, "DEN"), (4, "IS"), None, (1, "GND")),
     "right": pins((8, "OUT"), (9, "OUT"), (10, "OUT"), (12, "OUT"), (13, "OUT"), (14, "OUT"), None, (5, "NC"), (6, "NC"), (7, "NC"), (11, "NC"))},
    {"name": "LM66100", "ref": "U", "footprint": "Package_TO_SOT_SMD:SOT-363_SC-70-6", "description": "TI LM66100DCKR 理想ダイオード (SLVSEZ8A)",
     "left": pins((1, "VIN"), (3, "CE"), (2, "GND")), "right": pins((6, "VOUT"), (5, "ST"), (4, "N/C"))},
    {"name": "SN74AHCT125", "ref": "U", "footprint": "Package_SO:TSSOP-14_4.4x5mm_P0.65mm", "description": "TI SN74AHCT125PWR 4 回路 3 ステートバッファ (SCLS264R)",
     "left": pins((2, "1A"), (5, "2A"), (9, "3A"), (12, "4A"), None, (1, "~{1OE}"), (4, "~{2OE}"), (10, "~{3OE}"), (13, "~{4OE}")),
     "right": pins((3, "1Y"), (6, "2Y"), (8, "3Y"), (11, "4Y"), None, (14, "VCC"), None, None, (7, "GND"))},
    {"name": "CD74HC4050", "ref": "U", "footprint": "Package_SO:TSSOP-16_4.4x5mm_P0.65mm", "description": "TI CD74HC4050PWR 6 回路バッファ、入力 15 V まで (SCHS205I)",
     "left": pins((3, "1A"), (5, "2A"), (7, "3A"), (9, "4A"), (11, "5A"), (14, "6A"), (13, "NC"), (1, "VCC")),
     "right": pins((2, "1Y"), (4, "2Y"), (6, "3Y"), (10, "4Y"), (12, "5Y"), (15, "6Y"), (16, "NC"), (8, "GND"))},
    {"name": "AQY212GS", "ref": "K", "footprint": "Package_SO:SOP-4_4.4x2.6mm_P1.27mm", "description": "Panasonic AQY212GSX PhotoMOS 60 V 1 A",
     "left": pins((1, "A"), (2, "K")), "right": pins((4, "OUT"), (3, "OUT"))},
    {"name": "MAX9924", "ref": "U", "footprint": "Package_SO:MSOP-10_3x3mm_P0.5mm", "description": "MAX9924UAUB+T 可変リラクタンスセンサ インターフェース (19-4283)",
     "left": pins((1, "IN+"), (2, "IN-"), None, (4, "BIAS"), None, (6, "ZERO_EN"), (9, "INT_THRS"), None, (10, "VCC")),
     "right": pins((7, "COUT"), None, (8, "EXT"), None, None, (3, "NC"), None, None, (5, "GND"))},
    {"name": "ICM-42688-P", "ref": "U", "footprint": "Package_LGA:LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y", "description": "TDK ICM-42688-P 6 軸 IMU (DS-000347 Rev 1.2 Table 9)",
     "left": pins((12, "AP_CS"), (13, "AP_SCLK"), (14, "AP_SDI"), (1, "AP_SDO"), None, (4, "INT1"), (9, "INT2/FSYNC/CLKIN")),
     "top": pins((8, "VDD"), (5, "VDDIO")),
     "right": pins((2, "RESV"), (3, "RESV"), (7, "RESV"), (10, "RESV"), (11, "RESV"), None, (6, "GND"))},
    {"name": "TJA1044GT3", "ref": "U", "footprint": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "description": "NXP TJA1044GT/3 CAN トランシーバ (VIO 付き)",
     "left": pins((3, "VCC"), None, (7, "CANH"), (6, "CANL")), "right": pins((5, "VIO"), (8, "STB"), (1, "TXD"), (4, "RXD"), (2, "GND"))},
    {"name": "TLV9004", "ref": "U", "footprint": "Package_SO:TSSOP-14_4.4x5mm_P0.65mm", "description": "TI TLV9004IPWR 4 回路 RRIO オペアンプ (SBOS833R)",
     "left": pins((3, "IN1+"), (2, "IN1-"), (5, "IN2+"), (6, "IN2-"), (10, "IN3+"), (9, "IN3-"), (12, "IN4+"), (13, "IN4-")),
     "right": pins((1, "OUT1"), None, (7, "OUT2"), None, (8, "OUT3"), None, (14, "OUT4"), None, (4, "V+"), (11, "V-"))},
    {"name": "TPS2553", "ref": "U", "footprint": "Package_TO_SOT_SMD:SOT-23-6", "description": "TI TPS2553DBVR 電流制限スイッチ (SLVS841G)",
     "left": pins((1, "IN"), (3, "EN"), (2, "GND")), "right": pins((6, "OUT"), (4, "~{FAULT}"), (5, "ILIM"))},
    {"name": "NUP2105L", "ref": "D", "footprint": "Package_TO_SOT_SMD:SOT-23", "description": "CAN の ESD 保護 (NUP2105L 互換。1, 2 = CAN 線、3 = GND)",
     "left": pins((1, "IO1"), (2, "IO2")), "right": pins((3, "GND"))},
]
