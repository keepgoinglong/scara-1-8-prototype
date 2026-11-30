# -*- coding: utf-8 -*-
"""测试: 生成含 OMML 公式的 docx + 结构回读自检"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn

from omml import add_equation, omml2tex, M

EQ = [
    r"T_i^{i-1}=R_z(\theta_i)T_z(d_i)T_x(a_i)R_x(\alpha_i)",
    r"\dot{\theta}_3=\pm\arccos\frac{r^2+z'^2-L_1^2-L_2^2}{2L_1L_2}",
    r"\mathbf{J}_p=\begin{bmatrix}-s_1\rho & c_1A & c_1B\\ c_1\rho & s_1A & s_1B\\ 0 & C & D\end{bmatrix}",
    r"w=\sqrt{\det(\mathbf{J}_p\mathbf{J}_p^{T})}",
    r"\tau_i=\sum_{j=1}^{4}M_{ij}(q)\ddot{q}_j+G_i(q)",
    r"\left(\frac{\partial^{2}L}{\partial\dot{q}^{2}}\right)\ddot{q}-\frac{\partial L}{\partial q}=0",
    r"h_0=-L\sin\theta-\sqrt{l^{2}-(r-R_b-L\cos\theta)^{2}}",
    r"\mathbf{J}=\mathbf{A}^{-1}\mathbf{B}",
    r"\delta\mathbf{x}=\mathbf{J}_p\delta\mathbf{q}",
    r"\psi=\theta_1+\theta_4",
    r"\mathbf{T}_i^{i-1}=\begin{bmatrix}c_i & -s_i & 0 & a_{i-1}\\ 1 & 0 & 0 & 0\end{bmatrix}",
    r"\min_{q}\left\|M(q)\ddot{q}+C(q,\dot{q})+G(q)-\tau\right\|=0",
]

doc = Document()
st = doc.styles["Normal"]
st.font.name = "Times New Roman"
st.font.size = Pt(12)
st.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
for k, e in enumerate(EQ):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_equation(p, e)
    doc.add_paragraph("式 (%d) 说明。" % (k + 1))
path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "eqtest.docx")
doc.save(path)

# ---- 回读自检 ----
doc2 = Document(path)
maths = list(doc2.element.body.iter(M + "oMath"))
print("equation count:", len(maths), "expected:", len(EQ))


def norm(s):
    return s.replace(" ", "").replace("\\,", "")


bad = 0
for src, el in zip(EQ, maths):
    back = omml2tex(el)
    # 统一 mathbf 表示
    a, b = norm(back), norm(src).replace("\\mathbf{", "\\mathrm{")
    if a != b:
        bad += 1
        print("\nMISMATCH\n  src:", src, "\n  got:", back)
print("\nmismatch:", bad, "/", len(EQ))
