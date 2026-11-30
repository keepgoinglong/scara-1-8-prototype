# -*- coding: utf-8 -*-
"""
omml.py -- 轻量 LaTeX 子集 -> OMML (Office Math) 转换器
支持: 分式 \\frac{}{}, 上下标 ^ _ , 根式 \\sqrt{}, 括号 \\left( \\right),
      矩阵 \\begin{bmatrix}..\\end{bmatrix}, 求和 \\sum_{}^{}, 重音 \\dot \\ddot \\hat,
      希腊字母与常用运算符, \\mathbf \\mathrm \\text, 普通文本.
输出可直接插入 python-docx 段落的 <m:oMath> 元素.
"""
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε",
    "zeta": "ζ", "eta": "η", "theta": "θ", "iota": "ι", "kappa": "κ",
    "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ", "pi": "π", "rho": "ρ",
    "sigma": "σ", "tau": "τ", "upsilon": "υ", "phi": "φ", "varphi": "φ",
    "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ",
    "Pi": "Π", "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
}
OPS = {
    "cdot": "·", "times": "×", "pm": "±", "mp": "∓", "approx": "≈",
    "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "neq": "≠",
    "to": "→", "rightarrow": "→", "leftarrow": "←", "Rightarrow": "⇒",
    "infty": "∞", "partial": "∂", "nabla": "∇", "in": "∈", "subset": "⊂",
    "sim": "∼", "propto": "∝", "degree": "°", "circ": "∘", "star": "⋆",
    "ast": "∗", "bullet": "•", "ldots": "…", "cdots": "⋯",
    "left[": "[", "right]": "]", "left(": "(", "right)": ")",
}
ACCENTS = {"dot": "\u0307", "ddot": "\u0308", "hat": "\u0302", "bar": "\u0304",
           "tilde": "\u0303", "vec": "\u20d7", "check": "\u030c"}
SPACES = {"quad": "\u2003", ",": "\u2009", ";": "\u2005", " ": " ",
          ":": "\u2005"}


