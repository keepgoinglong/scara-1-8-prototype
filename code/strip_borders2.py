# -*- coding: utf-8 -*-
"""strip_borders2.py -- 更宽松的 GroupBox -> Box 转换"""
import re

P = r"D:\document\deepseek-harness\default-workspace\robot_design\firmware\tools\robot_panel.ps1"

with open(P, "r", encoding="utf-8-sig") as f:
    lines = f.read().splitlines()

out = []
i = 0
converted = 0
while i < len(lines):
    ln = lines[i]
    m = re.match(r"^\$(\w+)=New-Object System\.Windows\.Forms\.GroupBox$", ln.strip())
    if not m:
        out.append(ln)
        i += 1
        continue

    name = m.group(1)
    # 收集块：直到出现 .Size=
    block = [ln]
    j = i + 1
    while j < len(lines) and j < i + 8:
        block.append(lines[j])
        if re.search(r"\$%s\.Size=" % re.escape(name), lines[j]):
            break
        j += 1

    text = ""
    loc = None
    size = None
    for b in block:
        mt = re.search(r'\.Text="([^"]*)"', b)
        if mt:
            text = mt.group(1)
        ml = re.search(r"\.Location=.*?-ArgumentList (\d+),\s*(\d+)", b)
        if ml:
            loc = (int(ml.group(1)), int(ml.group(2)))
        ms = re.search(r"\.Size=.*?-ArgumentList (\d+),\s*(\d+)", b)
        if ms:
            size = (int(ms.group(1)), int(ms.group(2)))

    if loc and size and text:
        out.append('$%s=Box "%s" %d %d %d %d' % (name, text, loc[0], loc[1], size[0], size[1]))
        converted += 1
        i = j + 1
    else:
        # 解析失败，原样保留
        out.extend(block)
        i = j + 1

src = "\n".join(out)

# 删除紧随的 ForeColor 行与 SectionStyle 调用
src = re.sub(r"^\$(box\w+)\.ForeColor=\[System\.Drawing\.Color\]::[\w\.\(\)\d, ]+\r?\n", "", src, flags=re.M)
src = re.sub(r"SectionStyle \$box\w+; ", "", src)

with open(P, "w", encoding="utf-8-sig") as f:
    f.write(src)

print("转换成功:", converted)
print("剩余 GroupBox:", src.count("System.Windows.Forms.GroupBox"))
print("剩余 SectionStyle:", src.count("SectionStyle"))
