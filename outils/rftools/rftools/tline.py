"""Lignes de transmission planaires et coaxiales.

Microstrip et CPW/CPWG : modèles de scikit-rf (skrf.media.MLine, skrf.media.CPW).
  - Microstrip quasi-statique : Hammerstad et Jensen (1980) ; dispersion : Kirschning et Jansen (1982) ;
    pertes conducteur : règle de l'inductance incrémentale de Wheeler (1942). Références complètes
    dans la docstring de skrf.media.MLine.
  - CPW / CPWG quasi-statique : Ghione et Naldi (1983, 1984) ; dispersion : Frankel et al. (1991).
    Références complètes dans la docstring de skrf.media.CPW.
Stripline centrée, conducteur d'épaisseur nulle : formule exacte par transformation conforme
  (Cohn) : Z0 = (η0 / (4 √εr)) · K(k) / K(k'), k = sech(πW / 2b), k' = tanh(πW / 2b).
Coaxial : Z0 = η0 / (2π √εr) · ln(D/d).

Chaque formule propre à ce module est contrôlée dans tests/ contre une implémentation indépendante
(scikit-rf ou solveur 2D par différences finies, rftools.fd2d).
Unités : longueurs en mm (suffixe _mm), épaisseur de cuivre en µm (_um), fréquence en Hz.
"""

import warnings

import numpy as np
from scipy.optimize import brentq
from scipy.special import ellipk
from scipy import constants as _c

from .conv import ETA0, C0

RHO_CU = 1.68e-8  # Ω·m, résistivité du cuivre : valeur par défaut de scikit-rf


def _K(k):
    """Intégrale elliptique complète de première espèce K(k) (module k, pas paramètre m = k²)."""
    return ellipk(np.asarray(k, dtype=float) ** 2)


def _Kratio(k):
    """K(k)/K(k'), k' = √(1 − k²)."""
    kp = np.sqrt(1 - np.asarray(k, dtype=float) ** 2)
    return _K(k) / _K(kp)


def _freq(f_hz):
    import skrf as rf
    f = np.atleast_1d(np.asarray(f_hz, dtype=float))
    return rf.Frequency.from_f(f, unit="Hz")


def _pack(med, f_hz):
    """Résultats communs d'un média scikit-rf, pertes en dB/m, parties réelles."""
    gamma = np.asarray(med.gamma)
    eeff = np.real(np.asarray(med.ep_reff_f))
    f = np.atleast_1d(np.asarray(f_hz, dtype=float))
    out = {
        "f_hz": f,
        "z0": np.real(np.asarray(med.z0_characteristic)),
        "eeff": eeff,
        "z0_static": float(np.real(med.zl_eff)),
        "eeff_static": float(np.real(med.ep_reff)),
        "loss_db_per_m": 20 / np.log(10) * np.real(gamma),
        "alpha_c_db_per_m": 20 / np.log(10) * np.asarray(med.alpha_conductor) * np.ones_like(f),
        "alpha_d_db_per_m": 20 / np.log(10) * np.asarray(med.alpha_dielectric) * np.ones_like(f),
        "lambda_g_mm": C0 / (f * np.sqrt(eeff)) * 1e3,
    }
    if out["f_hz"].size == 1:
        out = {k: (v.item() if isinstance(v, np.ndarray) and v.size == 1 else v) for k, v in out.items()}
    return out


# ---------------------------------------------------------------- microstrip
def microstrip(w_mm, h_mm, er, f_hz=1e9, t_um=0.0, tand=0.0, rho=RHO_CU, rough_um=0.0,
               model="hammerstadjensen", disp="kirschningjansen"):
    """Microstrip (scikit-rf MLine). t_um = 0 : bande d'épaisseur nulle, pas de pertes conducteur.

    Renvoie un dict : z0 (Ω, à f), eeff (à f), z0_static, eeff_static, loss_db_per_m,
    alpha_c_db_per_m, alpha_d_db_per_m, lambda_g_mm. εr et tanδ sont tenus constants en fréquence.
    """
    from skrf.media import MLine
    t = t_um * 1e-6 if t_um and t_um > 0 else None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        med = MLine(frequency=_freq(f_hz), w=w_mm * 1e-3, h=h_mm * 1e-3, t=t, ep_r=er,
                    tand=tand, rho=rho if t else None, rough=rough_um * 1e-6,
                    model=model, disp=disp, diel="frequencyinvariant")
    return _pack(med, f_hz)


def microstrip_width(z0, h_mm, er, f_hz=1e9, **kw):
    """Largeur (mm) donnant Z0 à f_hz (résolution numérique sur microstrip())."""
    def err(lw):
        return microstrip(np.exp(lw), h_mm, er, f_hz, **kw)["z0"] - z0
    lw = brentq(err, np.log(h_mm * 1e-3), np.log(h_mm * 50))
    return float(np.exp(lw))


def hj_static(w_mm, h_mm, er):
    """Hammerstad-Jensen quasi-statique, épaisseur nulle, implémentation propre (contrôle croisé).

    Renvoie (Z0, εeff). Validité annoncée par les auteurs : 0,01 ≤ w/h ≤ 100, εr ≤ 128.
    """
    u = np.asarray(w_mm, dtype=float) / h_mm
    a = 1 + np.log((u ** 4 + (u / 52) ** 2) / (u ** 4 + 0.432)) / 49 + np.log(1 + (u / 18.1) ** 3) / 18.7
    b = 0.564 * ((er - 0.9) / (er + 3)) ** 0.053
    eeff = (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / u) ** (-a * b)
    fu = 6 + (2 * np.pi - 6) * np.exp(-(30.666 / u) ** 0.7528)
    z01 = ETA0 / (2 * np.pi) * np.log(fu / u + np.sqrt(1 + (2 / u) ** 2))
    return z01 / np.sqrt(eeff), eeff


