# -*- coding: utf-8 -*-
"""
robotmath.py  --  4-DOF manipulators: RRRR(palletizing), SCARA, Delta(+1R)

统一约定
--------
世界系 O-xyz : z 轴竖直向上, 原点在基座回转轴线与安装地面交点.
任务空间位姿 : (p, psi), p in R^3 为工具中心点(TCP)位置, psi 为绕世界 z 轴
               的偏航角; 工具坐标系 z_T 轴竖直向下(指向工件), x_T 为夹持前进方向.
单位         : 内部一律 SI (m, rad, s, kg).
"""
from __future__ import annotations

import numpy as np

G = 9.80665  # 重力加速度 m/s^2

# --------------------------------------------------------------------------
# 基本旋转/变换
# --------------------------------------------------------------------------
def rotz(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def roty(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]])


def rotx(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]])


def htm(R=None, p=None):
    T = np.eye(4)
    if R is not None:
        T[:3, :3] = R
    if p is not None:
        T[:3, 3] = np.asarray(p, dtype=float)
    return T


def pose_matrix(p, psi):
    """任务位姿 -> 4x4 (工具 z 轴竖直向下)"""
    return htm(rotz(psi) @ rotx(np.pi), p)


def wrap(a):
    """wrap to (-pi, pi]"""
    a = np.asarray(a, dtype=float)
    return (a + np.pi) % (2 * np.pi) - np.pi


def tangent_dir(theta):
    """给定方位角 theta, 水平切向单位矢量 (-sin, cos, 0)"""
    return np.array([-np.sin(theta), np.cos(theta), 0.0])


def radial_dir(theta):
    return np.array([np.cos(theta), np.sin(theta), 0.0])


def box_section(b, h, t):
    """空心矩形截面: 面积 A, 主惯性矩 Iy, Iz"""
    A = b * h - (b - 2 * t) * (h - 2 * t)
    Iy = (b * h ** 3 - (b - 2 * t) * (h - 2 * t) ** 3) / 12.0
    Iz = (h * b ** 3 - (h - 2 * t) * (b - 2 * t) ** 3) / 12.0
    return A, Iy, Iz


def link_mass(length, b, h, t, rho=7850.0):
    """箱形截面杆件: 返回 (质量, 截面面积, 绕两横向轴的截面惯性矩)"""
    A, Iy, Iz = box_section(b, h, t)
    return rho * A * length, A, Iy, Iz


