# -*- coding: utf-8 -*-
"""docctx.py -- 报告共享数据与格式化助手"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "out")
FIG = os.path.join(HERE, "..", "figures")
DOC = os.path.join(HERE, "..", "docs", "三种构型数学模型.docx")

R = json.load(open(os.path.join(OUT, "results.json"), encoding="utf-8"))
V = json.load(open(os.path.join(OUT, "verify.json"), encoding="utf-8"))
rr, sc, dr, db = R["rrrr"], R["scara"], R["delta_ref"], R["delta_big"]
g5 = R["base"]


def f(x, n=1):
    return ("%%.%df" % n) % x


def sci(x, n=2):
    e = int(np.floor(np.log10(abs(x)))) if x else 0
    m = x / 10 ** e
    return ("%%.%df" % n) % m + "×10^{%d}" % e


def fp(name):
    return os.path.join(FIG, name)
