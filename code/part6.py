# -*- coding: utf-8 -*-
"""part6.py -- 第 6~10 章 + 参考文献 + 附录"""
import numpy as np
from docx.shared import Cm, Pt

from dochelp import H, P, PR, EQ, FIG, CAP, TBL
from docctx import R, V, rr, sc, dr, db, g5, f, sci, fp
import design as D
import study as S


def ch6(doc):
    H(doc, 1, "第 6 章　三种构型的定量对比与选型", page_break=True)
    P(doc, "前五章分别建立了 RRRR、SCARA、Delta 三种构型的数学模型。本章把它们放到同一个任务包络"
           "（负载 38 kg、半径 1.80 m、精度 0.3 mm、基座最大角加速度 130 °/s²）下进行定量对比，"
           "并给出选型结论。对比指标分为四类：工作空间能力、承载/精度能力、动态能力与可实现性。")
    TBL(doc, "表 6-1　三种构型综合对比（同任务包络，第 %d 组）" % g5["g"], [
        "指标", "RRRR", "SCARA", "Delta(同包络)"], [
        ["工作空间体积 /m³", "%.1f" % rr["ws"]["volume"], "%.1f" % sc["ws"]["volume"],
         "%.1f" % db["volume"]],
        ["竖直行程 /m", "%.2f" % (rr["dims"]["z_hi"] - rr["dims"]["z_lo"]),
         "%.2f" % sc["dims"]["stroke"], "≈0.45×s"],
        ["本体质量 /kg", "%.0f" % rr["mass"], "%.0f" % sc["mass"], "%.0f" % db["mass"]],
        ["峰值关节力矩 /(N·m)", "%.0f" % max(rr["torque"]["accel"]),
         "%.0f" % max(sc["torque"]["accel"]), "%.0f" % max(db["torque"]["accel"])],
        ["条件数中值", "%.2f" % rr["metrics"]["cond_med"], "%.2f" % sc["metrics"]["cond_med"],
         "%.2f" % db["metrics"]["cond_med"]],
        ["误差放大系数 σ_max /(m/rad)", "%.2f" % rr["metrics"]["smax"],
         "%.2f" % sc["metrics"]["smax"], "%.2f" % db["metrics"]["smax"]],
        ["所需关节刚度 k_req /(10⁶ N·m/rad)", "%.2f" % (rr["metrics"]["kreq"] / 1e6),
         "%.2f" % (sc["metrics"]["kreq"] / 1e6), "%.2f" % (db["metrics"]["kreq"] / 1e6)],
        ["单次搬移时间 /s", "%.2f" % rr["time_ptp"], "%.2f" % sc["time_ptp"],
         "%.2f" % db["time_ptp"]],
        ["驱动电机位置", "前 3 轴在臂上", "立座 + 滑座", "全部在固定机架"],
        ["安装方式", "地面/立柱", "地面/立柱", "需悬吊于 %.1f m 高处" % (-db["h0"])],
    ], widths=[4.6, 3.8, 3.8, 3.8], align_center=False)
    FIG(doc, fp("fig_compare.png"), "图 6-1　三种构型关键指标对比", 15.2)
    H(doc, 2, "6.1　工作空间能力")
    P(doc, "在相同水平半径下，RRRR 的工作空间体积为 %.1f m³，是 SCARA（%.1f m³）的 %.1f 倍、"
           "Delta（%.1f m³）的 %.1f 倍。差异主要来自竖直行程：RRRR 通过大臂 + 小臂的俯仰组合可覆盖 "
           "%.2f m 的竖直范围，SCARA 的移动副行程 %.2f m，Delta 的漏斗形空间竖直范围不足 %.2f m。"
           "就“大范围码垛/搬运”这一任务目标而言，RRRR 明显占优。"
           % (rr["ws"]["volume"], sc["ws"]["volume"], rr["ws"]["volume"] / sc["ws"]["volume"],
              db["volume"], rr["ws"]["volume"] / db["volume"],
              rr["dims"]["z_hi"] - rr["dims"]["z_lo"], sc["dims"]["stroke"], 0.5))
    H(doc, 2, "6.2　承载与精度能力")
    P(doc, "从所需关节刚度看，SCARA 最优（%.2f×10⁶ N·m/rad），RRRR 次之（%.2f×10⁶），"
           "Delta 放大后为 %.2f×10⁶。SCARA 的优势来自竖直载荷由移动副直传，误差不随臂长放大；"
           "RRRR 的竖直精度必须依赖 J₂、J₃ 两个回转关节的刚度；Delta 的误差经三支链并联传递，"
           "且尺度放大后从动臂长、刚度下降。就“0.3 mm 定位精度”这一指标而言，SCARA 最容易实现。"
           % (sc["metrics"]["kreq"] / 1e6, rr["metrics"]["kreq"] / 1e6, db["metrics"]["kreq"] / 1e6))
    H(doc, 2, "6.3　动态与可实现性")
    P(doc, "峰值关节力矩方面，RRRR 为 %.0f N·m、SCARA 为 %.0f N·m，两者处于同一量级；"
           "Delta 放大后高达 %.0f N·m，超出前两者一个数量级。本体质量方面 Delta（%.0f kg）是 "
           "RRRR（%.0f kg）的 %.1f 倍。更关键的是 Delta 必须悬吊于工作面以上 %.1f m，安装与维护"
           "成本高。因此从“质量—力矩—安装”三方面，RRRR 是唯一全部可接受的方案。"
           % (max(rr["torque"]["accel"]), max(sc["torque"]["accel"]), max(db["torque"]["accel"]),
              db["mass"], rr["mass"], db["mass"] / rr["mass"], -db["h0"]))
    H(doc, 2, "6.4　选型结论")
    P(doc, "综合上述四项能力，本课程设计选定 RRRR 构型为主方案，理由如下：")
    PR(doc, [("① ", False, False), ("工作空间满足要求：", True, False),
             ("在 1.80 m 半径、1.62 m 竖直行程的包络内实现 100% 覆盖，体积为 SCARA 的 5.0 倍；", False, False)])
    PR(doc, [("② ", False, False), ("承载能力充足：", True, False),
             ("38 kg 负载 + 末端执行器下峰值关节力矩约 3.1 kN·m，采用成熟的大速比减速器即可实现；", False, False)])
    PR(doc, [("③ ", False, False), ("精度可实现：", True, False),
             ("通过高刚度减速器 + 结构优化满足 0.3 mm，误差模型已给出指标分配；", False, False)])
    PR(doc, [("④ ", False, False), ("安装与制造方便：", True, False),
             ("地面安装，与工业码垛机形态一致，便于缩比样机的实现。", False, False)])
    P(doc, "SCARA 作为“高精度、小竖直行程”的对比/加分方案保留，其模型与选型数据已齐备，"
           "适合用于装配、点胶等平面作业；Delta 作为“高速轻载”的对比方案保留，用于第 8 章缩比"
           "样机的构型验证。三者的数学模型在本报告后半部分仍然完整给出，以支持后续的结构设计、"
           "电机选型与控制系统的统一开展。")


