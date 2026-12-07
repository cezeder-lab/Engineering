"""S-paramètres (Touchstone) via scikit-rf : contrôle, tracés, cascade, de-embedding, stabilité.

Règle : regarder l'en-tête avant d'exploiter un fichier (format, unités, impédance de référence) ;
summary() le fait et signale passivité et réciprocité.
Stabilité : K et |Δ| (Rollett), μ et μ' (Edwards et Sinsky, IEEE Trans. MTT, 1992) ;
inconditionnellement stable si μ > 1 (équivalent à K > 1 et |Δ| < 1).
"""

import numpy as np


def load(path):
    import skrf as rf
    return rf.Network(str(path))


def header(path, n=12):
    """Premières lignes du fichier (commentaires et ligne d'options)."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        return "".join(fh.readline() for _ in range(n))


def summary(ntwk):
    """Ports, plage de fréquence, impédances de référence, passivité, réciprocité."""
    s = ntwk.s
    sv = np.linalg.svd(s, compute_uv=False).max(axis=1)        # norme spectrale par fréquence
    rec = np.abs(s - np.transpose(s, (0, 2, 1))).max()
    return {
        "ports": ntwk.nports,
        "f_min_hz": float(ntwk.f[0]), "f_max_hz": float(ntwk.f[-1]), "n_points": int(ntwk.f.size),
        "z0_ref_ohm": np.unique(np.round(ntwk.z0, 6)).tolist(),
        "max_singular_value": float(sv.max()),          # > 1 : non passif (gain ou erreur de mesure)
        "passive": bool(sv.max() <= 1 + 1e-6),
        "max_reciprocity_error": float(rec),            # max |Sij − Sji|
    }


def cascade(*ntwks):
    """Mise en cascade (port 2 de chaque réseau sur le port 1 du suivant)."""
    out = ntwks[0]
    for n in ntwks[1:]:
        out = out ** n
    return out


def deembed(meas, left=None, right=None):
    """Retire les accès : meas = left ** DUT ** right → DUT = left⁻¹ ** meas ** right⁻¹."""
    dut = meas
    if left is not None:
        dut = left.inv ** dut
    if right is not None:
        dut = dut ** right.inv
    return dut


def stability(ntwk):
    """K, |Δ|, μ (port 1) et μ' (port 2) par fréquence pour un 2-ports."""
    s11, s12, s21, s22 = ntwk.s[:, 0, 0], ntwk.s[:, 0, 1], ntwk.s[:, 1, 0], ntwk.s[:, 1, 1]
    delta = s11 * s22 - s12 * s21
    k = (1 - np.abs(s11) ** 2 - np.abs(s22) ** 2 + np.abs(delta) ** 2) / (2 * np.abs(s12 * s21))
    mu = (1 - np.abs(s11) ** 2) / (np.abs(s22 - delta * np.conj(s11)) + np.abs(s12 * s21))
    mu2 = (1 - np.abs(s22) ** 2) / (np.abs(s11 - delta * np.conj(s22)) + np.abs(s12 * s21))
    return {"f_hz": ntwk.f, "K": k, "abs_delta": np.abs(delta), "mu": mu, "mu_prime": mu2,
            "unconditionally_stable": bool(np.all(mu > 1))}


def vswr(ntwk, port=0):
    g = np.abs(ntwk.s[:, port, port])
    return (1 + g) / (1 - g)


def to_csv(ntwk, path, fmt="db"):
    """Export CSV : f_hz puis, pour chaque Sij, dB et phase (fmt='db') ou Re/Im (fmt='ri')."""
    cols, names = [ntwk.f], ["f_hz"]
    for i in range(ntwk.nports):
        for j in range(ntwk.nports):
            sij = ntwk.s[:, i, j]
            tag = f"S{i + 1}{j + 1}"
            if fmt == "db":
                cols += [20 * np.log10(np.abs(sij)), np.degrees(np.angle(sij))]
                names += [f"{tag}_db", f"{tag}_deg"]
            else:
                cols += [sij.real, sij.imag]
                names += [f"{tag}_re", f"{tag}_im"]
    np.savetxt(path, np.column_stack(cols), delimiter=",", header=",".join(names), comments="")
    return path


def plot_db(ntwks, params=((1, 1), (2, 1)), path=None, title=None):
    """Tracé |Sij| (dB) en fonction de la fréquence (GHz) pour un ou plusieurs réseaux."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    if not isinstance(ntwks, (list, tuple)):
        ntwks = [ntwks]
    fig, ax = plt.subplots(figsize=(7, 4))
    for n in ntwks:
        for i, j in params:
            if i <= n.nports and j <= n.nports:
                ax.plot(n.f / 1e9, 20 * np.log10(np.abs(n.s[:, i - 1, j - 1])), label=f"{n.name or ''} S{i}{j}".strip())
    ax.set_xlabel("Fréquence (GHz)")
    ax.set_ylabel("|S| (dB)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    if title:
        ax.set_title(title)
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=150)
        plt.close(fig)
    return path or fig


def plot_smith(ntwk, m=1, n=1, path=None):
    """Abaque de Smith de Smn (scikit-rf)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(5, 5))
    ntwk.plot_s_smith(m=m - 1, n=n - 1, ax=ax)
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=150)
        plt.close(fig)
    return path or fig
