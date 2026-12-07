"""S-paramètres : réseaux synthétiques, cascade et de-embedding aller-retour, stabilité contre scikit-rf."""

import numpy as np
import skrf as rf
from skrf.media import DefinedGammaZ0

from rftools import sparams


def _media():
    f = rf.Frequency(1, 6, 51, "GHz")
    return DefinedGammaZ0(frequency=f, z0=50, gamma=1j * 2 * np.pi * f.f / 3e8 * 1.8 + 0.5)


def test_cascade_lines():
    m = _media()
    a = m.line(10, "mm")
    b = m.line(20, "mm")
    c = m.line(30, "mm")
    assert np.allclose(sparams.cascade(a, b).s, c.s, atol=1e-10)


def test_deembed_roundtrip():
    m = _media()
    left = m.line(15, "mm") ** m.shunt_capacitor(0.3e-12)
    right = m.inductor(0.5e-9) ** m.line(25, "mm")
    dut = m.attenuator(-6) ** m.resistor(10)
    meas = sparams.cascade(left, dut, right)
    assert np.allclose(sparams.deembed(meas, left, right).s, dut.s, atol=1e-9)


def test_stability_matched_attenuator_and_vs_skrf():
    m = _media()
    att = m.attenuator(-3)
    st = sparams.stability(att)
    a2 = 10 ** (-3 / 10)
    assert np.allclose(st["K"], (1 + a2 ** 2) / (2 * a2))
    assert np.allclose(st["mu"], 1 / a2)
    amp = rf.Network(frequency=att.frequency, s=np.tile([[0.3, 0.05], [3.0, 0.4]], (51, 1, 1)), z0=50)
    assert np.allclose(sparams.stability(amp)["K"], amp.stability)


def test_summary_passivity():
    m = _media()
    assert sparams.summary(m.attenuator(-3))["passive"]
    amp = rf.Network(frequency=m.frequency, s=np.tile([[0.1, 0.01], [5.0, 0.1]], (51, 1, 1)), z0=50)
    assert not sparams.summary(amp)["passive"]


def test_touchstone_roundtrip(tmp_path):
    m = _media()
    n = m.line(12, "mm") ** m.shunt_capacitor(0.2e-12)
    n.name = "dut"
    n.write_touchstone(str(tmp_path / "dut"))
    back = sparams.load(tmp_path / "dut.s2p")
    assert np.allclose(back.s, n.s, atol=1e-8)
    p = sparams.to_csv(back, tmp_path / "dut.csv")
    assert np.loadtxt(p, delimiter=",", skiprows=1).shape == (51, 9)
