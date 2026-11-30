# -*- coding: utf-8 -*-
"""make_daily_log_1125.py -- 2026-11-25 工作日志"""
import os
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, "..", "docs")
OUT = os.path.join(DOCS, "工作日志_20261125.docx")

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


def set_run(run, size=10.5, bold=False, color=None):
    run.font.name = "宋体"; run.font.size = Pt(size); run.bold = bold
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    if color: run.font.color.rgb = color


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


def table(headers, rows, widths=None, font_size=9):
    t = doc.add_table(rows=1, cols=len(headers)); t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]; c.text = ""
        p = c.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h); set_run(r, font_size, True)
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
r = p.add_run("1/8 缩比 SCARA 样机 · 四轴 + 夹爪联调"); set_run(r, 11)
p.paragraph_format.space_after = Pt(2)
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("日期：2026 年 11 月 25 日    指导教师：郑荣业"); set_run(r, 10)
p.paragraph_format.space_after = Pt(10)

# ---------- 一、概要 ----------
h1("一、今日概要（一分钟版）")
para("今天把系统从「双轴能动」推进到「四轴 + 夹爪全部可控」，并纠正了两个关键的标定错误。", space_after=4)

summary = [
    ("机构达成", "J4 小臂接入，四轴（底座/大臂/小臂/升降）+ 舵机夹爪全部可独立驱动并通过带载测试。"),
    ("标定纠错", "J2 底座实测 80 步/°（28800 步/圈，减速比 9:1 而非 3:1）；J1/J4 为 1/4 细分（800 步/圈），与 J3 不同。"),
    ("运动规划重写", "修掉 3 个致命 bug：爬行逻辑劫持减速段（50 步/s 爬 200 秒）、1 ms 节拍丢失、加速度整数截断。"),
    ("安全限位", "四轴全部加软限位：J1 ±119°、J2 ±87.5°、J4 ±119°、z 0~174 mm，指令层与运行层双重保护。"),
    ("无线桥接", "ESP32-C3 桥接固件与手机网页控制台写完，本机缺 Arduino 工具链，烧录延后。"),
]
for k, v in summary:
    p = doc.add_paragraph()
    r = p.add_run("【" + k + "】"); set_run(r, 10.5, True)
    r2 = p.add_run(v); set_run(r2, 10.5)
    p.paragraph_format.left_indent = Cm(0.5); p.paragraph_format.space_after = Pt(3)

# ---------- 二、完成的工作 ----------
h1("二、今日完成的工作")

h2("2.1 J1 大臂调试与标定")
bullet("接线 PA0/PB0，Vref 调至 1.34 V，使能与点动正常。")
bullet("标定：发 400 步实测 180°，得 800 步/圈（1/4 细分）、2.222 步/°，俯视逆时针为正。")
bullet("往返重复性：±400 步循环 5 次，计数全部精确归零。")
bullet("发现 J1 与 J3 细分不同（1/4 与 1/16），原因是各模块 MS 脚配置不一致。")

h2("2.2 J2 底座重新标定（重要修正）")
bullet("原假设 26.667 步/°（9600 步/圈）与实际不符：2400 步实测仅 30°。")
bullet("重标定：2400 步 = 30°，得 80 步/°、28800 步/圈，反推减速比为 9:1（非 3:1）。")
bullet("底座分辨率因此提升到 0.0125°/步，是全系统最精密的轴（末端 250 mm 处约 0.055 mm）。")
bullet("限位改为 ±7000 步（±87.5°），并做越限拒绝测试：发送越界指令返回 ERR J2 limit。")

h2("2.3 J4 小臂接入（四轴完成）")
bullet("固件由 3 轴扩到 4 轴，新增 M4 指令与 PA3/PB11 引脚。")
bullet("标定：400 步 = 180°，800 步/圈（1/4），与 J1 一致。")
bullet("机械限位 ±120°，软限位取 ±265 步（±119.25°）。")

h2("2.4 末端执行器（夹爪）合并进 F103")
bullet("原执行器是独立的 STM32F407 工程，用 TIM1_CH1/PA8 出 50 Hz PWM 控制舵机。")
bullet("移植到本板：同样用 PA8（TIM1_CH1），50 Hz、1 MHz 计数、500~2500 µs。")
bullet("确认夹爪是位置舵机：1650 µs 展开、1350 µs 收起、1500 µs 中位。")
bullet("新增 GO / GC / GH 命令，脉宽按 3 µs/10 ms 平滑渐变（300 µs 行程约 1 秒），避免突然弹动。")
bullet("保留 W<us> 直接发脉宽用于标定；QF 可关闭 PWM 卸力。")

