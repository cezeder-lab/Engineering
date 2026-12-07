"""rftools : boîte à outils RF de l'organisation d'ingénierie de Kev.

Modules
-------
conv     conversions dB, dBm, VSWR, Γ, pertes de désadaptation, NF/température
tline    lignes : microstrip, CPW/CPWG (scikit-rf), stripline (Cohn, t = 0), coax, effet de peau
fd2d     solveur quasi-statique 2D par différences finies (contrôle indépendant des lignes)
chain    chaîne de réception : gain, NF (Friis), IIP3, P1dB, sensibilité, SFDR
link     bilan de liaison : FSPL, géométrie LEO, Doppler, Tsys, G/T, C/N0, Eb/N0
array    réseau : facteur de réseau, dépointage, pondérations, HPBW, SLL, directivité
sparams  Touchstone (scikit-rf) : contrôle, tracés, cascade, de-embedding, stabilité K/μ

Conventions : unités SI sauf suffixe explicite (w_mm, f_hz, ...) ; phaseurs e^{jωt}.
"""

__version__ = "0.1.0"

from . import conv, tline, fd2d, chain, link, array, sparams  # noqa: F401
