# -*- coding: utf-8 -*-
"""make_daily_log_1201.py -- 2026-12-01 工作日志"""
import os
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, "..", "docs")
OUT = os.path.join(DOCS, "工作日志_20261201.docx")

doc = Document()
st = doc.styles["Normal"]
st.font.name = "宋体"; st.font.size = Pt(10.5)
st.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
st.paragraph_format.line_spacing = 1.5
st.paragraph_format.space_after = Pt(3)

for sec in doc.sections:
    sec.top_margin = Cm(2.2); sec.bottom_margin = Cm(2.2)
    sec.left_margin = Cm(2.4); sec.right_margin = Cm(2.2)


def set_run(r, size=10.5, bold=False):
    r.font.name = "宋体"; r.font.size = Pt(size); r.bold = bold
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")


def para(t, size=10.5, bold=False, align=None, sa=3, indent=None):
    p = doc.add_paragraph(); r = p.add_run(t); set_run(r, size, bold)
    if align is not None: p.alignment = align
    p.paragraph_format.space_after = Pt(sa)
    if indent: p.paragraph_format.left_indent = Cm(indent)
    return p


def h1(t):
    p = doc.add_paragraph(); r = p.add_run(t); set_run(r, 14, True)
    p.paragraph_format.space_before = Pt(12); p.paragraph_format.space_after = Pt(6)
    return p


def h2(t):
    p = doc.add_paragraph(); r = p.add_run(t); set_run(r, 11.5, True)
    p.paragraph_format.space_before = Pt(8); p.paragraph_format.space_after = Pt(4)
    return p


def bullet(t):
    p = doc.add_paragraph(); r = p.add_run("• " + t); set_run(r, 10.5)
    p.paragraph_format.left_indent = Cm(0.6); p.paragraph_format.space_after = Pt(2)
    return p


def code(t):
    p = doc.add_paragraph(); r = p.add_run(t)
    r.font.name = "Consolas"; r.font.size = Pt(9)
    p.paragraph_format.left_indent = Cm(0.8); p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.15
    return p


def table(headers, rows, widths=None, fs=9):
    t = doc.add_table(rows=1, cols=len(headers)); t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, hh in enumerate(headers):
        c = t.rows[0].cells[i]; c.text = ""
        p = c.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        set_run(p.add_run(hh), fs, True)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""; set_run(cells[i].paragraphs[0].add_run(str(v)), fs)
    if widths:
        for i, w in enumerate(widths):
            for row in t.rows: row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


# ---------- 标题 ----------
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("工 作 日 志"); set_run(r, 20, True)
p.paragraph_format.space_after = Pt(2)
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
set_run(p.add_run("1/8 缩比 SCARA 样机 · 数字孪生与路径编程系统"), 11)
p.paragraph_format.space_after = Pt(2)
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
set_run(p.add_run("日期：2026 年 12 月 1 日    指导教师：郑荣业"), 10)
p.paragraph_format.space_after = Pt(10)

# ---------- 一 ----------
h1("一、今日概要（一分钟版）")
para("今天把上位机从「能点动」推进到「能编程」：3D 数字孪生可自由观察并显示三轴全部数据，"
     "运动学模型纠正了关节映射与旋转方向，路径系统从「逐点停顿」改为「分段连续运动」，"
     "夹爪动作可挂在路径点上执行。控制软件同时打包发布为 v1.0。", sa=4)

summary = [
    ("数字孪生", "3D 可拖动旋转/滚轮缩放，叠加工作空间包络与轨迹预览，左上显示角度/步数/限位余量/r/XY/腕向。"),
    ("运动学纠正", "θ1 带第一臂、θ2 转第二臂、θ3 只转腕部；并纠正旋转方向为俯视顺时针为正。"),
    ("路径系统", "取点→自动直线插补→分段连续执行；换向与夹爪处才停车，其余连续走完。"),
    ("夹爪挂点", "每个路径点可指定 展开 GO / 收起 GC / 中位 GH，执行到该点停稳后动作。"),
    ("工程化", "端口只列 CH340、未连接有明确提示、3D 20fps 实时、单实例保护；已发布 v1.0 控制软件包。"),
]
for k, v in summary:
    p = doc.add_paragraph()
    set_run(p.add_run("【" + k + "】"), 10.5, True)
    set_run(p.add_run(v), 10.5)
    p.paragraph_format.left_indent = Cm(0.5); p.paragraph_format.space_after = Pt(3)