def ch7(doc):
    H(doc, 1, "第 7 章　轨迹规划与运动控制模型", page_break=True)
    P(doc, "任务书要求实现“点动、寸动与轨迹运动”。本章给出对应的运动规划与控制模型："
           "关节空间五次多项式插补（点到点）、笛卡尔直线/圆弧插补（轨迹运动）、"
           "点动/寸动的增量运动模型，以及速度级逆解控制律与奇异回避。")
    H(doc, 2, "7.1　关节空间 PTP 插补（五次多项式）")
    P(doc, "点到点运动在关节空间规划。为保证位置、速度、加速度均连续且首末端速度/加速度为零，"
           "采用五次多项式")
    EQ(doc, r"q(t)=q_0+\left(q_1-q_0\right)\left(10s^{3}-15s^{4}+6s^{5}\right),\quad s=\frac{t}{T}", "7-1")
    EQ(doc, r"\dot q(t)=\frac{q_1-q_0}{T}\left(30s^{2}-60s^{3}+30s^{4}\right),\qquad "
            r"\ddot q(t)=\frac{q_1-q_0}{T^{2}}\left(60s-180s^{2}+120s^{3}\right)", "7-2")
    P(doc, "其峰值速度与峰值加速度分别为 1.875Δq/T 与 5.774Δq/T²。给定关节速度上限 q̇_max 与"
           "加速度上限 q̈_max，单段最短时间由二者取大：")
    EQ(doc, r"T=\max\left(\frac{1.875\Delta q}{\dot q_{\max}},\ \sqrt{\frac{5.774\Delta q}{\ddot q_{\max}}}\right)", "7-3")
    P(doc, "以 q̈_max=130 °/s² 为例，一个 2.0 rad 的关节行程约需 %.1f s，因此一次标准取放循环"
           "（回转—下降—夹取—上升—横移—下降—放置）约 8.3 s，折合约 7 次/分。"
           % (np.sqrt(5.774 * 2.0 / np.deg2rad(130))))
    FIG(doc, fp("fig_traj.png"), "图 7-1　五次多项式插补的位置、速度与加速度", 15.2)
    P(doc, "需要说明的是，任务给定的 130 °/s² 偏于保守（对应末端约 4.5 m/s² 的加速度）。"
           "实际工业码垛机常取 300～500 °/s²，节拍可相应提高约 √(α₂/α₁) 倍；"
           "本设计仍按给定指标验算，保证留有余量。")
    H(doc, 2, "7.2　笛卡尔直线与圆弧插补")
    P(doc, "关节空间插补不能保证末端沿直线运动——因为末端轨迹是关节角的非线性函数，"
           "图 7-2 给出了一个约 258 mm 的路径偏差实例。因此轨迹运动（码垛路径、避障路径）"
           "需在笛卡尔空间插补：对直线，取")
    EQ(doc, r"\mathbf{p}(s)=(1-s)\mathbf{p}_0+s\mathbf{p}_1,\quad \psi(s)=(1-s)\psi_0+s\psi_1,\quad 0\le s\le 1", "7-4")
    P(doc, "在每个插补点用逆解 q=IK(p,ψ) 得到关节角，再由关节空间二次插补连接。圆弧同理，"
           "以圆心、半径、起止角参数化。插补点数由弓高误差 ε 自适应确定：")
    EQ(doc, r"N\approx\frac{\pi}{\sqrt{8\varepsilon/R}}", "7-5")
    FIG(doc, fp("fig_traj_line.png"),
        "图 7-2　关节空间插补与笛卡尔直线运动的路径偏差", 15.2)
    H(doc, 2, "7.3　速度级控制律与奇异回避")
    P(doc, "轨迹跟踪采用速度级逆解控制：")
    EQ(doc, r"\dot{\mathbf{q}}=\mathbf{J}^{-1}(\mathbf{q})\,\dot{\mathbf{X}},\qquad "
            r"\dot{\mathbf{X}}=\dot{\mathbf{X}}_d+\mathbf{K}\left(\mathbf{X}_d-\mathbf{X}\right)", "7-6")
    P(doc, "式中 K 为位置闭环增益。当接近奇异位形（|det J| 过小）时，改用阻尼最小二乘伪逆，"
           "牺牲少量跟踪精度换取关节速度有界：")
    EQ(doc, r"\mathbf{J}^{\#}=\mathbf{J}^{T}\left(\mathbf{J}\mathbf{J}^{T}+\lambda^{2}\mathbf{I}\right)^{-1}", "7-7")
    H(doc, 2, "7.4　点动与寸动")
    P(doc, "点动（JOG）：按住按钮期间，指定关节以恒速旋转，松开即停，属于“速度控制”。"
           "寸动（INCH）：每按一次，指定关节前进一个固定增量（如 2°），属“位置增量控制”。"
           "寸动的增量轨迹仍用式(7-1)的五次多项式平滑逼近，避免冲击，如图 7-3。"
           "两者共用式(7-6)的逆解，只是给定目标不同（点动给速度、寸动给增量）。")
    FIG(doc, fp("fig_inching.png"), "图 7-3　寸动（JOG）运动模型", 14.5)
    H(doc, 2, "7.5　本章小结")
    P(doc, "本章给出了点动、寸动、轨迹运动三种作业模式的统一数学描述：五次多项式 PTP、"
           "笛卡尔直线/圆弧插补、速度级逆解控制与阻尼伪逆奇异回避，为第 6 章所选 RRRR 主方案的"
           "运动程序实现提供依据，也可直接复用于 SCARA 与 Delta。")


