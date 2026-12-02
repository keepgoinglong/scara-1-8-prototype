# -*- coding: utf-8 -*-
"""md2docx_manual.py -- 把 v1.1 的三份 Markdown 合并成一份 Word 手册（便于转 PDF 发微信）"""
import os
import re
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

HERE = os.path.dirname(os.path.abspath(__file__))
REL = os.path.join(HERE, "..", "release", "v1.1")
OUT = os.path.join(REL, "SCARA控制系统手册_v1.1.docx")

SRC = ["00_版本说明.md", "01_使用手册.md", "02_代码说明.md"]

doc = Document()
st = doc.styles["Normal"]
st.font.name = "宋体"; st.font.size = Pt(10.5)
st.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
st.paragraph_format.line_spacing = 1.45
st.paragraph_format.space_after = Pt(3)

for sec in doc.sections:
    sec.top_margin = Cm(2.0); sec.bottom_margin = Cm(2.0)
    sec.left_margin = Cm(2.2); sec.right_margin = Cm(2.0)


def set_run(r, size=10.5, bold=False, mono=False):
    name = "Consolas" if mono else "宋体"
    r.font.name = name; r.font.size = Pt(size); r.bold = bold
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体" if not mono else "Consolas")


def add_heading(text, level):
    sizes = {1: 16, 2: 13, 3: 11.5}
    p = doc.add_paragraph()
    r = p.add_run(text); set_run(r, sizes.get(level, 11.5), True)
    p.paragraph_format.space_before = Pt(12 if level == 1 else 8)
    p.paragraph_format.space_after = Pt(5)
    return p


def add_para(text):
    p = doc.add_paragraph()
    # 行内 **粗体** 与 `代码`
    parts = re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            set_run(p.add_run(part[2:-2]), 10.5, True)
        elif part.startswith("`") and part.endswith("`"):
            set_run(p.add_run(part[1:-1]), 9.5, mono=True)
        else:
            set_run(p.add_run(part), 10.5)
    p.paragraph_format.space_after = Pt(3)
    return p


def add_bullet(text):
    p = doc.add_paragraph()
    set_run(p.add_run("• "), 10.5)
    add_runs(p, text)
    p.paragraph_format.left_indent = Cm(0.6)
    p.paragraph_format.space_after = Pt(2)


def add_runs(p, text):
    parts = re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            set_run(p.add_run(part[2:-2]), 10.5, True)
        elif part.startswith("`") and part.endswith("`"):
            set_run(p.add_run(part[1:-1]), 9.5, mono=True)
        else:
            set_run(p.add_run(part), 10.5)


def add_code(lines):
    p = doc.add_paragraph()
    r = p.add_run("\n".join(lines))
    set_run(r, 9, mono=True)
    p.paragraph_format.left_indent = Cm(0.6)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.line_spacing = 1.1


def add_table(rows):
    if not rows:
        return
    header = rows[0]
    body = rows[1:]
    t = doc.add_table(rows=1, cols=len(header)); t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]; c.text = ""
        pp = c.paragraphs[0]; pp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        set_run(pp.add_run(h), 9, True)
    for row in body:
        cells = t.add_row().cells
        for i, v in enumerate(row[:len(header)]):
            cells[i].text = ""
            add_runs(cells[i].paragraphs[0], v)
            for r in cells[i].paragraphs[0].runs:
                r.font.size = Pt(8.5)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


# ---------- 封面 ----------
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(60)
set_run(p.add_run("1/8 缩比 SCARA 样机"), 22, True)
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
set_run(p.add_run("控制系统技术手册"), 20, True)
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(20)
set_run(p.add_run("使用手册 · 代码说明 · 版本记录"), 12)
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(40)
set_run(p.add_run("版本 v1.1"), 12)
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
set_run(p.add_run("2026 年 12 月 2 日"), 11)
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(30)
set_run(p.add_run("指导教师：郑荣业"), 10.5)
doc.add_page_break()

# ---------- 解析 Markdown ----------
for fn in SRC:
    path = os.path.join(REL, fn)
    if not os.path.exists(path):
        print("跳过缺失:", fn); continue
    with open(path, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()

    i = 0
    while i < len(lines):
        ln = lines[i]
        s = ln.rstrip()

        if s.startswith("```"):
            i += 1
            code = []
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i]); i += 1
            add_code(code); i += 1
            continue

        if s.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:\-|]+\|$", lines[i + 1].strip()):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                raw = lines[i].strip().strip("|")
                cells = [c.strip() for c in raw.split("|")]
                if not re.match(r"^[\s:\-]+$", "".join(cells)):
                    rows.append(cells)
                i += 1
            add_table(rows)
            continue

        if s.startswith("#"):
            m = re.match(r"^(#+)\s*(.*)$", s)
            add_heading(m.group(2), len(m.group(1)))
            i += 1; continue

        if s.startswith(">"):
            add_para(s.lstrip("> ").strip()); i += 1; continue

        if s.startswith("- ") or s.startswith("* "):
            add_bullet(s[2:].strip()); i += 1; continue

        m = re.match(r"^\d+\.\s+(.*)$", s)
        if m:
            add_bullet(m.group(1).strip()); i += 1; continue

        if s.strip() == "":
            i += 1; continue

        add_para(s.strip())
        i += 1

    doc.add_page_break()

doc.save(OUT)
print("saved:", OUT)
