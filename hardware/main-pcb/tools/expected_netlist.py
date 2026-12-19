"""照合用の接続表。build_sch.py とは別に、ネットごとに「どのピンがつながるか」をデータシートのピン表から書いたもの。

ピン番号の出どころ (docs/parts.md):
  U1  AP63205      1 FB / 2 EN / 3 VIN / 4 GND / 5 SW / 6 BST
  U2  LM66100      1 VIN / 2 GND / 3 CE / 4 N/C / 5 ST / 6 VOUT
  U3  Teensy 4.1   0〜41 = ピン番号、42 VIN、43 / 45 / 46 GND、44 / 47 3.3V、VBAT
  U4  BTS7008-1EPP 1 GND / 2 IN / 3 DEN / 4 IS / 5, 6, 7, 11 未接続 / 8〜10, 12〜14 OUT / 15 (裏のパッド) VS
  U5  Pololu G2    1, 2 GND / 3 VREF / 4 DIR / 5 PWM / 6 SLP / 7 FLT / 8 CS / 9 3V3 / 10 VM / 11 GND / 12 OUTB / 13 OUTA / 14 VIN
  K1  AQY212GS     1 A / 2 K / 3, 4 出力
  Q1  AO3400A      1 G / 2 S / 3 D
  U7  CD74HC4050   1 VCC / 3→2, 5→4, 7→6, 9→10, 11→12, 14→15 / 8 GND / 13, 16 未接続
  U8  SN74AHCT125  1, 4, 10, 13 OE / 2→3, 5→6, 9→8, 12→11 / 7 GND / 14 VCC
  U9  TLV9004      1 OUT1 2 IN1- 3 IN1+ / 4 V+ / 5 IN2+ 6 IN2- 7 OUT2 / 8 OUT3 9 IN3- 10 IN3+ / 11 V- / 12 IN4+ 13 IN4- 14 OUT4
  U10, U11 ADC モジュール  D = デジタル辺 (1, 2 5V / 3〜5 GND / 6 DAISY / 7 SDI / 8 RST / 9 SCLK / 10 CS / 11 SDO / 12 ALARM / 13, 14 GND / 15, 16 3V3)
                    A = アナログ辺 (1 6P / 2 6GND / 3 7P / 4 7GND / 5 0P / 6 0GND / 7 1GND / 8 1P / 9 2P / 10 2GND / 11 3GND / 12 3P /
                    13 4GND / 14 4P / 15 5GND / 16 5P)、G = 裏面の GND
  U12 ICM-42688-P  1 SDO / 2, 3 RESV (GND) / 4 INT1 / 5 VDDIO / 6 GND / 7 RESV (GND 指定) / 8 VDD / 9 INT2・FSYNC・CLKIN / 10, 11 RESV (未接続) / 12 CS / 13 SCLK / 14 SDI
  U13 TJA1044GT/3  1 TXD / 2 GND / 3 VCC / 4 RXD / 5 VIO / 6 CANL / 7 CANH / 8 STB
  U14 MAX9924      1 IN+ / 2 IN- / 3 NC / 4 BIAS / 5 GND / 6 ZERO_EN / 7 COUT / 8 EXT / 9 INT_THRS / 10 VCC
  U15 TPS2553      1 IN / 2 GND / 3 EN / 4 FAULT / 5 ILIM / 6 OUT
  ダイオード・LED  1 K / 2 A。電池 1 + / 2 -。
"""


def _p(ref, *nums):
    return [f"{ref}.{n}" for n in nums]


ADC_SENSE = ("A2", "A4", "A6", "A7", "A10", "A11", "A13", "A15")
ADC_GND = ("D3", "D4", "D5", "D13", "D14", "G") + ADC_SENSE

