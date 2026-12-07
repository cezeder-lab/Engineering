"""Lignes : contrôles croisés entre implémentations indépendantes.

- Hammerstad-Jensen (code propre) contre scikit-rf (code dérivé de Qucs).
- Formules fermées (HJ, Cohn, Ghione-Naldi) contre le solveur 2D par différences finies (fd2d),
  extrapolé à maille nulle (Richardson ordre 1).
- Aller-retour synthèse / analyse.
"""

import numpy as np
import pytest
import skrf as rf
from skrf.media import Coaxial

from rftools import tline, fd2d

MS_CASES = [(3.0, 1.6, 4.4), (0.5, 0.2, 3.66), (0.2, 0.8, 10.2), (8.0, 0.8, 2.2)]


@pytest.mark.parametrize("w,h,er", MS_CASES)
def test_hj_own_vs_skrf(w, h, er):
    z, e = tline.hj_static(w, h, er)
    m = tline.microstrip(w, h, er, f_hz=1e6, disp="none")
    assert abs(z - m["z0_static"]) / z < 1e-4
    assert abs(e - m["eeff_static"]) / e < 1e-4


@pytest.mark.parametrize("w,h,er", MS_CASES[:3])
def test_microstrip_vs_fd(w, h, er):
    z, e = tline.hj_static(w, h, er)
    r = fd2d.richardson(fd2d.microstrip, w, h, er, fine_mm=min(w, h) / 40)
    assert abs(r["z0"] - z) / z < 0.004, r
    assert abs(r["eeff"] - e) / e < 0.004, r


@pytest.mark.parametrize("w,b,er", [(1.0, 2.0, 3.0), (0.3, 1.0, 4.4), (3.0, 1.0, 2.2)])
def test_stripline_cohn_vs_fd(w, b, er):
    z = tline.stripline(w, b, er)
    r = fd2d.richardson(fd2d.stripline, w, b, er, fine_mm=min(w, b) / 80)
    assert abs(r["z0"] - z) / z < 0.003, r


@pytest.mark.parametrize("w,s,h,er,bk", [(1.0, 0.2, 1.6, 4.4, True), (0.5, 0.15, 0.5, 3.66, True),
                                         (0.5, 0.1, 1.0, 4.4, False)])
def test_cpw_own_vs_skrf(w, s, h, er, bk):
    z, e = tline.cpw_quasistatic(w, s, h, er, bk)
    c = tline.cpw(w, s, h, er, f_hz=1e6, backside=bk)
    assert abs(z - c["z0_static"]) / z < 1e-3
    assert abs(e - c["eeff_static"]) / e < 1e-3


@pytest.mark.parametrize("w,s,h,er,bk", [(1.0, 0.2, 1.6, 4.4, True), (0.5, 0.1, 1.0, 4.4, False)])
def test_cpw_vs_fd(w, s, h, er, bk):
    z, e = tline.cpw_quasistatic(w, s, h, er, bk)
    r = fd2d.richardson(fd2d.cpwg, w, s, h, er, fine_mm=s / 20, backside=bk)
    assert abs(r["z0"] - z) / z < 0.005, r
    assert abs(r["eeff"] - e) / e < 0.005, r


def test_synthesis_roundtrips():
    w = tline.microstrip_width(50, 1.6, 4.4, f_hz=2e9, t_um=35)
    assert abs(tline.microstrip(w, 1.6, 4.4, f_hz=2e9, t_um=35)["z0"] - 50) < 0.01
    s = tline.cpw_solve(50, 1.6, 4.4, w_mm=1.0, f_hz=2e9)
    assert abs(tline.cpw(1.0, s, 1.6, 4.4, f_hz=2e9)["z0"] - 50) < 0.01
    ws = tline.stripline_width(50, 1.5, 3.5)
    assert abs(tline.stripline(ws, 1.5, 3.5) - 50) < 1e-6
    r = tline.coax_ratio(50, 2.1)
    assert abs(tline.coax(1.0, r, 2.1)["z0"] - 50) < 1e-9


def test_coax_vs_skrf():
    f = rf.Frequency(1, 1, 1, "GHz")
    m = Coaxial(frequency=f, Dint=1.27e-3, Dout=4.1e-3, epsilon_r=2.1, sigma=1e12)
    z = tline.coax(1.27, 4.1, 2.1)["z0"]
    assert abs(z - np.real(m.z0_characteristic[0])) / z < 1e-3


def test_skin_depth_vs_skrf():
    from skrf.media.mline import skin_depth
    assert abs(tline.skin_depth_um(1e9, 1.68e-8) - skin_depth(1e9, 1.68e-8, 1) * 1e6) < 1e-6


def test_dispersion_monotonic():
    f = np.linspace(0.1e9, 30e9, 50)
    r = tline.microstrip(1.0, 0.5, 3.66, f_hz=f)
    assert np.all(np.diff(r["eeff"]) > 0) and r["eeff"][-1] < 3.66
    assert abs(r["eeff"][0] - r["eeff_static"]) / r["eeff_static"] < 1e-3


def test_dielectric_loss_vs_closed_form():
    # αd = (k0 εr (εeff − 1) tanδ) / (2 √εeff (εr − 1)) Np/m (forme fermée quasi-TEM, modèle indépendant)
    er, tand, f = 4.4, 0.02, 2e9
    m = tline.microstrip(3.0, 1.6, er, f_hz=f, tand=tand, disp="none")
    e = m["eeff"]
    k0 = 2 * np.pi * f / 299792458.0
    ad = k0 * er * (e - 1) * tand / (2 * np.sqrt(e) * (er - 1)) * 20 / np.log(10)
    assert abs(m["alpha_d_db_per_m"] - ad) / ad < 0.01
