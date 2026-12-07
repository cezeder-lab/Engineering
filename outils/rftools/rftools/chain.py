"""Chaîne de réception en cascade : gain, facteur de bruit (Friis), IIP3, P1dB, sensibilité, SFDR.

Hypothèses : étages adaptés (gains disponibles = gains d'insertion), sommes cohérentes au pire cas
pour IIP3 et P1dB (1/IIP3 = Σ G_avant / IIP3_i, en mW), bruit référencé à T0 = 290 K.
Références : H. T. Friis, « Noise figures of radio receivers », Proc. IRE, 1944 (cascade de bruit) ;
B. Razavi, RF Microelectronics, 2e éd., Prentice Hall, 2011, chap. 2 (non-linéarité en cascade).
"""

from dataclasses import dataclass, field

import numpy as np

from .conv import T0, KT0_DBM_HZ, lin10, db10, nf_to_te

INF = float("inf")


@dataclass
class Stage:
    name: str
    gain_db: float
    nf_db: float = 0.0
    iip3_dbm: float = INF
    ip1db_dbm: float = INF      # point de compression à 1 dB ramené à l'entrée de l'étage


def passive(name, loss_db, t_phys_k=T0, iip3_dbm=INF):
    """Élément passif à pertes (câble, filtre, commutateur) à la température physique t_phys_k.

    Te = (L − 1) T_phys ; NF = 10 log10(1 + (L − 1) T_phys / T0) ; = perte à 290 K.
    """
    L = lin10(loss_db)
    return Stage(name, -loss_db, float(db10(1 + (L - 1) * t_phys_k / T0)), iip3_dbm)


def _inv_sum(vals_dbm, g_before_lin):
    """Cascade 1/X = Σ G_avant/X_i (mW) ; renvoie X total en dBm."""
    acc = 0.0
    for x, g in zip(vals_dbm, g_before_lin):
        if np.isfinite(x):
            acc += g / lin10(x)
    return INF if acc == 0 else float(db10(1 / acc))


def cascade(stages):
    """Résultats cumulés à la sortie de chaque étage (liste de dict) ; le dernier = chaîne entière."""
    rows = []
    g_before = []      # gain linéaire cumulé AVANT chaque étage
    g_cum = 1.0
    f_cum = 1.0
    for st in stages:
        g_before.append(g_cum)
        f_cum += (lin10(st.nf_db) - 1) / g_cum
        g_cum *= lin10(st.gain_db)
        iip3 = _inv_sum([s.iip3_dbm for s in stages[:len(g_before)]], g_before)
        ip1 = _inv_sum([s.ip1db_dbm for s in stages[:len(g_before)]], g_before)
        nf = float(db10(f_cum))
        rows.append({
            "stage": st.name,
            "gain_db": float(db10(g_cum)),
            "nf_db": nf,
            "te_k": float(nf_to_te(nf)),
            "iip3_dbm": iip3,
            "oip3_dbm": iip3 + float(db10(g_cum)) if np.isfinite(iip3) else INF,
            "ip1db_dbm": ip1,
        })
    return rows


def noise_floor_dbm(nf_db, bw_hz, t0=T0):
    """Plancher de bruit ramené à l'entrée : kT0B + NF (dBm)."""
    return KT0_DBM_HZ + 10 * np.log10(t0 / T0) + nf_db + 10 * np.log10(bw_hz)


def sensitivity_dbm(nf_db, bw_hz, snr_min_db):
    """Sensibilité : kT0B + NF + SNR minimal (dBm)."""
    return noise_floor_dbm(nf_db, bw_hz) + snr_min_db


def sfdr_db(iip3_dbm, nf_db, bw_hz):
    """Dynamique sans parasite (IM3) : 2/3 (IIP3 − plancher de bruit)."""
    return 2 / 3 * (iip3_dbm - noise_floor_dbm(nf_db, bw_hz))


def table(rows):
    """Tableau texte des résultats de cascade()."""
    h = f"{'étage':<16}{'G cum (dB)':>11}{'NF cum (dB)':>12}{'Te (K)':>9}{'IIP3 (dBm)':>12}{'OIP3 (dBm)':>12}{'IP1dB (dBm)':>13}"
    lines = [h, "-" * len(h)]
    for r in rows:
        lines.append(f"{r['stage']:<16}{r['gain_db']:>11.2f}{r['nf_db']:>12.2f}{r['te_k']:>9.1f}"
                     f"{r['iip3_dbm']:>12.2f}{r['oip3_dbm']:>12.2f}{r['ip1db_dbm']:>13.2f}")
    return "\n".join(lines)
