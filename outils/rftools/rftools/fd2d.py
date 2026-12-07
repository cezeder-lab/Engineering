"""Solveur quasi-statique 2D par différences finies (Laplace), pour lignes TEM et quasi-TEM.

Usage : contrôle indépendant des formules fermées (tline) et sections de ligne non standard.
Méthode : potentiel aux nœuds d'une grille rectiligne non uniforme (raffinée près des bords des
conducteurs et des interfaces), permittivité par cellule, énergie W = ½ ε0 Σ_arêtes g_arête (Δφ)²,
avec g = (Σ ε·largeur duale) / longueur de l'arête ; C = 2W/V² ; Z0 = 1/(c √(C·C_air)) ; εeff = C/C_air.
Boîte blindée : les quatre bords sont à 0 V ; les placer loin de la ligne.
Précision : vérifier la convergence sur deux maillages (paramètre fine_mm divisé par deux).
"""

import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import spsolve
from scipy import constants as _c


def graded_axis(keys, fine, max_cell, ratio=1.15):
    """Nœuds de 0 à max(keys), qui passent par chaque point clé, raffinés près des clés."""
    keys = np.unique(np.round(np.asarray(keys, dtype=float), 12))
    nodes = [keys[0]]
    for a, b in zip(keys[:-1], keys[1:]):
        x = a
        while True:
            d = min(x - a, b - x)
            step = min(max_cell, fine + (ratio - 1) * d)
            if x + step >= b - 0.3 * fine:
                nodes.append(b)
                break
            x += step
            nodes.append(x)
    return np.array(nodes)


class Section:
    """Section transverse dans une boîte blindée ; x et y : nœuds (mm) croissants."""

    def __init__(self, x_mm, y_mm):
        self.x = np.asarray(x_mm, float)
        self.y = np.asarray(y_mm, float)
        nx, ny = self.x.size - 1, self.y.size - 1
        self.eps = np.ones((ny, nx))
        self.fixed = np.zeros((ny + 1, nx + 1), bool)
        self.val = np.zeros((ny + 1, nx + 1))
        self.fixed[0, :] = self.fixed[-1, :] = self.fixed[:, 0] = self.fixed[:, -1] = True

    def dielectric(self, x0, x1, y0, y1, er):
        xc = (self.x[:-1] + self.x[1:]) / 2
        yc = (self.y[:-1] + self.y[1:]) / 2
        m = np.outer((yc > y0) & (yc < y1), (xc > x0) & (xc < x1))
        self.eps[m] = er
        return self

    def conductor(self, x0, x1, y0, y1, volt):
        """Conducteur rectangulaire (y0 = y1 : bande d'épaisseur nulle), coordonnées en mm."""
        tol = 1e-9
        m = np.outer((self.y >= y0 - tol) & (self.y <= y1 + tol), (self.x >= x0 - tol) & (self.x <= x1 + tol))
        self.fixed[m] = True
        self.val[m] = volt
        return self

    def _edges(self, eps):
        dx, dy = np.diff(self.x), np.diff(self.y)
        ny, nx = eps.shape
        nid = np.arange((ny + 1) * (nx + 1)).reshape(ny + 1, nx + 1)
        # arêtes horizontales (j,i)-(j,i+1) : cellules [j-1,i] (hauteur dy[j-1]) et [j,i] (dy[j])
        ep = np.zeros((ny + 2, nx)); ep[1:-1] = eps
        dyp = np.zeros(ny + 2); dyp[1:-1] = dy
        sh = (ep[:-1] * dyp[:-1, None] + ep[1:] * dyp[1:, None]) / 2      # (ny+1, nx)
        gh = sh / dx[None, :]
        # arêtes verticales (j,i)-(j+1,i) : cellules [j,i-1] (largeur dx[i-1]) et [j,i] (dx[i])
        ep2 = np.zeros((ny, nx + 2)); ep2[:, 1:-1] = eps
        dxp = np.zeros(nx + 2); dxp[1:-1] = dx
        sv = (ep2[:, :-1] * dxp[None, :-1] + ep2[:, 1:] * dxp[None, 1:]) / 2  # (ny, nx+1)
        gv = sv / dy[:, None]
        p = np.concatenate([nid[:, :-1].ravel(), nid[:-1, :].ravel()])
        q = np.concatenate([nid[:, 1:].ravel(), nid[1:, :].ravel()])
        g = np.concatenate([gh.ravel(), gv.ravel()])
        return p, q, g, nid.size

    def capacitance(self, with_dielectric=True):
        """Capacité par unité de longueur (F/m) du conducteur porté au potentiel maximal."""
        eps = self.eps if with_dielectric else np.ones_like(self.eps)
        p, q, g, n = self._edges(eps)
        L = sp.coo_matrix((np.concatenate([g, g, -g, -g]),
                           (np.concatenate([p, q, p, q]), np.concatenate([p, q, q, p]))), shape=(n, n)).tocsr()
        fixed = self.fixed.ravel()
        phi = self.val.ravel().astype(float).copy()
        free = ~fixed
        A = L[free][:, free]
        b = -L[free][:, fixed] @ phi[fixed]
        phi[free] = spsolve(A.tocsc(), b)
        self.phi = phi.reshape(self.fixed.shape)
        v = self.val.max()
        return _c.epsilon_0 * np.sum(g * (phi[p] - phi[q]) ** 2) / v ** 2

    def line(self):
        """(Z0 en Ω, εeff) de la ligne : conducteur au potentiel maximal contre masses à 0 V."""
        c = self.capacitance(True)
        ca = self.capacitance(False)
        return 1 / (_c.c * np.sqrt(c * ca)), c / ca


