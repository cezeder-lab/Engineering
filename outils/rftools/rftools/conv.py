"""Conversions RF de base. Tout en numpy, accepte scalaires et tableaux."""

import numpy as np
from scipy import constants as _c

T0 = 290.0                                  # K, température de référence du facteur de bruit (IEEE)
K_BOLTZ = _c.k                              # J/K
K_DB = 10 * np.log10(_c.k)                  # dBW/K/Hz (≈ −228,6)
KT0_DBM_HZ = 10 * np.log10(_c.k * T0 * 1e3) # dBm/Hz à 290 K (≈ −174,0)
ETA0 = np.sqrt(_c.mu_0 / _c.epsilon_0)      # Ω, impédance du vide
C0 = _c.c                                   # m/s


def db10(x):
    """Puissance linéaire → dB."""
    return 10 * np.log10(np.asarray(x, dtype=float))


def db20(x):
    """Amplitude linéaire (|x|) → dB."""
    return 20 * np.log10(np.abs(x))


def lin10(x_db):
    """dB → puissance linéaire."""
    return 10 ** (np.asarray(x_db, dtype=float) / 10)


def lin20(x_db):
    """dB → amplitude linéaire."""
    return 10 ** (np.asarray(x_db, dtype=float) / 20)


def dbm_to_w(p_dbm):
    return 10 ** ((np.asarray(p_dbm, dtype=float) - 30) / 10)


def w_to_dbm(p_w):
    return 10 * np.log10(np.asarray(p_w, dtype=float)) + 30


def gamma_from_z(z, z0=50.0):
    """Coefficient de réflexion Γ = (Z − Z0)/(Z + Z0)."""
    z = np.asarray(z, dtype=complex)
    return (z - z0) / (z + z0)


def z_from_gamma(g, z0=50.0):
    g = np.asarray(g, dtype=complex)
    return z0 * (1 + g) / (1 - g)


def vswr_from_gamma(g):
    m = np.abs(g)
    return (1 + m) / (1 - m)


def gamma_from_vswr(s):
    s = np.asarray(s, dtype=float)
    return (s - 1) / (s + 1)


def rl_from_gamma(g):
    """Return loss en dB (positif) : RL = −20 log10|Γ|."""
    return -20 * np.log10(np.abs(g))


def gamma_from_rl(rl_db):
    return 10 ** (-np.asarray(rl_db, dtype=float) / 20)


def mismatch_loss_db(g):
    """Perte de désadaptation (positive) : −10 log10(1 − |Γ|²)."""
    return -10 * np.log10(1 - np.abs(g) ** 2)


def nf_to_te(nf_db, t0=T0):
    """Facteur de bruit (dB) → température de bruit équivalente (K) : Te = T0 (F − 1)."""
    return t0 * (lin10(nf_db) - 1)


def te_to_nf(te_k, t0=T0):
    return db10(1 + np.asarray(te_k, dtype=float) / t0)


def wavelength(f_hz, er=1.0):
    return C0 / (np.asarray(f_hz, dtype=float) * np.sqrt(er))
