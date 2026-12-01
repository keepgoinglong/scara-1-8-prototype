# -*- coding: utf-8 -*-
"""make_daily_log_1130.py -- 2026-11-30 工作日志"""
import os
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, "..", "docs")
OUT = os.path.join(DOCS, "工作日志_20261130.docx")

doc = Document()
st = doc.styles["Normal"]
st.font.name = "宋体"
st.font.size = Pt(10.5)
st.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
st.paragraph_format.line_spacing = 1.5
st.paragraph_format.space_after = Pt(3)

for sec in doc.sections:
    sec.top_margin = Cm(2.2); sec.bottom_margin = Cm(2.2)
    sec.left_margin = Cm(2.4); sec.right_margin = Cm(2.2)


def set_run(run, size=10.5, bold=False):
    run.font.name = "宋体"; run.font.size = Pt(size); run.bold = bold
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")


def para(text, size=10.5, bold=False, align=None, space_after=3, indent=None):
    p = doc.add_paragraph(); r = p.add_run(text); set_run(r, size, bold)
    if align is not None: p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    if indent: p.paragraph_format.left_indent = Cm(indent)
    return p


def h1(text):
    p = doc.add_paragraph(); r = p.add_run(text); set_run(r, 14, True)
    p.paragraph_format.space_before = Pt(12); p.paragraph_format.space_after = Pt(6)
    return p


def h2(text):
    p = doc.add_paragraph(); r = p.add_run(text); set_run(r, 11.5, True)
    p.paragraph_format.space_before = Pt(8); p.paragraph_format.space_after = Pt(4)
    return p


def bullet(text):
    p = doc.add_paragraph(); r = p.add_run("• " + text); set_run(r, 10.5)
    p.paragraph_format.left_indent = Cm(0.6); p.paragraph_format.space_after = Pt(2)
    return p


def code(text):
    p = doc.add_paragraph(); r = p.add_run(text)
    r.font.name = "Consolas"; r.font.size = Pt(9)
    p.paragraph_format.left_indent = Cm(0.8)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.15
    return p


def table(headers, rows, widths=None, font_size=9):
    t = doc.add_table(rows=1, cols=len(headers)); t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, hh in enumerate(headers):
        c = t.rows[0].cells[i]; c.text = ""
        p = c.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(hh); set_run(r, font_size, True)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            r = cells[i].paragraphs[0].add_run(str(v)); set_run(r, font_size)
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
r = p.add_run("1/8 缩比 SCARA 样机 · 四轴标定与数字孪生系统"); set_run(r, 11)
p.paragraph_format.space_after = Pt(2)
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("日期：2026 年 11 月 30 日    指导教师：郑荣业"); set_run(r, 10)
p.paragraph_format.space_after = Pt(10)

# ---------- 一、概要 ----------
h1("一、今日概要（一分钟版）")
para("今天完成四轴精确标定，建成了带自校准能力的数字孪生面板，并清掉了长期困扰的"
     "「莫名不动」问题——追查发现全部来自软件，不是硬件。", space_after=4)

summary = [
    ("标定完成", "四轴实测：大臂/小臂 1.111 步/°、底座 13.333 步/°、升降 3200 步/mm，全部写进固件与面板。"),
    ("Z 轴真相", "细分被改成 1/32（6400 步/圈），导致「命令 10 mm 只走 2 mm」。这是今天所有 Z 轴怪现象的总根源。"),
    ("数字孪生", "面板新增 3D 等轴测实时视图 + 位置数字孪生 + 实测对齐，可在软件里「看见」机器人的姿态并随时校准基准。"),
    ("8 个软件缺陷", "轴号映射错位、判零求和误判、使能门禁锁死、限位不分方向、排队不校验限位等全部修复。"),
    ("工程化", "代码已推送 GitHub（SSH-443），README 含完整标定表、速度上限与已知限制。"),
]
for k, v in summary:
    p = doc.add_paragraph()
    r = p.add_run("【" + k + "】"); set_run(r, 10.5, True)
    r2 = p.add_run(v); set_run(r2, 10.5)
    p.paragraph_format.left_indent = Cm(0.5); p.paragraph_format.space_after = Pt(3)

