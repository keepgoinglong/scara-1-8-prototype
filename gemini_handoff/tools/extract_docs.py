# -*- coding: utf-8 -*-
"""重新生成 gemini_handoff/05_文档摘录/

用法：在仓库任意位置运行
    python gemini_handoff/tools/extract_docs.py

依赖：python-docx、openpyxl
"""
import csv
import os
import re
import shutil

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
import openpyxl

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "docs")
DST = os.path.join(ROOT, "gemini_handoff", "05_文档摘录")

JOBS = {
    "1_6缩比SCARA样机_电机与电控选型.docx": "选型报告_1_6缩比.md",
    "过程性报告_控制开发负责人.docx": "过程性报告.md",
    "工作日志_20261124.docx": "工作日志_20261124.md",
    "工作日志_20261125.docx": "工作日志_20261125.md",
}


def para_text(p):
    el = getattr(p, "_p", p)
    return "".join(node.text or "" for node in el.iter(qn("w:t"))).strip()


def heading_level(style_name):
    if not style_name:
        return 0
    low = style_name.lower()
    if "heading" not in low and "标题" not in style_name:
        return 0
    m = re.search(r"(\d+)", style_name)
    return min(int(m.group(1)), 4) if m else 1


def cell_text(cell):
    t = " ".join(para_text(p) for p in cell.paragraphs).strip()
    return t.replace("|", "\\|").replace("\n", " ")


def table_md(tbl):
    rows = [[cell_text(c) for c in r.cells] for r in tbl.rows]
    if not rows:
        return []
    ncol = max(len(r) for r in rows)
    rows = [r + [""] * (ncol - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * ncol]
    out.extend("| " + " | ".join(r) + " |" for r in rows[1:])
    return out


def docx_to_md(path):
    doc = Document(path)
    lines, blank = [], True
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            para = Paragraph(child, doc)
            text = para_text(para._p)
            if not text:
                continue
            lvl = heading_level(para.style.name if para.style is not None else "")
            if lvl:
                lines.extend(["", "#" * lvl + " " + text, ""])
                blank = True
            else:
                lines.append(text)
                blank = False
        elif child.tag == qn("w:tbl"):
            tbl = Table(child, doc)
            if not blank:
                lines.append("")
            lines.extend(table_md(tbl))
            lines.append("")
            blank = True
    out, blanks = [], 0
    for ln in lines:
        if ln == "":
            blanks += 1
            if blanks <= 1:
                out.append("")
        else:
            blanks = 0
            out.append(ln)
    return "\n".join(out).strip() + "\n"


def main():
    os.makedirs(DST, exist_ok=True)
    for src, dst in JOBS.items():
        src_path = os.path.join(SRC, src)
        if not os.path.exists(src_path):
            print("skip (missing):", src)
            continue
        md = docx_to_md(src_path)
        with open(os.path.join(DST, dst), "w", encoding="utf-8") as f:
            f.write(md)
        print("ok", dst, len(md), "chars")

    xlsx = os.path.join(SRC, "采购清单_1_6SCARA样机.xlsx")
    if os.path.exists(xlsx):
        wb = openpyxl.load_workbook(xlsx, data_only=True)
        ws = wb.active
        with open(os.path.join(DST, "采购清单_1_6.csv"), "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            for row in ws.iter_rows(values_only=True):
                if any(v is not None and str(v).strip() for v in row):
                    w.writerow(["" if v is None else v for v in row])
        print("ok 采购清单_1_6.csv", ws.max_row, "rows")

    risk = os.path.join(SRC, "布线风险清单.md")
    if os.path.exists(risk):
        shutil.copy(risk, os.path.join(DST, "布线风险清单.md"))
        print("ok 布线风险清单.md")


if __name__ == "__main__":
    main()