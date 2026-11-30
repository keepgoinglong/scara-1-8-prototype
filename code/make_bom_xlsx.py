# -*- coding: utf-8 -*-
"""make_bom_xlsx.py -- 生成可下单的采购清单 Excel（带公式与预算校核）"""
import os

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

import bom16

HERE = os.path.dirname(os.path.abspath(__file__))
DST = os.path.join(HERE, "..", "docs", "采购清单_1_6SCARA样机.xlsx")

BUD = 500.0
SHIP = 25.0

wb = Workbook()
ws = wb.active
ws.title = "采购清单"

THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HDR_FILL = PatternFill("solid", fgColor="1F4E79")
CAT_FILL = PatternFill("solid", fgColor="DEEAF6")
SUM_FILL = PatternFill("solid", fgColor="FFF2CC")
TOT_FILL = PatternFill("solid", fgColor="FCE4D6")

HEAD = ["序号", "类别", "名称", "推荐型号（可搜索）", "关键参数 / 下单要点",
        "数量", "单位", "单价/元", "金额/元", "采购渠道 / 类目", "下单备注"]
WIDTH = [6, 11, 14, 30, 44, 7, 7, 9, 9, 34, 40]

ws.merge_cells("A1:K1")
c = ws["A1"]
c.value = "1/6 缩比 SCARA 样机 采购清单（含具体型号）"
c.font = Font(name="微软雅黑", size=15, bold=True, color="1F4E79")
c.alignment = Alignment(horizontal="center", vertical="center")
ws.row_dimensions[1].height = 26

ws.merge_cells("A2:K2")
c = ws["A2"]
c.value = ("尺寸：L₁=165 / L₂=135 mm，R=300 mm，Z 行程 75 mm　|　"
          "价格单位：元（参考价，下单前请在商城页面核对）　|　预算上限：500 元")
c.font = Font(name="微软雅黑", size=9.5, color="595959")
c.alignment = Alignment(horizontal="center", vertical="center")
ws.row_dimensions[2].height = 18

HR = 4
for j, h in enumerate(HEAD, 1):
    c = ws.cell(row=HR, column=j, value=h)
    c.font = Font(name="微软雅黑", size=9.5, bold=True, color="FFFFFF")
    c.fill = HDR_FILL
    c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    c.border = BORDER
ws.row_dimensions[HR].height = 30

for j, w in enumerate(WIDTH, 1):
    ws.column_dimensions[get_column_letter(j)].width = w

r = HR + 1
cur_cat = None
for i, (cat, name, model, params, qty, unit, price, ch, note) in enumerate(bom16.BOM, 1):
    ws.cell(row=r, column=1, value=i)
    ws.cell(row=r, column=2, value=cat)
    ws.cell(row=r, column=3, value=name)
    ws.cell(row=r, column=4, value=model)
    ws.cell(row=r, column=5, value=params)
    ws.cell(row=r, column=6, value=qty)
    ws.cell(row=r, column=7, value=unit)
    ws.cell(row=r, column=8, value=price)
    ws.cell(row=r, column=9, value="=F%d*H%d" % (r, r))
    ws.cell(row=r, column=10, value=ch)
    ws.cell(row=r, column=11, value=note)
    for j in range(1, 12):
        c = ws.cell(row=r, column=j)
        c.border = BORDER
        c.font = Font(name="微软雅黑", size=9)
        if j in (4, 5, 10, 11):
            c.alignment = Alignment(vertical="center", wrap_text=True)
        elif j in (6, 7, 8, 9, 1):
            c.alignment = Alignment(horizontal="center", vertical="center")
        else:
            c.alignment = Alignment(vertical="center", wrap_text=True)
        if j in (8, 9):
            c.number_format = "0.00"
    if cat != cur_cat:
        for j in range(1, 12):
            ws.cell(row=r, column=j).fill = CAT_FILL
        cur_cat = cat
    ws.row_dimensions[r].height = 30
    r += 1

last = r - 1
# ---- 汇总 ----
r += 1
ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=11)
c = ws.cell(row=r, column=1, value="预算汇总")
c.font = Font(name="微软雅黑", size=11, bold=True, color="1F4E79")
c.alignment = Alignment(horizontal="left", vertical="center")
r += 1

rows_sum = [
    ("电气/电控", '=SUMIF($B$%d:$B$%d,A%d,$I$%d:$I$%d)' % (HR + 1, last, r, HR + 1, last)),
    ("机械标准件", '=SUMIF($B$%d:$B$%d,A%d,$I$%d:$I$%d)' % (HR + 1, last, r + 1, HR + 1, last)),
    ("耗材/其他", '=SUMIF($B$%d:$B$%d,A%d,$I$%d:$I$%d)' % (HR + 1, last, r + 2, HR + 1, last)),
]
for name, formula in rows_sum:
    ws.cell(row=r, column=2, value=name).font = Font(name="微软雅黑", size=9.5)
    c = ws.cell(row=r, column=9, value=formula)
    c.number_format = "0.00"
    c.font = Font(name="微软雅黑", size=9.5, bold=True)
    for j in (2, 9):
        ws.cell(row=r, column=j).border = BORDER
        ws.cell(row=r, column=j).fill = SUM_FILL
    r += 1

sub_row = r
ws.cell(row=r, column=2, value="小计（不含运费）").font = Font(name="微软雅黑", size=10, bold=True)
c = ws.cell(row=r, column=9, value="=SUM(I%d:I%d)" % (r - 3, r - 1))
c.number_format = "0.00"
c.font = Font(name="微软雅黑", size=10, bold=True)
for j in (2, 9):
    ws.cell(row=r, column=j).border = BORDER
    ws.cell(row=r, column=j).fill = SUM_FILL
