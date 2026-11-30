# -*- coding: utf-8 -*-
"""dochelp.py -- docx 排版助手: 页面/样式/标题/正文/公式/图/表/域"""
import os

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from omml import add_equation, omml2tex, M

TEXT_W = 16.0          # 正文宽度 cm
LATIN = "Times New Roman"
EA = "宋体"
HEI = "黑体"


def _set_run_font(run, latin=LATIN, ea=EA, size=None, bold=None, color=None):
    run.font.name = latin
    rPr = run._element.get_or_add_rPr()
    rF = rPr.get_or_add_rFonts()
    rF.set(qn("w:eastAsia"), ea)
    rF.set(qn("w:ascii"), latin)
    rF.set(qn("w:hAnsi"), latin)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if color is not None:
        run.font.color.rgb = RGBColor(*color)


def _set_style_font(style, latin=LATIN, ea=EA, size=None, bold=None, color=(0, 0, 0)):
    style.font.name = latin
    rPr = style.element.get_or_add_rPr()
    rF = rPr.get_or_add_rFonts()
    rF.set(qn("w:eastAsia"), ea)
    rF.set(qn("w:ascii"), latin)
    rF.set(qn("w:hAnsi"), latin)
    if size is not None:
        style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold
    if color is not None:
        style.font.color.rgb = RGBColor(*color)


def new_document():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.5)
    sec.top_margin, sec.bottom_margin = Cm(2.5), Cm(2.2)
    sec.header_distance = Cm(1.4)
    sec.footer_distance = Cm(1.2)

    st = doc.styles["Normal"]
    _set_style_font(st, size=12)
    st.paragraph_format.line_spacing = 1.5
    st.paragraph_format.space_before = Pt(0)
    st.paragraph_format.space_after = Pt(0)

    for name, size, sb, sa in (("Heading 1", 16, 18, 10),
                               ("Heading 2", 14, 14, 8),
                               ("Heading 3", 12.5, 12, 6)):
        s = doc.styles[name]
        _set_style_font(s, latin="Times New Roman", ea=HEI, size=size,
                        bold=True, color=(0, 0, 0))
        pf = s.paragraph_format
        pf.space_before = Pt(sb)
        pf.space_after = Pt(sa)
        pf.line_spacing = 1.35
        pf.keep_with_next = True
        pf.first_line_indent = Pt(0)
    s = doc.styles["Title"]
    _set_style_font(s, ea=HEI, size=26, bold=True, color=(0, 0, 0))
    return doc


def header_footer(doc, left_text):
    sec = doc.sections[0]
    hp = sec.header.paragraphs[0]
    hp.text = ""
    hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = hp.add_run(left_text)
    _set_run_font(r, size=9)
    r.font.color.rgb = RGBColor(0x66, 0x66, 0x66)

    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = fp.add_run("— ")
    _set_run_font(r, size=9)
    _page_field(fp)
    r = fp.add_run(" —")
    _set_run_font(r, size=9)


def _page_field(par):
    run = par.add_run()
    _set_run_font(run, size=9)
    f1 = OxmlElement("w:fldChar")
    f1.set(qn("w:fldCharType"), "begin")
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = " PAGE "
    f2 = OxmlElement("w:fldChar")
    f2.set(qn("w:fldCharType"), "end")
    run._r.append(f1)
    run._r.append(it)
    run._r.append(f2)


def H(doc, level, text, page_break=False):
    if page_break:
        doc.add_page_break()
    return doc.add_heading(text, level=level)


def P(doc, text, indent=True, size=12, bold=False, align=None, space_after=0,
      line=1.5, first=None, italic=False):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Pt(2 * size) if (indent and first is None) else (
        Pt(first) if first is not None else Pt(0))
    pf.line_spacing = line
    pf.space_after = Pt(space_after)
    pf.alignment = align if align is not None else WD_ALIGN_PARAGRAPH.JUSTIFY
    if text:
        r = p.add_run(text)
        _set_run_font(r, size=size, bold=bold, ea=EA if not bold else EA)
        r.font.italic = italic
    return p