NETS = {
    # ---- 電源
    "+12V_IN": ["J2.21", "F1.1"],
    "+12V": ["F1.2", "D1.1", "U1.3", "U1.2"],
    "BUCK_SW": ["U1.5", "L1.1"],
    "BUCK_BST": ["U1.6"],
    "+5V_BUCK": ["L1.2", "U1.1", "U2.1"],
    "+5V": ["U2.6", "U2.3", "D2.1", "U3.42", "U8.14", "U9.4", "U13.3", "U14.10", "U14.6", "U14.9", "U15.1", "U15.3",
            "U10.D1", "U10.D2", "U11.D1", "U11.D2"],
    "+3V3": ["U3.44", "U3.47", "U7.1", "U12.5", "U12.8", "U13.5", "U10.D15", "U10.D16", "U11.D15", "U11.D16"],
    "GND": (_p("J1", 4, 6, 10) + _p("J2", 8, 22) + _p("J4", 4, 8) + ["D1.2", "U1.4", "U2.2", "U2.4", "LED1.1", "LED2.1"]
            + _p("J5", "A1", "A12", "B1", "B12", "SH") + ["U7.8", "BT1.2", "U9.11", "U14.5", "Q1.2", "D4.3", "U15.2"]
            + _p("U3", 43, 45, 46) + _p("U8", 7, 1, 4, 10, 13) + _p("U12", 2, 3, 6, 7) + _p("U5", 1, 2)
            + _p("U13", 2, 8) + _p("U10", *ADC_GND, "D6") + _p("U11", *ADC_GND)),
    "VBAT": ["U3.VBAT", "BT1.1"],
    "LED_5V": ["LED1.2"],
    # ---- USB
    "VBUS": _p("J5", "A4", "A9", "B4", "B9") + ["D2.2"],
    "USB_CC1": ["J5.A5"],
    "USB_CC2": ["J5.B5"],
    "USB_DP": ["J5.A6", "J5.B6", "TP1.1"],
    "USB_DM": ["J5.A7", "J5.B7", "TP2.1"],
    # ---- モーター
    "Motor 12V In": ["J3.2", "F2.1"],
    "Motor 0V": ["J3.1", "D3.2", "U5.11"],
    "VM_FUSED": ["F2.2", "D3.1", "U4.15"],
    "VM_SW": _p("U4", 8, 9, 10, 12, 13, 14) + ["U5.14"],
    "HSS_GND": ["U4.1"],
    "HSS_IN": ["U4.2"],
    "HSS_DEN": ["U4.3"],
    "LED_VM": ["LED2.2"],
    "Motor Power EN": ["U3.32"],
    "Motor A": ["J2.3", "J2.4", "U5.13"],
    "Motor B": ["J2.1", "J2.2", "U5.12"],
    "Motor DIR": ["U3.23", "U5.4"],
    "Motor PWM": ["U3.22", "U5.5"],
    "Motor SLP": ["U3.21", "U5.6"],
    "Motor FLT": ["U3.20", "U5.7"],
    "Motor CS": ["U5.8", "U9.12"],
    "Motor CS_buf": ["U9.13", "U9.14", "U10.A16"],
    # ---- Shutdown
    "Shutdown In": ["J2.5", "K1.3"],
    "Shutdown Out": ["J2.6", "K1.4"],
    "SDR_A": ["K1.1"],
    "SDR_K": ["K1.2", "Q1.3"],
    "Shutdown Relay": ["U3.29", "Q1.1"],
    "ETC Shutdown SIG": ["J2.20", "U7.14"],
    "ETC Shutdown SIG_buf": ["U7.15", "U3.16"],
    # ---- アナログ入力と写しの出力
    "APPS1": ["J1.11", "U10.A9"],
    "APPS1_IN": ["U9.10"],
    "APPS2": ["J1.13", "U10.A12"],
    "APPS2_IN": ["U9.3"],
    "TPS1": ["J1.15", "U10.A14"],
    "TPS1_IN": ["U9.5"],
    "TPS2": ["J1.5", "U10.A1"],
    "APP Target1": ["J1.7", "U10.A3"],
    "BPS": ["J1.9", "U10.A8"],
    "GPS": ["J1.8", "U10.A5"],
    "Clutch Pos": ["J1.1", "U11.A12"],
    "Stroke(RL) SIG": ["J1.2", "U11.A14"],
    "Stroke(RR) SIG": ["J1.3", "U11.A16"],
    "AUX1": ["J4.1", "U11.A1"],
    "AUX2": ["J4.3", "U11.A3"],
    "AUX3": ["J4.5", "U11.A5"],
    "AUX4": ["J4.6", "U11.A8"],
    "AUX5": ["J4.7", "U11.A9"],
    "+5V_AUX": ["J4.2", "U15.6"],
    "AUX_ILIM": ["U15.5"],
    "APPS1_buf": ["U9.8", "U9.9"],
    "APPS2_buf": ["U9.1", "U9.2"],
    "TPS_buf": ["U9.6", "U9.7"],
    "APPS1 Out": ["J1.12"],
    "APPS2 Out": ["J1.14"],
    "TPS Out": ["J1.16"],
    # ---- ADC の SPI (Teensy → 33 Ω → モジュール。U10 の SDO → U11 の DAISY、U11 の SDO → MISO)
    "ADC_SCK": ["U3.27"],
    "ADC_MOSI": ["U3.26"],
    "ADC_CS": ["U3.38"],
    "ADC_MISO": ["U3.39", "U11.D11"],
    "ADC_SCK_R": ["U10.D9", "U11.D9"],
    "ADC_MOSI_R": ["U10.D7", "U11.D7"],
    "ADC_CS_R": ["U10.D10", "U11.D10"],
    "ADC_RST": ["U10.D8", "U11.D8"],
    "ADC_DAISY": ["U10.D11", "U11.D6"],
    # ---- IMU
    "IMU_CS": ["U3.10", "U12.12"],
    "IMU_MISO": ["U3.12", "U12.1"],
    "IMU_MOSI": ["U3.11", "U12.14"],
    "IMU_SCK": ["U3.13", "U12.13"],
    "IMU_INT": ["U3.8", "U12.4"],
    "IMU_CLKIN": ["U3.9", "U12.9"],
    # ---- CAN
    "CTX": ["U3.31", "U13.1"],
    "CRX": ["U3.30", "U13.4"],
    "CAN H": ["J2.10", "U13.7", "D4.2", "JP1.1"],
    "CAN L": ["J2.9", "U13.6", "D4.1"],
    "CAN_TERM": ["JP1.2"],
    # ---- パルス入力
    "WSS(FL) SIG": ["J2.15", "U7.3"],
    "WSS(FR) SIG": ["J2.16", "U7.5"],
    "WSS(RL) SIG": ["J2.17", "U7.7"],
    "WSS(RR) SIG": ["J2.18", "U7.9"],
    "RPM(I) SIG": ["J2.19", "U7.11"],
    "WSS(FL)_buf": ["U7.2", "U3.24"],
    "WSS(FR)_buf": ["U7.4", "U3.25"],
    "WSS(RL)_buf": ["U7.6", "U3.28"],
    "WSS(RR)_buf": ["U7.10", "U3.36"],
    "RPM(I)_buf": ["U7.12", "U3.15"],
    "REF SIG": ["J2.7"],
    "VR_INP": ["U14.1"],
    "VR_INN": ["U14.2"],
    "VR_BIAS": ["U14.4"],
    "REF_COUT": ["U14.7", "U3.14"],
    # ---- 5 V ロジック出力
    "UP SIG Out_buf": ["U3.33", "U8.2"],
    "DOWN SIG Out_buf": ["U3.34", "U8.5"],
    "Starter_buf": ["U3.35", "U8.9"],
    "BL_buf": ["U3.37", "U8.12"],
    "UP_5V": ["U8.3"],
    "DOWN_5V": ["U8.6"],
    "STARTER_5V": ["U8.8"],
    "BL_5V": ["U8.11"],
    "UP SIG Out": ["J2.13"],
    "DOWN SIG Out": ["J2.14"],
    "Starter SIG Out": ["J2.11"],
    "BL SIG Out": ["J2.12"],
}