# ---------- 二 ----------
h1("二、数字孪生系统升级")

h2("2.1 可交互视角")
para("由固定等轴测改为参数化投影，鼠标拖动改方位角/俯仰角，滚轮缩放：", sa=2)
code("xr = X·cos(az) − Y·sin(az)\nyr = X·sin(az) + Y·cos(az)\n"
     "sx = cx + xr·S\nsy = cy + yr·sin(el)·S − Z·cos(el)·S")
para("az 5~360°，el 5~88°，S 由窗口自适应并乘缩放系数（0.35~3.0）。", sa=3)

h2("2.2 三轴数据面板")
para("左上角实时显示，限位余量低于阈值时变橙色警示：", sa=2)
table(
    ["字段", "含义", "告警阈值"],
    [
        ["θ1/θ2/θ3 角度", "各关节当前角度", "—"],
        ["步数", "固件位置计数，可直接与 K 指令对照", "—"],
        ["余量", "距最近软限位剩余量", "关节 8°，升降 5 mm"],
        ["r / X / Y", "末端极径与直角坐标", "r 超出 50~250 变红"],
        ["腕向", "θ1+θ2+θ3 的绝对朝向", "—"],
        ["L1 / L2", "臂长参数，确认标定用", "—"],
    ],
    widths=[3.4, 7.6, 4.6], fs=8.5)

h2("2.3 工作空间包络与轨迹预览")
para("绘制内 50 mm、外 250 mm 的可达域圆环，以及 +X（红）/+Y（绿）坐标轴；"
     "路径点连成绿色折线叠加显示，运行前可先看走向。", sa=3)

# ---------- 三 ----------
h1("三、运动学模型纠正（今日最重要）")

h2("3.1 关节映射错位")
para("原实现把 θ2 当作肩关节、θ3 当作肘关节，导致 3D 把两个 R 关节画成一根伸缩杆，"
     "且漏掉腕部朝向。经核对实物，正确链条为：", sa=2)
table(
    ["轴", "驱动对象", "说明"],
    [
        ["θ1（J2）", "底座 + 第一臂", "第一臂与底座刚性连接，肘部恒在 θ1 方向"],
        ["θ2（J1）", "第二臂", "相对第一臂旋转，末端方向 = θ1+θ2"],
        ["θ3（J4）", "腕部/执行器", "朝向 = θ1+θ2+θ3，不影响末端位置"],
        ["z（J3）", "升降", "垂直移动"],
    ],
    widths=[3.0, 4.2, 8.4], fs=8.5)
para("正解与反解随之改写：", sa=2)
code("末端 = (L1·cosθ1 + L2·cos(θ1+θ2), L1·sinθ1 + L2·sin(θ1+θ2))\n"
     "θ2 = ±acos[(r² − L1² − L2²)/(2·L1·L2)]\n"
     "θ1 = atan2(Y,X) − atan2(L2·sinθ2, L1 + L2·cosθ2)")

h2("3.2 旋转方向镜像")
para("实测俯视方向与数学正方向相反，故将 Y 分量取反，统一为「俯视顺时针为正」：", sa=2)
code("x = Xf\ny = −Yf        （FK 与 IK 同步）")
para("腕部方向与夹爪两指绘制也同步镜像。修正后 θ1=+30° 末端落在 (216.5, −125.0)，"
     "与实物顺时针转动一致。", sa=3)

# ---------- 四 ----------
h1("四、路径编程系统")

h2("4.1 取点与插补")
para("原「边动边记」采样会记录大量无效点（越界、跳变），改为取关键点后插补：", sa=2)
code("① 移到位置 → 选动作 → 取点\n② 重复取多个关键点\n"
     "③ 设插补步长（默认 2 mm）→ 生成路径\n④ 运行路径 / 存盘")
para("插补为笛卡尔直线：相邻点间按步长细分成密集点，末端走直线而非关节曲线。"
     "动作随每段末点携带，只在实际取点位置执行。", sa=3)

h2("4.2 执行器重写：分段连续运动")
para("原实现每个插补点都做「到位握手」，2 mm 一个点意味着每 2 mm 启停一次，"
     "表现为电机一顿一顿。新算法：", sa=2)
