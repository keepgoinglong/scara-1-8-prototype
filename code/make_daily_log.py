# -*- coding: utf-8 -*-
"""make_daily_log.py -- 生成 2026-11-24 工作日志 Word 文档"""
import os
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, "..", "docs")
OUT = os.path.join(DOCS, "工作日志_20261124.docx")

doc = Document()

# ---------- 全局样式 ----------
st = doc.styles["Normal"]
st.font.name = "宋体"
st.font.size = Pt(10.5)
st.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
st.paragraph_format.line_spacing = 1.5
st.paragraph_format.space_after = Pt(3)

for sec in doc.sections:
    sec.top_margin = Cm(2.2)
    sec.bottom_margin = Cm(2.2)
    sec.left_margin = Cm(2.4)
    sec.right_margin = Cm(2.2)


def set_run(run, size=10.5, bold=False, color=None, name="宋体"):
    run.font.name = name
    run.font.size = Pt(size)
    run.bold = bold
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if color:
        run.font.color.rgb = color


def para(text, size=10.5, bold=False, align=None, space_before=0,
         space_after=3, color=None, indent=None):
    p = doc.add_paragraph()
    r = p.add_run(text)
    set_run(r, size, bold, color)
    if align is not None:
        p.alignment = align
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    if indent:
        p.paragraph_format.left_indent = Cm(indent)
    return p