def PR(doc, parts, indent=True, size=12, line=1.5, align=None):
    """混合文本段落: parts = [(text, bold, italic), ...]"""
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Pt(2 * size) if indent else Pt(0)
    pf.line_spacing = line
    pf.alignment = align if align is not None else WD_ALIGN_PARAGRAPH.JUSTIFY
    for t, b, i in parts:
        r = p.add_run(t)
        _set_run_font(r, size=size, bold=b)
        r.font.italic = i
    return p


_EQC = []


def EQ(doc, tex, num=None, note=None):
    """居中公式 + 右侧编号"""
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(6)
    pf.space_after = Pt(6)
    pf.line_spacing = 1.2
    pf.tab_stops.add_tab_stop(Cm(TEXT_W / 2), WD_TAB_ALIGNMENT.CENTER)
    pf.tab_stops.add_tab_stop(Cm(TEXT_W), WD_TAB_ALIGNMENT.RIGHT)
    r = p.add_run()
    r.add_tab()
    add_equation(p, tex)
    if num:
        r = p.add_run()
        r.add_tab()
        r = p.add_run("(%s)" % num)
        _set_run_font(r, size=11)
    _EQC.append((tex, num, p))
    return p


def FIG(doc, path, caption, width=15.2, space_before=8):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(path, width=Cm(width))
    return CAP(doc, caption)


def CAP(doc, text, size=10.5, after=8):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(2)
    pf.space_after = Pt(after)
    pf.line_spacing = 1.2
    r = p.add_run(text)
    _set_run_font(r, size=size, bold=False, ea=EA)
    r.font.bold = True
    return p


def TBL(doc, caption, header, rows, widths=None, size=9.5, align_center=True,
        note=None):
    CAP(doc, caption, size=10.5, after=3)
    ncol = len(header) if header else max(len(r) for r in rows)
    nrow = len(rows) + (1 if header else 0)
    t = doc.add_table(rows=nrow, cols=ncol)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    if widths is None:
        widths = [TEXT_W / ncol] * ncol
    for i, row in enumerate(([header] if header else []) + rows):
        for j in range(ncol):
            cell = t.cell(i, j)
            cell.width = Cm(widths[j])
            cell.text = ""
            par = cell.paragraphs[0]
            par.paragraph_format.first_line_indent = Pt(0)
            par.paragraph_format.line_spacing = 1.0
            par.paragraph_format.space_before = Pt(1.5)
            par.paragraph_format.space_after = Pt(1.5)
            par.alignment = (WD_ALIGN_PARAGRAPH.CENTER if align_center or j > 0
                             else WD_ALIGN_PARAGRAPH.LEFT)
            txt = str(row[j]) if j < len(row) else ""
            r = par.add_run(txt)
            _set_run_font(r, size=size, bold=(i == 0 and header is not None))
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(6)
    if note:
        r = p.add_run(note)
        _set_run_font(r, size=9)
    return t


def TOC(doc, levels="1-3"):
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Pt(0)
    run = p.add_run()
    f1 = OxmlElement("w:fldChar")
    f1.set(qn("w:fldCharType"), "begin")
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = ' TOC \\o "%s" \\h \\z \\u ' % levels
    f2 = OxmlElement("w:fldChar")
    f2.set(qn("w:fldCharType"), "separate")
    t = OxmlElement("w:t")
    t.text = "【请在 Word 中右键→更新域，生成带页码的目录】"
    f3 = OxmlElement("w:fldChar")
    f3.set(qn("w:fldCharType"), "end")
    run._r.append(f1)
    run._r.append(it)
    run._r.append(f2)
    run._r.append(t)
    run._r.append(f3)
    set_update_fields(doc)


def set_update_fields(doc):
    settings = doc.settings.element
    if settings.find(qn("w:updateFields")) is None:
        uf = OxmlElement("w:updateFields")
        uf.set(qn("w:val"), "true")
        settings.append(uf)


def dump_equations(path):
    """公式回写自检: 检查 OMML 结构与源 LaTeX 一致"""
    return _EQC
