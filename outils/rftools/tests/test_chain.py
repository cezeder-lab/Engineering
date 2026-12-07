"""Chaîne RX : identités exactes et simulation temporelle indépendante pour l'IIP3."""

import numpy as np
from scipy import constants as C

from rftools import chain
from rftools.conv import lin10, db10


def test_passive_before_lna_adds_loss():
    # un passif à 290 K de perte L devant un étage de NF F donne NF = L(dB) + F(dB), exactement
    rows = chain.cascade([chain.passive("cable", 3.0), chain.Stage("lna", 20, 1.0)])
    assert abs(rows[-1]["nf_db"] - 4.0) < 1e-9


def test_friis_equals_temperature_sum():
    st = [chain.Stage("lna", 18, 0.8), chain.passive("filtre", 2.0), chain.Stage("mix", -7, 9.0),
          chain.Stage("if", 25, 4.0)]
    te, g = 0.0, 1.0
    for s in st:
        te += 290 * (lin10(s.nf_db) - 1) / g
        g *= lin10(s.gain_db)
    assert abs(chain.cascade(st)[-1]["nf_db"] - db10(1 + te / 290)) < 1e-9


def test_iip3_identical_stages():
    rows = chain.cascade([chain.Stage("a", 0, 0, 10.0), chain.Stage("b", 0, 0, 10.0)])
    assert abs(rows[-1]["iip3_dbm"] - (10 - db10(2))) < 1e-9


def test_kt0():
    assert abs(chain.noise_floor_dbm(0, 1) - 10 * np.log10(C.k * 290 * 1e3)) < 1e-9


def _iip3_sim(a1, a3, b1, b3, amp=1e-3):
    """IIP3 (dB relatif à 1 unité de puissance A²/2) mesuré par FFT sur deux tons."""
    n, f1, f2 = 4096, 200, 230
    t = np.arange(n) / n
    x = amp * (np.cos(2 * np.pi * f1 * t) + np.cos(2 * np.pi * f2 * t))
    y = a1 * x + a3 * x ** 3
    z = b1 * y + b3 * y ** 3
    Z = np.abs(np.fft.rfft(z)) / (n / 2)
    p_fund = 20 * np.log10(Z[f1])
    p_im3 = 20 * np.log10(Z[2 * f1 - f2])
    pin = 20 * np.log10(amp) - db10(2)          # puissance par ton : A²/2
    return pin + (p_fund - p_im3) / 2


def test_iip3_cascade_vs_two_tone_simulation():
    # étages polynomiaux y = a1 x + a3 x³ ; IIP3 d'un étage (puissance A²/2) = (2/3)|a1/a3|
    a1, a3, b1, b3 = 3.0, -0.5, 2.0, -0.2
    iip3_1 = db10(2 / 3 * abs(a1 / a3))
    iip3_2 = db10(2 / 3 * abs(b1 / b3))
    # gain en puissance du premier étage = a1²
    rows = chain.cascade([chain.Stage("1", db10(a1 ** 2), 0, iip3_1 + 30), chain.Stage("2", db10(b1 ** 2), 0, iip3_2 + 30)])
    formula = rows[-1]["iip3_dbm"] - 30
    sim = _iip3_sim(a1, a3, b1, b3)
    assert abs(sim - formula) < 0.05, (sim, formula)