# ---------- 二、标定 ----------
h1("二、四轴精确标定")
para("标定方法：给一条已知步数的指令，用角度尺/卡尺测出实际位移，反算步距。", space_after=4)

table(
    ["轴", "测试指令", "实测结果", "换算", "步/圈", "细分/传动"],
    [
        ["J1 大臂", "M1 100", "90°", "1.111 步/°", "400", "1/2 直驱"],
        ["J2 底座", "M2 600", "45°", "13.333 步/°", "4800", "1/8 × 3:1 同步带"],
        ["J3 升降", "M3 12800", "电机 2 圈", "3200 步/mm", "6400", "1/32，T8×2"],
        ["J4 小臂", "M4 100", "90°", "1.111 步/°", "400", "1/2 直驱"],
    ],
    widths=[2.2, 3.0, 2.8, 3.2, 2.2, 4.4], font_size=8.5)

para("分辨率：底座 0.075°/步；大臂、小臂 0.9°/步；升降 0.31 µm/步。", space_after=4)
para("软限位：J1/J4 ±133 步（±120°）；J2 ±1600 步（±120°）；Z 0~544000 步（0~170 mm）。", space_after=3)

h2("2.1 Z 轴细分漂移的发现过程")
para("现象：面板命令上升 10 mm，实际只走 2.8 mm；两次共 16000 步只走 5.5 mm。", space_after=3)
para("排查：先怀疑机械打滑，于是让电机走 12800 步并观察电机轴转了几圈——实测只有 2 圈。", space_after=3)
code("12800 步 ÷ 2 圈 = 6400 步/圈\n6400 ÷ 200（整步）= 32  →  1/32 细分\n6400 ÷ 2 mm 导程 = 3200 步/mm")
para("验算：8000 步 ÷ 3200 = 2.5 mm（实测 2.8）；16000 步 ÷ 3200 = 5.0 mm（实测 5.5），"
     "偏差均来自目视/卡尺误差，比例完全吻合。", space_after=3)
para("结论：细分在下午重接线缆时被改动（MS 跳线），从 1/8 变成 1/32，"
     "所有距离换算需乘以 4。这也解释了「6 cm 要走 10 秒」——实际只走了 1.5 cm。", space_after=3)

h2("2.2 机械堵转的定性")
para("现象：Z 轴在高速或某些行程段出现明显阻力、异响，甚至停转；而固件位置计数始终正常累加、"
     "指令也正常接受（无 ERR 返回）。", space_after=3)
para("排查过程：先排除软件层——指令被正确解析、步数被正确累加、位置计数与实际脉冲一致；"
     "再排除电控层——驱动器无过流报警、母线电压稳定、电流设定正常。"
     "最终判定为机械阻力问题，与软件和电控无关。", space_after=3)
para("已采取临时措施：对丝杆与导轨加注硅油润滑，阻力明显下降，可继续完成今天的标定工作。", space_after=3)
para("处理计划：该项不在今天的范围内彻底解决，留到装配检查阶段统一处理，重点检查：", space_after=2)
bullet("丝杆润滑状态，是否有异物、毛刺；")
bullet("联轴器两端同轴度（偏心会引起周期性顿挫，转速越高越明显）；")
bullet("螺母座与导轨的平行度、预紧是否过大；")
bullet("丝杆中段是否有轻微弯曲（表现为某个固定行程段阻力突增）。")
para("说明：硅油只降低摩擦、改善短期手感，不能替代装配精度的检查与修正。"
     "在装配问题解决前，Z 轴速度上限不宜按电机能力取满，应留足余量。", space_after=3)
