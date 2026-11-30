# -*- coding: utf-8 -*-
"""part5.py -- 第 5 章 Delta 构型"""
import numpy as np

from dochelp import H, P, PR, EQ, FIG, CAP, TBL
from docctx import R, V, rr, sc, dr, db, g5, f, sci, fp
import design as D


def ch5(doc):
    H(doc, 1, "第 5 章　Delta 构型的数学模型", page_break=True)
    P(doc, "Delta 是典型的并联机构：三条对称支链共同驱动动平台实现 3 个平动自由度，"
           "动平台再叠加一个绕竖直轴的回转（由穿过机架的中心花键轴驱动），构成 4 自由度 3T1R 机械臂。"
           "其全部驱动电机安装在固定机架上，运动质量小、速度快，广泛用于高速分拣与包装。"
           "本章建立其约束方程、逆解、正解、雅可比、奇异与简化动力学模型，"
           "并重点讨论其在“大包络 + 大负载”任务条件下的相似律限制。")

    H(doc, 2, "5.1　结构组成与约束方程")
    P(doc, "如图 5-1 所示，固定平台上有三个均布（相距 120°）的主动臂铰点 B_i（i=1,2,3），"
           "到中心的外接圆半径为 R_b；动平台三个铰点 P_i 的外接圆半径为 r；主动臂长 L，"
           "从动臂（平行四边形）长 l。主动臂在含 B_i 的竖直平面内绕水平轴转过 θ_i，"
           "动平台始终作平动（不旋转）。")
    FIG(doc, fp("fig_delta_scheme.png"), "图 5-1　Delta（3T1R）机构结构示意图", 13.5)
    P(doc, "记 φ₁=0、φ₂=2π/3、φ₃=4π/3，定义 u_i=(cosφ_i, sinφ_i, 0)、v_i=(−sinφ_i, cosφ_i, 0)。"
           "各铰点与肘点坐标为")
    EQ(doc, r"B_i=R_b u_i,\qquad "
            r"E_i=\begin{bmatrix}(R_b+L\cos\theta_i)\cos\varphi_i\\ (R_b+L\cos\theta_i)\sin\varphi_i\\ "
            r"-L\sin\theta_i\end{bmatrix},\qquad P_i=\mathbf{P}+r u_i", "5-1")
    P(doc, "其中 θ_i 为主动臂自水平面的下摆角（向下为正），P=(x,y,z) 为动平台中心。"
           "从动臂长度不变，给出第 i 支链的约束方程：")
    EQ(doc, r"\left\|P_i-E_i\right\|=l,\qquad i=1,2,3", "5-2")

    H(doc, 2, "5.2　逆解（逐支链闭式）")
    P(doc, "把式(5-1)代入式(5-2)并展开，令 a=P·u_i+r−R_b、v=P·v_i、z=P_z：")
    EQ(doc, r"\left(a-L\cos\theta_i\right)^{2}+v^{2}+\left(z+L\sin\theta_i\right)^{2}=l^{2}", "5-3")
    P(doc, "整理为关于 θ_i 的线性三角方程")
    EQ(doc, r"A\sin\theta_i+B\cos\theta_i=C,\qquad A=z,\ B=-a,\ "
            r"C=-\frac{a^{2}+v^{2}+z^{2}+L^{2}-l^{2}}{2L}", "5-4")
    P(doc, "其一般解为")
    EQ(doc, r"\theta_i=\arcsin\frac{C}{\sqrt{A^{2}+B^{2}}}-\arctan\frac{B}{A}\quad\text{或}\quad"
            r"\theta_i=\pi-\arcsin\frac{C}{\sqrt{A^{2}+B^{2}}}-\arctan\frac{B}{A}", "5-5")
    P(doc, "两支链解对应主动臂“内倾/外倾”两种装配形态。工程上取主动臂外倾且向下的一支"
           "（0<θ_i<π/2），即式(5-5)的第二式，并对 θ_i 做 2π 归一化后作行程判别。"
           "当 |C|>√(A²+B²) 时该支链无解，对应点在工作空间之外。图 5-2 给出单支链的求解几何。")
    FIG(doc, fp("fig_delta_chain.png"), "图 5-2　Delta 单支链逆解几何", 13.5)
    P(doc, "第 4 轴（中心回转轴）与位置解耦，姿态角为")
    EQ(doc, r"\psi=\theta_4", "5-6")

    H(doc, 2, "5.3　正解（三球面交会）")
    P(doc, "给定三个主动角 θ_i，正解是求三球面的交点。令 Q_i=E_i−r u_i，则式(5-2)改写为")
    EQ(doc, r"\left\|\mathbf{P}-Q_i\right\|^{2}=l^{2},\qquad i=1,2,3", "5-7")
    P(doc, "两两相减消去二次项，得两个线性方程（两平面之交线为直线），再代入任一球面方程，"
           "得到关于直线参数 t 的二次方程，其两个根对应动平台在静平台上方/下方的两个镜像解。"
           "取 z 较小的（下方）解即得唯一正解 P：")
    EQ(doc, r"2\left(Q_j-Q_1\right)\cdot\mathbf{P}=\left\|Q_j\right\|^{2}-\left\|Q_1\right\|^{2},\quad j=2,3", "5-8")
    P(doc, "该正解为纯代数闭式，无迭代，可用于实时闭环与工作空间扫描。")

    H(doc, 2, "5.4　速度雅可比与奇异位形")
    P(doc, "对约束方程(5-2)求导，利用 (P_i−E_i)·(Ṗ_i−Ė_i)=0，记 n_i=(P_i−E_i)/l 为从动臂单位方向，")
    EQ(doc, r"\mathbf{A}\dot{\mathbf{P}}=\mathbf{B}\dot{\boldsymbol{\theta}},\qquad "
            r"A_{ij}=n_{ij},\quad B_{ii}=n_i\cdot\frac{\partial E_i}{\partial\theta_i}", "5-9")
    P(doc, "其中 ∂E_i/∂θ_i=−L(sinθ_i u_i + cosθ_i ẑ)。由此")
    EQ(doc, r"\mathbf{J}=\mathbf{A}^{-1}\mathbf{B},\qquad \dot{\mathbf{P}}=\mathbf{J}\dot{\boldsymbol{\theta}}", "5-10")
    P(doc, "并联机构的雅可比出现“两个”奇异条件：")
    EQ(doc, r"\det\mathbf{A}=0\ \left(\text{动平台奇异：三条从动臂共面/退化}\right),\qquad "
            r"\det\mathbf{B}=0\ \left(\text{主动臂奇异：}\theta_i=90^{\circ},\ \text{臂完全下垂}\right)", "5-11")
    P(doc, "前者为工作空间边界（第 I 类奇异），后者为关节极限（第 II 类奇异），在正常工作区内"
           "均可通过行程限制避免。")

    H(doc, 2, "5.5　动力学简化模型")
    P(doc, "Delta 的运动质量小，动态性能好，但精确动力学因包含闭环约束而较复杂。"
           "本报告采用“主动臂绕定轴 + 从动臂/动平台随质心平动”的简化模型（忽略从动臂转动惯量）：")
    EQ(doc, r"T=\frac{1}{2}\sum_{i=1}^{3}\left[J_{u}\dot\theta_i^{2}+m_f\left\|\frac{\partial E_i}{\partial\theta_i}"
            r"\frac{\dot\theta_i}{2}+\frac{\dot{\mathbf{P}}}{2}\right\|^{2}\right]"
            r"+\frac{1}{2}m_p\left\|\dot{\mathbf{P}}\right\|^{2}", "5-12")
    EQ(doc, r"V=\sum_i m_ugz_{ui}+\sum_i m_fgz_{fi}+m_pgz", "5-13")
    P(doc, "式中 J_u=m_uL²/3 为主动臂绕肩轴的转动惯量，m_u、m_f、m_p 分别为主动臂、从动臂与"
           "动平台（含负载）质量。由式(2-9)～(2-13)生成 M、C、G 与关节力矩。参考算例"
           "（5 kg 负载、0.64 m 半径）的峰值关节力矩约 %.0f N·m，重力力矩约占 %d%%。"
           % (max(dr["torque"]["accel"]), round(100 * max(dr["torque"]["static"]) / max(dr["torque"]["accel"]))))

    H(doc, 2, "5.6　工作空间与尺寸综合")
    P(doc, "取参考算例 R_b=0.35、r=0.12、L=0.55、l=1.10 m，按式(5-5)在工作空间网格上逐点判解，"
           "得到图 5-3 所示的子午截面与名义工作平面。其水平可达半径为 %.2f m，"
           "工作空间体积 %.2f m³，名义工作高度 h₀=−%.2f m（动平台在静平台下方）。"
           % (dr["rho_max"], dr["volume"], -dr["h0"]))
    FIG(doc, fp("fig_delta_ws.png"), "图 5-3　Delta 构型工作空间", 15.0)
    P(doc, "Delta 工作空间的特点是“漏斗形”：在名义高度附近水平半径最大，向两侧逐渐收缩，"
           "且截面呈三叶形（沿主动臂方向半径大、两臂之间半径小），竖直范围约 0.45 m。"
           "可见 Delta 的工作空间形状与 RRRR/SCARA 的圆柱形有本质不同，其体积对臂长呈高次方增长。")

    H(doc, 2, "5.7　同任务包络的相似律分析")
    P(doc, "把 Delta 放大到任务半径 R=1.80 m，需要确定放大系数。几何相似下，水平半径与所有长度"
           "同比例放大，故 s=R/ρ_ref=%.2f。按相似律：质量 ∝ s³、关节力矩 ∝ s⁴（重力的力臂与自重"
           "同时放大）。计算结果见表 5-1。"
           % (db["dims"]["s"]))
    P(doc, "同时按式(2-16)计算该尺度下满足 0.3 mm 精度所需的关节刚度 k_req=%.2f×10⁶ N·m/rad。"
           % (db["metrics"]["kreq"] / 1e6))
    TBL(doc, "表 5-1　Delta 构型的几何相似放大（参考算例 → 同包络）", [
        "放大系数 s", "主动臂 L /m", "从动臂 l /m", "基座半径 R_b/m", "水平半径 ρ /m",
        "结构质量 /kg", "峰值力矩 /(N·m)"], [
        ["1.0", "0.55", "1.10", "0.35", "0.64", "70", "127"],
        ["1.5", "0.83", "1.65", "0.53", "0.97", "236", "643"],
        ["2.0", "1.10", "2.20", "0.70", "1.29", "560", "2032"],
        ["%.2f" % db["dims"]["s"], "%.2f" % db["dims"]["Lu"], "%.2f" % db["dims"]["Ll"],
         "%.2f" % db["dims"]["Rb"], "%.2f" % db["rho_max"],
         "%.0f" % (70.03 * db["dims"]["s"] ** 3), "%.0f" % (127.0 * db["dims"]["s"] ** 4)],
    ], widths=[2.0, 2.2, 2.2, 2.4, 2.2, 2.4, 2.6],
        note="注：结构质量 ∝ s³（按 70 kg 基准），峰值力矩 ∝ s⁴（按 127 N·m 基准）；"
             "同包络实例计入 45.8 kg 负载后本体质量 %.0f kg。" % db["mass"])
    P(doc, "结果清楚地显示 Delta 构型在本任务条件下的固有矛盾：要把工作半径做到 1.80 m，"
           "从动臂需长 %.2f m，本体质量达 %.0f kg（是 RRRR 的 %.1f 倍），单臂峰值力矩 %.0f N·m"
           "（是 RRRR 的 %.1f 倍），且固定平台必须悬吊在工作面以上 %.1f m 处。"
           "相比之下 RRRR 只需 %.0f kg、%.0f N·m 即可覆盖同一包络。因此 Delta 不适用于本任务的"
           "“大包络 + 大负载”条件，而应在缩比样机（第 8 章）和高速轻载场合发挥优势。"
           % (db["dims"]["Ll"], db["mass"], db["mass"] / rr["mass"],
              max(db["torque"]["accel"]), max(db["torque"]["accel"]) / max(rr["torque"]["accel"]),
              -db["h0"], rr["mass"], max(rr["torque"]["accel"])))

    H(doc, 2, "5.8　本章小结")
    P(doc, "本章建立了 Delta 构型的数学模型：由长度约束导出逐支链闭式逆解、三球面交会正解、"
           "基于约束求导的并联雅可比与两类奇异条件，以及简化动力学模型。相似律分析表明，"
           "Delta 在本任务的大包络、大负载下质量与力矩按 s³、s⁴ 急剧放大，因而不适合作为主方案，"
           "其价值在于高速、轻载、小包络的应用以及作为缩比样机的对比构型。")