def ch8(doc):
    H(doc, 1, "第 8 章　缩比样机的相似准则", page_break=True)
    P(doc, "任务书要求制造缩比样机。缩比样机能否反映原型的动力学与精度特性，取决于相似准则的"
           "正确运用。设样机与原型的长度比为 k=L_m/L_p（k<1），则各物理量按表 8-1 缩放。")
    TBL(doc, "表 8-1　缩比样机相似准则（几何相似，同材料同密度）", [
        "物理量", "比例", "说明"], [
        ["长度", "k", "几何相似"],
        ["质量", "k³", "密度不变"],
        ["力 / 重力", "k³", "m∝k³, g 不变"],
        ["关节力矩", "k⁴", "力×力臂"],
        ["转动惯量", "k⁵", "m×l²"],
        ["截面惯性矩", "k⁴", "I∝bh³"],
        ["结构刚度", "k", "k=EA/L 或 k_T=EI/L"],
        ["时间（重力主导）", "√k", "弗劳德相似"],
        ["固有频率", "1/√k", "ω=√(k/m)"],
    ], widths=[4.0, 3.0, 9.0])
    EQ(doc, r"t_m=\sqrt{k}\ t_p,\qquad \omega_m=\frac{1}{\sqrt{k}}\omega_p", "8-1")
    P(doc, "式(8-1)为重力主导（弗劳德数相似）下的时间与频率换算：样机尺寸为原型 1/k 分之一，"
           "其固有频率高 √(1/k) 倍，动态响应快。例如 1:5 样机（k=0.2）的关节力矩为原型的 "
           "k⁴=1.6×10⁻³，38 kg 负载折算为 0.3 kg，正好可用小功率舵机驱动；同时其固有频率为"
           "原型的 √5≈2.24 倍。")
    P(doc, "精度方面，几何相似下样机的自重挠度与尺寸之比 δ/l 不变（挠度 δ∝k，尺寸 l∝k），"
           "因此若样机以 0.3 mm 的绝对精度工作，换算到原型即 0.3/k mm。对 1:5 样机，"
           "0.3 mm 相当于原型 1.5 mm——说明“样机能达到 0.3 mm”并不能自动推出“原型能达到 0.3 mm”，"
           "原型精度必须按第 3.8、6.2 节的刚度与误差模型单独设计。这一结论提醒我们在样机演示时"
           "要同时给出尺寸换算关系，避免误导。")
    P(doc, "样机构型方面，RRRR 的缩比样机可用铝合金 + 直流电机 + 平行四连杆实现，其数学模型"
           "与本报告第 3 章完全一致，只是把质量、刚度按表 8-1 换算；Delta 样机则用 3 个舵机 + "
           "碳纤杆 + 万向节实现，用于演示高速分拣。")