# --------------------------------------------------------------------------
# 4 自由度机械臂基类
# --------------------------------------------------------------------------
class Arm4:
    name = "Arm4"

    def fk(self, q):
        raise NotImplementedError

    def ik(self, p, psi=0.0, branch=0):
        raise NotImplementedError

    def jac(self, q):
        raise NotImplementedError

    def link_states(self, q):
        raise NotImplementedError

    def __init__(self):
        self.q_lim = np.array([[-np.pi, np.pi]] * 4, dtype=float)
        self.q_names = [r"$\theta_1$", r"$\theta_2$", r"$\theta_3$", r"$\theta_4$"]
        self.unit_names = ["rad", "rad", "rad", "rad"]
        self.vel_lim = np.array([2.0, 2.0, 2.0, 2.5])

    def pose(self, q):
        p, psi = self.fk(q)
        return pose_matrix(p, psi)

    def jac_num(self, q, h=1e-6):
        J = np.zeros((4, 4))
        for i in range(4):
            dq = np.zeros(4)
            dq[i] = h
            pm, psim = self.fk(q - dq)
            pp, psip = self.fk(q + dq)
            J[:3, i] = (pp - pm) / (2 * h)
            J[3, i] = (psip - psim) / (2 * h)
        return J

    def q_in_limits(self, q, tol=0.0):
        return bool(np.all(q >= self.q_lim[:, 0] - tol) and np.all(q <= self.q_lim[:, 1] + tol))

    def mass_matrix(self, q):
        M = np.zeros((4, 4))
        for L in self.link_states(q):
            Jv, Jw = self._link_jac(L, q)
            M += L["m"] * (Jv.T @ Jv) + Jw.T @ L["Ic"] @ Jw
        return M

    @staticmethod
    def _link_jac(L, q):
        Jv = np.zeros((3, 4))
        Jw = np.zeros((3, 4))
        dofs = L.get("dofs", list(range(len(L["joints"]))))
        for (e, p0, kind), k in zip(L["joints"], dofs):
            if kind == "R":
                Jv[:, k] += np.cross(e, L["pc"] - p0)
                Jw[:, k] += e
            else:
                Jv[:, k] += e
        return Jv, Jw

    def potential(self, q):
        V = 0.0
        for L in self.link_states(q):
            V += L["m"] * G * L["pc"][2]
        return V

    def gravity(self, q, h=1e-6):
        Gq = np.zeros(4)
        for i in range(4):
            dq = np.zeros(4)
            dq[i] = h
            Gq[i] = (self.potential(q + dq) - self.potential(q - dq)) / (2 * h)
        return Gq

    def dM(self, q, h=1e-5):
        n = 4
        dM_ = np.zeros((n, n, n))
        for k in range(n):
            dq = np.zeros(n)
            dq[k] = h
            dM_[:, :, k] = (self.mass_matrix(q + dq) - self.mass_matrix(q - dq)) / (2 * h)
        return dM_

    def coriolis(self, q, qd):
        """Christoffel: c_i = sum_jk Gamma_ijk qd_j qd_k"""
        dM_ = self.dM(q)
        c = np.zeros(4)
        for i in range(4):
            for j in range(4):
                for k in range(4):
                    gamma = 0.5 * (dM_[i, j, k] + dM_[i, k, j] - dM_[j, k, i])
                    c[i] += gamma * qd[j] * qd[k]
        return c

    def tau(self, q, qd=None, qdd=None):
        if qd is None:
            qd = np.zeros(4)
        if qdd is None:
            qdd = np.zeros(4)
        return self.mass_matrix(q) @ qdd + self.coriolis(q, qd) + self.gravity(q)

    def manipulability(self, q):
        Jp = self.jac(q)[:3, :3]
        w = np.sqrt(max(np.linalg.det(Jp @ Jp.T), 0.0))
        s = np.linalg.svd(Jp, compute_uv=False)
        cond = s[0] / max(s[-1], 1e-12)
        return w, cond, s