# ---------------------------------------------------------------- CPW / CPWG
def cpw(w_mm, s_mm, h_mm, er, f_hz=1e9, backside=True, t_um=0.0, tand=0.0, rho=RHO_CU):
    """CPW (backside=False) ou CPWG (backside=True), scikit-rf CPW.

    w_mm : largeur du conducteur central ; s_mm : fente ; plans de masse latéraux supposés larges
    et vias de couture supposés présents (le modèle ne les représente pas).
    """
    from skrf.media import CPW
    t = t_um * 1e-6 if t_um and t_um > 0 else None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        med = CPW(frequency=_freq(f_hz), w=w_mm * 1e-3, s=s_mm * 1e-3, h=h_mm * 1e-3, t=t,
                  ep_r=er, tand=tand, rho=rho if t else None, has_metal_backside=backside,
                  diel="frequencyinvariant")
    return _pack(med, f_hz)


def cpw_quasistatic(w_mm, s_mm, h_mm, er, backside=True):
    """CPW/CPWG quasi-statique par transformation conforme, implémentation propre (contrôle croisé).

    CPW sur substrat d'épaisseur h : k0 = w/(w+2s), k1 = sinh(πw/4h)/sinh(π(w+2s)/4h).
    CPWG : k3 = tanh(πw/4h)/tanh(π(w+2s)/4h). Renvoie (Z0, εeff).
    """
    w, s, h = float(w_mm), float(s_mm), float(h_mm)
    k0 = w / (w + 2 * s)
    r0 = _Kratio(k0)                      # K(k0)/K(k0')
    if backside:
        k3 = np.tanh(np.pi * w / (4 * h)) / np.tanh(np.pi * (w + 2 * s) / (4 * h))
        r3 = _Kratio(k3)
        q = r3 / r0
        eeff = (1 + er * q) / (1 + q)
        z0 = 60 * np.pi / np.sqrt(eeff) / (r0 + r3) * (ETA0 / (120 * np.pi))
    else:
        k1 = np.sinh(np.pi * w / (4 * h)) / np.sinh(np.pi * (w + 2 * s) / (4 * h))
        r1 = _Kratio(k1)
        eeff = 1 + (er - 1) / 2 * r1 / r0
        z0 = 30 * np.pi / np.sqrt(eeff) / r0 * (ETA0 / (120 * np.pi))
    return float(z0), float(eeff)


def cpw_solve(z0, h_mm, er, w_mm=None, s_mm=None, f_hz=1e9, backside=True, **kw):
    """Donne la fente s (si w_mm fixé) ou la largeur w (si s_mm fixé) qui produit Z0 à f_hz."""
    if (w_mm is None) == (s_mm is None):
        raise ValueError("fixer exactement un de w_mm ou s_mm")
    if w_mm is not None:
        f = lambda ls: cpw(w_mm, np.exp(ls), h_mm, er, f_hz, backside, **kw)["z0"] - z0
    else:
        f = lambda lw: cpw(np.exp(lw), s_mm, h_mm, er, f_hz, backside, **kw)["z0"] - z0
    lo, hi = np.log(1e-3), np.log(20 * h_mm)
    return float(np.exp(brentq(f, lo, hi)))


# ---------------------------------------------------------------- stripline
def stripline(w_mm, b_mm, er):
    """Stripline centrée, bande d'épaisseur nulle, plans espacés de b : formule exacte de Cohn."""
    k = 1 / np.cosh(np.pi * np.asarray(w_mm, dtype=float) / (2 * b_mm))
    return ETA0 / (4 * np.sqrt(er)) * _Kratio(k)


def stripline_width(z0, b_mm, er):
    return float(np.exp(brentq(lambda lw: stripline(np.exp(lw), b_mm, er) - z0,
                               np.log(b_mm * 1e-3), np.log(b_mm * 50))))


# ---------------------------------------------------------------- coaxial
def coax(d_mm, D_mm, er=1.0):
    """Coaxial : Z0 (Ω) et fréquence de coupure approchée du mode TE11 (Hz).

    fc(TE11) ≈ c / (π (a + b) √εr), a et b rayons ; approximation k_c ≈ 2/(a+b) (Pozar).
    """
    z0 = ETA0 / (2 * np.pi * np.sqrt(er)) * np.log(D_mm / d_mm)
    fc = C0 / (np.pi * (d_mm + D_mm) / 2 * 1e-3 * np.sqrt(er))
    return {"z0": float(z0), "fc_te11_hz_approx": float(fc)}


def coax_ratio(z0, er=1.0):
    """Rapport D/d donnant Z0."""
    return float(np.exp(z0 * 2 * np.pi * np.sqrt(er) / ETA0))


# ---------------------------------------------------------------- divers
def skin_depth_um(f_hz, rho=RHO_CU, mu_r=1.0):
    """Épaisseur de peau δ = √(ρ / (π f μ0 μr)), en µm."""
    return np.sqrt(rho / (np.pi * np.asarray(f_hz, dtype=float) * _c.mu_0 * mu_r)) * 1e6


def electrical_length_deg(length_mm, f_hz, eeff):
    return 360 * length_mm * 1e-3 * f_hz * np.sqrt(eeff) / C0


def physical_length_mm(deg, f_hz, eeff):
    return deg / 360 * C0 / (f_hz * np.sqrt(eeff)) * 1e3