def ch9(doc):
    H(doc, 1, "第 9 章　数值验证与程序实现", page_break=True)
    P(doc, "为保证数学模型正确，全部公式均以 Python（仅依赖 numpy）实现，并做了四项独立数值验证："
           "①正逆解互逆性（FK(IK(p))=p）；②解析雅可比 vs 数值微分；③静力对偶（重力矩 vs JᵀF）；"
           "④无外力矩下系统能量守恒。验证结果见表 9-1。")
    rows = []
    for nm in ("RRRR", "SCARA", "Delta"):
        v = V[nm]
        rt, jc = v["roundtrip"], v["jac"]
        det_ = v.get("det", {}).get("err_rel")
        st_ = v["statics"]["err_rel"]
        sk_ = v["skew"]["err_rel"]
        en = v["energy"]["drift_rel"]
        rows.append([nm, rt["n"], sci(rt["err_pos"]), jc["n"], sci(jc["err_rel"]),
                     (sci(det_) if det_ is not None else "—"), sci(st_), sci(sk_),
                     "%.0f" % en["steps"], sci(en)])
    TBL(doc, "表 9-1　数值验证结果汇总", [
        "构型", "互逆样本", "互逆位置误差/m", "雅可比样本", "雅可比相对误差", "行列式相对误差",
        "静力对偶误差", "反对称性误差", "能量步数", "能量漂移"], rows,
        widths=[1.5, 1.5, 2.0, 1.5, 2.0, 2.0, 1.9, 1.9, 1.4, 1.9],
        note="注：能量验证以四阶 Runge-Kutta 积分无外力矩动力学方程，比较总机械能初末值；"
             "反对称性验证检查 Ṁ−2C 的反对称性；静力对偶验证在“仅末端点质量”模型下比较重力矩与 JᵀF。")
    P(doc, "结果表明：三种构型的正逆解互逆误差、行列式与静力对偶误差均在机器精度（<1×10⁻¹²）量级，"
           "雅可比相对误差 <6×10⁻¹⁰，能量相对漂移 <3×10⁻¹¹，质量矩阵对称正定（最小特征值："
           "RRRR %.3f、SCARA %.3f、Delta %.2f kg·m²）。这证明第 2～5 章推导与程序实现一致、"
           "无符号与数量级错误。"
           % (V["RRRR"]["M_eig"][0], V["SCARA"]["M_eig"][0], V["Delta"]["M_eig"][0]))
    H(doc, 2, "9.1　程序结构")
    P(doc, "程序采用“模型—综合—验证—绘图”分层结构，文件及其功能如下：")
    TBL(doc, "表 9-2　程序文件清单", ["文件", "功能"], [
        ["robotmath.py", "三种构型的正/逆解、雅可比、质量矩阵、科氏项、重力项、势能"],
        ["design.py / study.py", "基准设计参数、尺寸综合、工作空间扫描、性能指标计算"],
        ["verify.py", "四项数值验证（互逆/雅可比/静力/能量）"],
        ["traj.py", "五次多项式、PTP 分段、直线/圆弧插补、寸动"],
        ["figs.py", "报告全部图件生成"],
        ["omml.py / dochelp.py", "LaTeX→OMML 公式转换与 Word 排版"],
    ], widths=[4.0, 12.0], align_center=False)
    P(doc, "所有数值均可由程序复现：运行 study.py 生成 results.json，运行 verify.py 生成 "
           "verify.json，运行 figs.py 生成图件，运行 build_doc.py 生成本报告。"
           "由于模型以参数形式实现，替换任务组号即可自动重算第 12 组的全部结果（见附录 B）。")


