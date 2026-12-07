"""Réseaux d'antennes : facteur de réseau, dépointage, pondérations, métriques de diagramme.

Convention : e^{jωt}, onde sortante e^{−jkr} ; un élément en r_n contribue w_n · e^{+j k r_n·û}.
Dépointage vers û0 : w_n = a_n · e^{−j k r_n·û0}. Angles θ depuis l'axe z (broadside), φ depuis x.
Pondérations : scipy.signal.windows (Taylor, Dolph-Chebyshev, Hann...) ; références :
T. T. Taylor, IRE Trans. AP, 1955 ; C. L. Dolph, Proc. IRE, 1946.
Le modèle d'élément est optionnel : isotrope, ou cos^q(θ) dans le demi-espace avant.
Couplage mutuel et diagramme actif d'élément non modélisés : prendre le diagramme simulé (.ffd) pour
un résultat de conception.
"""

import numpy as np
from scipy.signal import windows

from .conv import C0


# ---------------------------------------------------------------- géométrie
def ula(n, d_m, axis="x"):
    """Réseau linéaire uniforme centré, n éléments au pas d (m), le long de x ou y."""
    p = np.zeros((n, 3))
    p[:, 0 if axis == "x" else 1] = (np.arange(n) - (n - 1) / 2) * d_m
    return p


def ura(nx, ny, dx_m, dy_m):
    """Réseau rectangulaire uniforme centré dans le plan xy."""
    x = (np.arange(nx) - (nx - 1) / 2) * dx_m
    y = (np.arange(ny) - (ny - 1) / 2) * dy_m
    X, Y = np.meshgrid(x, y, indexing="ij")
    return np.column_stack([X.ravel(), Y.ravel(), np.zeros(X.size)])


def unit_vector(theta_deg, phi_deg):
    t, p = np.radians(theta_deg), np.radians(phi_deg)
    return np.stack([np.sin(t) * np.cos(p), np.sin(t) * np.sin(p), np.cos(t)], axis=-1)


# ---------------------------------------------------------------- pondérations
def taper(n, kind="uniform", sll_db=30.0, nbar=4):
    """Pondération d'amplitude 1D normalisée au maximum : uniform, taylor, chebyshev, hann, cosine."""
    if kind == "uniform":
        a = np.ones(n)
    elif kind == "taylor":
        a = windows.taylor(n, nbar=nbar, sll=sll_db, norm=False)
    elif kind == "chebyshev":
        import warnings
        with warnings.catch_warnings():          # avertissement scipy propre à l'analyse spectrale
            warnings.simplefilter("ignore")
            a = windows.chebwin(n, at=sll_db)
    elif kind == "hann":
        a = windows.hann(n, sym=True) if n > 2 else np.ones(n)
    elif kind == "cosine":
        a = windows.cosine(n, sym=True)
    else:
        raise ValueError(kind)
    return a / a.max()


def taper_2d(nx, ny, kind_x="uniform", kind_y=None, **kw):
    """Pondération séparable pour ura() (même ordre d'éléments)."""
    ax = taper(nx, kind_x, **kw)
    ay = taper(ny, kind_y or kind_x, **kw)
    return np.outer(ax, ay).ravel()


def steering(pos_m, f_hz, theta0_deg, phi0_deg=0.0):
    """Phases de dépointage e^{−j k r_n·û0}."""
    k = 2 * np.pi * f_hz / C0
    return np.exp(-1j * k * pos_m @ unit_vector(theta0_deg, phi0_deg))


# ---------------------------------------------------------------- diagramme
def element_pattern(theta_deg, q=0.0):
    """Champ d'élément cos^q(θ) dans le demi-espace avant, 0 derrière ; q = 0 : isotrope."""
    if q == 0:
        return np.ones_like(np.asarray(theta_deg, float))
    c = np.cos(np.radians(theta_deg))
    return np.where(c > 0, np.clip(c, 0, None) ** q, 0.0)


