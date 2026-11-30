# -*- coding: utf-8 -*-
import numpy as np
import design as D

dl = D.make_delta()
rhos = np.linspace(0, 0.85, 120)


def rho_max_at(phi, z):
    best = 0.0
    for rr in rhos:
        P = np.array([rr * np.cos(phi), rr * np.sin(phi), z])
        q = dl.ik(P)
        if q is not None and dl.q_in_limits(q):
            best = rr
    return best


for z in np.linspace(dl.h0 - 0.28, dl.h0 + 0.05, 12):
    print(f"z={z:7.3f}  rho(0deg)={rho_max_at(0.0, z):.3f}  rho(60deg)={rho_max_at(np.pi/3, z):.3f}")