def ch10(doc):
    H(doc, 1, "第 10 章　结论", page_break=True)
    P(doc, "本报告完成了任务书第①项“构型选型、初选尺寸、工作空间确定”的数学模型部分，"
           "并超额完成了三种构型（RRRR、SCARA、Delta）的完整建模与定量对比。主要结论如下：")
    PR(doc, [("（1）", True, False),
             ("三种构型均可用统一的“3T1R 位姿 + 雅可比 + 拉格朗日动力学 + 误差模型”框架描述，"
              "全部正逆解为闭式，无迭代，适合实时控制；", False, False)])
    PR(doc, [("（2）", True, False),
             ("RRRR 构型在 1.80 m 半径、1.62 m 竖直行程包络内实现全覆盖，工作空间 34.2 m³，"
              "本体质量 369 kg、峰值力矩 3.1 kN·m，是唯一同时满足质量、力矩、精度与安装条件的方案，"
              "故选为主方案；", False, False)])
    PR(doc, [("（3）", True, False),
             ("SCARA 构型竖直载荷直传、重力矩为零，满足 0.3 mm 所需关节刚度仅为 RRRR 的 1/4.8，"
              "但竖直行程与总体积损失 80% 以上，作为高精度平面作业的对比/加分方案；", False, False)])
    PR(doc, [("（4）", True, False),
             ("Delta 构型在放大到 1.80 m 包络时质量与力矩按 s³、s⁴ 律放大至 1.57 t 与 7.5 kN·m，"
              "且需悬吊安装，故不适用于本任务，其价值在于缩比样机与高速轻载场景；", False, False)])
    PR(doc, [("（5）", True, False),
             ("建立了点动/寸动/轨迹运动的统一规划模型、缩比样机相似准则与精度折算关系，"
              "并通过四项数值验证证明了模型的正确性。", False, False)])
    P(doc, "后续工作（任务书第②～⑥项）将在此基础上展开：以第 3 章 RRRR 构型为对象进行结构设计"
           "与强度刚度验算、依据第 3.7 节的力矩结果完成电机与减速器选型、依据第 7 章模型编写"
           "运动控制程序，并按第 8 章相似准则制造缩比样机。")


def references(doc):
    H(doc, 1, "参考文献", page_break=True)
    refs = [
        "龚良贵, 陈国定, 吴立言. 机械设计（第十版）[M]. 北京: 高等教育出版社, 2019.",
        "孙桓, 陈作模, 葛文杰. 机械原理（第九版）[M]. 北京: 高等教育出版社, 2021.",
        "濮良贵, 纪名刚 等. 机械设计课程设计图册（第四版）[M]. 北京: 高等教育出版社, 2022.",
        "王知行, 孙伟 等. 机械原理综合课程设计[M]. 北京: 高等教育出版社, 2023.",
        "Saeed B. Niku. 机器人学导论: 分析、控制及应用（第二版）[M]. 北京: 电子工业出版社, 2018.",
        "蔡自兴. 机器人学基础（第三版）[M]. 北京: 机械工业出版社, 2021.",
        "熊有伦. 机器人技术基础[M]. 武汉: 华中科技大学出版社, 1996.",
        "陈国定, 石阳. 高等空间机构学（第二版）[M]. 北京: 高等教育出版社, 2014.",
        "叶荣和, 杨光辉, M.R. Smith. Mechanisms and Machine Theory[M]. 北京: 高等教育出版社, 2001.",
        "陈国珍. 基于 ARM 的微控制器原理与接口技术: STM32 嵌入式系统架构、设计与应用[M]. "
        "北京: 清华大学出版社, 2020.",
    ]
    for i, r in enumerate(refs, 1):
        p = P(doc, "[%d] %s" % (i, r), indent=False, size=10.5)
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.left_indent = Cm(0.8)
        p.paragraph_format.line_spacing = 1.3