table(
    ["步骤", "做法"],
    [
        ["① 关节化", "每个 (X,Y,Z) 用 IKCart 反解成 (θ1,θ2,θ3)，保持腕部朝向不变"],
        ["② 切块", "每 16 点一块；任一轴换向或夹爪动作点处强制切块并停车"],
        ["③ 下发", "每块只发 1 组 V + 1 组 M（原来每点 8 条指令）"],
        ["④ 衔接", "块间不停车，靠固件 todo 累加保持连续，速度不衰减"],
    ],
    widths=[2.6, 13.0], fs=8.5)
table(
    ["指标", "原算法", "新算法"],
    [
        ["60 mm 路径启停次数", "约 30 次", "1 次"],
        ["指令数量", "30 点 × 8 = 240 条", "4 块 × 8 = 32 条"],
        ["运动形态", "锯齿状、抖动明显", "连续平滑"],
    ],
    widths=[5.0, 5.6, 5.6], fs=8.5)

h2("4.3 夹爪动作挂点")
para("每个取点可指定动作，执行到该点停稳后下发：", sa=2)
table(
    ["选项", "指令", "脉宽", "实际效果"],
    [
        ["动作 无", "—", "—", "到点不停留"],
        ["动作 展开 GO", "GO", "1650 µs", "夹爪张开（放置用）"],
        ["动作 收起 GC", "GC", "1350 µs", "夹爪夹紧（抓取用）"],
        ["动作 中位 GH", "GH", "1500 µs", "归中"],
    ],
    widths=[4.0, 2.4, 3.0, 6.6], fs=8.5)

# ---------- 五 ----------
h1("五、今日修复的缺陷（9 项）")
table(
    ["#", "现象", "根因", "修复"],
    [
        ["1", "端口选择后提示「端口不存在」",
         "下拉框存的是「COM10 · USB-SERIAL CH340」，用 -replace 截取端口名时字符编码不匹配，替换失败",
         "下拉框只存端口名，设备名另存哈希表仅用于日志"],
        ["2", "点动按钮完全无反应",
         "早先正则替换时误删了 θ1/θ2/θ3/z/回零/取当前点共 10 个事件绑定",
         "补回全部绑定，并在编辑后 grep 关键符号校验"],
        ["3", "取点点击后无反应",
         "AddPoint / Refresh-List / P2S 三个辅助函数被同一批替换删掉，点击抛异常被 WinForms 吞掉",
         "补回三个函数"],
        ["4", "路径运行只走前面一段",
         "采样点含大量越界点（r<50）与跳变点，反解失败后握手超时并中止整条路径",
         "任务执行改为跳过不可达点、超时不中止；采样侧加越界与跳变过滤"],
        ["5", "电机一顿一顿",
         "每个插补点都做到位握手，2 mm 一点即每次启停",
         "改为分段连续运动，只在换向与夹爪处停车"],
        ["6", "路径里的夹爪动作不响应",
         "取点后未作废旧路径，运行的仍是上一次生成的路径（带旧动作）",
         "AddPoint 时置 path=null，标签提示「路径未生成」"],
        ["7", "末端夹爪动作触发两次",
         "生成路径末尾重复附加了最后一个点",
         "删除重复附加"],
        ["8", "夹爪动作方向相反",
         "取点下拉写「动作 抓 GO」，但 GO 实际是舵机展开，语义歧义",
         "改为「展开 GO / 收起 GC / 中位 GH」，列表标记改 展/收/中"],
        ["9", "125% 缩放下按钮文字换行、数据显示重叠",
         "中文字体在高 DPI 下实际渲染更大",
         "缩短按钮文字、加宽控件、重排行距"],
    ],
    widths=[0.7, 4.4, 6.2, 5.0], fs=8)

# ---------- 六 ----------
h1("六、工程化与发布")

h2("6.1 连接健壮化")
bullet("端口列表通过 VID_1A86 只筛 CH340，蓝牙虚拟串口不再混入；新增「刷新」按钮。")
bullet("未连接时发指令会明确提示「⚠ 未连接串口，指令未发送」，不再静默失败。")
bullet("发送异常自动断开并恢复按钮状态。")
bullet("命名互斥体实现单实例，避免多个面板抢串口。")