def array_factor(pos_m, weights, f_hz, theta_deg, phi_deg):
    """Facteur de réseau complexe ; theta et phi diffusables (broadcast) ensemble."""
    k = 2 * np.pi * f_hz / C0
    u = unit_vector(np.asarray(theta_deg, float), np.asarray(phi_deg, float))   # (..., 3)
    phase = np.exp(1j * k * (u @ pos_m.T))                                        # (..., N)
    return phase @ np.asarray(weights, complex)


def pattern_db(pos_m, weights, f_hz, theta_deg, phi_deg, q=0.0):
    """Diagramme normalisé (dB, max = 0) avec élément cos^q."""
    e = np.abs(array_factor(pos_m, weights, f_hz, theta_deg, phi_deg)) * element_pattern(theta_deg, q)
    return 20 * np.log10(np.maximum(e / e.max(), 1e-12))


def cut_metrics(theta_deg, p_db):
    """Sur une coupe (θ de −90 à 90° par ex.) : direction du max, HPBW, SLL max (dB, relatif au max).

    HPBW interpolé linéairement sur la grille ; SLL = plus haut maximum local hors lobe principal
    (le lobe principal s'arrête aux premiers minima de part et d'autre du maximum).
    """
    th = np.asarray(theta_deg, float)
    p = np.asarray(p_db, float)
    i0 = int(np.argmax(p))
    # demi-puissance
    def cross(idx_range):
        prev = i0
        for i in idx_range:
            if p[i] < -3.0103:
                t = (-3.0103 - p[prev]) / (p[i] - p[prev])
                return th[prev] + t * (th[i] - th[prev])
            prev = i
        return np.nan
    left = cross(range(i0 - 1, -1, -1))
    right = cross(range(i0 + 1, len(p)))
    # bornes du lobe principal : premiers minima locaux
    il = i0
    while il > 0 and p[il - 1] <= p[il]:
        il -= 1
    ir = i0
    while ir < len(p) - 1 and p[ir + 1] <= p[ir]:
        ir += 1
    side = np.concatenate([p[:il], p[ir + 1:]])
    is_peak = np.r_[False, (side[1:-1] >= side[:-2]) & (side[1:-1] >= side[2:]), False] if side.size > 2 else np.zeros(side.size, bool)
    sll = float(side[is_peak].max()) if is_peak.any() else (float(side.max()) if side.size else -np.inf)
    return {"peak_deg": float(th[i0]), "hpbw_deg": float(right - left), "sll_db": sll}


def directivity_dbi(pos_m, weights, f_hz, q=0.0, n_theta=361, n_phi=721):
    """Directivité numérique (dBi) : 4π |E|²max / ∫∫ |E|² sinθ dθ dφ, élément cos^q (q = 0 : isotrope)."""
    th = np.linspace(0, 180, n_theta)
    ph = np.linspace(0, 360, n_phi)
    T, P = np.meshgrid(th, ph, indexing="ij")
    e2 = np.abs(array_factor(pos_m, weights, f_hz, T, P) * element_pattern(T, q)) ** 2
    integ = np.trapezoid(np.trapezoid(e2 * np.sin(np.radians(T)), np.radians(ph), axis=1), np.radians(th))
    return float(10 * np.log10(4 * np.pi * e2.max() / integ))


def grating_lobe_free_spacing(f_hz, theta_max_deg):
    """Pas maximal (m) sans lobe de réseau dans le visible : d < λ / (1 + |sin θmax|)."""
    return C0 / f_hz / (1 + abs(np.sin(np.radians(theta_max_deg))))


def taper_efficiency(weights):
    """Rendement de pondération (Σ|w|)² / (N Σ|w|²) : perte de gain due à l'amplitude seule."""
    w = np.abs(np.asarray(weights))
    return float(np.abs(w.sum()) ** 2 / (w.size * np.sum(np.abs(w) ** 2)))
