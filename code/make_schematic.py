# -*- coding: utf-8 -*-
"""make_schematic.py -- A3 原理图（引脚级），DXF + PNG

风格参照 Proteus：器件画成带引脚编号/引脚名的符号，连线用导线 + 网络标号。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, "..", "docs")
FIG = os.path.join(HERE, "..", "figures")

W, H = 420.0, 297.0
prims = []
LW = {"FRAME": 0.5, "OUTLINE": 0.5, "THIN": 0.25, "TEXT": 0.25, "WIRE": 0.25}


def line(x1, y1, x2, y2, layer="THIN"):
    prims.append(("line", x1, y1, x2, y2, layer))


def rect(x1, y1, x2, y2, layer="OUTLINE"):
    line(x1, y1, x2, y1, layer); line(x2, y1, x2, y2, layer)
    line(x2, y2, x1, y2, layer); line(x1, y2, x1, y1, layer)


def text(x, y, h, s, layer="TEXT", align="left", rot=0):
    prims.append(("text", x, y, h, s, layer, align, rot))


def wire(x1, y1, x2, y2):
    line(x1, y1, x2, y2, "WIRE")


def ic(x, y, w, h, ref, part, left, right, pitch=None, pinlen=7.0, fs=2.4):
    """画 IC 符号：left/right = [(pin_no, pin_name), ...]"""
    rect(x, y, x + w, y + h, "OUTLINE")
    text(x + w / 2, y + h - 5.5, 3.0, ref, "TEXT", "center")
    text(x + w / 2, y + h - 10.5, 2.6, part, "TEXT", "center")
    n = max(len(left), len(right))
    p = pitch if pitch else (h - 16.0) / max(n - 1, 1)
    y0 = y + h - 15.0
    for i, (no, nm) in enumerate(left):
        yy = y0 - i * p
        wire(x - pinlen, yy, x, yy)
        text(x - pinlen + 0.6, yy + 1.0, 1.9, str(no), "TEXT")
        text(x + 2.2, yy - 0.8, fs, nm, "TEXT")
    for i, (no, nm) in enumerate(right):
        yy = y0 - i * p
        wire(x + w, yy, x + w + pinlen, yy)
        text(x + w + pinlen - 2.6, yy + 1.0, 1.9, str(no), "TEXT")
        text(x + w - 2.2, yy - 0.8, fs, nm, "TEXT", "right")
    return y0, p


def label(x, y, s, side="right", h=2.2):
    if side == "right":
        text(x + 1.2, y - 0.8, h, s, "TEXT")
    else:
        text(x - 1.2, y - 0.8, h, s, "TEXT", "right")


# ==================== 图框 / 标题栏 ====================
rect(5, 5, 415, 292, "FRAME")
rect(25, 5, 415, 292, "FRAME")
rect(235, 5, 415, 45)
for yy in (13, 21, 29, 37):
    line(235, yy, 415, yy)
line(330, 13, 330, 45)
line(370, 13, 370, 45)
text(238, 22, 3.0, "图号 SCARA-EC-01")
text(333, 22, 3.0, "比例 1:8")
text(238, 14, 3.0, "设计            日期 2026.11")
text(333, 14, 3.0, "张次 1/1")
text(238, 38, 3.6, "1/8 缩比 SCARA 样机")
text(238, 30, 3.6, "电控原理图")
text(373, 30, 2.8, "指导")
text(373, 24, 2.8, "郑荣业")

text(30, 282, 6.0, "1/8 缩比 SCARA 样机  电控原理图")
text(30, 274, 3.2, "U1 STM32F103C8T6  |  U2-U5 TMC2209  |  M1-M4 42BYGH1653  |  SV1 夹爪舵机")

# ==================== U1 主控 ====================
STM_L = [(1, "VBAT"), (2, "PC13"), (3, "PC14"), (4, "PC15"), (5, "PD0"),
         (6, "PD1"), (7, "NRST"), (8, "VSSA"), (9, "VDDA"), (10, "PA0"),
         (11, "PA1"), (12, "PA2"), (13, "PA3"), (14, "PA4"), (15, "PA5"),
         (16, "PA6"), (17, "PA7"), (18, "PB0"), (19, "PB1"), (20, "PB2"),
         (21, "PB10"), (22, "PB11"), (23, "VSS"), (24, "VDD")]
STM_R = [(48, "VDD"), (47, "VSS"), (46, "PB9"), (45, "PB8"), (44, "BOOT0"),
         (43, "PB7"), (42, "PB6"), (41, "PB5"), (40, "PB4"), (39, "PB3"),
         (38, "PA15"), (37, "PA14"), (36, "VDD"), (35, "VSS"), (34, "PA13"),
         (33, "PA12"), (32, "PA11"), (31, "PA10"), (30, "PA9"), (29, "PA8"),
         (28, "PB15"), (27, "PB14"), (26, "PB13"), (25, "PB12")]

UX, UY, UW, UH = 55, 68, 62, 176
y0, p = ic(UX, UY, UW, UH, "U1", "STM32F103C8T6", STM_L, STM_R, pinlen=9)

# 主控引脚网络标号（左）
net_l = {10: "STEP_J1", 11: "STEP_J2", 12: "STEP_J3", 13: "STEP_J4",
         18: "DIR_J1", 19: "DIR_J2", 21: "DIR_J3", 22: "DIR_J4",
         2: "LED", 7: "NRST"}
for no, nm in STM_L:
    i = [x[0] for x in STM_L].index(no)
    yy = y0 - i * p
    if no in net_l:
        label(UX - 9, yy, net_l[no], "left")
    elif nm in ("VSSA", "VDDA", "VSS", "VDD", "VBAT"):
        label(UX - 9, yy, "3V3" if nm in ("VDDA", "VDD", "VBAT") else "GND", "left")

# 主控引脚网络标号（右）
net_r = {25: "EN", 29: "SVO", 30: "UART_TX", 31: "UART_RX", 34: "SWDIO",
         37: "SWCLK", 43: "MS1", 42: "MS2", 45: "?PB8"}
for no, nm in STM_R:
    i = [x[0] for x in STM_R].index(no)
    yy = y0 - i * p
    if no in net_r and net_r[no] != "?PB8":
        label(UX + UW + 9, yy, net_r[no], "right")
    elif nm in ("VDD", "VSS"):
        label(UX + UW + 9, yy, "3V3" if nm == "VDD" else "GND", "right")

# ==================== 驱动器 U2~U5 ====================
DRV_L = [(1, "EN"), (2, "MS1"), (3, "MS2"), (4, "STEP"), (5, "DIR"), (6, "CLK")]
DRV_R = [(16, "VM"), (15, "GND"), (14, "1A"), (13, "1B"), (12, "2A"),
         (11, "2B"), (10, "VIO"), (9, "DIAG")]

drv_y = [188, 142, 96, 50]
DRVX, DRVW, DRVH = 200, 52, 40
axis = ["J1 腰转", "J2 肘转", "J3 升降", "J4 腕转"]
for k, dy in enumerate(drv_y):
    y0d, pd = ic(DRVX, dy, DRVW, DRVH, "U%d" % (k + 2),
                 "TMC2209", DRV_L, DRV_R, pinlen=8, fs=2.2)
    text(DRVX + DRVW / 2, dy + 7, 2.4, axis[k], "TEXT", "center")
    # 左：网络标号
    lnets = {1: "EN", 2: "MS1", 3: "MS2", 4: "STEP_J%d" % (k + 1),
             5: "DIR_J%d" % (k + 1), 6: ""}
    for i, (no, nm) in enumerate(DRV_L):
        yy = y0d - i * pd
        if lnets.get(no):
            label(DRVX - 8, yy, lnets[no], "left")
    # 右：VM/GND/VIO/电机
    rnets = {16: "+24V", 15: "GND", 10: "3V3", 14: "", 13: "", 12: "", 11: "", 9: ""}
    for i, (no, nm) in enumerate(DRV_R):
        yy = y0d - i * pd
        if rnets.get(no):
            label(DRVX + DRVW + 8, yy, rnets[no], "right")

# ==================== 电机 M1~M4 ====================
MOT_L = [(1, "A+"), (2, "A-"), (3, "B+"), (4, "B-")]
MX, MW, MH = 300, 44, 40
for k, dy in enumerate(drv_y):
    y0m, pm = ic(MX, dy, MW, MH, "M%d" % (k + 1), "42BYGH1653", MOT_L, [],
                 pinlen=8, fs=2.2)
    text(MX + MW / 2, dy + 7, 2.4, "1.8° 1.65A", "TEXT", "center")
    mnets = {1: "J%d_1A" % (k + 1), 2: "J%d_1B" % (k + 1),
             3: "J%d_2A" % (k + 1), 4: "J%d_2B" % (k + 1)}
    for i, (no, nm) in enumerate(MOT_L):
        yy = y0m - i * pm
        label(MX - 8, yy, mnets[no], "left")

# ==================== 末端执行器：夹爪舵机 ====================
SVX, SVY, SVW, SVH = 300, 238, 52, 44
rect(SVX, SVY, SVX + SVW, SVY + SVH)
text(SVX + SVW / 2, SVY + SVH - 6, 3.0, "SV1", "TEXT", "center")
text(SVX + SVW / 2, SVY + SVH - 12, 2.4, "夹爪舵机", "TEXT", "center")
text(SVX + SVW / 2, SVY + SVH - 18, 2.1, "MG996R 类", "TEXT", "center")
text(SVX + SVW / 2, SVY + 4, 1.9, "PWM 50Hz / 独立 5~6V", "TEXT", "center")
_sv = [(1, "SIG", 270, "SVO"), (2, "V+", 260, "+5V_SVO"), (3, "GND", 250, "GND")]
for _no, _nm, _yy, _net in _sv:
    wire(SVX - 9, _yy, SVX, _yy)
    text(SVX - 8.2, _yy + 1.0, 1.9, str(_no), "TEXT")
    text(SVX + 2.2, _yy - 0.8, 2.2, _nm, "TEXT")
    label(SVX - 9, _yy, _net, "left")# ==================== 供电单元 ====================
text(30, 46, 3.6, "供电单元")
line(30, 42, 110, 42)

rect(30, 16, 62, 38)
text(46, 32, 2.6, "220V 50Hz", "TEXT", "center")
text(46, 26, 2.4, "市电输入", "TEXT", "center")
text(46, 20, 2.4, "带保护地", "TEXT", "center")

rect(72, 14, 112, 40)
text(92, 34, 2.6, "24V 电源模块", "TEXT", "center")
text(92, 28, 2.2, "≥5A / 可调", "TEXT", "center")
text(92, 22, 2.2, "过流保护", "TEXT", "center")

wire(62, 27, 72, 27)
wire(112, 27, 122, 27)
text(117, 29, 2.2, "+24V", "TEXT", "center")

# 电容
wire(122, 27, 132, 27)
wire(132, 27, 132, 20)
wire(128, 20, 136, 20)
wire(128, 16, 136, 16)
wire(132, 16, 132, 12)
text(133, 17, 2.2, "1000µF")
wire(132, 12, 132, 9)
for w, yy in ((6, 9), (4, 7.4), (2, 5.8)):
    wire(132 - w / 2, yy, 132 + w / 2, yy)
text(135, 6, 2.2, "GND")

# 网络标号引出
text(122, 33, 2.2, "+24V → U2~U5 的 VM")


# ==================== 说明 ====================
notes = ["注：",
         "1. 网络标号相同即电气相连，图中未画全部走线",
         "2. MS1/MS2 接 3V3，TMC2209 固定 1/16（3200 步/圈）",
         "3. Vref 调至 1.0V，对应相电流约 1.1A",
         "4. 电机四线按分相结果接 1A/1B、2A/2B",
         "5. 电机线必须断电插拔，防反电动势损坏驱动器",
         "6. 全部 GND 汇于电源出口同一点（星形接地）"]
for i, s in enumerate(notes):
    text(132, 62 - i * 3.7, 2.3, s)

# ==================== 输出 ====================
def emit_dxf(path):
    import dxfout
    dxfout.emit_dxf(path, prims, LW)
    n1, n2, nl = dxfout.verify(path)
    print("    DXF 校验: LINE=%d TEXT=%d 图层=%d" % (n1, n2, nl))

def emit_png(path):
    sys.path.insert(0, os.path.join(HERE, "..", "pylibs"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    matplotlib.rcParams.update({
        "font.sans-serif": ["Microsoft YaHei", "SimHei"],
        "axes.unicode_minus": False,
    })
    fig = plt.figure(figsize=(W / 25.4, H / 25.4), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
    for pp in prims:
        if pp[0] == "line":
            _, x1, y1, x2, y2, lay = pp
            ax.plot([x1, x2], [y1, y2], color="#111111",
                    lw=LW.get(lay, 0.25) * 2.4, solid_capstyle="butt")
        else:
            _, x, y, h, s, lay, al, rot = pp
            ha = {"center": "center", "right": "right"}.get(al, "left")
            ax.text(x, y, s, fontsize=h * 2.55, ha=ha, va="bottom", color="#111111")
    fig.savefig(path, dpi=200, facecolor="white")
    fig.savefig(path.replace(".png", ".pdf"), facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    os.makedirs(DOCS, exist_ok=True)
    dxf = os.path.join(DOCS, "总接线图_原理图_CAD.dxf")
    png = os.path.join(FIG, "cad_schematic.png")
    emit_dxf(dxf)
    emit_png(png)
    print("  ->", dxf)
    print("  ->", png)
