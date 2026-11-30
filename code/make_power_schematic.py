# -*- coding: utf-8 -*-
"""make_power_schematic.py -- 供电与保护原理图（A3 引脚级），DXF + PNG"""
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


def text(x, y, h, s, layer="TEXT", align="left"):
    prims.append(("text", x, y, h, s, layer, align, 0))


def wire(x1, y1, x2, y2):
    line(x1, y1, x2, y2, "WIRE")


def dot(x, y):
    line(x - 1.0, y, x + 1.0, y, "WIRE")
    line(x, y - 1.0, x, y + 1.0, "WIRE")


def cap_v(x, y, ref, val, polarity=True):
    """竖直电容符号，(x,y) 为下引出脚，向上 8mm 为上引出脚"""
    wire(x, y, x, y + 3)
    line(x - 3, y + 3, x + 3, y + 3, "WIRE")
    line(x - 3, y + 5, x + 3, y + 5, "WIRE")
    wire(x, y + 5, x, y + 8)
    text(x + 4.5, y + 5.5, 2.2, ref)
    text(x + 4.5, y + 2.0, 2.2, val)
    if polarity:
        text(x - 4.5, y + 8.0, 2.4, "+", "TEXT", "right")


def cap_h(x, y, ref, val):
    """水平电容符号，(x,y) 为左引出脚"""
    wire(x, y, x + 3, y)
    line(x + 3, y - 3, x + 3, y + 3, "WIRE")
    line(x + 5, y - 3, x + 5, y + 3, "WIRE")
    wire(x + 5, y, x + 8, y)
    text(x + 2, y + 5.5, 2.2, ref, "TEXT", "center")
    text(x + 2, y - 7.5, 2.2, val, "TEXT", "center")


def gnd(x, y):
    wire(x, y, x, y - 2.5)
    for w, yy in ((7, y - 2.5), (4.4, y - 4.2), (2, y - 5.9)):
        line(x - w / 2, yy, x + w / 2, yy, "WIRE")
    text(x + 4.5, y - 4.4, 2.2, "PE / GND")


def fuse(x, y, w=26, h=12, ref="F1", val="T4A"):
    rect(x, y - h / 2, x + w, y + h / 2)
    wire(x, y, x + w, y)
    line(x, y, x + w, y)
    text(x + w / 2, y + 2.0, 2.2, ref, "TEXT", "center")
    text(x + w / 2, y - 4.6, 2.2, val, "TEXT", "center")


def ic(x, y, w, h, ref, part, left, right, pinlen=8, fs=2.3):
    rect(x, y, x + w, y + h, "OUTLINE")
    text(x + w / 2, y + h - 6, 3.0, ref, "TEXT", "center")
    text(x + w / 2, y + h - 11.5, 2.5, part, "TEXT", "center")
    for no, nm, yy in left:
        wire(x - pinlen, yy, x, yy)
        text(x - pinlen + 0.5, yy + 1.0, 1.9, str(no))
        text(x + 2.2, yy - 0.8, fs, nm)
    for no, nm, yy in right:
        wire(x + w, yy, x + w + pinlen, yy)
        text(x + w + pinlen - 2.2, yy + 1.0, 1.9, str(no))
        text(x + w - 2.2, yy - 0.8, fs, nm, "TEXT", "right")


# ==================== 图框 / 标题栏 ====================
rect(5, 5, 415, 292, "FRAME")
rect(25, 5, 415, 292, "FRAME")
rect(235, 5, 415, 45)
for yy in (13, 21, 29, 37):
    line(235, yy, 415, yy)
line(330, 13, 330, 45)
line(370, 13, 370, 45)
text(238, 22, 3.0, "图号 SCARA-EC-02")
text(333, 22, 3.0, "比例 1:8")
text(238, 14, 3.0, "设计            日期 2026.11")
text(333, 14, 3.0, "张次 1/2")
text(238, 38, 3.6, "1/8 缩比 SCARA 样机")
text(238, 30, 3.6, "供电与保护原理图")
text(373, 30, 2.8, "指导")
text(373, 24, 2.8, "郑荣业")

text(30, 282, 6.0, "1/8 缩比 SCARA 样机  供电与保护原理图")
text(30, 274, 3.2, "输入 AC220V / 输出 DC24V ≥5A / 四轴并联配电 / 星形单点接地")

# ==================== AC 输入与开关 ====================
X1X, X1Y, X1W, X1H = 28, 210, 58, 62
rect(X1X, X1Y, X1X + X1W, X1Y + X1H)
text(X1X + X1W / 2, X1Y + X1H - 7, 3.0, "X1", "TEXT", "center")
text(X1X + X1W / 2, X1Y + X1H - 13, 2.3, "AC 输入端子", "TEXT", "center")
pin_y = [258, 246, 234]
for i, (nm, yy) in enumerate(zip(["L", "N", "PE"], pin_y)):
    wire(X1X + X1W, yy, X1X + X1W + 8, yy)
    text(X1X + X1W + 1.0, yy + 1.0, 1.9, str(i + 1))
    text(X1X + X1W - 2.5, yy - 0.8, 2.4, nm, "TEXT", "right")

