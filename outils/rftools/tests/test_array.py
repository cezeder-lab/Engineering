"""Réseau : résultats analytiques connus, recalculés indépendamment dans le test."""

import numpy as np
from scipy.optimize import minimize_scalar

from rftools import array as ar

F = 10e9
LAM = 299792458.0 / F
TH = np.linspace(-90, 90, 18001)


def test_ula_directivity_equals_n():
    # ULA isotrope uniforme au pas λ/2 : D = N exactement
    for n in [4, 8, 16]:
        pos = ar.ula(n, LAM / 2)
        d = ar.directivity_dbi(pos, np.ones(n), F, n_theta=721, n_phi=1441)
        assert abs(d - 10 * np.log10(n)) < 0.02, (n, d)


def test_uniform_first_sidelobe():
    # grand N : premier lobe secondaire → max de |sin x / x| après le premier zéro, recalculé ici
    res = minimize_scalar(lambda x: -abs(np.sin(x) / x), bounds=(np.pi + 0.1, 2 * np.pi - 0.1), method="bounded")
    ref = 20 * np.log10(-res.fun)
    pos = ar.ula(128, LAM / 2)
    m = ar.cut_metrics(TH, ar.pattern_db(pos, np.ones(128), F, TH, 0))
    assert abs(m["sll_db"] - ref) < 0.05, (m, ref)


def test_chebyshev_sll():
    n = 16
    pos = ar.ula(n, LAM / 2)
    m = ar.cut_metrics(TH, ar.pattern_db(pos, ar.taper(n, "chebyshev", sll_db=30), F, TH, 0))
    assert abs(m["sll_db"] + 30) < 0.1, m


def test_taylor_sll():
    n = 32
    pos = ar.ula(n, LAM / 2)
    m = ar.cut_metrics(TH, ar.pattern_db(pos, ar.taper(n, "taylor", sll_db=30, nbar=5), F, TH, 0))
    assert -31.0 < m["sll_db"] < -29.0, m


def test_steering_peak():
    pos = ar.ula(16, LAM / 2)
    w = ar.steering(pos, F, 30, 0)
    m = ar.cut_metrics(TH, ar.pattern_db(pos, w, F, TH, 0))
    assert abs(m["peak_deg"] - 30) < 0.02


def test_grating_lobe_rule():
    th0 = 60
    dmax = ar.grating_lobe_free_spacing(F, th0)
    for d, expect in [(0.95 * dmax, False), (0.9 * LAM, True)]:
        pos = ar.ula(16, d)
        p = ar.pattern_db(pos, ar.steering(pos, F, th0, 0), F, TH, 0)
        far = np.abs(TH - th0) > 20
        assert (p[far].max() > -3) == expect, (d / LAM, p[far].max())


def test_taper_efficiency():
    assert abs(ar.taper_efficiency(np.ones(10)) - 1) < 1e-12
    assert ar.taper_efficiency(ar.taper(10, "taylor")) < 1
    pos = ar.ula(10, LAM / 2)
    assert abs(ar.taper_efficiency(ar.steering(pos, F, 40)) - 1) < 1e-12   # phase seule : pas de perte