def esc(t):
    return (t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def run(text, upright=False, bold=False):
    pr = ""
    if upright or bold:
        pr = "<m:rPr>"
        if bold:
            pr += '<m:sty m:val="b"/>'
        else:
            pr += '<m:sty m:val="p"/>'
        pr += "</m:rPr>"
    return ('<m:r>%s<m:t xml:space="preserve">%s</m:t></m:r>'
            % (pr, esc(text)))


class Parser:
    def __init__(self, s):
        self.s = s
        self.i = 0

    # ---------- 基础 ----------
    def peek(self):
        return self.s[self.i] if self.i < len(self.s) else ""

    def skip_ws(self):
        while self.peek() in (" ", "\n", "\t"):
            self.i += 1

    def read_group(self):
        """读取 {..} 或单个字符, 返回 (omml, 是否单字符)"""
        self.skip_ws()
        if self.peek() == "{":
            self.i += 1
            inner = self.seq(stop="}")
            if self.peek() == "}":
                self.i += 1
            return inner
        if self.peek() == "\\":
            return self.command()
        if self.peek():
            ch = self.s[self.i]
            self.i += 1
            return run(ch)
        return ""

    def command(self):
        assert self.peek() == "\\"
        self.i += 1
        # 读取命令名
        j = self.i
        while j < len(self.s) and (self.s[j].isalpha()):
            j += 1
        name = self.s[self.i:j]
        if not name:                       # \{ \} \, 等
            ch = self.s[self.i]
            self.i += 1
            if ch in SPACES:
                return run(SPACES[ch])
            return run(ch)
        self.i = j
        # ---------- 结构 ----------
        if name == "frac":
            a = self.read_group()
            b = self.read_group()
            return ('<m:f><m:num>%s</m:num><m:den>%s</m:den></m:f>' % (a, b))
        if name == "sqrt":
            a = self.read_group()
            return ('<m:rad><m:radPr><m:degHide m:val="1"/></m:radPr>'
                    '<m:deg/><m:e>%s</m:e></m:rad>' % a)
        if name in ("mathbf", "boldsymbol"):
            inner = self.read_group()
            inner = inner.replace('<m:r><m:t', '<m:r><m:rPr><m:sty m:val="bi"/></m:rPr><m:t')
            return inner
        if name in ("mathrm", "text", "unit", "operatorname"):
            content = self.raw_group()
            return run(content, upright=True)
        if name in ("begin",):
            env = self.raw_group()
            return self.matrix(env)
        if name in ("left", "right"):
            return ""          # 由 case 处理; 单独出现时忽略
        if name == "sum":
            sub = sup = ""
            self.skip_ws()
            if self.peek() == "_":
                self.i += 1
                sub = self.read_group()
            self.skip_ws()
            if self.peek() == "^":
                self.i += 1
                sup = self.read_group()
            body = self.read_group()
            return ('<m:nary><m:naryPr><m:chr m:val="∑"/><m:limLoc m:val="undOvr"/>'
                    '</m:naryPr><m:sub>%s</m:sub><m:sup>%s</m:sup><m:e>%s</m:e>'
                    '</m:nary>' % (sub, sup, body))
        if name in ACCENTS:
            a = self.read_group()
            return ('<m:acc><m:accPr><m:chr m:val="%s"/></m:accPr><m:e>%s</m:e>'
                    '</m:acc>' % (ACCENTS[name], a))
        if name in GREEK:
            return run(GREEK[name])
        if name in OPS:
            return run(OPS[name])
        if name in SPACES:
            return run(SPACES[name])
        if name in ("quad", "qquad"):
            return run("\u2003")
        return run(name)

    def raw_group(self):
        self.skip_ws()
        if self.peek() != "{":
            ch = self.peek()
            self.i += 1
            return ch
        depth = 0
        out = []
        while self.i < len(self.s):
            ch = self.s[self.i]
            if ch == "{":
                depth += 1
                if depth > 1:
                    out.append(ch)
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    self.i += 1
                    break
                out.append(ch)
            else:
                out.append(ch)
            self.i += 1
        return "".join(out)

    def matrix(self, env):
        rows = []
        cur = []
        cell = []
        depth = 1
        while self.i < len(self.s):
            if self.s.startswith("\\end", self.i):
                k = self.s.find("{", self.i)
                self.i = self.s.find("}", k) + 1
                break
            ch = self.s[self.i]
            if self.s.startswith("\\\\", self.i):
                cur.append("".join(cell))
                rows.append(cur)
                cur, cell = [], []
                self.i += 2
                continue
            if ch == "&":
                cur.append("".join(cell))
                cell = []
                self.i += 1
                continue
            cell.append(ch)
            self.i += 1
        if cell or cur:
            cur.append("".join(cell))
            rows.append(cur)
        ncol = max(len(r) for r in rows) if rows else 1
        beg, end = ("[", "]") if env == "bmatrix" else (
            ("(", ")") if env == "pmatrix" else ("", ""))
        mc = ('<m:mPr><m:mcs><m:mc><m:mcPr>'
              '<m:count m:val="%d"/><m:mcJc m:val="center"/>'
              '</m:mcPr></m:mc></m:mcs></m:mPr>' % ncol)
        body = ""
        for r in rows:
            body += "<m:mr>"
            for k in range(ncol):
                cell_tex = r[k] if k < len(r) else ""
                body += "<m:e>%s</m:e>" % Parser(cell_tex).seq(stop=None)
            body += "</m:mr>"
        mat = "<m:m>%s%s</m:m>" % (mc, body)
        if beg:
            return ('<m:d><m:dPr><m:begChr m:val="%s"/><m:endChr m:val="%s"/>'
                    '</m:dPr><m:e>%s</m:e></m:d>' % (beg, end, mat))
        return mat

    # ---------- 序列 ----------
    def seq(self, stop=None):
        out = []
        pending = []          # 已解析节点, 用于 ^ _ 绑定
        while True:
            self.skip_ws()
            ch = self.peek()
            if ch == "":
                break
            if stop and ch == stop:
                break
            if ch in "^_":
                base = pending.pop() if pending else run("")
                sub = sup = ""
                while self.peek() in ("^", "_"):
                    c = self.peek()
                    self.i += 1
                    g = self.read_group()
                    if c == "_":
                        sub = g
                    else:
                        sup = g
                    self.skip_ws()
                if sub and sup:
                    node = ('<m:sSubSup><m:e>%s</m:e><m:sub>%s</m:sub>'
                            '<m:sup>%s</m:sup></m:sSubSup>' % (base, sub, sup))
                elif sub:
                    node = ('<m:sSub><m:e>%s</m:e><m:sub>%s</m:sub></m:sSub>'
                            % (base, sub))
                else:
                    node = ('<m:sSup><m:e>%s</m:e><m:sup>%s</m:sup></m:sSup>'
                            % (base, sup))
                pending.append(node)
                continue
            if ch == "{":
                self.i += 1
                inner = self.seq(stop="}")
                if self.peek() == "}":
                    self.i += 1
                pending.append(inner)
                continue
            if ch == "\\":
                if self.s.startswith("\\left", self.i):
                    self.i += 5
                    beg = self.read_chr()
                    inner = self.seq(stop=None)
                    # 找到 \right
                    k = self.s.find("\\right", self.i)
                    end = ")"
                    if k >= 0:
                        j = k + 6
                        while j < len(self.s) and self.s[j] in " \n":
                            j += 1
                        end = self.s[j] if j < len(self.s) else ")"
                        self.i = j + 1
                    pending.append(
                        '<m:d><m:dPr><m:begChr m:val="%s"/><m:endChr m:val="%s"/>'
                        '</m:dPr><m:e>%s</m:e></m:d>' % (esc(beg), esc(end), inner))
                    continue
                if self.s.startswith("\\right", self.i):
                    self.i += 6
                    self.read_chr()
                    break
                pending.append(self.command())
                continue
            # 普通字符: 连续字母/数字合并为一个 run
            j = self.i
            while j < len(self.s) and self.s[j] not in "\\^_{}$&}" and \
                    not self.s.startswith("\\\\", j):
                j += 1
            if j == self.i:
                j = self.i + 1
            txt = self.s[self.i:j]
            self.i = j
            pending.append(run(txt))
        out = "".join(pending)
        return out

    def read_chr(self):
        self.skip_ws()
        ch = self.s[self.i]
        self.i += 1
        return ch


def omml(tex, display=False):
    """返回可插入段落的 oMath 元素"""
    body = Parser(tex).seq()
    xml = '<m:oMath %s>%s</m:oMath>' % (nsdecls("m"), body)
    return parse_xml(xml)


M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"


def omml2tex(el):
    """把 oMath 元素回写为伪 LaTeX, 用于结构自检"""
    tag = el.tag.split("}")[1] if "}" in el.tag else el.tag
    kids = list(el)
    if tag == "r":
        t = "".join(x.text or "" for x in el.iter(M + "t"))
        pr = el.find(M + "rPr")
        if pr is not None and pr.find(M + "sty") is not None:
            return "\\mathrm{%s}" % t
        return t
    if tag == "f":
        num = el.find(M + "num")
        den = el.find(M + "den")
        return "\\frac{%s}{%s}" % (omml2tex(num), omml2tex(den))
    if tag == "sSub":
        return "%s_{%s}" % (omml2tex(el.find(M + "e")), omml2tex(el.find(M + "sub")))
    if tag == "sSup":
        return "%s^{%s}" % (omml2tex(el.find(M + "e")), omml2tex(el.find(M + "sup")))
    if tag == "sSubSup":
        return "%s_{%s}^{%s}" % (omml2tex(el.find(M + "e")),
                                 omml2tex(el.find(M + "sub")),
                                 omml2tex(el.find(M + "sup")))
    if tag == "rad":
        return "\\sqrt{%s}" % omml2tex(el.find(M + "e"))
    if tag == "acc":
        pr = el.find(M + "accPr")
        ch = pr.find(M + "chr").get(M + "val") if pr is not None else ""
        name = {chr(0x307): "dot", chr(0x308): "ddot", chr(0x302): "hat",
                chr(0x304): "bar", chr(0x303): "tilde"}.get(ch, "dot")
        return "\\%s{%s}" % (name, omml2tex(el.find(M + "e")))
    if tag == "d":
        pr = el.find(M + "dPr")
        beg = pr.find(M + "begChr").get(M + "val") if pr is not None else "("
        end = pr.find(M + "endChr").get(M + "val") if pr is not None else ")"
        inner = "".join(omml2tex(e) for e in el.findall(M + "e"))
        if inner.startswith("\\begin{bmatrix}"):
            return inner
        return "\\left%s%s\\right%s" % (beg, inner, end)
    if tag == "m":
        rows = []
        for mr in el.findall(M + "mr"):
            rows.append(" & ".join(omml2tex(e) for e in mr.findall(M + "e")))
        return "\\begin{bmatrix}%s\\end{bmatrix}" % "\\\\".join(rows)
    if tag == "nary":
        pr = el.find(M + "naryPr")
        ch = pr.find(M + "chr").get(M + "val") if pr is not None else "∑"
        sub = el.find(M + "sub")
        sup = el.find(M + "sup")
        s = "\\sum"
        if sub is not None:
            s += "_{%s}" % omml2tex(sub)
        if sup is not None:
            s += "^{%s}" % omml2tex(sup)
        return s + "{%s}" % omml2tex(el.find(M + "e"))
    if tag in ("oMath", "e", "num", "den", "sub", "sup", "oMathPara"):
        return "".join(omml2tex(k) for k in kids)
    return "".join(omml2tex(k) for k in kids)


def add_equation(paragraph, tex):
    paragraph._p.append(omml(tex))


def norm(tex):
    """归一化: 去空白与冗余花括号, 便于结构比对"""
    out = []
    i = 0
    s = tex.replace(" ", "").replace("\\,", "")
    while i < len(s):
        ch = s[i]
        if ch in "{}" and (i + 1 < len(s)) and (i > 0) and \
                s[i + 1] not in "^{_}" and s[i - 1] not in "^{_":
            single = (i + 2 < len(s)) and s[i + 2] in "^{_}" or (i + 2 == len(s))
            if single and s[i + 1] != "\\":
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out)


if __name__ == "__main__":
    for t in [r"T_i^{i-1}=R_z(\theta_i)T_z(d_i)T_x(a_i)R_x(\alpha_i)",
              r"\mathbf{J}=\begin{bmatrix}a & b\\ c & d\end{bmatrix}",
              r"\dot{q}=\mathbf{J}^{-1}\dot{p}",
              r"w=\sqrt{\det(\mathbf{J}\mathbf{J}^{T})}"]:
        print(omml(t) is not None, t[:40])
