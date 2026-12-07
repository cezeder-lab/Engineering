"""Tableau de validation de rftools : chaque ligne compare deux calculs indépendants.

Lancer : python validation/run_validation.py > validation/resultats.txt   (≈ 3 min, solveur 2D)
"""

import sys
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rftools import tline, fd2d, chain, link, array as ar           # noqa: E402
from rftools.conv import db10                                        # noqa: E402

rows = []


def add(objet, cas, a_nom, a, b_nom, b, unite):
    rows.append((objet, cas, a_nom, a, b_nom, b, unite, abs(a - b) / abs(b) * 100))


# lignes
for w, h, er in [(3.0, 1.6, 4.4), (0.5, 0.2, 3.66), (0.2, 0.8, 10.2)]:
    z, e = tline.hj_static(w, h, er)
    m = tline.microstrip(w, h, er, f_hz=1e6, disp="none")
    add("microstrip Z0", f"w={w} h={h} εr={er}", "HJ propre", z, "scikit-rf", m["z0_static"], "Ω")
    r = fd2d.richardson(fd2d.microstrip, w, h, er, fine_mm=min(w, h) / 40)
    add("microstrip Z0", f"w={w} h={h} εr={er}", "FD 2D extrap.", r["z0"], "HJ", z, "Ω")
    add("microstrip εeff", f"w={w} h={h} εr={er}", "FD 2D extrap.", r["eeff"], "HJ", e, "-")
for w, b, er in [(1.0, 2.0, 3.0), (0.3, 1.0, 4.4), (3.0, 1.0, 2.2)]:
    z = tline.stripline(w, b, er)
    r = fd2d.richardson(fd2d.stripline, w, b, er, fine_mm=min(w, b) / 80)
    add("stripline Z0", f"w={w} b={b} εr={er}", "FD 2D extrap.", r["z0"], "Cohn exact", z, "Ω")
for w, s, h, er, bk in [(1.0, 0.2, 1.6, 4.4, True), (0.5, 0.1, 1.0, 4.4, False)]:
    z, e = tline.cpw_quasistatic(w, s, h, er, bk)
    c = tline.cpw(w, s, h, er, f_hz=1e6, backside=bk)
    nom = "CPWG" if bk else "CPW"
    add(f"{nom} Z0", f"w={w} s={s} h={h} εr={er}", "conforme propre", z, "scikit-rf", c["z0_static"], "Ω")
    r = fd2d.richardson(fd2d.cpwg, w, s, h, er, fine_mm=s / 20, backside=bk)
    add(f"{nom} Z0", f"w={w} s={s} h={h} εr={er}", "FD 2D extrap.", r["z0"], "conforme", z, "Ω")
    add(f"{nom} εeff", f"w={w} s={s} h={h} εr={er}", "FD 2D extrap.", r["eeff"], "conforme", e, "-")

# chaîne RX : IIP3 en cascade contre simulation deux tons
from tests.test_chain import _iip3_sim                                # noqa: E402
a1, a3, b1, b3 = 3.0, -0.5, 2.0, -0.2
rws = chain.cascade([chain.Stage("1", db10(a1 ** 2), 0, db10(2 / 3 * abs(a1 / a3)) + 30),
                     chain.Stage("2", db10(b1 ** 2), 0, db10(2 / 3 * abs(b1 / b3)) + 30)])
add("IIP3 cascade", "2 étages cubiques", "simulation 2 tons", _iip3_sim(a1, a3, b1, b3) + 30,
    "formule", rws[-1]["iip3_dbm"], "dBm")
rws = chain.cascade([chain.passive("câble", 3.0), chain.Stage("lna", 20, 1.0)])
add("NF cascade", "3 dB à 290 K + LNA 1 dB", "Friis", rws[-1]["nf_db"], "identité L+F", 4.0, "dB")

# liaison : Doppler contre dérivée numérique de la distance
h, f = 600e3, 2.0e9
v = link.orbital_speed_ms(h)
t = np.linspace(-400, 400, 800001)
ang = v / (link.RE_WGS84 + h) * t
sat = np.column_stack([(link.RE_WGS84 + h) * np.sin(ang), (link.RE_WGS84 + h) * np.cos(ang)])
rng = np.hypot(sat[:, 0], sat[:, 1] - link.RE_WGS84)
el = np.degrees(np.arctan2(sat[:, 1] - link.RE_WGS84, np.abs(sat[:, 0])))
rdot = np.gradient(rng, t)
i = np.argmin(np.abs(el[: t.size // 2] - 30))
add("Doppler", "h=600 km, f=2 GHz, E≈30°", "formule", link.doppler_hz(f, h, el[i]) / 1e3,
    "dérivée numérique", abs(f * rdot[i] / 299792458.0) / 1e3, "kHz")

# réseau
F = 10e9
LAM = 299792458.0 / F
TH = np.linspace(-90, 90, 18001)
add("directivité ULA", "N=16, λ/2, isotrope", "intégration", ar.directivity_dbi(ar.ula(16, LAM / 2), np.ones(16), F, n_theta=721, n_phi=1441),
    "10 log N", 10 * np.log10(16), "dBi")
res = minimize_scalar(lambda x: -abs(np.sin(x) / x), bounds=(np.pi + 0.1, 2 * np.pi - 0.1), method="bounded")
m = ar.cut_metrics(TH, ar.pattern_db(ar.ula(128, LAM / 2), np.ones(128), F, TH, 0))
add("SLL uniforme", "N=128, λ/2", "diagramme", m["sll_db"], "max |sinx/x|", 20 * np.log10(-res.fun), "dB")
m = ar.cut_metrics(TH, ar.pattern_db(ar.ula(16, LAM / 2), ar.taper(16, "chebyshev", sll_db=30), F, TH, 0))
add("SLL Chebyshev", "N=16, consigne −30 dB", "diagramme", m["sll_db"], "consigne", -30.0, "dB")

w = max(len(r[1]) for r in rows)
print(f"{'objet':<17}{'cas':<{w + 2}}{'calcul A':<18}{'A':>10}  {'calcul B':<18}{'B':>10}  unité  écart (%)")
for o, c, an, a, bn, b, u, d in rows:
    print(f"{o:<17}{c:<{w + 2}}{an:<18}{a:>10.3f}  {bn:<18}{b:>10.3f}  {u:<5}  {d:8.3f}")