# --------------------------------------------------------------------------
# 1) RRRR: 4 轴关节型(码垛)机械臂
# --------------------------------------------------------------------------
class RRRR(Arm4):
    name = "RRRR"

    def __init__(self, h1, L1, L2, dt, masses=None):
        super().__init__()
        self.h1, self.L1, self.L2, self.dt = float(h1), float(L1), float(L2), float(dt)
        self.q_names = [r"$\theta_1$", r"$\theta_2$", r"$\theta_3$", r"$\theta_4$"]
        self.unit_names = ["rad", "rad", "rad", "rad"]
        self.q_lim = np.deg2rad([[-170, 170], [-45, 80], [-150, 0], [-180, 180]])
        self.vel_lim = np.array([1.92, 1.75, 2.09, 2.62])
        self.set_masses(*(masses or self.default_masses()))

    def default_masses(self):
        L1, L2 = self.L1, self.L2
        m2 = link_mass(L1, 0.24, 0.20, 0.008)[0] + 0.35 * 40.0
        m3 = link_mass(L2, 0.20, 0.17, 0.007)[0] + 22.0
        m4 = 42.0
        m1 = 180.0
        return m1, m2, m3, m4

    def set_masses(self, m1, m2, m3, m4):
        self.m1, self.m2, self.m3, self.m4 = float(m1), float(m2), float(m3), float(m4)

    def fk(self, q):
        th1, th2, th3, th4 = q
        c1, s1 = np.cos(th1), np.sin(th1)
        c2, s2 = np.cos(th2), np.sin(th2)
        c23, s23 = np.cos(th2 + th3), np.sin(th2 + th3)
        rho = self.L1 * c2 + self.L2 * c23
        p = np.array([rho * c1, rho * s1,
                      self.h1 + self.L1 * s2 + self.L2 * s23 - self.dt])
        return p, th1 + th4

    def wrist(self, q):
        th1, th2, th3 = q[0], q[1], q[2]
        c1, s1 = np.cos(th1), np.sin(th1)
        rho = self.L1 * np.cos(th2) + self.L2 * np.cos(th2 + th3)
        return np.array([rho * c1, rho * s1,
                         self.h1 + self.L1 * np.sin(th2) + self.L2 * np.sin(th2 + th3)])

    def elbow(self, q):
        th1, th2 = q[0], q[1]
        return np.array([self.L1 * np.cos(th2) * np.cos(th1),
                         self.L1 * np.cos(th2) * np.sin(th1),
                         self.h1 + self.L1 * np.sin(th2)])

    def ik(self, p, psi=0.0, branch=0):
        x, y, z = p
        r = np.hypot(x, y)
        zp = z + self.dt - self.h1
        c3 = (r ** 2 + zp ** 2 - self.L1 ** 2 - self.L2 ** 2) / (2 * self.L1 * self.L2)
        if abs(c3) > 1.0:
            return None
        s3 = np.sqrt(max(1 - c3 ** 2, 0.0))
        th3 = np.arctan2(s3, c3)
        if branch == 0:
            th3 = -th3
        th2 = np.arctan2(zp, r) - np.arctan2(self.L2 * np.sin(th3),
                                             self.L1 + self.L2 * np.cos(th3))
        th1 = np.arctan2(y, x)
        th4 = float(wrap(psi - th1))
        return np.array([th1, th2, th3, th4])

    def jac(self, q):
        th1, th2, th3, th4 = q
        c1, s1 = np.cos(th1), np.sin(th1)
        s2, c2 = np.sin(th2), np.cos(th2)
        s23, c23 = np.sin(th2 + th3), np.cos(th2 + th3)
        rho = self.L1 * c2 + self.L2 * c23
        A = -(self.L1 * s2 + self.L2 * s23)
        B = -self.L2 * s23
        C = self.L1 * c2 + self.L2 * c23
        D = self.L2 * c23
        return np.array([
            [-s1 * rho, c1 * A, c1 * B, 0.0],
            [c1 * rho, s1 * A, s1 * B, 0.0],
            [0.0, C, D, 0.0],
            [1.0, 0.0, 0.0, 1.0],
        ])

    def det_jac(self, q):
        rho = self.L1 * np.cos(q[1]) + self.L2 * np.cos(q[1] + q[2])
        return -self.L1 * self.L2 * rho * np.sin(q[2])

    def link_states(self, q):
        th1, th2, th3, th4 = q
        u1 = radial_dir(th1)
        e1 = np.array([0.0, 0.0, 1.0])
        e2 = tangent_dir(th1)
        zw = np.array([0.0, 0.0, 1.0])
        P2 = np.array([0.0, 0.0, self.h1])
        u2 = np.cos(th2) * u1 + np.sin(th2) * zw
        P3 = P2 + self.L1 * u2
        u3 = np.cos(th2 + th3) * u1 + np.sin(th2 + th3) * zw
        P4 = P3 + self.L2 * u3
        P5 = P4 - np.array([0.0, 0.0, self.dt])

        links = []
        Ic1 = np.diag([self.m1 * 0.09, self.m1 * 0.09, self.m1 * 0.16])
        links.append(dict(m=self.m1, pc=np.array([0.0, 0.0, 0.35]), Ic=Ic1,
                          joints=[(e1, np.zeros(3), "R")]))
        c2 = P2 + 0.5 * self.L1 * u2
        _, Iy2, Iz2 = box_section(0.24, 0.20, 0.008)
        Ixx2 = 0.5 * 0.6 * self.m2 * 0.10 ** 2
        Iyy2 = self.m2 * self.L1 ** 2 / 12 + 7850 * Iy2 * self.L1
        Izz2 = self.m2 * self.L1 ** 2 / 12 + 7850 * Iz2 * self.L1
        R2 = np.column_stack([u2, e2, np.cross(u2, e2)])
        Ic2 = R2 @ np.diag([Ixx2, Iyy2, Izz2]) @ R2.T
        links.append(dict(m=self.m2, pc=c2, Ic=Ic2,
                          joints=[(e1, np.zeros(3), "R"), (e2, P2, "R")]))
        c3 = P3 + 0.45 * self.L2 * u3
        _, Iy3, Iz3 = box_section(0.20, 0.17, 0.007)
        Ixx3 = 0.5 * 0.55 * self.m3 * 0.085 ** 2
        Iyy3 = self.m3 * self.L2 ** 2 / 12 + 7850 * Iy3 * self.L2
        Izz3 = self.m3 * self.L2 ** 2 / 12 + 7850 * Iz3 * self.L2
        R3 = np.column_stack([u3, e2, np.cross(u3, e2)])
        Ic3 = R3 @ np.diag([Ixx3, Iyy3, Izz3]) @ R3.T
        links.append(dict(m=self.m3, pc=c3, Ic=Ic3,
                          joints=[(e1, np.zeros(3), "R"), (e2, P2, "R"), (e2, P3, "R")]))
        c4 = 0.5 * (P4 + P5)
        Ic4 = np.diag([0.55 * self.m4 * 0.05 ** 2, 0.55 * self.m4 * 0.05 ** 2,
                       0.25 * self.m4 * 0.12 ** 2])
        links.append(dict(m=self.m4, pc=c4, Ic=Ic4,
                          joints=[(e1, np.zeros(3), "R"), (e2, P2, "R"), (e2, P3, "R"),
                                  (e1, P4, "R")]))
        return links


