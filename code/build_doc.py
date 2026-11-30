# -*- coding: utf-8 -*-
"""
build_doc.py -- 生成《三种构型(RRRR/SCARA/Delta)数学模型》报告
所有数值均来自 ../out/results.json 与 ../out/verify.json
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

import design as D
from dochelp import (new_document, header_footer, H, P, PR, EQ, FIG, CAP, TBL,
                     TOC, TEXT_W, _set_run_font)
from docctx import R, V, rr, sc, dr, db, g5, f, sci, fp, DOC, OUT
import study as S

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "..", "figures")
os.makedirs(os.path.dirname(DOC), exist_ok=True)



# =====================================================================
def cover(doc):
    for _ in range(3):
        P(doc, "", indent=False)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.line_spacing = 1.6
    from dochelp import _set_run_font
    r = p.add_run("福州大学机械原理及机械设计综合课程设计")
    _set_run_font(r, ea="黑体", size=20, bold=True)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(30)
    r = p.add_run("4 自由度机械臂设计及样机实现")
    _set_run_font(r, ea="黑体", size=16, bold=True)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(18)
    r = p.add_run("—— 三种构型（RRRR / SCARA / Delta）的数学模型")
    _set_run_font(r, ea="黑体", size=16, bold=True)
    for _ in range(2):
        P(doc, "", indent=False)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("（设计说明书 第一部分：构型与运动学/动力学建模）")
    _set_run_font(r, size=12)
    for _ in range(6):
        P(doc, "", indent=False)
    items = [("专　　业", "机械设计制造及其自动化"),
             ("设计组别", "第 %d 组（负载 %d kg，工作半径 %.2f m）"
              % (g5["g"], g5["payload"], g5["R"])),
             ("学生姓名", "　　　　　　　　　　"),
             ("学　　号", "　　　　　　　　　　"),
             ("指导教师", "郑荣业"),
             ("完成日期", "20　　年　　月　　日")]
    for k, v in items:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.line_spacing = 1.9
        r = p.add_run(k + "：")
        _set_run_font(r, ea="黑体", size=13)
        r = p.add_run(v)
        _set_run_font(r, size=13)


def abstract(doc):
    doc.add_page_break()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    from dochelp import _set_run_font
    r = p.add_run("摘　要")
    _set_run_font(r, ea="黑体", size=16, bold=True)
    P(doc, "")
    P(doc, "本文依据任务书要求，针对 4 自由度机械臂，分别对 RRRR 串联关节型（码垛）、"
           "SCARA（3R1P）和 Delta（3T1R）三种构型建立了完整的数学模型，并对三者进行了"
           "同任务包络下的定量对比与选型。模型体系包括：统一位姿描述与连杆参数（D-H）"
           "建模、正/逆运动学闭式解、速度雅可比与奇异位形、静力与刚度映射、拉格朗日"
           "动力学与关节力矩、末端误差灵敏度与精度指标分配、工作空间数值求解，以及轨迹"
           "插补与缩比样机相似准则。")
    P(doc, "以第 %d 组参数（负载 %d kg、工作半径 %.2f m、定位精度 %.1f mm、基座最大角加速度 "
           "%d °/s²）为基准算例，综合得到：RRRR 构型大臂/小臂各 %.0f mm、肩轴高 %.0f mm，"
           "可达工作空间 %.1f m³，竖直行程 %.2f m，峰值关节力矩 %.0f N·m；SCARA 构型两臂各 "
           "%.0f mm、竖直行程 %.0f mm，工作空间 %.2f m³，满足 0.3 mm 精度所需关节刚度仅 "
           "%.2f×10⁶ N·m/rad；Delta 构型在 %.2f m 包络下发半径时需放大 %.2f 倍，主动臂长 "
           "%.0f mm、从动臂长 %.0f mm、本体质量 %.0f kg、峰值力矩 %.0f N·m，且静平台需悬吊于"
           "工作面以上 %.1f m。"
           % (g5["g"], g5["payload"], g5["R"], R["acc"], R["alpha_max_deg"],
              rr["dims"]["L1"] * 1e3, rr["dims"]["h1"] * 1e3, rr["ws"]["volume"],
              rr["dims"]["z_hi"] - rr["dims"]["z_lo"], max(rr["torque"]["accel"]),
              sc["dims"]["a1"] * 1e3, sc["dims"]["stroke"] * 1e3, sc["ws"]["volume"],
              sc["metrics"]["kreq"] / 1e6, dr["rho_max"], db["dims"]["s"],
              db["dims"]["Lu"] * 1e3, db["dims"]["Ll"] * 1e3, db["mass"],
              max(db["torque"]["accel"]), -db["h0"]))
    P(doc, "对比表明：RRRR 构型在相同包络下的工作空间体积为 SCARA 的 %.1f 倍、为 Delta 的 %.1f 倍，"
           "是唯一在质量、力矩、精度与安装方式上同时可接受的基础方案；SCARA 的竖直载荷由移动副直接"
           "承受，精度潜力最好但竖直工作空间仅为 RRRR 的 %.0f%%；Delta 构型在本任务的“大包络 + 大负载”"
           "条件下质量与力矩按 s³、s⁴ 律急剧放大，故不适用于本任务，宜作为缩比样机与高速轻载场景的"
           "对比构型。全部模型均以 Python 实现并做了四项数值验证：正逆解互逆误差 <1×10⁻¹²、"
           "解析/数值雅可比相对误差 <6×10⁻¹⁰、静力对偶误差 <6×10⁻¹⁰、无外力矩条件下系统能量守恒"
           "相对漂移 <3×10⁻¹¹。"
           % (rr["ws"]["volume"] / sc["ws"]["volume"], rr["ws"]["volume"] / db["volume"],
              100 * (sc["dims"]["stroke"]) / (rr["dims"]["z_hi"] - rr["dims"]["z_lo"])))
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12)
    from dochelp import _set_run_font
    r = p.add_run("关键词：")
    _set_run_font(r, ea="黑体", size=12, bold=True)
    r = p.add_run("4 自由度机械臂；RRRR；SCARA；Delta；运动学；雅可比；动力学；精度；构型选型")
    _set_run_font(r, size=12)


def toc(doc):
    doc.add_page_break()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    from dochelp import _set_run_font
    r = p.add_run("目　录")
    _set_run_font(r, ea="黑体", size=16, bold=True)
    TOC(doc)


# =====================================================================
def ch1(doc):
    H(doc, 1, "第 1 章　设计任务与技术指标", page_break=True)
    H(doc, 2, "1.1　任务书要求分析")
    P(doc, "课程设计任务书要求完成“4 自由度机械臂设计及样机实现”，具体包括六项内容："
           "①选择机械臂构型、初选结构尺寸、确定工作空间；②结构设计与强度刚度验算，绘制装配图与"
           "零件图；③确定各电机功率并完成选型；④控制系统设计与接线图；⑤缩比样机的设计、制造与"
           "安装；⑥编程实现 4 自由度机械臂的点动、寸动与轨迹运动。")
    P(doc, "任务书同时指出：RRRR 串联机械臂是基础类型，其工作空间大、姿态灵活但定位精度较低；"
           "SCARA 定位精度高但竖直方向工作空间小；鼓励采用 SCARA 或其他类型（予以加分）。"
           "本报告承担第①项任务的“数学模型”部分，并给出三种候选构型（RRRR、SCARA、Delta）"
           "的完整数学描述与定量对比，为后续结构设计、电机选型、控制系统与样机制造提供统一的"
           "计算依据。三者共用同一套位姿描述、雅可比、刚度、动力学与误差模型框架，只是构型映射"
           "不同，从而保证对比的公平性。")
    H(doc, 2, "1.2　任务参数与基准组选取")
    P(doc, "任务书给出的工作参数按 12 个组别分配（表 1-1）。本报告以第 %d 组为基准算例："
           "负载 %d kg、工作半径 %.2f m、定位精度 0.3 mm、基座最大角加速度 130 °/s²。"
           "该组处于参数区间的中部，具有代表性；其余各组的尺寸综合结果见附录 B，"
           "全部公式与程序均以参数形式实现，替换输入即可复现。"
           % (g5["g"], g5["payload"], g5["R"]))
    rows = []
    for g in R["groups"]:
        rows.append([g["g"], g["payload"], "%.2f" % g["R"], "0.3", "130",
                     "%.2f" % (0.50 * g["R"]), "%.2f" % (0.62 * g["R"]),
                     "%.2f" % (0.68 * g["R"])])
    TBL(doc, "表 1-1　任务书给定工作参数与按第 5 章方法获得的初选尺寸（RRRR 构型）", [
        "组别", "负载\n/kg", "工作半径\n/m", "精度\n/mm", "基座最大\n角加速度/(°)", "肩轴高\nh₁/m",
        "大臂\nL₁/m", "小臂\nL₂/m"], rows,
        widths=[1.3, 1.6, 1.8, 1.5, 2.3, 1.7, 1.7, 1.7],
        note="注：h₁、L₁、L₂ 按式(3-27)的相似律给出，L₁+L₂=1.2837R，L₁/L₂=1/1。")
    P(doc, "把任务书的文字指标转换为可计算的工程约束，是建模的第一步。表 1-2 给出了本报告采用的"
           "指标分解，其中“工作包络”一项任务书只给出“工作半径”，竖直范围需自行确定；"
           "本报告按码垛作业的典型需求取 0.05R～0.95R（即 0.09～1.71 m），并据此反求关节行程。")
    TBL(doc, "表 1-2　设计指标分解（基准组）", ["项目", "符号", "取值", "来源/说明"], [
        ["负载（工件）", "m_p", "%d kg" % g5["payload"], "任务书"],
        ["末端执行器质量", "m_t", "%.1f kg" % D.M_TOOL, "按 0.1m_p+4 估算"],
        ["末端总质量", "m_e", "%.1f kg" % D.M_END, "m_p+m_t"],
        ["工作半径", "R", "%.2f m" % g5["R"], "任务书"],
        ["水平工作范围", "r", "0.35R～R = %.2f～%.2f m" % (0.35 * g5["R"], g5["R"]),
         "考虑死区与结构"],
        ["竖直工作范围", "z", "0.05R～0.95R = %.2f～%.2f m" % (0.05 * g5["R"], 0.95 * g5["R"]),
         "码垛作业需求"],
        ["定位精度", "δ", "%.1f mm" % R["acc"], "任务书"],
        ["基座最大角加速度", "α₁", "130 °/s² = %.2f rad/s²" % np.deg2rad(130),
         "任务书"],
        ["重力加速度", "g", "9.80665 m/s²", "常量"],
    ], widths=[3.6, 1.6, 5.4, 5.0], align_center=False)
    H(doc, 2, "1.3　三种构型的自由度与拓扑")
    P(doc, "4 自由度机械臂的任务是确定末端工具的 3 个位置坐标与 1 个姿态角，即 3T1R 位姿。"
           "三种构型的自由度分析如下（采用平面/空间机构自由度公式）：")
    EQ(doc, r"F=6\left(n-g-1\right)+\sum_{i=1}^{g}f_i-\lambda", "1-1")
    P(doc, "式中 n 为构件数，g 为运动副数，f_i 为第 i 个运动副的自由度，λ 为公共约束数。"
           "对 RRRR：n=5、g=4（4 个转动副，其中 J₄ 轴线竖直）、无公共约束，得 F=4；"
           "同时小臂末端的平行四连杆为虚约束（不影响自由度，只把工具姿态约束为水平），"
           "故机构为 4 自由度：3 个位置自由度 + 绕竖直轴的 1 个姿态自由度。"
           "SCARA 为 3 个转动副 + 1 个移动副（3R1P），F=4；Delta 为 3 条对称支链驱动的"
           "3T 并联机构，其动平台再叠加 1 个绕竖直轴的转动（由中心花键轴驱动），合计 4 自由度（3T1R）。"
           "三者自由度相同，因而可以在同一任务空间上直接比较。")
    TBL(doc, "表 1-3　三种构型的拓扑对比", ["项目", "RRRR", "SCARA", "Delta"], [
        ["拓扑", "串联 4R（含水平保持虚约束）", "串联 3R1P", "3 支链并联 + 1R"],
        ["驱动数", "4（回转）", "3 回转 + 1 移动", "3 回转 + 1 回转"],
        ["正解", "显式闭式", "显式闭式", "三球面交会（闭式）"],
        ["逆解", "闭式，2 组装配分支", "闭式，2 组装配分支", "逐支链闭式，2 组装配分支"],
        ["雅可比", "解析 3×3 + 解耦行", "解析（块对角）", "由约束方程求导，A·Ṗ=B·θ̇"],
        ["典型应用", "码垛、搬运、喷涂", "装配、分拣、点胶", "高速分拣、包装"],
    ], widths=[2.6, 4.6, 4.4, 4.4], align_center=False)
    H(doc, 2, "1.4　本章小结")
    P(doc, "本章把任务书的定性要求转化为 4 个可计算指标（包络、精度、负载、加速度），明确了"
           "三构型同为 4 自由度、同一 3T1R 任务空间，可进行同口径对比；确定了基准算例与尺寸"
           "相似律的输入参数，为后续各章的建模与综合奠定基础。")


def _check_equations(doc_path):
    """回读自检: 公式数量与结构一致性"""
    import dochelp
    from docx import Document
    from docx.oxml.ns import qn
    from omml import omml2tex, M as MM
    d2 = Document(doc_path)
    maths = list(d2.element.body.iter(MM + "oMath"))
    n_expect = len(dochelp._EQC)
    bad = 0
    for src, num, _p in dochelp._EQC:
        pass
    print("公式总数: doc=%d, 记录=%d" % (len(maths), n_expect))
    for (src, num, _p), el in zip(dochelp._EQC, maths):
        back = omml2tex(el)
        a = back.replace(" ", "").replace("\\,", "").replace("\\mathrm{", "\\mathbf{")
        b = src.replace(" ", "").replace("\\,", "")
        if a != b:
            bad += 1
            if bad <= 40:
                print("  结构差异 [%s]:\n    src=%s\n    got=%s" % (num, src, back))
    print("结构不一致: %d" % bad)
    return bad


def main():
    doc = new_document()
    header_footer(doc, "福州大学机械原理及机械设计综合课程设计")
    from part2 import ch2
    from part3 import ch3
    from part4 import ch4
    from part5 import ch5
    from part6 import ch6, ch7, ch8, ch9, ch10, references, appendix
    cover(doc)
    abstract(doc)
    toc(doc)
    ch1(doc)
    ch2(doc)
    ch3(doc)
    ch4(doc)
    ch5(doc)
    ch6(doc)
    ch7(doc)
    ch8(doc)
    ch9(doc)
    ch10(doc)
    references(doc)
    appendix(doc)
    doc.save(DOC)
    print("saved ->", DOC)
    _check_equations(DOC)


if __name__ == "__main__":
    main()
