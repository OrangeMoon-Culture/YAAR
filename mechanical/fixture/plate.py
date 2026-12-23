"""Bicubic C1 rectangular plate on unilateral springs. mm, MPa, N.
Evaluate displacement needed for probe travel. Not a joint strain qualification.
"""
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
from nest import *
import numpy as np
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import splu
from shapely import contains_xy
from numpy.polynomial.legendre import leggauss
from functools import lru_cache
import argparse

PSI = np.array(
    [[1.0, 0.0, -3.0, 2.0], [0.0, 1.0, -2.0, 1.0], [0.0, 0.0, 3.0, -2.0], [0.0, 0.0, -1.0, 1.0]]
)
LOAD = 1.20
E = 14000
T = 1.08
NU = 0.18
K = 300.0
MESH = (1.50, 1.05, 0.75)


def basis(t, l, k):
    # Values and physical first derivatives, left to right.
    v = [[1, t, t * t, t**3], [0, 1, 2 * t, 3 * t * t], [0, 0, 2, 6 * t]][k]
    return (PSI @ v) * np.array([1, l, 1, l]) / l**k


def row(x, y, dx, dy, ix=0, iy=0):
    b = np.outer(basis(y, dy, iy), basis(x, dx, ix)).reshape(2, 2, 2, 2)
    return b.transpose(0, 2, 1, 3).ravel()


def quad(dx, dy):
    v, w = leggauss(4)
    for a, x in enumerate((1 + v) / 2):
        for b, y in enumerate((1 + v) / 2):
            yield x, y, w[a] * w[b] * dx * dy / 4


def assemble(dx, dy, D, nu):
    mat = np.zeros((16, 16))
    for x, y, weight in quad(dx, dy):
        op = np.array([row(x, y, dx, dy, 2, 0), row(x, y, dx, dy, 0, 2), row(x, y, dx, dy, 1, 1)])
        mat += weight * D * (op.T @ np.array([[1, nu, 0], [nu, 1, 0], [0, 0, 2 * (1 - nu)]]) @ op)
    return mat


class Plate:
    def __init__(self, w, h, pitch, t=T, e=E, nu=NU):
        nx, ny = math.ceil(w / pitch), math.ceil(h / pitch)
        self.dx, self.dy = dx, dy = w / nx, h / ny
        self.w = w
        self.h = h
        self.nx, self.ny = nx, ny
        self.d = e * t**3 / (12 * (1 - nu**2))
        local = assemble(dx, dy, self.d, nu)
        y, x = np.indices((ny + 1, nx + 1))
        self.xy = np.column_stack([(x * dx).ravel(), (y * dy).ravel()])
        self.N = len(self.xy) * 4
        nodes = np.arange(len(self.xy)).reshape(x.shape)
        labels = nodes[:-1, :-1].ravel()[:, None] + np.array([0, 1, nx + 1, nx + 2])
        self.at = (labels[:, :, None] * 4 + np.arange(4)).reshape(-1, 16)
        r = np.repeat(self.at, 16, axis=1)
        c = np.tile(self.at, (1, 16))
        self.mat = coo_matrix(
            (np.tile(local.ravel(), len(labels)), (r.ravel(), c.ravel())), shape=(self.N, self.N)
        ).tocsc()
        self.seat = (
            dx
            * dy
            * np.where((x == 0) | (x == nx), 0.5, 1)
            * np.where((y == 0) | (y == ny), 0.5, 1)
        )

    def point(self, x, y):
        require(0 <= x <= self.w and 0 <= y <= self.h, "contact off board")
        i, j = min(int(x / self.dx), self.nx - 1), min(int(y / self.dy), self.ny - 1)
        return self.at[j * self.nx + i], row(x / self.dx - i, y / self.dy - j, self.dx, self.dy)