def h1(text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    set_run(r, 14, True)
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(6)
    return p


def h2(text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    set_run(r, 11.5, True)
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(4)
    return p


def bullet(text, level=0):
    p = doc.add_paragraph()
    r = p.add_run(("• " if level == 0 else "– ") + text)
    set_run(r, 10.5)
    p.paragraph_format.left_indent = Cm(0.6 + 0.6 * level)
    p.paragraph_format.space_after = Pt(2)
    return p


def table(headers, rows, widths=None, font_size=9):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = t.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        set_run(r, font_size, True)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            r = p.add_run(str(v))
            set_run(r, font_size, False, None)
    if widths:
        for i, w in enumerate(widths):
            for row in t.rows:
                row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


# ---------- 标题 ----------
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("工 作 日 志")
set_run(r, 20, True)
p.paragraph_format.space_after = Pt(2)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("1/8 缩比 SCARA 样机 · 电控与运动调试")
set_run(r, 11, False)
p.paragraph_format.space_after = Pt(2)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("日期：2026 年 11 月 24 日    指导教师：郑荣业")
set_run(r, 10)
p.paragraph_format.space_after = Pt(10)

# ---------- 一、今日概要 ----------
h1("一、今日概要（一分钟版）")

para("今天把电控系统从「单轴能动」推进到「双轴联动出轨迹」，并查清了一次烧板事故的根本原因。核心结论如下：",
     space_after=4)

summary = [
    ("目标达成", "J2 底座回转与 J3 升降完成联调，成功在圆柱面画出 8 字轨迹（底座 ±60°、升降 90±30 mm，40 秒 2 个 8 字）。"),
    ("精度达标", "Z 轴单向定位精度 0.04%（50 mm 误差 0.02 mm），回程差 0.048 mm，10 次往返精确回零，有效行程 184 mm 已标定。"),
    ("事故查明", "上午烧毁 1 片 TMC2209，根因是面包板内部 PA0/PA1 短路导致两路 STEP 互顶；面包板已更换，信号线改为直连。"),
    ("固件修复", "今日迭代 5 版固件，修掉 9 个故障，含 2 个由我引入的 GPIO 配置错误（MS1/MS2 与 PC13 被误配为输入）。"),
    ("规范确立", "明确「烧录、复位、插拔信号线时必须断开 24 V」，这是今天两次险情的共同根因。"),
]
for k, v in summary:
    p = doc.add_paragraph()
    r = p.add_run("【" + k + "】")
    set_run(r, 10.5, True)
    r2 = p.add_run(v)
    set_run(r2, 10.5)
    p.paragraph_format.left_indent = Cm(0.5)
    p.paragraph_format.space_after = Pt(3)

# ---------- 二、完成的工作 ----------
h1("二、今日完成的工作")

h2("2.1 硬件")
bullet("完成 J2 底座回转驱动器的接线、Vref 标定（1.5 V）与首次使能验证。")
bullet("J3 升降 Vref 调整为 1.3 V（原 0.9 V，电流仅为额定 39%，是此前「出力不足」的主因之一）。")
bullet("梳理电源架构：24 V 只进驱动器 VM，3.3 V 只供 VIO，逻辑地与功率地在电源出口单点汇合。")
bullet("EN 改为硬件接地（串联急停常闭触点），固件不再驱动该引脚，避免与地线冲突。")
bullet("更换面包板，信号线改为从 Blue Pill 排针直连驱动器，不再经面包板。")

h2("2.2 固件（今日 5 个版本）")
table(
    ["版本特征", "解决的问题"],
    [
        ["三轴化（J1/J2/J3）", "单轴固件扩展为三轴独立定位，新增 M1/M2/M3、V1/V2/V3 指令"],
        ["SQ 脉冲自检", "新增 SQ<轴> <hz>，输出 50% 占空比方波，用万用表即可判断某轴是否在发脉冲"],
        ["收尾逻辑修正", "剩余 1~2 步时 f_tgt 被刹车逻辑置零后无法再增，造成死锁；改为仅在 f_tgt 归零时强推爬行频率"],
        ["1 ms tick 补偿", "主循环被 printf 阻塞时丢失的规划节拍未补执行，导致「速度设得越高反而越慢」；改为计数补偿"],
        ["安全初始化", "新增 Pins_Safe_Init()，复位后第一时间把 STEP/DIR 配成输入下拉，避免芯片 halt 期间引脚悬空拾噪"],
        ["EN 硬件模式", "EN 引脚改浮空输入，E 指令只置软件标志，消除与硬件接地的电平冲突"],
        ["MS1/MS2 与 PC13 修复", "二者被误继承为输入浮空模式，导致细分设置失效、指示灯不亮"],
    ],
    widths=[4.5, 11.5])

h2("2.3 运动学")
bullet("机型确认修正：整机为 RPRR（3R1P）四自由度，仅 Z 轴使用丝杆，两臂为直驱关节。")
bullet("给出完整反解：θ₁=atan2(y,x)，r=√(x²+y²)，θ₃=−arccos[(r²−L₁²−L₂²)/(2L₁L₂)]，θ₂=−atan2(L₂sinθ₃, L₁+L₂cosθ₃)。")
bullet("L₁=150 mm、L₂=100 mm，工作空间半径 50～250 mm。")
bullet("脉冲换算：底座 26.667 步/°（3:1 同步带）、大臂 8.889 步/°、升降 1600 步/mm。")

h2("2.4 测试与标定")
bullet("Z 轴往返测试：20 mm×3、50 mm×2、100 mm×1，全部精确归零。")
bullet("Z 轴回程差：采用「5 次换向放大法」，累计 0.24 mm，单次 0.048 mm。")
bullet("J2 底座：小角度摆动（6°/30°）与 3 轮往返，角度误差为 0 步，同步带无打滑。")
bullet("双轴联动：8 字轨迹两轮，频率比 1:2，收尾回正后底座 0.00°、升降 90.02 mm。")

# ---------- 三、实测数据 ----------
h1("三、实测数据")

h2("3.1 Z 轴升降（J3）")
table(
    ["指标", "实测值", "说明"],
    [
        ["单向定位精度", "0.04 %", "命令 50 mm，实测 49.98 mm"],
        ["回程差", "0.048 mm", "5 次换向累计 0.24 mm"],
        ["重复性", "0 步", "10 次往返净位移为零"],
        ["单步分辨率", "0.625 µm", "1/16 细分、1600 步/mm"],
        ["有效行程", "184 mm", "总高 240 − 上下联轴器各 10 − 臂厚 36"],
        ["软限位", "0 ～ +174 mm", "零点取底部上方 10 mm"],
        ["稳定速度", "2.5 mm/s", "V=4000；上限 10 mm/s（V=16000）"],
        ["丝杆推力余量", "约 23 倍", "T8×2、效率 0.40、0.365 N·m 时 459 N"],
    ],
    widths=[3.6, 3.0, 9.4])

h2("3.2 底座回转（J2）")
table(
    ["指标", "数值", "说明"],
    [
        ["传动比", "3:1", "同步带，电机 3 圈 / 输出 1 圈"],
        ["脉冲当量", "26.667 步/°", "9600 步/圈"],
        ["角度分辨率", "0.0375 °/步", "末端 250 mm 处约 0.16 mm"],
        ["摆动幅度", "±60 °", "8 字演示参数"],
        ["同步带表现", "无打滑", "3 轮往返时间波动 < 0.1 s"],
    ],
    widths=[3.6, 3.0, 9.4])

# ---------- 四、故障与处理 ----------
h1("四、故障记录与处理")

table(
    ["#", "现象", "根本原因", "处理"],
    [
        ["1", "TMC2209 芯片烧毁", "面包板内部 PA0/PA1 短路，两路推挽输出互顶，STEP 电平错乱致驱动器长期异常导通", "更换面包板；信号线直连；增加断电测通断环节"],
        ["2", "板上灯微弱、端口掉线", "5 V 与地误接到 STM32 的 3.3 V 与地，3.3 V 轨被抬到 4.3 V", "纠正接线；改由多路电源模块单独供 5 V"],
        ["3", "串口能打开但零回传", "CH340 的 TXD/RXD 与 PA9/PA10 接反", "对调两根线"],
        ["4", "EN 拉不低、电机无保持力", "TMC 的 VIO 接 5 V，EN 被上拉至 4.9 V", "VIO 改接 3.3 V；EN 改硬件接地"],
        ["5", "串口连接坏端口时界面卡死", "代码对失败端口重试 6 次，蓝牙串口每次超时 5.1 s", "端口列表只保留 CH340；增加存在性预检；重试减为 2 次"],
        ["6", "烧录后底座自行旋转", "芯片处于 halt，PA1 高阻，STEP 线拾取噪声被当作脉冲", "新增 Pins_Safe_Init 下拉；规范要求烧录时断 24 V"],
        ["7", "剩 2 步走不完", "刹车逻辑把 f_tgt 置零后，爬行补偿只改 f_tgt 不改 f_cur，形成死锁", "改为在 f_tgt 归零且仍有剩余步数时强推 f_cur"],
        ["8", "速度设得越高反而越慢", "主循环被串口输出阻塞时，1 ms 规划节拍丢失且不补执行", "中断累加 tick_pend，主循环补执行欠账节拍"],
        ["9", "PC13 指示灯不亮、细分异常", "EN 改为浮空后，后续 GPIO_Init 继承了该模式，MS1/MS2 与 PC13 被误配为输入", "显式指定各引脚模式"],
    ],
    widths=[0.8, 3.6, 6.6, 5.0], font_size=8.5)

# ---------- 五、经验与规范 ----------
h1("五、经验与操作规范")

h2("5.1 安全规范（今日两次险情的共同根因）")
para("两次险情（烧板、乱转）本质相同：24 V 带电时，信号线状态不可控。因此确立以下硬性要求：", space_after=3)
bullet("烧录、复位、插拔任何信号线或电机线时，必须断开 24 V。")
bullet("上电顺序：先逻辑 3.3 V → 确认串口有回执 → 再上 24 V → 最后发使能与运动指令。")
bullet("断电顺序相反：先断 24 V，再断逻辑。")
bullet("首次给新驱动器上 24 V 时，使用限流电源、串联灯泡或先降压到 12 V 试。")
bullet("每个 STEP 输入端建议并 10 kΩ 下拉电阻，作为软件兜底之外的硬件保证。")

h2("5.2 测量方法的纠正")
table(
    ["错误做法", "结果", "正确做法"],
    [
        ["通电时用电阻档量两引脚", "读到 0 Ω，误判为短路", "断电后用电阻档量；引脚间应为几十至上百 kΩ"],
        ["通电量两输出脚通断", "万用表蜂鸣，误判为短路", "属 ESD 二极管经电源轨形成的通路，正常现象"],
        ["用示波器判断有无脉冲", "设备不便", "用 SQ 指令输出 50% 占空比方波，万用表直流档读 1.65 V 即可判定"],
    ],
    widths=[5.0, 5.0, 6.0], font_size=9)

h2("5.3 布线与配电原则")
bullet("面包板只承担逻辑信号与小电流分发（VIO、MS、EN、逻辑地），24 V 与电机线一律直连端子。")
bullet("每个驱动器 VM 就近并联 100 µF，电源出口并联 1000 µF。")
bullet("逻辑地与功率地只在电源出口汇合一次，避免电机电流流经逻辑地。")
bullet("信号线与动力线分开捆扎，间距 20 mm 以上。")

# ---------- 六、遗留问题 ----------
h1("六、遗留问题")

table(
    ["#", "问题", "影响", "计划"],
    [
        ["1", "J1 大臂尚未接线", "无法做完整的 3R1P 定位", "明日接入 PA0/PB0"],
        ["2", "J4 小臂驱动器缺失（一片已烧）", "小臂角度只能锁定为常数", "采购补件，或先按锁定 θ₃ 的降维方案"],
        ["3", "控制面板反解仍为旧模型", "面板的 x/y/z 换算不适用于 RPRR", "按 RPRR 四自由度重写面板"],
        ["4", "同步带回程差未测", "影响底座双向定位精度", "用换向放大法测量"],
        ["5", "上电瞬间 1000 µF 冲击", "电源限流保护，偶发启动不稳", "减小电容或加软启动"],
        ["6", "面包板 MS2 被焊死在 GND", "细分无法切到 1/16 之外", "可接受，实测仍为 1600 步/mm"],
    ],
    widths=[0.8, 5.0, 5.2, 5.0], font_size=9)

# ---------- 七、明日计划 ----------
h1("七、明日计划")
bullet("接入 J1 大臂（STEP=PA0、DIR=PB0），验证方向与脉冲当量。")
bullet("按 RPRR 模型重写控制面板：直角坐标输入 → 反解 → 三轴脉冲，含点动、寸动、轨迹编程。")
bullet("测量底座同步带回程差，评估是否需要反向间隙补偿。")
bullet("若补件到货，接入 J4 小臂，完成完整四自由度。")
bullet("把今日测试数据与图纸整理进过程性报告。")

# ---------- 落款 ----------
doc.add_paragraph()
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
r = p.add_run("记录人：控制开发负责人          2026-11-24 23:40")
set_run(r, 9.5)

doc.save(OUT)
print("saved:", OUT)
