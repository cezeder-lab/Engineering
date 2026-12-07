"""Démonstration de rftools sur des valeurs illustratives (pas des données de projet).

Lancer depuis la racine : python examples/demo.py   → sorties dans examples/out/
"""

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rftools import tline, chain, link, array as ar, sparams    # noqa: E402

OUT = ROOT / "examples" / "out"
OUT.mkdir(parents=True, exist_ok=True)

print("== 1. Lignes à 2 GHz, FR4 εr = 4,4, tanδ = 0,02, h = 1,6 mm, cuivre 35 µm (valeurs illustratives)")
w = tline.microstrip_width(50, 1.6, 4.4, f_hz=2e9, t_um=35, tand=0.02)
m = tline.microstrip(w, 1.6, 4.4, f_hz=2e9, t_um=35, tand=0.02)
print(f"microstrip 50 Ω : w = {w:.3f} mm ; εeff = {m['eeff']:.3f} ; λg = {m['lambda_g_mm']:.1f} mm ; "
      f"pertes = {m['loss_db_per_m'] / 10:.3f} dB/cm (cond. {m['alpha_c_db_per_m'] / 10:.3f}, diél. {m['alpha_d_db_per_m'] / 10:.3f})")
s = tline.cpw_solve(50, 1.6, 4.4, w_mm=1.0, f_hz=2e9)
print(f"CPWG 50 Ω avec w = 1,0 mm : fente s = {s:.3f} mm")
print(f"stripline 50 Ω, b = 1,0 mm, εr = 3,5 : w = {tline.stripline_width(50, 1.0, 3.5):.3f} mm")
print(f"coax 50 Ω PTFE εr = 2,1 : D/d = {tline.coax_ratio(50, 2.1):.3f}")

print("\n== 2. Chaîne RX (étages illustratifs)")
stages = [chain.passive("câble", 0.5), chain.Stage("LNA", 20, 1.2, iip3_dbm=-5),
          chain.passive("filtre", 2.0), chain.Stage("mélangeur", -7, 9, iip3_dbm=10),
          chain.Stage("ampli FI", 25, 4, iip3_dbm=15)]
rows = chain.cascade(stages)
print(chain.table(rows))
nf = rows[-1]["nf_db"]
print(f"sensibilité (B = 1 MHz, SNR 10 dB) = {chain.sensitivity_dbm(nf, 1e6, 10):.1f} dBm ; "
      f"SFDR = {chain.sfdr_db(rows[-1]['iip3_dbm'], nf, 1e6):.1f} dB")

print("\n== 3. Bilan de liaison LEO (examples/liaison_leo_exemple.json, valeurs illustratives)")
p, r = link.budget_from_json(ROOT / "examples" / "liaison_leo_exemple.json")
print(link.report(p, r))
print(f"angle au nadir = {link.nadir_angle_deg(600e3, 30):.1f}° ; Doppler (zénith, E = 30°) = {link.doppler_hz(2e9, 600e3, 30) / 1e3:.1f} kHz")

print("\n== 4. Réseau 8 × 8 au pas λ/2 à 2 GHz, Taylor 25 dB, dépointé à 40° (φ = 0), élément cos^1,2")
f = 2e9
lam = 299792458.0 / f
pos = ar.ura(8, 8, lam / 2, lam / 2)
wts = ar.taper_2d(8, 8, "taylor", sll_db=25, nbar=4) * ar.steering(pos, f, 40, 0)
th = np.linspace(-90, 90, 3601)
pdb = ar.pattern_db(pos, wts, f, th, 0, q=1.2)
cm = ar.cut_metrics(th, pdb)
print(f"max à {cm['peak_deg']:.1f}° ; HPBW = {cm['hpbw_deg']:.1f}° ; SLL = {cm['sll_db']:.1f} dB ; "
      f"D = {ar.directivity_dbi(pos, wts, f, q=1.2):.2f} dBi ; rendement de pondération = {ar.taper_efficiency(wts):.3f} ; "
      f"pas max sans lobe de réseau à 40° = {ar.grating_lobe_free_spacing(f, 40) * 1e3:.1f} mm")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt   # noqa: E402
fig, ax = plt.subplots(figsize=(7, 4))
ax.plot(th, pdb)
ax.set_ylim(-50, 2)
ax.set_xlabel("θ (°), coupe φ = 0")
ax.set_ylabel("diagramme normalisé (dB)")
ax.grid(True, alpha=0.3)
fig.tight_layout()
fig.savefig(OUT / "reseau_8x8_coupe.png", dpi=150)
print(f"figure : {OUT / 'reseau_8x8_coupe.png'}")

print("\n== 5. S-paramètres : réseau synthétique (ligne + atténuateur), stabilité, tracés")
import skrf as rf   # noqa: E402
from skrf.media import DefinedGammaZ0   # noqa: E402
fr = rf.Frequency(1, 3, 101, "GHz")
med = DefinedGammaZ0(frequency=fr, z0=50, gamma=1j * 2 * np.pi * fr.f / 3e8 * 1.8)
n = med.line(30, "mm") ** med.attenuator(-3) ** med.shunt_capacitor(0.5e-12)
n.name = "exemple"
n.write_touchstone(str(OUT / "exemple"))
n = sparams.load(OUT / "exemple.s2p")
print(sparams.summary(n))
st = sparams.stability(n)
print(f"μ min = {st['mu'].min():.3f} ; inconditionnellement stable : {st['unconditionally_stable']}")
sparams.plot_db(n, path=OUT / "exemple_db.png")
sparams.plot_smith(n, 1, 1, path=OUT / "exemple_smith.png")
sparams.to_csv(n, OUT / "exemple.csv")
print(f"fichiers : {OUT}")
