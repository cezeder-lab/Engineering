"""Liaison : contrôles géométriques indépendants (loi des cosinus, dérivée numérique du Doppler)."""

import numpy as np
from scipy import constants as C

from rftools import link
from rftools.link import RE_WGS84 as RE


def test_fspl_vs_friis():
    d, f = 1200e3, 2.0e9
    lam = C.c / f
    assert abs(link.fspl_db(d, f) - (-20 * np.log10(lam / (4 * np.pi * d)))) < 1e-9


def test_slant_range_geometry():
    h = 550e3
    for el in [10, 25, 45, 70, 90]:
        lam = np.radians(link.central_angle_deg(h, el))
        d_cos = np.sqrt(RE ** 2 + (RE + h) ** 2 - 2 * RE * (RE + h) * np.cos(lam))
        assert abs(link.slant_range_m(h, el) - d_cos) < 1e-3
    assert abs(link.slant_range_m(h, 90) - h) < 1e-6


def test_doppler_vs_numerical_derivative():
    h, f = 600e3, 2.0e9
    v = link.orbital_speed_ms(h)
    w = v / (RE + h)
    t = np.linspace(-400, 400, 800001)
    ang = w * t                                           # passage au zénith, Terre non tournante
    sat = np.column_stack([(RE + h) * np.sin(ang), (RE + h) * np.cos(ang)])
    rng = np.hypot(sat[:, 0], sat[:, 1] - RE)
    el = np.degrees(np.arctan2(sat[:, 1] - RE, np.abs(sat[:, 0])))
    rdot = np.gradient(rng, t)
    for e in [15, 30, 60]:
        i = np.argmin(np.abs(el[: t.size // 2] - e))
        fd_num = -f * rdot[i] / C.c
        assert abs(abs(fd_num) - link.doppler_hz(f, h, el[i])) / abs(fd_num) < 1e-4


def test_tsys_no_loss():
    assert abs(link.tsys_k(100, 0, 1.0) - (100 + 290 * (10 ** 0.1 - 1))) < 1e-9


def test_budget_closure():
    p = {"f_hz": 2e9, "eirp_dbw": 10, "distance_m": 1e6, "g_over_t_dbk": -20, "losses_db": {"atm": 0.5}}
    r = link.budget(p)
    expected = 10 - link.fspl_db(1e6, 2e9) - 0.5 - 20 - 10 * np.log10(C.k)
    assert abs(r["cn0_dbhz"] - expected) < 1e-9
