# -*- coding: utf-8 -*-
"""design.py -- 基准设计(第5组)三构型参数与实例化, 供绘图/报告调用"""
import numpy as np

from robotmath import RRRR, SCARA, DELTA, link_mass

# ---- 任务输入 (第 5 组) ----
PAYLOAD = 38.0
R_WORK = 1.80
ACC = 0.3e-3
ALPHA = np.deg2rad(130.0)
M_TOOL = 0.10 * PAYLOAD + 4.0
M_END = PAYLOAD + M_TOOL

# ---- RRRR ----
RR = dict(h1=0.90, L1=1.1552928937719649, L2=1.1552928937719649, dt=0.198,
          r_min=0.63, z_lo=0.09, z_hi=1.71,
          J2=(10.0, 125.0), J3=(-155.0, 0.0))

# ---- SCARA ----
SC = dict(a1=1.008, a2=1.008, h1=1.098, stroke=0.594, r_min=0.63)

# ---- Delta ----
DL = dict(Rb=0.35, rp=0.12, Lu=0.55, Ll=1.10, payload=5.0)


def make_rrrr():
    arm = RRRR(RR["h1"], RR["L1"], RR["L2"], RR["dt"],
               masses=(180.0, link_mass(RR["L1"], 0.24, 0.20, 0.008)[0] + 14.0,
                       link_mass(RR["L2"], 0.20, 0.17, 0.007)[0] + 22.0, M_END))
    arm.q_lim = np.deg2rad([[-170, 170], list(RR["J2"]), list(RR["J3"]), [-180, 180]])
    return arm


def make_scara():
    return SCARA(SC["a1"], SC["a2"], SC["h1"], SC["stroke"],
                 masses=(link_mass(SC["a1"], 0.20, 0.18, 0.008)[0] + 150.0,
                         link_mass(SC["a2"], 0.16, 0.15, 0.006)[0] + 60.0, 55.0, M_END))


def make_delta(payload=None):
    p = DL["payload"] if payload is None else payload
    return DELTA(DL["Rb"], DL["rp"], DL["Lu"], DL["Ll"],
                 masses=None if payload is None else
                 (DELTA(DL["Rb"], DL["rp"], DL["Lu"], DL["Ll"]).mu,
                  DELTA(DL["Rb"], DL["rp"], DL["Lu"], DL["Ll"]).mf,
                  DELTA(DL["Rb"], DL["rp"], DL["Lu"], DL["Ll"]).mpl, 12.0 + p))


def q_rrrr_home():
    return np.array([0.0, np.deg2rad(50), np.deg2rad(-80), 0.0])


def q_scara_home():
    return np.array([0.0, np.deg2rad(60), 0.30, 0.0])


def q_delta_home():
    return np.array([np.deg2rad(50)] * 3 + [0.0])
