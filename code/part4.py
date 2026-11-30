# -*- coding: utf-8 -*-
"""part4.py -- 第 4 章 SCARA 构型"""
import numpy as np

from dochelp import H, P, PR, EQ, FIG, CAP, TBL
from docctx import R, V, rr, sc, dr, db, g5, f, sci, fp
import design as D


def ch4(doc):
    H(doc, 1, "第 4 章　SCARA 构型的数学模型", page_break=True)
    P(doc, "SCARA（Selective Compliance Assembly Robot Arm）是 3R1P 的四自由度机械臂："
           "三个转动副轴线相互平行（均竖直），末端一个移动副沿竖直方向伸缩，再叠加一个绕竖直轴的"
           "回转。由于重力沿关节轴线方向，其回转关节几乎不承受重力矩，竖直载荷由移动副直接承受，"
           "因此水平面内刚度高、定位精度好，特别适合装配与平面搬运作业。")

    H(doc, 2, "4.1　结构组成与坐标系统")
    P(doc, "如图 4-1 所示，机构由立座、大臂（长度 a₁）、小臂（长度 a₂）、Z 轴滑座与末端回转体组成。"
           "大臂绕 J₁ 回转 θ₁，小臂绕 J₂ 回转 θ₂（与 J₁ 平行），Z 轴滑座沿竖直方向移动 d₃，"
           "末端绕 J₄ 回转 θ₄。水平面内为标准的平面两杆机构，竖直方向独立。")
    FIG(doc, fp("fig_scara_scheme.png"), "图 4-1　SCARA 机械臂机构简图与尺寸链", 15.0)
    P(doc, "取大臂平面所在高度为 h₁，则 D-H 参数如式(4-1)（令三个回转轴线均沿 z 轴，"
           "移动副沿 −z 方向为正）。")
    EQ(doc, r"\begin{array}{c|c|c|c|c}\text{连杆} & \theta & d & a & \alpha\\ \hline"
            r"1 & \theta_1 & h_1 & 0 & 0\\ 2 & \theta_2 & 0 & a_1 & 0\\ "
            r"3 & 0 & -d_3 & a_2 & 0\\ 4 & \theta_4 & 0 & 0 & 0\end{array}", "4-1")

    H(doc, 2, "4.2　位置正解")
    P(doc, "由平面两杆几何直接写出 TCP 位置与姿态：")
    EQ(doc, r"\mathbf{p}=\begin{bmatrix}a_1\cos\theta_1+a_2\cos(\theta_1+\theta_2)\\ "
            r"a_1\sin\theta_1+a_2\sin(\theta_1+\theta_2)\\ h_1-d_3\end{bmatrix},\qquad "
            r"\psi=\theta_1+\theta_2+\theta_4", "4-2")
    P(doc, "可见 x、y 只由 θ₁、θ₂ 决定，z 只由 d₃ 决定，ψ 由 θ₁+θ₂+θ₄ 决定——三个方向的自由度"
           "完全解耦，这是 SCARA 控制简单、易于标定的根本原因。")

    H(doc, 2, "4.3　位置逆解")
    P(doc, "给定 (x,y,z,ψ)，令 r=√(x²+y²)。由余弦定理：")
    EQ(doc, r"\cos\theta_2=\frac{r^{2}-a_1^{2}-a_2^{2}}{2a_1a_2}", "4-3")
    EQ(doc, r"\theta_2=\pm\arccos\frac{r^{2}-a_1^{2}-a_2^{2}}{2a_1a_2},\qquad "
            r"\theta_1=\arctan\frac{y}{x}-\arctan\frac{a_2\sin\theta_2}{a_1+a_2\cos\theta_2}", "4-4")
    P(doc, "θ₂ 的两组解对应“肘左/肘右”两种装配形态。取 θ₂≥0（肘左）为工作分支后：")
    EQ(doc, r"d_3=h_1-z,\qquad \theta_4=\psi-\theta_1-\theta_2", "4-5")
    P(doc, "与 RRRR 相同，逆解为纯解析闭式，无迭代，适合实时控制。")

    H(doc, 2, "4.4　工作空间")
    P(doc, "水平工作空间是两杆可及的圆环：内半径为 |a₁−a₂|，外半径为 a₁+a₂，因此其面积与半径"
           "利用率完全由两杆长度决定。按任务半径 R=1.80 m、取 12%% 奇异裕度，得 a₁=a₂=1.008 m，"
           "外半径 2.016 m，内半径接近 0。计入 J₁ 的 ±170° 行程后，水平可达面积 %.2f m²。"
           % (sc["ws"]["area"]))
    P(doc, "竖直方向由 Z 轴行程决定。任务书对 SCARA 的评述是“竖直方向工作空间小”，为此本方案取"
           "Z 轴行程 s=0.33R=%.0f mm（工作高度 %.2f～%.2f m），仅为 RRRR 竖直行程的 %.0f%%。"
           "这与 SCARA 的结构特点一致：其竖直承载由丝杠/滚珠花键移动副实现，行程越大，"
           "导向刚度与制造成本越高。"
           % (sc["dims"]["stroke"] * 1e3, sc["ws"]["z_lo"], sc["ws"]["z_hi"],
              100 * sc["dims"]["stroke"] / (rr["dims"]["z_hi"] - rr["dims"]["z_lo"])))
    P(doc, "总体积为 %.2f m³（任务包络 %.2f m³，覆盖率 100%%）。对比 RRRR 的 %.2f m³，"
           "在相同水平半径下，SCARA 的竖直空间损失了 %.0f%% 以上——这正是两种构型本质差异的"
           "量化体现。"
           % (sc["ws"]["volume"], sc["ws"]["volume_env"], rr["ws"]["volume"],
              100 * (1 - sc["ws"]["volume"] / rr["ws"]["volume"])))
    FIG(doc, fp("fig_scara_ws.png"), "图 4-2　SCARA 构型工作空间与竖直行程对比", 15.0)

    H(doc, 2, "4.5　速度雅可比与奇异位形")
    P(doc, "对式(4-2)求偏导：")
    EQ(doc, r"\mathbf{J}=\begin{bmatrix}-a_1s_1-a_2s_{12} & -a_2s_{12} & 0 & 0\\ "
            r"a_1c_1+a_2c_{12} & a_2c_{12} & 0 & 0\\ 0 & 0 & -1 & 0\\ "
            r"1 & 1 & 0 & 1\end{bmatrix}", "4-6")
    EQ(doc, r"\det\mathbf{J}=-a_1a_2\sin\theta_2", "4-7")
    P(doc, "奇异发生在 sinθ₂=0，即 θ₂=0（两杆完全伸直，外边界）或 θ₂=180°（两杆完全重叠，内边界）。"
           "奇异位形与 RRRR 一样都位于工作空间边界，正常工作区内不存在奇异。")
    P(doc, "值得注意的是，SCARA 雅可比的 x、y 两行与 z、ψ 两行完全解耦，且 z 行的元素为常数 −1，"
           "说明竖直方向的误差放大系数恒为 1：")
    EQ(doc, r"\sigma_{\max,z}=1,\qquad \delta z=\delta d_3", "4-8")
    P(doc, "即竖直方向的末端误差等于移动副本身的定位误差，不随臂长放大。这与 RRRR 形成鲜明对比——"
           "RRRR 的竖直精度必须通过 J₂、J₃ 两个回转关节的刚度间接保证，这是 SCARA 精度优势的"
           "力学本质。水平面内两杆的误差放大系数 σ_max 在包络内为 %.2f～%.2f m/rad，"
           "与 RRRR 相当。"
           % (sc["metrics"]["smin"], sc["metrics"]["smax"]))
    FIG(doc, fp("fig_scara_dex.png"), "图 4-3　SCARA 水平面条件数分布", 12.5)

    H(doc, 2, "4.6　静力学与刚度")
    P(doc, "末端负载 F=(0,0,−m_e g)ᵀ 时，由 τ=JᵀF 得")
    EQ(doc, r"\tau_1=\tau_2=\tau_4=0,\qquad \tau_3=-m_eg", "4-9")
    P(doc, "三个回转关节的重力保持力矩为零，全部竖直载荷由移动副以 −m_e g=−%.0f N 的轴向力承受"
           "（表 4-1）。这大大简化了驱动选型：J₁、J₂ 只需克服水平惯量，无需重力补偿；"
           "J₃ 选用带制动的滚珠丝杠或气缸即可自锁保持。"
           % (D.M_END * 9.80665))
    P(doc, "刚度方面，由式(2-16)计算满足 0.3 mm 精度所需关节刚度仅为 %.2f×10⁶ N·m/rad，"
           "约为 RRRR 的 1/%.0f。其原因是竖直载荷由移动副以拉/压形式直接承受，"
           "对应刚度映射中的主项为常数 1/k₃，而不是随臂长放大的回转项。"
           % (sc["metrics"]["kreq"] / 1e6, rr["metrics"]["kreq"] / sc["metrics"]["kreq"]))

    H(doc, 2, "4.7　动力学模型")
    P(doc, "按式(2-10)建立质量矩阵。由于三个回转关节轴线竖直，重力势能只随 d₃ 变化，"
           "故重力项只有第 3 轴非零：")
    EQ(doc, r"\mathbf{G}(\mathbf{q})=\begin{bmatrix}0 & 0 & -m_3g-m_4g & 0\end{bmatrix}^{T}", "4-10")
    P(doc, "回转方向的惯量由两臂绕竖直轴的转动惯量决定。表 4-1 给出三种工况下的关节力矩/力。"
           "J₁ 的力矩最大（约 %.0f N·m），因为它要驱动整条臂 + 负载绕立座回转；J₂ 约 %.0f N·m；"
           "J₃ 为移动副轴向力，约 %.0f N（启动加速）。"
           % (sc["torque"]["accel"][0], sc["torque"]["accel"][1], sc["torque"]["accel"][2]))
    TBL(doc, "表 4-1　SCARA 构型关节力矩/力（包络内最不利位形）", [
        "关节", "静态保持", "启动加速", "高速运行", "量纲/说明"], [
        ["J₁ 肩回转", "0", "%.0f N·m" % sc["torque"]["accel"][0],
         "%.0f N·m" % sc["torque"]["vel"][0], "水平惯量"],
        ["J₂ 肘回转", "0", "%.0f N·m" % sc["torque"]["accel"][1],
         "%.0f N·m" % sc["torque"]["vel"][1], "水平惯量"],
        ["J₃ Z 轴", "%.0f N" % sc["torque"]["static"][2], "%.0f N" % sc["torque"]["accel"][2],
         "%.0f N" % sc["torque"]["vel"][2], "重力+竖直惯量"],
        ["J₄ 末端回转", "0", "%.2f N·m" % sc["torque"]["accel"][3], "0", "工具惯量"],
    ], widths=[3.0, 2.9, 3.3, 3.3, 3.5])
    FIG(doc, fp("fig_scara_torque.png"), "图 4-4　SCARA 构型一次取放循环的关节力矩", 15.2)

    H(doc, 2, "4.8　精度模型")
    P(doc, "SCARA 的误差模型同样由式(2-14)描述，但因其结构解耦，可以分轴独立分析：竖直精度由 "
           "d₃ 的移动副决定（不放大），水平精度由 θ₁、θ₂ 的回转误差决定，放大系数 σ_max=%.2f m/rad。"
           "按 0.3 mm 指标反推，水平关节允许误差约 %.2f mrad，竖直移动副允许误差即 0.3 mm。"
           "由于移动副采用丝杠 + 闭环光栅尺后精度可达 0.01 mm 量级，SCARA 的整机精度瓶颈在"
           "两臂回转关节与减速器回差上，可通过提高减速器刚度 + 末端视觉补偿进一步提高。"
           % (sc["metrics"]["smax"], 0.3e-3 / sc["metrics"]["smax"] * 1e3))
    H(doc, 2, "4.9　本章小结")
    P(doc, "SCARA 构型的数学模型具有“位置解耦、竖直载荷直传、重力矩为零”三大特点：正逆解均为"
           "闭式、雅可比块对角、奇异仅在工作空间边界、竖直刚度需求仅为 RRRR 的约 1/%.0f。"
           "其代价是竖直工作行程仅为 RRRR 的 %.0f%%、总体积损失 %.0f%% 以上。因此它更适合"
           "竖直行程小、精度要求高的平面作业，与 RRRR 形成互补而非替代。"
           % (rr["metrics"]["kreq"] / sc["metrics"]["kreq"],
              100 * sc["dims"]["stroke"] / (rr["dims"]["z_hi"] - rr["dims"]["z_lo"]),
              100 * (1 - sc["ws"]["volume"] / rr["ws"]["volume"])))