h2("6.2 3D 实时渲染")
bullet("状态轮询 100 ms → 50 ms（20 fps）。")
bullet("双缓冲（反射设置 DoubleBuffered），消除换帧闪烁。")
bullet("姿态变化即重绘，静止时每 4 帧补画一次，兼顾流畅与开销。")

h2("6.3 发布 v1.0 控制软件")
table(
    ["内容", "说明"],
    [
        ["release/控制软件_v1.0/", "robot_panel.ps1、main.c、使用说明.md"],
        ["out/SCARA_控制软件_v1.0.zip", "可直接分发（约 30 KB）"],
        ["标签 v1.0-control", "可检出该版本"],
    ],
    widths=[6.4, 9.2], fs=8.5)
para("使用说明覆盖：包内文件、硬件连接与引脚映射、快速开始、标定参数、运动学模型、"
     "面板功能、串口指令表、标定方法、常见故障、安全要求，共十章。", sa=3)

h2("6.4 与远程分支整合")
para("远程出现了另一路开发（TMC2209 UART 版固件、门形轨迹规划器、交接文档）。处理原则：", sa=2)
bullet("固件与面板保留本地版本（基于 2026-11-30 实测标定）。")
bullet("远程 UART 版固件存档为 docs/参考_TMC_UART版固件_main.c.txt，避免成果丢失。")
bullet("门形轨迹规划器（Python）直接合并保留。")

# ---------- 七 ----------
h1("七、当前系统状态")

h2("7.1 标定（未变）")
table(
    ["轴", "换算", "软限位"],
    [
        ["θ1 底座", "13.333 步/°", "±120°"],
        ["θ2 第二臂", "1.111 步/°", "±120°"],
        ["θ3 腕部", "1.111 步/°", "±120°"],
        ["z 升降", "3200 步/mm", "0~170 mm"],
    ],
    widths=[4.4, 5.6, 5.6], fs=8.5)

h2("7.2 面板功能")
table(
    ["区域", "功能"],
    [
        ["顶部", "端口（仅 CH340）/ 刷新 / 连接 / 急停"],
        ["状态", "θ1/θ2/θ3/z、X/Y/R、急停状态"],
        ["目标", "直角坐标移动、关节角移动、直角→关节反解"],
        ["点动", "步长可选、各轴 ±、Z ±、回零位"],
        ["Z 区", "数字孪生滑块、目标移动、实测对齐、±0.1 微调"],
        ["夹爪", "展开/收起/中位/脉宽/状态"],
        ["3D", "拖动旋转、滚轮缩放、包络、轨迹预览、三轴数据"],
        ["Z 调速", "0.1~24 mm/s 实时，显示步/s、rpm、6cm 用时"],
        ["关节输入", "三轴独立移动、三轴同时、Z 全速"],
        ["轨迹", "示教、取点、生成路径、运行、存盘读盘"],
    ],
    widths=[2.6, 13.0], fs=8.5)

# ---------- 八 ----------
h1("八、遗留问题与明日计划")

h2("8.1 遗留")
table(
    ["#", "问题", "影响"],
    [
        ["1", "Z 轴仍有机械阻力", "高速堵转，需装配检查（丝杆润滑、联轴器同轴度）"],
        ["2", "无原点开关", "断电或卡死后基准失真，需人工对齐"],
        ["3", "第二臂/腕部分辨率 0.9°/步", "250 mm 处单步 3.9 mm，精度偏粗"],
        ["4", "拐角处仍要停车", "无速度前瞻，直线段之间会有停顿"],
        ["5", "TMC UART 未启用", "无法调电流、无 SpreadCycle、无 StallGuard 回零"],
    ],
    widths=[0.7, 5.4, 9.5], fs=8.5)

h2("8.2 明日计划")
bullet("加入速度前瞻（look-ahead）：拐角前提前减速而不停车，实现圆滑过渡。")
bullet("利用已合并的门形轨迹规划器，把门形轨迹接入面板「生成路径」。")
bullet("路径执行时实时比对孪生位置与目标，超差即报警停机。")
bullet("配合装配检查解决 Z 轴机械阻力，之后再恢复更高速度上限。")
bullet("考虑为大臂/小臂加装细分跳线到 1/16，提升末端精度。")

# ---------- 落款 ----------
doc.add_paragraph()
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
set_run(p.add_run("记录人：控制开发负责人          2026-12-01"), 9.5)

doc.save(OUT)
print("saved:", OUT)
