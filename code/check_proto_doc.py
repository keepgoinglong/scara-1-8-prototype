# -*- coding: utf-8 -*-
"""检查生成的报告: 标题结构/图片数/公式数/可疑文本"""
import sys
from docx import Document
from docx.oxml.ns import qn

path = sys.argv[1]
d = Document(path)
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"

heads = []
for p in d.paragraphs:
    if p.style.name.startswith("Heading"):
        heads.append((p.style.name, p.text.strip()))
print("== 标题 (%d) ==" % len(heads))
for st, t in heads:
    lvl = st.replace("Heading ", "")
    print("  " * (int(lvl) - 1) + ("H%s " % lvl) + t)

print("\n== 统计 ==")
print("段落:", len(d.paragraphs))
print("表格:", len(d.tables))
print("公式:", len(list(d.element.body.iter(M + "oMath"))))
print("图片:", len(d.element.body.findall(".//" + qn("w:drawing"))))
print("分页符:", len(d.element.body.findall(".//" + qn("w:br"))))

print("\n== 可疑文本 ==")
bad = 0
for i, p in enumerate(d.paragraphs):
    t = p.text
    for token in ("nan", "None", "{", "}", "%%", "%.", "  "):
        if token in t:
            print("  [%d] %r: %s" % (i, token, t[:90]))
            bad += 1
            break
print("可疑段落数:", bad)

print("\n== 表格内容抽样 ==")
for k, tb in enumerate(d.tables):
    print("表%d: %d×%d | 首行: %s" % (k + 1, len(tb.rows), len(tb.columns),
                                     " | ".join(c.text.strip()[:14] for c in tb.rows[0].cells)))