def analytic():
    # Simply supported edges. Exact solution sin(pi*x/a)*sin(pi*y/b).
    # w=0 and tangential derivative=0 constrain both end values and edge cubics.
    rel = []
    for pitch in (4.0, 2.0, 1.0):
        p = Plate(26, 18, pitch)
        x, y = p.xy.T
        tx, ty = math.pi / p.w, math.pi / p.h
        q0 = p.d * (tx**2 + ty**2) ** 2
        exact = np.sin(tx * x) * np.sin(ty * y)
        f = np.zeros(p.N)
        for a, b, weight in quad(p.dx, p.dy):
            local = row(a, b, p.dx, p.dy)
            xy = p.xy[p.at[:, 0] // 4]
            force = (
                q0
                * weight
                * np.sin(tx * (xy[:, 0] + p.dx * a))
                * np.sin(ty * (xy[:, 1] + p.dy * b))
            )
            np.add.at(f, p.at, force[:, None] * local[None, :])
        ex = (abs(x) < 1e-8) | (abs(x - p.w) < 1e-8)
        ey = (abs(y) < 1e-8) | (abs(y - p.h) < 1e-8)
        ids = np.flatnonzero(~np.column_stack((ex | ey, ey, ex, np.zeros_like(ey))))
        u = np.zeros(p.N)
        u[ids] = splu(p.mat[ids][:, ids]).solve(f[ids])
        rel.append(float(max(abs(u[::4] - exact))))
    require(rel[2] < 2e-5 and rel[2] < rel[1] < rel[0], ("unsupported plate", rel))
    return rel


def solve(p, f, k):
    # Semismooth Newton on E = 1/2 u'Au + 1/2 k max(w,0)^2 - f'u.
    # Positive Z points down in this subproblem. Uplift causes no downforce.
    u = np.zeros(len(f))
    active = k > 0
    for j in range(80):
        tangent = np.where(active, k, 0)
        candidate = splu(p.mat + diags(tangent, format="csc")).solve(f)
        r = k * np.maximum(candidate, 0)
        err = p.mat @ candidate + r - f
        new = (candidate >= 0) & (k > 0)
        u = candidate
        if np.linalg.norm(err, np.inf) < 1e-8:
            break
        active = new
    else:
        raise RuntimeError("support iteration stalled")
    require(min(r) >= 0 and not np.any(r[u < 0] > 0), "seat gave tensile force")
    fn = f[::4].sum()
    balance = np.array([r.sum() - fn, *((r - f)[::4] @ p.xy - [f[1::4].sum(), f[2::4].sum()])])
    require(np.max(abs(balance)) < 2e-4, ("reaction mismatch", balance))
    return u, r, j + 1


def study(t, p, pitch, kind):
    pad = t.support
    density = K
    # A larger opening approximates milling overcut, edge relief, tolerance
    # and a poorly seated perimeter. Keep the same load at each bore.
    if kind == "relief":
        pad = pad.buffer(-0.70)
        density = 140
    elif kind == "nominal":
        pad = pad.buffer(-0.22)
    elif kind == "flat":
        pad = t.badge
    else:
        raise ValueError(kind)
    s = contains_xy(pad, *p.xy.T)
    k = np.zeros(p.N)
    k[::4] = density * p.seat.ravel() * s
    q = np.zeros(p.N)
    for site in t.contacts.values():
        ids, r = p.point(site.x, site.y)
        q[ids] += LOAD * r
    u, rf, it = solve(p, q, k)
    tips = []
    for site in t.contacts.values():
        ids, r = p.point(site.x, site.y)
        tips.append(u[ids] @ r)
    require(max(tips) < 0.05 and min(tips) > 0, ("contact displacement", tips))
    return (
        t.name,
        pitch,
        kind,
        p.N,
        int(s.sum()),
        it,
        len(tips) * LOAD,
        rf.sum(),
        min(u[::4]),
        max(u[::4]),
        np.argmax(tips) + 1,
        max(tips),
        tips,
    )


def one(m):
    t = Nest(m)
    results = []
    for pitch in MESH:
        p = Plate(t.w, t.h, pitch)
        for case in ("nominal", "relief"):
            rec = study(t, p, pitch, case)
            results.append(rec)
            print(m, pitch, case, rec[5], rec[10], f"{rec[11]:.6f}", flush=True)
    for a, b in zip(results[-4:-2], results[-2:]):
        require(max(abs(np.array(a[-1]) - b[-1])) < 0.005, "mesh changes by more than 5um")
    return results


if __name__ == "__main__":
    import concurrent.futures

    reference = analytic()
    print("Navier sine L-inf", reference)
    with concurrent.futures.ProcessPoolExecutor(max_workers=2) as pool:
        rows = [q for part in pool.map(one, BOARDS) for q in part]
    with (REPORT / (REV + "-board.csv")).open("w", encoding="ascii", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            "head mesh_mm seat dof springs iterations force_N reaction_N uplift_mm max_deflection_mm worst_P max_contact_mm".split()
            + [f"TP{i+1}_mm" for i in range(len(rows[0][-1]))]
        )
        for q in rows:
            w.writerow([round(u, 8) if isinstance(u, float) else u for u in [*q[:-1], *q[-1]]])