def microstrip(w_mm, h_mm, er, fine_mm, box_w_mm=None, box_h_mm=None):
    """Microstrip d'épaisseur nulle dans une boîte (par défaut 80 h + w de large, 40 h de haut)."""
    bw = box_w_mm or 80 * h_mm + w_mm
    bh = box_h_mm or 40 * h_mm
    x0 = (bw - w_mm) / 2
    mc = min(max(h_mm, w_mm) / 2, 12 * fine_mm)
    x = graded_axis([0, x0, bw / 2, x0 + w_mm, bw], fine_mm, mc)
    y = graded_axis([0, h_mm, bh], fine_mm, mc)
    s = Section(x, y).dielectric(0, bw, 0, h_mm, er)
    return s.conductor(x0, x0 + w_mm, h_mm, h_mm, 1.0).line()


def stripline(w_mm, b_mm, er, fine_mm, box_w_mm=None):
    """Stripline centrée d'épaisseur nulle entre deux plans espacés de b (bords latéraux à 10 b)."""
    bw = box_w_mm or 20 * b_mm + w_mm
    x0 = (bw - w_mm) / 2
    mc = min(max(b_mm, w_mm) / 4, 12 * fine_mm)
    x = graded_axis([0, x0, bw / 2, x0 + w_mm, bw], fine_mm, mc)
    y = graded_axis([0, b_mm / 2, b_mm], fine_mm, mc)
    s = Section(x, y).dielectric(0, bw, 0, b_mm, er)
    return s.conductor(x0, x0 + w_mm, b_mm / 2, b_mm / 2, 1.0).line()


def cpwg(w_mm, s_mm, h_mm, er, fine_mm, gnd_mm=None, box_h_mm=None, backside=True):
    """CPW(G) d'épaisseur nulle : masses coplanaires de largeur gnd_mm (par défaut 10 h).

    backside=True : plan de masse arrière (bas de la boîte au contact du substrat).
    backside=False : substrat suspendu à mi-hauteur d'une boîte haute (cas CPW sans plan arrière).
    """
    g = gnd_mm or 10 * h_mm
    bw = 2 * g + w_mm + 2 * s_mm + 2 * h_mm
    bh = box_h_mm or 40 * h_mm
    y0 = 0.0 if backside else bh / 2 - h_mm / 2
    xc = bw / 2
    xs = [xc - w_mm / 2 - s_mm - g, xc - w_mm / 2 - s_mm, xc - w_mm / 2, xc + w_mm / 2,
          xc + w_mm / 2 + s_mm, xc + w_mm / 2 + s_mm + g]
    mc = min(max(h_mm, w_mm) / 2, 12 * fine_mm)
    x = graded_axis([0, *xs, xc, bw], fine_mm, mc)
    y = graded_axis([0, y0, y0 + h_mm, bh], fine_mm, mc)
    sec = Section(x, y).dielectric(0, bw, y0, y0 + h_mm, er)
    yt = y0 + h_mm
    sec.conductor(xs[2], xs[3], yt, yt, 1.0)
    sec.conductor(xs[0], xs[1], yt, yt, 0.0)
    sec.conductor(xs[4], xs[5], yt, yt, 0.0)
    return sec.line()


def richardson(fn, *args, fine_mm, **kw):
    """Calcule fn(*args, fine_mm) et fn(*args, fine_mm/2), extrapole à maille nulle (ordre 1).

    L'ordre 1 correspond à la singularité de bord d'une bande d'épaisseur nulle (observé dans tests/).
    Renvoie dict : z0, eeff (extrapolés), z0_coarse, z0_fine, ecart_pct (|fine − coarse| / fine).
    """
    z1, e1 = fn(*args, fine_mm, **kw)
    z2, e2 = fn(*args, fine_mm / 2, **kw)
    return {"z0": 2 * z2 - z1, "eeff": 2 * e2 - e1, "z0_coarse": z1, "z0_fine": z2,
            "ecart_pct": abs(z2 - z1) / z2 * 100}