r += 1

ws.cell(row=r, column=2, value="运费（估）").font = Font(name="微软雅黑", size=10)
c = ws.cell(row=r, column=9, value=SHIP)
c.number_format = "0.00"
for j in (2, 9):
    ws.cell(row=r, column=j).border = BORDER
    ws.cell(row=r, column=j).fill = SUM_FILL
r += 1

ws.cell(row=r, column=2, value="合计（含运费）").font = Font(name="微软雅黑", size=10.5, bold=True)
c = ws.cell(row=r, column=9, value="=I%d+I%d" % (sub_row, r - 1))
c.number_format = "0.00"
c.font = Font(name="微软雅黑", size=10.5, bold=True, color="C00000")
for j in (2, 9):
    ws.cell(row=r, column=j).border = BORDER
    ws.cell(row=r, column=j).fill = TOT_FILL
r += 1

ws.cell(row=r, column=2, value="预算上限").font = Font(name="微软雅黑", size=10)
c = ws.cell(row=r, column=9, value=BUD)
c.number_format = "0.00"
for j in (2, 9):
    ws.cell(row=r, column=j).border = BORDER
r += 1

ws.cell(row=r, column=2, value="预算余量").font = Font(name="微软雅黑", size=10, bold=True)
c = ws.cell(row=r, column=9, value="=I%d-I%d" % (r - 1, r - 2))
c.number_format = "0.00"
c.font = Font(name="微软雅黑", size=10, bold=True, color="1E8449")
for j in (2, 9):
    ws.cell(row=r, column=j).border = BORDER
r += 2

notes = [
    "下单前必核 4 点：",
    "① 步进电机要 1.7 A / 0.40 N·m / 轴 Ø5 D 型（42BYGH40 或 17HS4401），四台同型号便于互为备件；",
    "② T8 丝杆必须“导程 2、单头”，才能自锁（λ=5.1° < ρv=8.5°）；不要买 T8×8 多头丝杆；",
    "③ 腕部 M4 轴为 Ø5，配 685ZZ（5×11×5），不能用 608（Ø8 孔）；",
    "④ MG996R 必须是 180° 位置版，不要买 360° 连续旋转版。",
    "",
    "价格说明：以上为参考价（依据《SCARA 样机设计与制造指导》BOM 与常见电商行情）。",
    "嘉立创 FA 商品列表页为动态加载，实时单价请在 www.jlcfa.com 下单选型页确认；",
    "若报价超出预算，优先替换步进电机、电源、PLA 三项，通常可再降 40~60 元。",
]
for t in notes:
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=11)
    c = ws.cell(row=r, column=1, value=t)
    c.font = Font(name="微软雅黑", size=9, bold=t.endswith("："))
    c.alignment = Alignment(horizontal="left", vertical="center")
    r += 1

ws.freeze_panes = "A%d" % (HR + 1)
ws.auto_filter.ref = "A%d:K%d" % (HR, last)

# ---- 第二页：按类目核对 ----
ws2 = wb.create_sheet("核对要点")
ws2.column_dimensions["A"].width = 4
ws2.column_dimensions["B"].width = 22
ws2.column_dimensions["C"].width = 96
ws2.merge_cells("A1:C1")
c = ws2["A1"]
c.value = "选型核对表（采购收货时逐项确认）"
c.font = Font(name="微软雅黑", size=13, bold=True, color="1F4E79")
c.alignment = Alignment(horizontal="center")
CHK = [
    ("步进电机", "42×42×40 mm，1.8°，4 线（双极性），0.40 N·m，1.7 A，轴 Ø5 D 型，"
                 "四台阻值一致（约 1.5 Ω/相）"),
    ("TMC2209 模块", "2 A RMS 版（非 TMC2100/A4988），排针已焊，含散热片，Vref 可调"),
    ("STM32 板", "STM32F103C8T6 核心板，板载 8 MHz 晶振（非 12 MHz F103C6 仿板），SWD 排针"),
    ("24 V 电源", "空载实测 24.0±0.5 V，额定 ≥5 A，插头 5.5×2.1 内正外负"),
    ("LM2596 模块", "输出调至 5.0 V 后锁定电位器，空载与 2 A 负载下压降 <0.2 V"),
    ("MG996R", "金属齿，180° 版，堵转 ≥9 kg·cm，配 25T 舵盘"),
    ("608ZZ / 685ZZ", "608：8×22×7；685：5×11×5。手转无异响、无卡滞"),
    ("LM8UU", "8×15×24，配 Ø8 h6 光轴手感顺滑无旷动"),
    ("GT2 同步轮", "齿数 20 / 60，带 6 mm，孔 5 / 8 mm，金属件（非打印件）"),
    ("GT2 同步带", "环形闭合带，周长 200 mm，齿距 2 mm，无接缝"),
    ("T8 丝杆", "导程 2 mm 单头，配防回差铜螺母；转动有自锁感（反向推不动）"),
    ("亚克力底板", "300×240×5 mm，孔位与立柱底板一致"),
]
r = 3
for a, b in CHK:
    ws2.cell(row=r, column=2, value=a).font = Font(name="微软雅黑", size=9.5, bold=True)
    ws2.cell(row=r, column=2).alignment = Alignment(vertical="center")
    ws2.cell(row=r, column=3, value=b).font = Font(name="微软雅黑", size=9.5)
    ws2.cell(row=r, column=3).alignment = Alignment(vertical="center", wrap_text=True)
    ws2.row_dimensions[r].height = 26
    r += 1

wb.save(DST)
try:
    wb.calculation.fullCalcOnLoad = True
    wb.save(DST)
except Exception:
    pass
print("saved ->", DST)
