# -*- coding: utf-8 -*-
"""strip_borders.py -- 把 GroupBox 换成无边框面板，去掉按钮/输入框描边"""
import re
import sys

P = r"D:\document\deepseek-harness\default-workspace\robot_design\firmware\tools\robot_panel.ps1"

with open(P, "r", encoding="utf-8-sig") as f:
    src = f.read()

orig_len = len(src)

# 1) GroupBox 三行定义 -> Box 一行
pat = re.compile(
    r"\$(box\w+)=New-Object System\.Windows\.Forms\.GroupBox\r?\n"
    r"\$(box\w+)\.Text=\"([^\"]*)\"; \$\2\.Location=New-Object System\.Drawing\.Point -ArgumentList (\d+),(\d+)\r?\n"
    r"\$\2\.Size=New-Object System\.Drawing\.Size -ArgumentList (\d+),(\d+)\r?\n"
)
count = [0]


def repl(m):
    name = m.group(1)
    title = m.group(3)
    x, y, w, h = m.group(4), m.group(5), m.group(6), m.group(7)
    count[0] += 1
    return f'${name}=Box "{title}" {x} {y} {w} {h}\n'


src = pat.sub(repl, src)
print("转换 GroupBox -> Box:", count[0], "个")

# 2) 删除紧随其后的 ForeColor 行
src = re.sub(r"^\$(box\w+)\.ForeColor=\[System\.Drawing\.Color\]::\w+\r?\n", "", src, flags=re.M)

# 3) 删除 SectionStyle 调用
src = re.sub(r"SectionStyle \$box\w+; ", "", src)
src = re.sub(r"SectionStyle \$box\w+\r?\n", "", src)

with open(P, "w", encoding="utf-8-sig") as f:
    f.write(src)

print("原长 %d -> 新长 %d" % (orig_len, len(src)))
print("剩余 GroupBox 引用:", src.count("System.Windows.Forms.GroupBox"))
print("剩余 SectionStyle:", src.count("SectionStyle"))