# ---------- 三、缺陷 ----------
h1("三、今日修复的软件缺陷（8 项）")
table(
    ["#", "缺陷", "后果", "修复"],
    [
        ["1", "速度指令 V1..V4 与轴号错位\n（底座发 V1、升降发 V4）",
         "升降拿到小臂的速度 50 步/s\n= 0.06 mm/s，慢 160 倍",
         "引入 AX_ARM1/AX_BASE/AX_Z/AX_ARM2\n常量，全部按常量拼接指令"],
        ["2", "多轴判零用 d1+d2+d3+d4 求和",
         "一正一负抵消时误判「已在目标」", "改为逐轴判零"],
        ["3", "急停按钮发 E 0 → enabled=0\n且规划器有 if(!enabled) 门禁",
         "todo 疯狂累积到 55 万步，\n电机完全不动且无法恢复",
         "删除软件使能门禁；\n急停只发 S；E0 仅清指令"],
        ["4", "运行层限位不分方向",
         "停在限位上后，反方向指令\n被立即清零 → 永久锁死",
         "改为方向敏感：只有继续\n朝越界方向才刹车"],
        ["5", "排队累加时跳过限位检查",
         "连点可能累积越界", "用「位置+剩余+增量」判断"],
        ["6", "M 指令在运动中直接换向",
         "高速反向丢步", "改为累加排队，依次走完"],
        ["7", "Pins_Safe_Init 漏配第 4 轴",
         "烧录瞬间 PA3/PB11 悬空拾噪", "四轴全部下拉"],
        ["8", "面板多实例抢串口 / 窗口高于屏幕",
         "「链路断了」、底部控件看不见",
         "命名互斥体单实例；\n窗口高度适配工作区"],
    ],
    widths=[0.7, 5.4, 5.4, 5.2], font_size=8)

# ---------- 四、数字孪生 ----------
h1("四、数字孪生系统（重点）")

h2("4.1 它是什么")
para("数字孪生是面板右侧的 3D 实时视图：它根据固件里各轴的位置计数，实时推算出机械臂的空间姿态，"
     "并用等轴测投影画出来。屏幕上看到的姿态，就是「控制器认为机器人现在在哪」。", space_after=4)
para("关键认识：本机是开环系统，没有编码器。所以数字孪生反映的是「脉冲累计结果」，"
     "不是「实测位置」。当发生丢步时，孪生与现实就会分离——这正是需要一个「实测对齐」通道的原因。", space_after=3)

h2("4.2 数据链路")
code("固件 position 计数器\n   │  （K 紧凑状态：K p1 p2 p3 p4 en，约 20 字符）\n   ▼\n面板每 100 ms 非阻塞读取\n   │\n   ▼\n单位换算（步 → 度 / mm）\n   │\n   ▼\n正运动学（关节角 → 末端坐标）\n   │\n   ▼\n等轴测投影（3D → 屏幕 2D）\n   │\n   ▼\nGDI+ 绘制位图 → PictureBox")

h2("4.3 三层数学模型")
para("① 单位换算层。各轴步距不同，先统一到物理量：", space_after=2)
code("θ1 = p1 / 13.333      （底座，度）\nθ2 = p2 / 1.111       （大臂，度）\nz  = p3 / 3200        （升降，mm）\nθ3 = p4 / 1.111       （小臂，度）")

para("② 正运动学层。末端半径与平面坐标：", space_after=2)
code("r = L1·cosθ2 + L2·cos(θ2+θ3)        L1 = 150 mm, L2 = 100 mm\nX = r·cosθ1\nY = r·sinθ1\nZ = z")
para("关节角带符号，θ2、θ3 反向为正；因此 r 可以是负值，表示臂甩到反方向。", space_after=3)

para("③ 投影层。等轴测（isometric）投影把三维点压到二维屏幕：", space_after=2)
code("sx = cx + (X - Y) · 0.866 · S\nsy = cy + ((X + Y)/2 - Z) · S")
para("其中 S 为自适应比例尺（取 min(宽/470, 高/450)），cx、cy 为投影中心。"
     "0.866 是 cos30°，0.5 是 sin30°——这是标准等轴测的两个系数。", space_after=3)

h2("4.4 画面构成")
table(
    ["元素", "含义", "数据来源"],
    [
        ["地面网格（50 mm 间距）", "空间尺度参考", "固定几何"],
        ["基座椭圆", "底座回转中心与回转平面", "(0,0,0) 投影"],
        ["灰色立柱", "升降高度，长度 = z", "(0,0,0) → (0,0,z)"],
        ["橙色线段", "大臂，长度 = L1·cosθ2", "θ2"],
        ["蓝色线段", "小臂，末端到关节 2", "θ2 + θ3"],
        ["黄色圆点", "末端执行器位置", "(X, Y, z)"],
        ["白色圆点", "肘关节", "L1·cosθ2 处"],
        ["左侧文字", "θ1/θ2/θ3/z/r/X/Y 实时值", "换算结果"],
        ["底部色条", "50 mm 标尺", "投影同一个点"],
    ],
    widths=[5.0, 6.0, 5.0], font_size=8.5)