NC = (["U2.5", "J5.A8", "J5.B8", "U7.13", "U7.16", "U14.3", "U14.8", "U12.10", "U12.11", "U15.4", "U10.D12", "U11.D12"]
      + _p("U3", 0, 1, 2, 3, 4, 5, 6, 7, 17, 18, 19, 40, 41) + _p("U4", 4, 5, 6, 7, 11) + _p("U5", 3, 9, 10))

# 抵抗とコンデンサ: (種類, 値, 片側のネット, もう片側のネット)。回路ブロックごとに、仕様とデータシートの参考回路から。
PASSIVES = [
    # 降圧 (AP63205 Table 3): 入力 10 µF + 100 nF、BST 100 nF、出力 22 µF × 2
    ("C", "10uF", "+12V", "GND"), ("C", "100nF", "+12V", "GND"), ("C", "100nF", "BUCK_SW", "BUCK_BST"),
    ("C", "22uF", "+5V_BUCK", "GND"), ("C", "22uF", "+5V_BUCK", "GND"),
    # +5V のまとまった容量と表示
    ("C", "22uF", "+5V", "GND"), ("C", "1uF", "+5V", "GND"), ("R", "1k", "+5V", "LED_5V"),
    # USB-C の CC
    ("R", "5.1k", "USB_CC1", "GND"), ("R", "5.1k", "USB_CC2", "GND"),
    # 4050: バイパス、プルアップ 5 本、ETC Shutdown SIG のプルダウン
    ("C", "100nF", "+3V3", "GND"),
    ("R", "4.7k", "WSS(FL) SIG", "+5V"), ("R", "4.7k", "WSS(FR) SIG", "+5V"), ("R", "4.7k", "WSS(RL) SIG", "+5V"),
    ("R", "4.7k", "WSS(RR) SIG", "+5V"), ("R", "4.7k", "RPM(I) SIG", "+5V"), ("R", "100k", "ETC Shutdown SIG", "GND"),
    # +3V3 のまとまった容量
    ("C", "10uF", "+3V3", "GND"),
    # AHCT125: バイパス、入力のプルダウン 4 本、出力の直列 100 Ω 4 本
    ("C", "100nF", "+5V", "GND"),
    ("R", "10k", "UP SIG Out_buf", "GND"), ("R", "10k", "DOWN SIG Out_buf", "GND"), ("R", "10k", "Starter_buf", "GND"), ("R", "10k", "BL_buf", "GND"),
    ("R", "100", "UP_5V", "UP SIG Out"), ("R", "100", "DOWN_5V", "DOWN SIG Out"),
    ("R", "100", "STARTER_5V", "Starter SIG Out"), ("R", "100", "BL_5V", "BL SIG Out"),
    # オペアンプ: バイパス、出力の直列 100 Ω 3 本
    ("C", "100nF", "+5V", "GND"),
    ("R", "100", "APPS1_buf", "APPS1 Out"), ("R", "100", "APPS2_buf", "APPS2 Out"), ("R", "100", "TPS_buf", "TPS Out"),
    # 断線を範囲外にする抵抗 (spec §5.16)。APPS は 0 % より下、TPS は 100 % より上、BPS は上限より上へ
    ("R", "47k", "APPS1", "GND"), ("R", "47k", "APPS2", "+5V"), ("R", "47k", "TPS1", "+5V"), ("R", "47k", "TPS2", "GND"), ("R", "47k", "BPS", "+5V"),
    # オペアンプの入力の直列 10 kΩ 3 本 (電源が落ちたときに流れ込む電流を抑える)
    ("R", "10k", "APPS1", "APPS1_IN"), ("R", "10k", "APPS2", "APPS2_IN"), ("R", "10k", "TPS1", "TPS1_IN"),
    # G2 の電源のまとまった容量 (スイッチ U4 の手前)
    ("C", "220uF", "VM_FUSED", "Motor 0V"),
    # MAX9924 モード A1 (Fig. 2): 入力 10 kΩ × 2 + 1 nF、BIAS は 1 kΩ / 1 kΩ + 10 µF + 100 nF、COUT のプルアップ、VCC に 10 nF + 100 nF + 1 µF
    ("R", "10k", "REF SIG", "VR_INP"), ("R", "10k", "VR_INN", "GND"), ("C", "1nF", "VR_INP", "VR_INN"),
    ("R", "1k", "+5V", "VR_BIAS"), ("R", "1k", "VR_BIAS", "GND"), ("C", "10uF", "VR_BIAS", "GND"), ("C", "100nF", "VR_BIAS", "GND"),
    ("R", "10k", "REF_COUT", "+3V3"), ("C", "10nF", "+5V", "GND"), ("C", "100nF", "+5V", "GND"), ("C", "1uF", "+5V", "GND"),
    # IMU: VDD 100 nF + 2.2 µF、VDDIO 10 nF (DS-000347 Table 10)
    ("C", "100nF", "+3V3", "GND"), ("C", "2.2uF", "+3V3", "GND"), ("C", "10nF", "+3V3", "GND"),
    # ハイサイドスイッチ (BTS7008 Table 22): GND 47 Ω、IN / DEN 4.7 kΩ、VS 100 nF、VS-GND ピン 47 nF、OUT 10 nF、表示
    ("R", "47", "HSS_GND", "GND"), ("R", "4.7k", "Motor Power EN", "HSS_IN"), ("R", "4.7k", "HSS_DEN", "GND"),
    ("C", "100nF", "VM_FUSED", "GND"), ("C", "47nF", "VM_FUSED", "HSS_GND"), ("C", "10nF", "VM_SW", "GND"),
    ("R", "4.7k", "VM_SW", "LED_VM"),
    # モータードライバの FLT (オープンドレイン) のプルアップ
    ("R", "10k", "Motor FLT", "+3V3"),
    # フォトリレー: LED の直列 470 Ω (+5 V から。GND 側を Q1 で切る)、起動中に点かないための Q1 のゲートのプルダウン
    ("R", "470", "+5V", "SDR_A"), ("R", "10k", "Shutdown Relay", "GND"),
    # ADC: SPI の直列 33 Ω 3 本、RST のプルアップ、+5V のまとまった容量 2 個
    ("R", "33", "ADC_SCK", "ADC_SCK_R"), ("R", "33", "ADC_MOSI", "ADC_MOSI_R"), ("R", "33", "ADC_CS", "ADC_CS_R"),
    ("R", "10k", "ADC_RST", "+3V3"), ("C", "10uF", "+5V", "GND"), ("C", "10uF", "+5V", "GND"),
    # CAN: VCC と VIO のバイパス、終端 120 Ω (ジャンパ経由)
    ("C", "100nF", "+5V", "GND"), ("C", "100nF", "+3V3", "GND"), ("R", "120", "CAN_TERM", "CAN L"),
    # 予備の 5 V: ILIM 210 kΩ、入力 100 nF、出力 1 µF
    ("R", "210k", "AUX_ILIM", "GND"), ("C", "100nF", "+5V", "GND"), ("C", "1uF", "+5V_AUX", "GND"),
]