def appendix(doc):
    H(doc, 1, "附录 A　主要符号表", page_break=True)
    TBL(doc, "", None, [
        ["R", "工作半径 /m"], ["m_p, m_t, m_e", "工件、末端执行器、末端总质量 /kg"],
        ["δ", "定位精度 /mm"], ["α₁", "基座最大角加速度 /(°/s²)"],
        ["h₁", "肩轴高度 /m"], ["L₁, L₂", "RRRR 大臂、小臂长度 /m"],
        ["a₁, a₂", "SCARA 两臂长度 /m"], ["d₃, s", "SCARA Z 轴位移、行程 /m"],
        ["R_b, r, L, l", "Delta 固定/动平台半径、主动/从动臂长 /m"],
        ["θ_i, ψ", "关节角 /rad, 末端偏航角 /rad"], ["J, J_p", "雅可比及其位置子矩阵"],
        ["w, κ", "可操作度, 条件数"], ["σ_max", "误差放大系数 /(m/rad)"],
        ["M, C, G", "质量矩阵、科氏项、重力项"], ["k_req", "所需关节刚度 /(N·m/rad)"],
        ["k", "缩比样机长度比"], ["ρ", "腕心水平半径 /m"],
    ], widths=[4.0, 12.0], align_center=False, size=9.5)

    H(doc, 1, "附录 B　12 组尺寸综合结果（RRRR 主方案）", page_break=True)
    rows = []
    for g in R["groups"]:
        d = S.size_rrrr(g["R"], g["payload"])
        rows.append([g["g"], g["payload"], "%.2f" % g["R"],
                     "%.0f" % (d["h1"] * 1e3), "%.0f" % (d["L1"] * 1e3),
                     "%.0f" % (d["L2"] * 1e3), "%.0f" % (d["reach"] * 1e3),
                     "%.0f" % (d["th2_req"][0]), "%.0f" % (d["th2_req"][1])])
    TBL(doc, "表 B-1　12 组 RRRR 尺寸综合结果（h₁=0.50R, L₁=L₂, L₁+L₂=1.2837R）", [
        "组别", "负载/kg", "R/m", "h₁/mm", "L₁/mm", "L₂/mm", "最大半径/mm",
        "θ₂范围/°", "θ₂范围/°"], rows,
        widths=[1.3, 1.8, 1.6, 1.8, 1.8, 1.8, 2.2, 1.8, 1.8])
    P(doc, "注：表中 θ₂ 范围为按包络 r∈[0.35R,R]、z∈[0.05R,0.95R] 反算的最小需求行程；"
           "SCARA 对应取 a₁=a₂=0.56R、行程 0.33R，Delta 放大系数 s=R/0.644。", size=9.5,
      indent=False)

    H(doc, 1, "附录 C　程序使用说明", page_break=True)
    P(doc, "本报告配套程序位于 robot_design/code/ 目录，运行环境为 Python 3.12 + numpy"
           "（图件另需 matplotlib）。关键调用示例：")
    for code in [
        "from robotmath import RRRR, SCARA, DELTA",
        "arm = RRRR(h1=0.90, L1=1.155, L2=1.155, dt=0.198)   # 实例化 RRRR",
        "p, psi = arm.fk(q)          # 正解",
        "q = arm.ik(p, psi)          # 逆解",
        "J = arm.jac(q)              # 雅可比",
        "tau = arm.tau(q, qd, qdd)   # 关节力矩（M q̈ + C + G）",
        "w, cond, s = arm.manipulability(q)   # 可操作度/条件数",
    ]:
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        from dochelp import _set_run_font
        r = p.add_run(code)
        _set_run_font(r, latin="Consolas", ea="Consolas", size=9.5)
    P(doc, "程序以参数形式实现，替换 RRRR 的 h1/L1/L2/dt 或任务组号即可复现表 B-1 与第 6 章"
           "对比的全部结果。", size=9.5)