h2("4.5 性能设计：只在姿态变化时重绘")
para("位图重建约 5 ms，如果每 100 ms 无条件重建，会持续占用 CPU 并造成闪烁。"
     "因此把「姿态字符串」作为缓存键：", space_after=2)
code('$pose = "θ1|θ2|θ3|z"\nif ($pose -ne $script:lastPose) { 重绘 }')
para("静止时几乎零开销，运动时才按帧更新。", space_after=3)

h2("4.6 双向同步：孪生不只用来「看」")
para("单向显示只能发现问题，不能修正问题。因此增加了一条反向通道——实测对齐：", space_after=3)
table(
    ["方向", "机制", "指令", "作用"],
    [
        ["控制器 → 孪生", "每 100 ms 读 K 状态", "K", "显示当前姿态"],
        ["物理 → 控制器", "填入卡尺实测值后点「对齐」", "X3 <mm×3200>", "强制改写位置计数，不产生运动"],
        ["控制器 → 物理", "目标位置 / 微调", "M3 <步>", "实际驱动升降"],
    ],
    widths=[3.4, 5.2, 3.6, 5.8], font_size=8.5)
para("这条反向通道解决了一个开环系统的根本问题：计数一旦失真（丢步、卡死、复位），"
     "整个坐标系都会错。有了 X 指令，只要用卡尺量一次、点一下，基准立刻恢复，"
     "不必重烧固件、也不必断电重来。", space_after=3)

h2("4.7 位置数字孪生滑块")
para("Z 区左侧的滑块是只读的——它跟随实际位置，不可拖动。这与「调速滑块」「目标输入框」"
     "形成三类不同语义的控件：", space_after=3)
table(
    ["控件", "语义", "是否驱动电机"],
    [
        ["数字孪生滑块 + 大数字", "显示当前实际位置", "否（只读）"],
        ["目标框 + 移动", "命令走到指定位置", "是"],
        ["实测框 + 对齐", "校准控制器基准", "否（只改计数）"],
        ["调速滑块", "实时改速度上限", "否（改参数）"],
        ["±0.1 微调", "相对移动 0.1 mm", "是"],
    ],
    widths=[5.0, 5.5, 5.5], font_size=8.5)

h2("4.8 目前的局限")
bullet("显示的是「控制器认为的位置」，不是实测位置；丢步时孪生与现实会分离。")
bullet("没有碰撞检测、没有工作空间边界提示，臂超出可达范围时只是画到画外。")
bullet("投影是固定视角的等轴测，不能旋转/缩放。")
bullet("只画了连杆骨架，没有壳体、线缆、夹爪的实际外形。")

# ---------- 五、面板功能 ----------
h1("五、控制面板功能清单（截至今日）")
table(
    ["区域", "功能", "指令"],
    [
        ["顶部", "串口选择/连接、急停", "— / S"],
        ["关节区", "θ1/θ2/θ3 各自输入角度并单轴移动", "V<n>/M<n>"],
        ["关节区", "三轴同时到位（时间协调）", "V1..V4 + M1/M2/M4"],
        ["关节区", "Z 全速开关（升降不参与协调）", "A3/V3 + M3"],
        ["Z 区", "数字孪生滑块（只读）+ 位置显示", "K"],
        ["Z 区", "目标 mm 移动 / 回零", "A3/V3/M3"],
        ["Z 区", "实测 mm 对齐固件", "X3 <步>"],
        ["Z 区", "±0.1 mm 微调", "M3 ±320"],
        ["Z 调速区", "0.1~24 mm/s 实时调速，显示步/s、rpm、6cm 用时", "A3/V3"],
        ["夹爪区", "展开 / 收起 / 中位 / 发脉宽 / 状态", "GO/GC/GH/W/Q"],
        ["3D 区", "等轴测实时姿态", "K"],
        ["日志区", "指令与应答流水", "—"],
    ],
    widths=[2.4, 10.4, 5.2], font_size=8.5)

