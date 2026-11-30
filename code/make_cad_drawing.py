# -*- coding: utf-8 -*-
"""make_cad_drawing.py -- 生成 A3 CAD 图纸（DXF R12）+ PNG 预览

图纸：1/6 缩比 SCARA 样机 电控与供电接线图
说明：DXF 以 GBK 编码写出（R12 惯例，中文在 AutoCAD 中文版可正常显示）
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, "..", "docs")
FIG = os.path.join(HERE, "..", "figures")

W, H = 420.0, 297.0          # A3 横放

prims = []                    # ('line', x1,y1,x2,y2, layer) / ('rect',...)/ ('text', x,y,h,s,layer,align)

LW = {"OUTLINE": 0.5, "THIN": 0.25, "TEXT": 0.25, "FRAME": 0.5}


def line(x1, y1, x2, y2, layer="THIN"):
    prims.append(("line", x1, y1, x2, y2, layer))


def rect(x1, y1, x2, y2, layer="OUTLINE"):
    line(x1, y1, x2, y1, layer)
    line(x2, y1, x2, y2, layer)
    line(x2, y2, x1, y2, layer)
    line(x1, y2, x1, y1, layer)


def text(x, y, h, s, layer="TEXT", align="left"):
    prims.append(("text", x, y, h, s, layer, align))


# ==================== 图框 ====================
rect(5, 5, 415, 292, "FRAME")
rect(25, 5, 415, 292, "FRAME")          # 装订边 25 mm

# 标题栏（180 × 40）
TB_X1, TB_Y1, TB_X2, TB_Y2 = 235, 5, 415, 45
rect(TB_X1, TB_Y1, TB_X2, TB_Y2, "OUTLINE")
for yy in (13, 21, 29, 37):
    line(TB_X1, yy, TB_X2, yy, "THIN")
line(330, 13, 330, TB_Y2, "THIN")
line(370, 13, 370, TB_Y2, "THIN")

text(240, 38, 4.2, "1/6 缩比 SCARA 样机", "TEXT")
text(240, 30, 4.2, "电控与供电接线图", "TEXT")
text(238, 22, 3.0, "图号 SCARA-EC-01", "TEXT")
text(333, 22, 3.2, "比例  1:1", "TEXT")
text(240, 14, 3.2, "设计             日期 2026.11", "TEXT")
text(333, 14, 3.2, "张次  1/1", "TEXT")
text(373, 30, 3.2, "指导", "TEXT")
text(373, 24, 3.2, "郑荣业", "TEXT")

# 图名
text(30, 280, 6.5, "1/6 缩比 SCARA 样机  电控与供电接线图", "TEXT")
text(30, 271, 3.6, "控制器 STM32F103C8T6   驱动器 4×TMC2209   执行器 4×42BYGH1653", "TEXT")

# ==================== （一）供电 ====================
text(30, 258, 4.6, "（一）供电链与配电", "TEXT")
line(30, 253, 130, 253, "THIN")

# 220V
rect(35, 218, 70, 246)
text(52.5, 239, 3.4, "220V 50Hz", "TEXT", "center")
text(52.5, 231, 3.0, "市电输入", "TEXT", "center")
text(52.5, 224, 3.0, "带保护地", "TEXT", "center")

# 24V 模块
rect(82, 214, 136, 250)
text(109, 242, 3.4, "24V 开关电源", "TEXT", "center")
text(109, 234, 3.0, "≥5A 输出", "TEXT", "center")
text(109, 226, 3.0, "过流保护可调", "TEXT", "center")

# 开关 + 保险
rect(148, 221, 170, 243)
text(159, 236.5, 3.0, "总开关", "TEXT", "center")
text(159, 229.5, 3.0, "KCD1", "TEXT", "center")

rect(178, 221, 200, 243)
text(189, 236.5, 3.0, "保险", "TEXT", "center")
text(189, 229.5, 3.0, "T4A", "TEXT", "center")

# 连线
line(70, 232, 82, 232, "THIN")
line(136, 232, 148, 232, "THIN")
line(170, 232, 178, 232, "THIN")
line(200, 232, 212, 232, "THIN")

# 母线
line(212, 192, 212, 244, "OUTLINE")
line(220, 192, 220, 244, "OUTLINE")
text(212, 247, 3.2, "+24V", "TEXT", "center")
text(220.5, 247, 3.2, "GND", "TEXT", "center")

# 主电容
line(206, 232, 206, 224, "THIN")
line(202, 224, 210, 224, "OUTLINE")
line(202, 220, 210, 220, "OUTLINE")
line(206, 220, 206, 212, "THIN")
line(206, 212, 220, 212, "THIN")
text(206, 206, 3.0, "1000µF", "TEXT", "center")

# 四路分支
for i, y in enumerate((236, 224, 212, 200)):
    line(212, y, 258, y, "THIN")
    line(220, y - 3, 258, y - 3, "THIN")
    text(259, y - 1, 3.0, "J%d  VMOT/GND" % (i + 1), "TEXT")

text(212, 186, 3.0, "星形单点接地（与 STM32 GND 同点）", "TEXT", "center")
text(300, 232, 3.2, "每条分支独立引线，禁止串接", "TEXT")
text(300, 224, 3.2, "功率线 18/20AWG，信号线 26AWG", "TEXT")
text(300, 216, 3.2, "各驱动器就近并联 100µF", "TEXT")

# ==================== （二）控制 ====================
text(30, 182, 4.6, "（二）控制与信号", "TEXT")
line(30, 177, 130, 177, "THIN")

# STM32
rect(35, 62, 115, 170)
text(75, 162, 3.8, "STM32F103C8T6", "TEXT", "center")
text(75, 155, 3.0, "72MHz  TIM3 100kHz", "TEXT", "center")

pins = [("PA0", "STEP J1", 146), ("PA1", "STEP J2", 140),
        ("PA2", "STEP J3", 134), ("PA3", "STEP J4", 128),
        ("PB0/1/10/11", "DIR 四轴", 120), ("PB12", "EN 共用", 112),
        ("3.3V", "VIO 共用", 104), ("PA9/PA10", "UART1", 94),
        ("PA13/PA14", "SWD", 86), ("GND", "共地", 78)]
for p, n, y in pins:
    text(38, y, 2.8, p, "TEXT")
    text(66, y, 2.8, n, "TEXT")

# 驱动器 + 电机
for i, y0 in enumerate((142, 110, 78, 46)):
    # driver
    rect(170, y0, 240, y0 + 26)
    text(205, y0 + 18, 3.2, "TMC2209  #%d" % (i + 1), "TEXT", "center")
    text(205, y0 + 11, 2.8, "J%d  %s" % (i + 1, ["腰转", "肘转", "升降", "腕转"][i]),
         "TEXT", "center")
    text(205, y0 + 4, 2.6, "1/16  Vref 1.0V", "TEXT", "center")
    # motor
    rect(285, y0 + 3, 345, y0 + 23)
    text(315, y0 + 17, 2.8, "42BYGH1653", "TEXT", "center")
    text(315, y0 + 10, 2.6, "四线双极 1.8°", "TEXT", "center")
    text(315, y0 + 5, 2.4, "1A 1B / 2A 2B", "TEXT", "center")
    # 信号 + 动力线
    line(115, y0 + 13, 170, y0 + 13, "THIN")
    text(142, y0 + 15, 2.6, "J%d" % (i + 1), "TEXT", "center")
    line(240, y0 + 13, 285, y0 + 13, "THIN")

text(205, 40, 2.8, "VMOT / GND 见（一）配电", "TEXT", "center")

# 调试接口
rect(35, 10, 85, 30)
text(60, 24.5, 3.0, "CH340 USB-TTL", "TEXT", "center")
text(60, 18.0, 2.6, "115200 8N1", "TEXT", "center")
text(60, 12.5, 2.4, "→ PA9/PA10", "TEXT", "center")

rect(95, 10, 145, 30)
text(120, 24.5, 3.0, "ST-Link V2", "TEXT", "center")
text(120, 18.0, 2.6, "SWD 下载", "TEXT", "center")
text(120, 12.5, 2.4, "→ PA13/PA14", "TEXT", "center")

# 说明
notes = ["注：",
         "1. STEP/DIR 每轴独立，EN、VIO 四轴并联共用",
         "2. MS1/MS2 接 3.3V，硬件固定 1/16（3200 步/圈）",
         "3. 电机四线按分相结果接 1A/1B、2A/2B",
         "4. 电机线断电插拔，防反电动势损坏驱动器",
         "5. 全部 GND 汇于母线同一点，不得分开悬空"]
for i, s in enumerate(notes):
    text(22, 56 - i * 4.2, 2.7, s, "TEXT")

# ==================== 输出 DXF ====================
def emit_dxf(path):
    out = []
    def a(code, val):
        out.append(str(code))
        out.append(str(val))

    # HEADER
    a(0, "SECTION"); a(2, "HEADER")
    a(9, "$ACADVER"); a(1, "AC1009")
    a(9, "$DWGCODEPAGE"); a(3, "ANSI_936")
    a(9, "$INSBASE"); a(10, 0.0); a(20, 0.0); a(30, 0.0)
    a(9, "$EXTMIN"); a(10, 0.0); a(20, 0.0); a(30, 0.0)
    a(9, "$EXTMAX"); a(10, W); a(20, H); a(30, 0.0)
    a(0, "ENDSEC")

    # TABLES: LAYER
    a(0, "SECTION"); a(2, "TABLES")
    a(0, "TABLE"); a(2, "LAYER"); a(70, 4)
    for name, lw in LW.items():
        a(0, "LAYER"); a(2, name); a(70, 0)
        a(62, {"OUTLINE": 7, "THIN": 7, "TEXT": 7, "FRAME": 7}[name])
        a(6, "CONTINUOUS")
        a(370, int(lw * 100))
    a(0, "ENDTAB")
    a(0, "ENDSEC")

    # ENTITIES
    a(0, "SECTION"); a(2, "ENTITIES")
    for p in prims:
        if p[0] == "line":
            _, x1, y1, x2, y2, layer = p
            a(0, "LINE"); a(8, layer)
            a(10, round(x1, 3)); a(20, round(y1, 3)); a(30, 0.0)
            a(11, round(x2, 3)); a(21, round(y2, 3)); a(31, 0.0)
        elif p[0] == "text":
            _, x, y, h, s, layer, align = p
            a(0, "TEXT"); a(8, layer)
            a(10, round(x, 3)); a(20, round(y, 3)); a(30, 0.0)
            a(40, h); a(1, s)
            a(7, "STANDARD")
            if align == "center":
                a(72, 1)
                a(11, round(x, 3)); a(21, round(y, 3)); a(31, 0.0)
    a(0, "ENDSEC")
    a(0, "EOF")

    data = "\r\n".join(out) + "\r\n"
    with open(path, "wb") as f:
        f.write(data.encode("gbk", errors="replace"))


# ==================== 输出 PNG ====================
def emit_png(path):
    sys.path.insert(0, os.path.join(HERE, "..", "pylibs"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    matplotlib.rcParams.update({
        "font.sans-serif": ["Microsoft YaHei", "SimHei"],
        "axes.unicode_minus": False,
    })
    fig = plt.figure(figsize=(W / 25.4, H / 25.4), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")

    for p in prims:
        if p[0] == "line":
            _, x1, y1, x2, y2, layer = p
            ax.plot([x1, x2], [y1, y2], color="#1a1a1a",
                    lw=LW.get(layer, 0.25) * 2.2, solid_capstyle="butt")
        else:
            _, x, y, h, s, layer, align = p
            ha = "center" if align == "center" else "left"
            ax.text(x, y, s, fontsize=h * 2.6, ha=ha, va="bottom",
                    color="#1a1a1a")
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    os.makedirs(DOCS, exist_ok=True)
    dxf = os.path.join(DOCS, "总接线图_控制与供电_CAD.dxf")
    png = os.path.join(FIG, "cad_wiring.png")
    emit_dxf(dxf)
    emit_png(png)
    print("  ->", dxf)
    print("  ->", png)