h2("2.5 运动规划重写")
table(
    ["修复项", "原问题", "后果", "新做法"],
    [
        ["减速段", "刹车时把目标速度一键清零，随后爬行补偿立刻接管",
         "剩余 10000 步以 50 步/s 爬行，耗时 200 秒",
         "改为按 v ≤ √(2·a·剩余距离) 连续限速，速度随距离自然衰减"],
        ["节拍丢失", "主循环被串口输出阻塞时，1 ms 规划节拍丢失且不补执行",
         "速度设得越高反而越慢", "中断累加欠账节拍，主循环补执行"],
        ["加速度精度", "加速度除以 1000 后整数截断（1500→1）",
         "实际加速只有 1000 步/s²，高速永远到不了", "加千分之一余数累加器，加速度精确"],
    ],
    widths=[2.6, 5.6, 4.4, 5.4], font_size=8.5)

h2("2.6 无线桥接（代码完成，待烧录）")
bullet("编写 ESP32-C3 桥接固件：WiFi 热点 SCARA-ARM + 手机网页控制台 + 串口透传。")
bullet("网页含底座/大臂/小臂/升降/夹爪/系统六组按钮，每 2.5 秒自动刷新状态，可命令行发任意指令。")
bullet("本机未安装 Arduino IDE 与 ESP32 核心，且 ESP32 未被识别为 USB 设备，烧录推迟。")

# ---------- 三、标定总表 ----------
h1("三、四轴标定总表（最终值）")
table(
    ["轴", "关节", "STEP", "DIR", "步/圈", "细分", "换算", "软限位"],
    [
        ["J1", "θ2 大臂", "PA0", "PB0", "800", "1/4", "2.222 步/°", "±265 步（±119°）"],
        ["J2", "θ1 底座", "PA1", "PB1", "28800", "1/16×9:1", "80 步/°", "±7000 步（±87.5°）"],
        ["J3", "z 升降", "PA2", "PB10", "3200", "1/16", "1600 步/mm", "0~174 mm"],
        ["J4", "θ3 小臂", "PA3", "PB11", "800", "1/4", "2.222 步/°", "±265 步（±119°）"],
        ["J5", "夹爪", "PA8(TIM1)", "—", "—", "—", "1650/1350/1500 µs", "—"],
    ],
    widths=[1.2, 2.6, 2.2, 1.8, 2.0, 2.2, 3.0, 3.2], font_size=8.5)

para("公共：EN = PB13（硬件经急停常闭接地，MCU 不驱动）、MS1=PB6、MS2=PB7。", space_after=3)

# ---------- 四、实测数据 ----------
h1("四、实测数据")

h2("4.1 各轴性能")
table(
    ["项目", "结果", "说明"],
    [
        ["J1 往返重复性", "5 轮全零", "±400 步（180°）循环 5 次"],
        ["J2 往返重复性", "3 轮全零", "±1600 步（20°）循环 3 次"],
        ["J2 大角度", "75° 平滑", "6000 步行程，无卡滞、无复位"],
        ["J3 往返", "10 次全零", "5/10/20 mm 组合，累计零误差"],
        ["J3 单向精度", "0.04 %", "50 mm 命令实测 49.98 mm"],
        ["三轴同时运动", "3 轮全零", "大臂 112.5° + 底座 20° + 升降 5 mm 同时进行"],
        ["夹爪动作", "符合预期", "展开→收起→中位，平滑无冲击"],
    ],
    widths=[3.6, 3.0, 9.6])

h2("4.2 安全参数（验证过的边界）")
table(
    ["参数", "安全值", "越界后果"],
    [
        ["加速度 A", "≤ 2000 步/s²", "A=5000 时电机启动冲击导致 MCU 掉电复位"],
        ["速度 V", "≤ 1000 步/s", "再高需先保证电源余量"],
        ["J1 行程", "±265 步", "超出返回 ERR J1 limit"],
        ["J2 行程", "±7000 步", "超出返回 ERR J2 limit"],
        ["J4 行程", "±265 步", "超出返回 ERR J4 limit"],
    ],
    widths=[3.2, 4.2, 9.0])