# --------------------------------------------------------------------------
# 2) SCARA: 3R + 1P (theta1, theta2, d3, theta4)
# --------------------------------------------------------------------------
class SCARA(Arm4):
    name = "SCARA"

    def __init__(self, a1, a2, h1, d3max, masses=None):
        super().__init__()
        self.a1, self.a2, self.h1, self.d3max = float(a1), float(a2), float(h1), float(d3max)
        self.q_names = [r"$\theta_1$", r"$\theta_2$", r"$d_3$", r"$\theta_4$"]
        self.unit_names = ["rad", "rad", "m", "rad"]
        self.q_lim = np.array([[-150, 150], [-145, 145], [0.0, d3max], [-180, 180]], float)
        self.q_lim[:2] = np.deg2rad(self.q_lim[:2])
        self.vel_lim = np.array([2.62, 3.14, 1.0, 3.14])
        self.set_masses(*(masses or self.default_masses()))

    def default_masses(self):
        m1 = link_mass(self.a1, 0.20, 0.18, 0.008)[0] + 150.0
        m2 = link_mass(self.a2, 0.16, 0.15, 0.006)[0] + 60.0
        m3 = 55.0
        m4 = 42.0
        return m1, m2, m3, m4

    def set_masses(self, m1, m2, m3, m4):
        self.m1, self.m2, self.m3, self.m4 = map(float, (m1, m2, m3, m4))

    def fk(self, q):
        t1, t2, d3, t4 = q
        c1, s1 = np.cos(t1), np.sin(t1)
        c12, s12 = np.cos(t1 + t2), np.sin(t1 + t2)
        p = np.array([self.a1 * c1 + self.a2 * c12,
                      self.a1 * s1 + self.a2 * s12,
                      self.h1 - d3])
        return p, t1 + t2 + t4

    def ik(self, p, psi=0.0, branch=0):
        x, y, z = p
        r = np.hypot(x, y)
        c2 = (r ** 2 - self.a1 ** 2 - self.a2 ** 2) / (2 * self.a1 * self.a2)
        if abs(c2) > 1.0:
            return None
        s2 = np.sqrt(max(1 - c2 ** 2, 0.0))
        t2 = np.arctan2(s2, c2)
        if branch == 1:
            t2 = -t2
        t1 = np.arctan2(y, x) - np.arctan2(self.a2 * np.sin(t2), self.a1 + self.a2 * np.cos(t2))
        d3 = self.h1 - z
        t4 = float(wrap(psi - t1 - t2))
        return np.array([float(wrap(t1)), t2, d3, t4])

    def jac(self, q):
        t1, t2, d3, t4 = q
        c1, s1 = np.cos(t1), np.sin(t1)
        c12, s12 = np.cos(t1 + t2), np.sin(t1 + t2)
        return np.array([
            [-self.a1 * s1 - self.a2 * s12, -self.a2 * s12, 0.0, 0.0],
            [self.a1 * c1 + self.a2 * c12, self.a2 * c12, 0.0, 0.0],
            [0.0, 0.0, -1.0, 0.0],
            [1.0, 1.0, 0.0, 1.0],
        ])

    def det_jac(self, q):
        return -self.a1 * self.a2 * np.sin(q[1])

    def link_states(self, q):
        t1, t2, d3, t4 = q
        e1 = np.array([0.0, 0.0, 1.0])
        P1 = np.array([0.0, 0.0, self.h1])
        u1 = radial_dir(t1)
        P2 = P1 + self.a1 * u1
        u2 = radial_dir(t1 + t2)
        P3 = P2 + self.a2 * u2
        P4 = np.array([P3[0], P3[1], self.h1 - d3])

        links = []
        j1 = (e1, np.zeros(3), "R")
        j2 = (e1, P2, "R")
        j3 = (-e1, P3, "P")
        j4 = (e1, P4, "R")
        Ic1 = np.diag([self.m1 * 0.05, self.m1 * 0.05, self.m1 * 0.22])
        links.append(dict(m=self.m1, pc=np.array([0.35 * u1[0], 0.35 * u1[1], self.h1]),
                          Ic=Ic1, joints=[j1]))
        c2 = P1 + 0.5 * self.a1 * u1
        Izz2 = self.m2 * self.a1 ** 2 / 12 + self.m2 * 0.06 ** 2
        Ic2 = rotz(t1) @ np.diag([Izz2 * 0.25, Izz2 * 0.25, Izz2]) @ rotz(t1).T
        links.append(dict(m=self.m2, pc=c2, Ic=Ic2, joints=[j1, j2]))
        c3 = P2 + 0.5 * self.a2 * u2
        Izz3 = self.m3 * 0.05 ** 2 + self.m3 * self.a2 ** 2 / 14
        Ic3 = rotz(t1 + t2) @ np.diag([Izz3, Izz3, Izz3 * 1.4]) @ rotz(t1 + t2).T
        links.append(dict(m=self.m3, pc=np.array([c3[0], c3[1], self.h1 - d3]),
                          Ic=Ic3, joints=[j1, j2, j3]))
        Ic4 = np.diag([0.3 * self.m4 * 0.06 ** 2, 0.3 * self.m4 * 0.06 ** 2,
                       0.3 * self.m4 * 0.06 ** 2])
        links.append(dict(m=self.m4, pc=P4, Ic=Ic4, joints=[j1, j2, j3, j4]))
        return links