KX = 104
rect(KX, 250, KX + 24, 266)
text(KX + 12, 259.5, 2.5, "K1", "TEXT", "center")
text(KX + 12, 253.5, 2.1, "KCD1", "TEXT", "center")
wire(X1X + X1W + 8, 258, KX, 258)
wire(KX + 24, 258, 138, 258)
wire(X1X + X1W + 8, 246, 138, 246)
wire(X1X + X1W + 8, 234, 138, 234)
text(96, 249, 2.0, "N 直通", "TEXT")
text(96, 237, 2.0, "PE 直通", "TEXT")

# ==================== U1 24V 模块 ====================
UX, UY, UW, UH = 138, 208, 54, 68
ic(UX, UY, UW, UH, "U1", "AC-DC 24V/5A",
   [(1, "L", 258), (2, "N", 246), (3, "PE", 234)],
   [(4, "+V", 250), (5, "-V", 236)])

# 保险 F1
fuse(200, 250, 24, 11, "F1", "T4A")
wire(UX + UW + 8, 250, 200, 250)
wire(224, 250, 246, 250)

# ==================== 母线 ====================
BUSP, BUSN = 246, 255
wire(246, 38, 246, 250)
wire(255, 38, 255, 236)
wire(UX + UW + 8, 236, 255, 236)
dot(246, 250); dot(255, 236)
text(246, 255, 2.4, "+24V", "TEXT", "center")
text(256.5, 240, 2.4, "GND")

# 主滤波电容 C1
wire(246, 214, 248, 214)
line(248, 211, 248, 217, "WIRE")
line(250, 211, 250, 217, "WIRE")
wire(250, 214, 255, 214)
dot(255, 214)
text(244, 207, 2.2, "C1 1000µF/35V", "TEXT", "right")

# ==================== 四轴配电 ====================
br_y = [186, 156, 126, 96]
for k, by in enumerate(br_y):
    wire(246, by, 298, by)
    wire(255, by - 10, 298, by - 10)
    dot(246, by); dot(255, by - 10)
    cap_v(276, by - 10, "C%d" % (k + 2), "100µF")
    rect(298, by - 16, 326, by + 5)
    text(312, by + 0.5, 2.6, "J%d" % (k + 1), "TEXT", "center")
    text(312, by - 6, 2.1, "VM / GND", "TEXT", "center")
    text(312, by - 12, 1.9, "至 TMC U%d" % (k + 2), "TEXT", "center")

# ==================== LM2596 -> 5V ====================
LX, LYW, LH = 348, 58, 40
rect(LX, 52, LX + LYW, 52 + LH)
text(LX + LYW / 2, 52 + LH - 6, 2.9, "U6", "TEXT", "center")
text(LX + LYW / 2, 52 + LH - 11.5, 2.3, "LM2596 降压", "TEXT", "center")
for no, nm, yy in [(1, "IN+", 78), (2, "IN-", 66)]:
    wire(LX - 8, yy, LX, yy)
    text(LX - 7.5, yy + 1.0, 1.9, str(no))
    text(LX + 2.2, yy - 0.8, 2.2, nm)
wire(246, 78, LX - 8, 78)
wire(255, 66, LX - 8, 66)
for no, nm, yy in [(5, "OUT+", 60), (4, "OUT-", 56)]:
    wire(LX + LYW, yy, LX + LYW + 8, yy)
    text(LX + LYW + 6.0, yy + 1.0, 1.9, str(no))
    text(LX + LYW - 2.2, yy - 0.8, 2.2, nm, "TEXT", "right")
wire(LX + LYW + 6, 60, LX + LYW + 6, 60)


# ==================== 说明 ====================
notes = ["注：",
         "1. 220V 侧 L、N 经 K1 总开关；PE 直通并接机壳；",
         "2. 直流侧 F1 为 T4A 慢熔保险（峰值 3.4A，不可用 3A 快熔）；",
         "3. C1 1000µF 装在电源出口，吸收母线浪涌；",
         "4. 每个驱动器旁就近并联 100µF（C2~C5）；",
         "5. 四路 VMOT 与 GND 均为独立分支，禁止串接取电；",
         "6. 全部 GND 汇聚到电源出口同一点（星形单点接地）；",
         "7. U6 输出 5V 供 STM32 VDD，3.3V 由板载 LDO 产生；",
         "8. 上电顺序：先 24V，确认电压后再插电机线。"]
for i, s in enumerate(notes):
    text(30, 190 - i * 6.0, 2.6, s)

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
    dxf = os.path.join(DOCS, "供电原理图_CAD.dxf")
    png = os.path.join(FIG, "cad_power.png")
    emit_dxf(dxf)
    emit_png(png)
    print("  ->", dxf)
    print("  ->", png)