# ---------- 五、故障记录 ----------
h1("五、故障记录与处理")
table(
    ["#", "现象", "根本原因", "处理"],
    [
        ["1", "MS1/MS2 与 PC13 全部失效（细分异常、指示灯不亮）",
         "把 EN 改为浮空输入后，后续 GPIO_Init 继承了该模式，MS 与 LED 被误配为输入",
         "每处显式指定引脚模式"],
        ["2", "J2 越跑越慢、10000 步爬 200 秒", "减速段被爬行补偿劫持", "重写为按剩余距离限速"],
        ["3", "速度设得越高反而越慢", "主循环阻塞时 1 ms 节拍丢失", "中断累加欠账节拍"],
        ["4", "高速永远达不到设定值", "加速度整数截断（1500→1000）", "千分之一余数累加器"],
        ["5", "MCU 频繁掉电复位（一动就复位）",
         "逻辑电与 24 V 共用一路输入，电机启动瞬时拉低母线；且 A=5000 冲击过大",
         "逻辑改独立 5 V 供电；A 降至 1500~2000"],
        ["6", "万用表表笔一碰 STEP 线，底座乱动",
         "STEP 输入无下拉，处于高阻态，表笔引入的干扰被当成脉冲",
         "禁止带电探针；需加 10 kΩ 下拉电阻（待焊）"],
        ["7", "Z 轴有保持力但脉冲不转", "电机一相线断（焊接处脱开）", "重新焊接后正常"],
        ["8", "面板夹爪按钮不出现", "PowerShell 调用了不存在的 Replace 三参数重载，替换未生效且异常被吞",
         "改用标准两参数 Replace 并加断言"],
        ["9", "烧录后底座自行旋转", "芯片 halt 期间 STEP 悬空拾噪", "加 Pins_Safe_Init 下拉；规范要求烧录断 24 V"],
    ],
    widths=[0.7, 4.2, 6.4, 4.7], font_size=8.5)

# ---------- 六、经验 ----------
h1("六、经验与规范")

h2("6.1 新增的硬性要求")
bullet("烧录、复位、插拔信号线时必须断开 24 V（昨天已定，今天再次验证）。")
bullet("禁止用万用表探针接触通电的 STEP/DIR 线（会注入假脉冲）。")
bullet("逻辑电源与电机电源必须分开供电，只在电源出口共地。")
bullet("加速度 A 不超过 2000，否则启动冲击会拖垮电源。")

h2("6.2 关于细分不一致")
para("四个驱动器的 MS 脚状态并不一致，导致同型号电机步距不同。处理方法是不去改动硬件，"
     "而是在固件与上位机里对每个轴分别换算。代价只是分辨率的差别，不影响功能。", space_after=4)

h2("6.3 关于开环系统的局限")
bullet("固件计数只反映「发了多少脉冲」，不反映「实际走了多少」。")
bullet("丢步、断相、堵转都不会报警，只能通过外部测量发现。")
bullet("今天的 Z 轴断相故障，正是「位置在走、机械不动」才暴露出来的。")

# ---------- 七、遗留 ----------
h1("七、遗留问题")
table(
    ["#", "问题", "影响", "计划"],
    [
        ["1", "ESP32-C3 无线桥接未烧录", "暂时只能 USB 有线控制", "装 Arduino IDE + ESP32 核心后烧录"],
        ["2", "STEP/DIR 未加 10 kΩ 下拉", "悬空时易受干扰，乱动风险", "采购电阻后焊在驱动器输入端"],
        ["3", "同步带回程差未测", "影响底座双向定位", "用换向放大法测量"],
        ["4", "背隙补偿未实现", "往复运动有 0.05 mm 级偏差", "可在固件中按换向补步"],
        ["5", "轨迹点未带夹爪动作", "无法自动抓放", "轨迹数据结构加夹爪字段"],
        ["6", "360° 无线遥控的急停缺失", "无线不能替代硬件急停", "保持硬件急停为唯一停机手段"],
    ],
    widths=[0.7, 4.6, 5.0, 5.2], font_size=8.5)

# ---------- 八、明日计划 ----------
h1("八、明日计划")
bullet("安装 Arduino 工具链，烧录 ESP32-C3，打通手机无线控制闭环。")
bullet("直角坐标定位验证：输入 (x, y, z)，用卷尺量末端实际位置，核对反解正确性。")
bullet("测量 J2 同步带回程差，决定是否加背隙补偿。")
bullet("给轨迹功能加夹爪动作，实现「移动 → 抓取 → 搬运 → 放置」完整流程。")
bullet("整理今日标定数据与图纸，补入过程性报告。")

# ---------- 落款 ----------
doc.add_paragraph()
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
r = p.add_run("记录人：控制开发负责人          2026-11-25")
set_run(r, 9.5)

doc.save(OUT)
print("saved:", OUT)
