# -*- coding: utf-8 -*-
"""part2.py -- 第 2～5 章"""
import numpy as np

from dochelp import H, P, PR, EQ, FIG, CAP, TBL
from docctx import R, V, rr, sc, dr, db, g5, f, sci, fp
import design as D


# =====================================================================
def ch2(doc):
    H(doc, 1, "第 2 章　建模基础与统一约定", page_break=True)
    P(doc, "三种构型虽然拓扑不同，但都可以纳入同一套机器人学框架。本章给出全文统一的坐标系、"
           "位姿表示、连杆参数、速度/静力/动力学关系与误差模型，后续各章只补充构型特有的映射关系，"
           "从而保证模型的可比性与程序的复用性。")
    H(doc, 2, "2.1　坐标系与位姿描述")
    P(doc, "取世界坐标系 O-xyz：z 轴竖直向上，原点位于基座回转轴线与安装地面的交点，x 轴指向"
           "机器人正前方。4 自由度机械臂的任务是确定末端工具中心点（TCP）的 3 个位置坐标和绕竖直"
           "轴的 1 个姿态角，故定义任务位姿向量")
    EQ(doc, r"\mathbf{X}=\begin{bmatrix}x & y & z & \psi\end{bmatrix}^{T}", "2-1")
    P(doc, "其中 (x,y,z) 为 TCP 位置，ψ 为工具坐标系绕世界 z 轴的偏航角（yaw）。工具坐标系 z_T 轴"
           "竖直向下指向工件，x_T 轴为夹持前进方向，其姿态矩阵为")
    EQ(doc, r"\mathbf{R}_T=\mathbf{R}_z(\psi)\,\mathbf{R}_x(\pi)", "2-2")
    P(doc, "以齐次变换矩阵描述刚体位置与姿态更为方便：")
    EQ(doc, r"\mathbf{T}=\begin{bmatrix}\mathbf{R} & \mathbf{p}\\ \mathbf{0} & 1\end{bmatrix},"
            r"\quad \mathbf{R}\in SO(3),\ \mathbf{p}\in \mathbb{R}^{3}", "2-3")
    P(doc, "相邻连杆之间的变换采用 Denavit-Hartenberg（D-H）约定，"
           "第 i 个连杆的变换矩阵为四个基本变换的乘积：")
    EQ(doc, r"\mathbf{T}_i^{i-1}=\mathbf{R}_z(\theta_i)\,\mathbf{T}_z(d_i)\,"
            r"\mathbf{T}_x(a_i)\,\mathbf{R}_x(\alpha_i)", "2-4")
    P(doc, "展开后为")
    EQ(doc, r"\mathbf{T}_i^{i-1}=\begin{bmatrix}c_{\theta_i} & -s_{\theta_i}c_{\alpha_i} & "
            r"s_{\theta_i}s_{\alpha_i} & a_ic_{\theta_i}\\ s_{\theta_i} & c_{\theta_i}c_{\alpha_i} & "
            r"-c_{\theta_i}s_{\alpha_i} & a_is_{\theta_i}\\ 0 & s_{\alpha_i} & c_{\alpha_i} & d_i\\ "
            r"0 & 0 & 0 & 1\end{bmatrix}", "2-5")
    P(doc, "式中 c_θ 表示 cosθ、s_θ 表示 sinθ，α_i 为相邻两关节轴线的扭角，a_i 为连杆长度，"
           "d_i 为连杆偏距。末端位姿由连乘得到：")
    EQ(doc, r"\mathbf{T}_n^{0}=\mathbf{T}_1^{0}\mathbf{T}_2^{1}\cdots\mathbf{T}_n^{n-1}", "2-6")
    P(doc, "需要说明的是，RRRR 构型的第 4 轴轴线竖直，这一几何要求无法由纯串联 4R 链在任意 θ₂、θ₃ "
           "下满足，必须由小臂上的平行四连杆（虚约束）把工具平台“调平”。因此 RRRR 实为“串联 3R + "
           "闭链调平 + 独立腕转”的混合机构，其第 4 轴转动与位置解耦，这正是它能把 4 个自由度"
           "分配到 3T1R 任务上的原因。")
    H(doc, 2, "2.2　速度映射、静力对偶与动力学")
    P(doc, "对位置方程求导并整理成矩阵形式，得到速度级映射：")
    EQ(doc, r"\dot{\mathbf{X}}=\mathbf{J}(\mathbf{q})\,\dot{\mathbf{q}},\qquad "
            r"\mathbf{J}=\frac{\partial \mathbf{X}}{\partial \mathbf{q}}\in\mathbb{R}^{4\times 4}", "2-7")
    P(doc, "J 的前 3 行为位置雅可比 J_p，第 4 行为姿态雅可比。对 4 自由度机械臂，前三轴决定位置、"
           "第 4 轴只影响 ψ，故 J 的第 4 列只有最后一行非零，行列式可解耦计算。")
    P(doc, "由虚功原理，末端受力 F 与关节力矩 τ 之间满足静力对偶关系：")
    EQ(doc, r"\tau=\mathbf{J}^{T}\mathbf{F}", "2-8")
    P(doc, "该式说明雅可比同时是速度传递与静力传递的桥梁，是刚度、精度与力矩估算的共同基础。")
    P(doc, "把各连杆视为刚体，用拉格朗日方程建立动力学模型。系统动能由各连杆质心平动动能与"
           "绕质心转动动能之和构成：")
    EQ(doc, r"T=\frac{1}{2}\sum_{i=1}^{n}\left(m_i\,\mathbf{v}_{ci}^{T}\mathbf{v}_{ci}+"
            r"\boldsymbol{\omega}_i^{T}\mathbf{I}_{ci}\boldsymbol{\omega}_i\right)"
            r"=\frac{1}{2}\dot{\mathbf{q}}^{T}\mathbf{M}(\mathbf{q})\dot{\mathbf{q}}", "2-9")
    EQ(doc, r"\mathbf{M}(\mathbf{q})=\sum_{i=1}^{n}\left(m_i\mathbf{J}_{vi}^{T}\mathbf{J}_{vi}+"
            r"\mathbf{J}_{\omega i}^{T}\mathbf{R}_i\mathbf{I}_{i}\mathbf{R}_i^{T}\mathbf{J}_{\omega i}\right)", "2-10")
    P(doc, "其中 J_vi、J_ωi 为第 i 个连杆质心的平动与转动雅可比，I_i 为连杆在其自身坐标系下的"
           "惯性张量。取势能为各连杆质心高度之和 V=Σm_igz_ci，拉格朗日方程给出")
    EQ(doc, r"\mathbf{M}(\mathbf{q})\ddot{\mathbf{q}}+\mathbf{C}(\mathbf{q},\dot{\mathbf{q}})"
            r"+\mathbf{G}(\mathbf{q})=\boldsymbol{\tau}", "2-11")
    EQ(doc, r"C_i=\sum_{j=1}^{n}\sum_{k=1}^{n}\Gamma_{ijk}\dot{q}_j\dot{q}_k,\qquad "
            r"\Gamma_{ijk}=\frac{1}{2}\left(\frac{\partial M_{ij}}{\partial q_k}+"
            r"\frac{\partial M_{ik}}{\partial q_j}-\frac{\partial M_{jk}}{\partial q_i}\right)", "2-12")
    EQ(doc, r"G_i=\frac{\partial V}{\partial q_i}=\sum_{j}m_j\,g\,\frac{\partial z_{cj}}{\partial q_i}", "2-13")
    P(doc, "式中 Γ_ijk 为第二类 Christoffel 符号。式(2-10)～(2-13)构成了三种构型通用的动力学框架："
           "只要给出各连杆的质心位置与惯性张量，即可由程序自动生成 M、C、G 与关节力矩。")
    H(doc, 2, "2.3　刚度与误差模型")
    P(doc, "机械臂的末端误差主要来自三类：①关节传动误差（减速器回差、编码器分辨率）；"
           "②关节与结构的弹性变形；③连杆参数（D-H 参数）标定误差。三者都可以用雅可比统一表达。"
           "设各关节的综合角误差为 δq_i，则末端位置误差为")
    EQ(doc, r"\delta\mathbf{p}=\mathbf{J}_p\,\delta\mathbf{q},\qquad "
            r"\left\|\delta\mathbf{p}\right\|\le\sigma_{\max}(\mathbf{J}_p)\left\|\delta\mathbf{q}\right\|", "2-14")
    P(doc, "σ_max(J_p) 称为误差放大系数（单位 m/rad），其物理含义是“单位关节误差引起的最大末端"
           "位移”。它只与位形有关，可在工作空间内绘成云图，用于确定最不利工况。")
    P(doc, "设各关节的等效扭转刚度为 k_i，关节刚度矩阵 K_q=diag(k_i)，末端受力 F 引起的静位移为")
    EQ(doc, r"\delta\mathbf{p}=\mathbf{J}_p\mathbf{K}_q^{-1}\mathbf{J}_p^{T}\mathbf{F}", "2-15")
    P(doc, "若各关节刚度相同（k_i=k），则由式(2-15)可反解出满足给定精度 δ 所需的关节刚度：")
    EQ(doc, r"k_{req}=\max_{\mathbf{q}}\frac{\left\|\mathbf{J}_p\mathbf{J}_p^{T}\mathbf{F}\right\|}{\delta}", "2-16")
    P(doc, "k_req 是一个非常有用的构型评价指标：它把“0.3 mm 的整机指标”折算成“关节减速器必须"
           "达到的刚度”，可以直接用于选型。本文第 6 章将用它比较三种构型。")
    H(doc, 2, "2.4　连杆质量与惯量的估算模型")
    P(doc, "在方案设计阶段尚未完成结构图，需按经验截面估算连杆质量。取连杆为箱形（矩形管）截面：")
    EQ(doc, r"m=\rho_s\,A_d\,L,\qquad A_d=bh-(b-2t)(h-2t)", "2-17")
    EQ(doc, r"I_{y}=\rho_s L\left[\frac{bh^{3}-(b-2t)(h-2t)^{3}}{12}\right],\quad "
            r"I_{z}=\rho_s L\left[\frac{hb^{3}-(h-2t)(b-2t)^{3}}{12}\right]", "2-18")
    P(doc, "式中 ρ_s=7850 kg/m³ 为钢的密度，b、h 为截面外形尺寸，t 为壁厚，L 为杆长。"
           "本报告按表 2-1 的截面参数估算三种构型的质量与惯量，其中平衡缸、平行四边形连杆、"
           "减速器与线缆等的质量按经验系数折算到相应连杆。")
    TBL(doc, "表 2-1　连杆截面与质量估算参数", ["连杆", "截面 b×h×t /mm", "长度/mm", "附加质量/kg", "估算质量/kg"], [
        ["RRRR 腰部回转体", "—", "—", "180（含减速器）", "180.0"],
        ["RRRR 大臂", "240×200×8", "%.0f" % (rr["dims"]["L1"] * 1e3), "14（平衡缸）", "75.5"],
        ["RRRR 小臂", "200×170×7", "%.0f" % (rr["dims"]["L2"] * 1e3), "22（平行四边形）", "58.1"],
        ["RRRR 腕部+末端", "—", "—", "%.1f（工具+负载）" % D.M_END, "%.1f" % D.M_END],
        ["SCARA 大臂", "200×180×8", "%.0f" % (sc["dims"]["a1"] * 1e3), "150（立座）", "195.2"],
        ["SCARA 小臂", "160×150×6", "%.0f" % (sc["dims"]["a2"] * 1e3), "60（Z 轴滑座）", "110.5"],
        ["Delta 主动臂", "100×90×4", "550", "—", "6.3"],
        ["Delta 从动臂(单根)", "45×45×3", "1100", "1.5 倍", "6.5"],
    ], widths=[3.6, 3.2, 2.6, 3.6, 3.0])
    H(doc, 2, "2.5　本章小结")
    P(doc, "本章建立了全文统一的形式体系：以 4 维位姿向量描述 3T1R 任务，以 D-H 变换描述连杆，"
           "以雅可比 J 统一速度、静力、刚度与误差，以拉格朗日方程统一动力学，并给出了连杆质量"
           "惯量的估算方法。后续三章只需给出各构型的映射 p=f(q) 与雅可比 J(q)，其余模型直接套用。")