# --------------------------------------------------------------------------
# 3) Delta + 1R (3T1R)
# --------------------------------------------------------------------------
class DELTA(Arm4):
    name = "Delta"

    def __init__(self, Rb, rp, Lu, Ll, masses=None, h0=None):
        super().__init__()
        self.Rb, self.rp, self.Lu, self.Ll = map(float, (Rb, rp, Lu, Ll))
        self.phi = np.array([0.0, 2 * np.pi / 3, 4 * np.pi / 3])
        self.q_names = [r"$\theta_1$", r"$\theta_2$", r"$\theta_3$", r"$\theta_4$"]
        self.unit_names = ["rad", "rad", "rad", "rad"]
        self.q_lim = np.deg2rad([[0, 90], [0, 90], [0, 90], [-180, 180]])
        self.vel_lim = np.array([6.0, 6.0, 6.0, 8.0])
        self.set_masses(*(masses or self.default_masses()))
        self.h0 = h0 if h0 is not None else self.home_z()

    def default_masses(self):
        mu = link_mass(self.Lu, 0.10, 0.09, 0.004)[0]
        mf = link_mass(self.Ll, 0.045, 0.045, 0.003)[0] * 1.5
        mpl = 12.0
        mload = 12.0
        return mu, mf, mpl, mload

    def set_masses(self, mu, mf, mpl, mload):
        self.mu, self.mf, self.mpl, self.mload = map(float, (mu, mf, mpl, mload))

    def base_pt(self, i):
        return np.array([self.Rb * np.cos(self.phi[i]), self.Rb * np.sin(self.phi[i]), 0.0])

    def elbow(self, i, th):
        return np.array([(self.Rb + self.Lu * np.cos(th)) * np.cos(self.phi[i]),
                         (self.Rb + self.Lu * np.cos(th)) * np.sin(self.phi[i]),
                         -self.Lu * np.sin(th)])

    def elbow_d(self, i, th):
        return np.array([-self.Lu * np.sin(th) * np.cos(self.phi[i]),
                         -self.Lu * np.sin(th) * np.sin(self.phi[i]),
                         -self.Lu * np.cos(th)])

    def ik_theta(self, i, P):
        u = radial_dir(self.phi[i])
        v = tangent_dir(self.phi[i])
        a = float(np.dot(P, u)) + self.rp - self.Rb
        vv = float(np.dot(P, v))
        z = float(P[2])
        A = z
        B = -a
        C = -(a ** 2 + vv ** 2 + z ** 2 + self.Lu ** 2 - self.Ll ** 2) / (2 * self.Lu)
        rho = np.hypot(A, B)
        if rho < 1e-12 or abs(C) > rho:
            return None
        base = np.arctan2(B, A)
        s1 = np.arcsin(np.clip(C / rho, -1, 1))
        # 关节角以 2*pi 为周期, 必须归一化到 (-pi, pi] 再作行程判断
        return (float(wrap(s1 - base)), float(wrap(np.pi - s1 - base)))

    def ik(self, p, psi=0.0, branch=0, ref=None):
        """物理装配分支: 主动臂外倾且向下, 即 theta in (0, pi/2)"""
        P = np.asarray(p, dtype=float)
        q = np.zeros(4)
        nom = (np.full(3, np.deg2rad(50.0)) if ref is None
               else np.asarray(ref, dtype=float)[:3])
        for i in range(3):
            sols = self.ik_theta(i, P)
            if sols is None:
                return None
            cand = [s for s in sols if -1e-12 <= s <= np.pi / 2 + 1e-12]
            if not cand:
                return None
            q[i] = min(cand, key=lambda s: abs(s - nom[i]))
        q[3] = float(wrap(psi))
        return q

    def fk(self, q):
        Q = []
        for i in range(3):
            E = self.elbow(i, q[i])
            Q.append(E - self.rp * radial_dir(self.phi[i]))
        Q = np.array(Q)
        A = np.zeros((2, 3))
        b = np.zeros(2)
        for k in range(2):
            A[k] = 2.0 * (Q[k + 1] - Q[0])
            b[k] = np.dot(Q[k + 1], Q[k + 1]) - np.dot(Q[0], Q[0])
        n = np.cross(A[0], A[1])
        nn = np.linalg.norm(n)
        if nn < 1e-12:
            raise ValueError("Delta FK degenerate")
        n = n / nn
        P0 = np.linalg.lstsq(A, b, rcond=None)[0]
        d = np.dot(P0 - Q[0], n)
        e = np.dot(P0 - Q[0], P0 - Q[0]) - self.Ll ** 2
        disc = d ** 2 - e
        if disc < 0:
            raise ValueError("Delta FK no solution")
        cand = [P0 + (-d + np.sqrt(disc)) * n, P0 + (-d - np.sqrt(disc)) * n]
        return min(cand, key=lambda p_: p_[2]), q[3]

    def jac(self, q):
        P, _ = self.fk(q)
        A = np.zeros((3, 3))
        B = np.zeros((3, 3))
        for i in range(3):
            E = self.elbow(i, q[i])
            Pi = P + self.rp * radial_dir(self.phi[i])
            ni = (Pi - E) / np.linalg.norm(Pi - E)
            dE = self.elbow_d(i, q[i])
            A[i] = ni
            B[i, i] = float(np.dot(ni, dE))
        Jp = np.linalg.solve(A, B)      # A * Pdot = B * qdot  =>  Pdot = Jp * qdot
        J = np.zeros((4, 4))
        J[:3, :3] = Jp
        J[3, 3] = 1.0
        return J

    def constr_ok(self, q):
        P, _ = self.fk(q)
        err = 0.0
        for i in range(3):
            E = self.elbow(i, q[i])
            Pi = P + self.rp * radial_dir(self.phi[i])
            err = max(err, abs(np.linalg.norm(Pi - E) - self.Ll))
        return err

    def home_z(self, th=np.deg2rad(50.0)):
        a = self.rp - self.Rb
        disc = self.Ll ** 2 - (a - self.Lu * np.cos(th)) ** 2
        if disc <= 0:
            raise ValueError("home_z no solution")
        return -self.Lu * np.sin(th) - np.sqrt(disc)

    def link_states(self, q):
        P, _ = self.fk(q)
        J = self.jac(q)
        links = []
        Iu = self.mu * self.Lu ** 2 / 3.0
        for i in range(3):
            E = self.elbow(i, q[i])
            Bp = self.base_pt(i)
            e = tangent_dir(self.phi[i])
            pc = 0.5 * (Bp + E)
            ur = radial_dir(self.phi[i])
            R = np.column_stack([ur, e, np.cross(ur, e)])
            Ic = R @ np.diag([self.mu * 0.007, Iu, self.mu * self.Lu ** 2 / 12]) @ R.T
            links.append(dict(m=self.mu, pc=pc, Ic=Ic, joints=[(e, Bp, "R")]))
            Pi = P + self.rp * radial_dir(self.phi[i])
            pcf = 0.5 * (E + Pi)
            dE = self.elbow_d(i, q[i])
            Jf = np.zeros((3, 4))
            Jf[:, i] = 0.5 * dE
            Jf[:, :3] += 0.5 * J[:3, :3]
            links.append(dict(m=self.mf, pc=pcf, Ic=np.zeros((3, 3)), joints=[], _Jf=Jf))
        mp = self.mpl + self.mload
        links.append(dict(m=mp, pc=P, Ic=np.diag([mp * 0.04, mp * 0.04, mp * 0.04]),
                          joints=[(np.array([0.0, 0.0, 1.0]), P, "R")], dofs=[3]))
        return links

    def mass_matrix(self, q):
        M = np.zeros((4, 4))
        for L in self.link_states(q):
            if "_Jf" in L:
                Jv = L["_Jf"]
                Jw = np.zeros((3, 4))
            else:
                Jv, Jw = self._link_jac(L, q)
            M += L["m"] * (Jv.T @ Jv) + Jw.T @ L["Ic"] @ Jw
        return M

    def potential(self, q):
        V = 0.0
        for L in self.link_states(q):
            V += L["m"] * G * L["pc"][2]
        return V
