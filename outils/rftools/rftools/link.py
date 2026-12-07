"""Bilan de liaison et géométrie d'orbite circulaire (LEO/MEO/GEO).

Formules (skill radiation) :
  FSPL = 20 log10(4π d f / c)
  Tsys (entrée LNA) = Tant/Lr + T0 (1 − 1/Lr) + T0 (F − 1)       Lr : pertes avant LNA à T0
  G/T = Gr − Lr − 10 log10(Tsys)
  C/N0 = PIRE − FSPL − Σ pertes + G/T − 10 log10(k)
  Eb/N0 = C/N0 − 10 log10(Rb)
  d = √((Re + h)² − (Re cos E)²) − Re sin E
Les pertes atmosphériques, de pluie, de polarisation et de pointage sont des entrées : aucun modèle
ITU-R n'est implémenté ici.
"""

import json

import numpy as np
from scipy import constants as _c

from .conv import T0, K_DB, lin10, db10, C0

RE_WGS84 = 6378137.0          # m, demi-grand axe WGS-84 (valeur par défaut, modifiable)
MU_EARTH = 3.986004418e14     # m³/s², paramètre gravitationnel terrestre (WGS-84)


def fspl_db(d_m, f_hz):
    return 20 * np.log10(4 * np.pi * np.asarray(d_m, float) * np.asarray(f_hz, float) / C0)


def slant_range_m(h_m, el_deg, re_m=RE_WGS84):
    """Distance oblique station-satellite pour une orbite circulaire d'altitude h, élévation E."""
    e = np.radians(el_deg)
    return np.sqrt((re_m + h_m) ** 2 - (re_m * np.cos(e)) ** 2) - re_m * np.sin(e)


def nadir_angle_deg(h_m, el_deg, re_m=RE_WGS84):
    """Angle au nadir vu du satellite (dépointage de l'antenne satellite) : sin η = Re cos E / (Re + h)."""
    return np.degrees(np.arcsin(re_m * np.cos(np.radians(el_deg)) / (re_m + h_m)))


def central_angle_deg(h_m, el_deg, re_m=RE_WGS84):
    """Angle au centre de la Terre entre la station et le point sub-satellite : λ = 90° − E − η."""
    return 90 - np.asarray(el_deg, float) - nadir_angle_deg(h_m, el_deg, re_m)


def orbital_speed_ms(h_m, re_m=RE_WGS84, mu=MU_EARTH):
    return np.sqrt(mu / (re_m + h_m))


def doppler_hz(f_hz, h_m, el_deg, re_m=RE_WGS84, mu=MU_EARTH):
    """Doppler d'un passage au zénith (station dans le plan orbital), Terre non tournante.

    f_d = (f / c) · v · Re cos E / (Re + h) ; maximum à l'élévation minimale. Majorant usuel en LEO ;
    la rotation terrestre et les passages hors zénith ne sont pas pris en compte.
    """
    v = orbital_speed_ms(h_m, re_m, mu)
    return f_hz / C0 * v * re_m * np.cos(np.radians(el_deg)) / (re_m + h_m)


def tsys_k(t_ant_k, loss_before_lna_db, nf_lna_db, t0=T0):
    """Température système ramenée à l'entrée du LNA (pertes avant LNA à la température t0)."""
    lr = lin10(loss_before_lna_db)
    return t_ant_k / lr + t0 * (1 - 1 / lr) + t0 * (lin10(nf_lna_db) - 1)


def g_over_t_db(g_rx_dbi, loss_before_lna_db, t_ant_k, nf_lna_db):
    return g_rx_dbi - loss_before_lna_db - db10(tsys_k(t_ant_k, loss_before_lna_db, nf_lna_db))


def budget(p):
    """Bilan de liaison à partir d'un dict de paramètres ; renvoie un dict de résultats.

    Clés attendues (dB, dBi, dBW, K, Hz, m, °) :
      f_hz, eirp_dbw  (ou p_tx_dbw + g_tx_dbi − l_tx_db),
      distance_m      (ou altitude_m + elevation_deg),
      g_rx_dbi, l_rx_db (pertes avant LNA), t_ant_k, nf_lna_db   (ou g_over_t_dbk directement),
      losses_db : dict {nom: dB} (atmosphère, pluie, polarisation, pointage, ...),
      data_rate_bps (optionnel), bandwidth_hz (optionnel), required_ebn0_db ou required_cn_db (optionnel).
    """
    r = {}
    eirp = p.get("eirp_dbw")
    if eirp is None:
        eirp = p["p_tx_dbw"] + p["g_tx_dbi"] - p.get("l_tx_db", 0.0)
    r["eirp_dbw"] = float(eirp)
    d = p.get("distance_m")
    if d is None:
        d = float(slant_range_m(p["altitude_m"], p["elevation_deg"], p.get("re_m", RE_WGS84)))
    r["distance_km"] = d / 1e3
    r["fspl_db"] = float(fspl_db(d, p["f_hz"]))
    extra = p.get("losses_db", {})
    r["other_losses_db"] = float(sum(extra.values()))
    if "g_over_t_dbk" in p:
        r["g_over_t_dbk"] = float(p["g_over_t_dbk"])
    else:
        r["tsys_k"] = float(tsys_k(p["t_ant_k"], p.get("l_rx_db", 0.0), p["nf_lna_db"]))
        r["g_over_t_dbk"] = float(g_over_t_db(p["g_rx_dbi"], p.get("l_rx_db", 0.0), p["t_ant_k"], p["nf_lna_db"]))
    r["k_dbw_k_hz"] = float(K_DB)
    r["cn0_dbhz"] = r["eirp_dbw"] - r["fspl_db"] - r["other_losses_db"] + r["g_over_t_dbk"] - K_DB
    if "data_rate_bps" in p:
        r["ebn0_db"] = r["cn0_dbhz"] - 10 * np.log10(p["data_rate_bps"])
        if "required_ebn0_db" in p:
            r["margin_db"] = r["ebn0_db"] - p["required_ebn0_db"]
    if "bandwidth_hz" in p:
        r["cn_db"] = r["cn0_dbhz"] - 10 * np.log10(p["bandwidth_hz"])
        if "required_cn_db" in p and "margin_db" not in r:
            r["margin_db"] = r["cn_db"] - p["required_cn_db"]
    return r


def budget_from_json(path):
    """Lit un JSON {"params": {...}, "sources": {...}} et renvoie (params, résultats)."""
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    params = doc.get("params", doc)
    return params, budget(params)


def report(params, res):
    """Tableau texte du bilan."""
    order = ["eirp_dbw", "distance_km", "fspl_db", "other_losses_db", "tsys_k", "g_over_t_dbk",
             "k_dbw_k_hz", "cn0_dbhz", "ebn0_db", "cn_db", "margin_db"]
    units = {"eirp_dbw": "dBW", "distance_km": "km", "fspl_db": "dB", "other_losses_db": "dB",
             "tsys_k": "K", "g_over_t_dbk": "dB/K", "k_dbw_k_hz": "dBW/K/Hz", "cn0_dbhz": "dBHz",
             "ebn0_db": "dB", "cn_db": "dB", "margin_db": "dB"}
    lines = [f"{'grandeur':<18}{'valeur':>10}  unité", "-" * 36]
    for k in order:
        if k in res:
            lines.append(f"{k:<18}{res[k]:>10.2f}  {units[k]}")
    for name, v in params.get("losses_db", {}).items():
        lines.append(f"  dont {name:<12}{v:>10.2f}  dB")
    return "\n".join(lines)