# ---------- 六、速度 ----------
h1("六、Z 轴速度数据（实测）")
table(
    ["设定速度", "步率", "电机转速", "40 mm 用时", "实测平均"],
    [
        ["10 mm/s", "32000 步/s", "300 rpm", "—", "—"],
        ["12 mm/s", "38400 步/s", "360 rpm", "约 3.8 s", "10.5 mm/s"],
        ["15 mm/s", "48000 步/s", "450 rpm", "约 3.3 s", "12.0 mm/s"],
        ["18.8 mm/s", "60000 步/s", "563 rpm", "3.34 s", "12.05 mm/s"],
        ["20 mm/s", "64000 步/s", "600 rpm", "3.32 s", "12.08 mm/s"],
    ],
    widths=[3.0, 3.4, 3.0, 3.4, 3.4], font_size=8.5)
para("注：上表 15 mm/s 以上的转数是按 1/8 细分测得的转速；细分为 1/32 后，相同 mm/s "
     "对应的步率与转速都变为 4 倍，因此当前 12 mm/s 已是 360 rpm。", space_after=3)
para("丢步判定：18.8 mm/s 下 400 mm 行程漂移约 0.1 mm（0.025%），12 mm/s 下同样行程漂移可忽略。", space_after=3)

# ---------- 七、遗留 ----------
h1("七、遗留问题")
table(
    ["#", "问题", "影响", "计划"],
    [
        ["1", "无原点开关", "断电或卡死后基准失真，需人工对齐", "加微动开关接 PB12，固件做回零"],
        ["2", "大臂/小臂细分仅 1/2（0.9°/步）", "250 mm 处单步误差 3.9 mm", "改为 1/16，精度可到 0.49 mm"],
        ["3", "四轴细分不一致且会被人改动", "换算全错，排查耗时", "模块上标注细分值并拍照留档"],
        ["4", "Z 轴存在机械阻力（非软件/电控）", "高速堵转失步；已加硅油临时润滑", "装配检查时处理：丝杆润滑、联轴器同轴度、螺母座平行度、丝杆弯曲"],
        ["5", "轨迹回放固定延时 1500 ms", "长距离会提前下发下一点", "改为等待 T=0 的到位握手"],
        ["6", "数字孪生不显示工作空间边界", "看不出能否到达", "画可达域包络"],
    ],
    widths=[0.7, 4.6, 5.4, 5.2], font_size=8.5)

# ---------- 八、明日 ----------
h1("八、明日计划")
h2("8.1 细化数字孪生")
bullet("把固定视角改为可旋转/缩放，便于观察俯视与侧视。")
bullet("叠加工作空间包络（r = 50~250 mm 的空心圆环）与关节软限位警示色。")
bullet("增加轨迹预览：把即将执行的点位连成折线，先画后动。")
bullet("把「孪生位置」与「实测位置」做成两条记录，偏差超过阈值时高亮提示。")
bullet("加入实时偏差读数，为后续加装原点开关/编码器做接口预留。")

h2("8.2 路径编程系统")
bullet("点位编程：记录当前关节角/直角坐标为一个点，按顺序连成路径。")
bullet("直线插补：笛卡尔直线，按 1 mm 步长离散后逐点反解，末端走直线而不是关节空间曲线。")
bullet("圆弧插补：三点定圆，离散后执行。")
bullet("速度与过渡：每段可设速度、加速度，拐角可选「精确到位」或「圆滑过渡」。")
bullet("夹爪动作嵌入路径：在指定点插入 GO/GC。")
bullet("路径存盘与回放：保存为文本格式（点位+关节角+动作），支持单步、连续、循环执行。")
bullet("执行时实时比对数字孪生位置与目标点，超差（丢步）则报警停机。")

h2("8.3 硬件改进")
bullet("给 Z 与底座加原点开关，实现上电自动回零（解决遗留问题 1）。")
bullet("把大臂/小臂细分改到 1/16，提升末端精度（遗留问题 2）。")

# ---------- 落款 ----------
doc.add_paragraph()
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
r = p.add_run("记录人：控制开发负责人          2026-11-30")
set_run(r, 9.5)

doc.save(OUT)
print("saved:", OUT)
