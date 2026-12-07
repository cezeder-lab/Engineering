# rftools : boîte à outils RF

Fonctions Python de calcul RF pour l'agent « RF et systèmes » et pour Kev. Elles remplacent les calculettes en ligne : chaque formule a sa référence, et chaque module est contrôlé contre un calcul indépendant (`tests/`, `validation/resultats.txt`).

## Installation

```
pip install numpy scipy matplotlib scikit-rf pytest
```
Versions de la validation : Python 3.13, numpy 2.5, scipy 1.18, scikit-rf 2.3.
Utilisation : ajouter le dossier `rftools/` (celui qui contient ce README) au chemin Python, puis `import rftools`.

## Modules

| Module | Contenu | Modèle |
|---|---|---|
| `conv` | dB, dBm, Γ, VSWR, RL, perte de désadaptation, NF et Te | définitions |
| `tline` | microstrip (analyse, synthèse, dispersion, pertes) ; CPW et CPWG ; stripline ; coax ; effet de peau | scikit-rf (Hammerstad-Jensen, Kirschning-Jansen, Ghione-Naldi) ; Cohn (stripline, t = 0) |
| `fd2d` | solveur quasi-statique 2D par différences finies, maillage raffiné, extrapolation de Richardson | Laplace, énergie |
| `chain` | cascade gain, NF (Friis), IIP3, P1dB ; sensibilité ; SFDR | Friis ; cascade d'IP3 cohérente |
| `link` | FSPL, distance oblique, angle au nadir, Doppler, Tsys, G/T, C/N0, Eb/N0, bilan depuis un JSON | formules du skill `radiation` |
| `array` | ULA, URA, positions quelconques ; dépointage ; Taylor, Chebyshev, Hann ; coupe, HPBW, SLL ; directivité ; pas sans lobe de réseau | facteur de réseau, élément cos^q |
| `sparams` | Touchstone : en-tête, contrôle (passivité, réciprocité, Z ref), cascade, de-embedding, K, μ, μ', CSV, tracés dB et Smith | scikit-rf ; Edwards-Sinsky |

Unités : longueurs en mm (`w_mm`, `h_mm`), cuivre en µm (`t_um`), fréquences en Hz, distances de liaison en m. Phaseurs en e^{jωt}.

## Exemples

```python
from rftools import tline, chain, link, array as ar, sparams

w = tline.microstrip_width(50, h_mm=1.6, er=4.4, f_hz=2e9, t_um=35, tand=0.02)
tline.microstrip(w, 1.6, 4.4, f_hz=2e9, t_um=35, tand=0.02)      # z0, eeff, λg, pertes dB/m
tline.cpw_solve(50, h_mm=1.6, er=4.4, w_mm=1.0, f_hz=2e9)          # fente d'une CPWG

rows = chain.cascade([chain.passive("câble", 0.5), chain.Stage("LNA", 20, 1.2, iip3_dbm=-5)])
print(chain.table(rows))

p, r = link.budget_from_json("examples/liaison_leo_exemple.json")
print(link.report(p, r))

pos = ar.ura(8, 8, 0.075, 0.075)
w8 = ar.taper_2d(8, 8, "taylor", sll_db=25) * ar.steering(pos, 2e9, 40, 0)
ar.directivity_dbi(pos, w8, 2e9, q=1.2)

n = sparams.load("mesure.s2p"); sparams.summary(n); sparams.stability(n)
```
Démonstration complète : `python examples/demo.py` (sorties dans `examples/out/`, journal dans `examples/out_demo.txt`). Les valeurs de la démo et de `liaison_leo_exemple.json` sont illustratives : ce ne sont ni des données de projet ni des valeurs de datasheet.

## Validation

`python -m pytest -q` : 42 tests, environ 3 minutes (les tests du solveur 2D sont les plus longs).
`python validation/run_validation.py` : tableau des comparaisons, enregistré dans `validation/resultats.txt`.

| Contrôle | Comparaison | Écart max (voir `validation/resultats.txt`) |
|---|---|---|
| Microstrip Z0, εeff (3 géométries, w/h de 0,25 à 2,5, εr de 3,66 à 10,2) | solveur 2D contre Hammerstad-Jensen | 0,14 % |
| Stripline Z0 (3 géométries) | solveur 2D contre Cohn | 0,08 % |
| CPWG et CPW Z0, εeff | solveur 2D contre formules conformes | 0,29 % |
| Microstrip, CPW | code propre contre scikit-rf | < 0,001 % |
| IIP3 en cascade | simulation temporelle à deux tons | < 0,001 dB |
| NF en cascade | identité « passif à 290 K puis LNA » | exact |
| Doppler LEO | dérivée numérique de la distance | < 0,01 % |
| Directivité d'un ULA isotrope au pas λ/2 | D = N | 0,001 % |
| SLL uniforme ; Chebyshev | max de sin x / x ; consigne | ≈ 0,002 dB ; < 0,001 dB |

Aussi testés : allers-retours synthèse/analyse, pertes diélectriques contre la forme fermée quasi-TEM, dispersion monotone, distance oblique contre loi des cosinus, cascade puis de-embedding, K contre scikit-rf, relecture Touchstone.

## Limites

- Microstrip et CPW : modèles quasi-TEM à formules fermées. Ils ne remplacent pas une simulation EM pour les discontinuités, le couplage, les vias ou les plans de masse finis. La CPWG suppose des masses latérales larges et des vias de couture.
- Stripline : bande d'épaisseur nulle seulement.
- εr et tanδ sont constants en fréquence (`diel="frequencyinvariant"`).
- Liaison : pas de modèle ITU-R (pluie, gaz, scintillation) ; ces pertes sont des entrées. Doppler : passage au zénith, Terre non tournante. Re et GM par défaut : valeurs WGS-84, modifiables.
- Réseau : Taylor sur peu d'éléments : le SLL obtenu peut dépasser la consigne (8 éléments, consigne −25 dB : −21,6 dB dans la démo) ; toujours le mesurer avec `cut_metrics`. Pas de couplage mutuel ni de diagramme actif. Le diagramme d'élément est cos^q. Pour un résultat de conception, utiliser le diagramme simulé (outil MATLAB .ffd).
- Chaîne RX : étages supposés adaptés ; IP3 et P1dB additionnés de façon cohérente (pire cas).
- Solveur 2D : boîte blindée ; vérifier la convergence (`fd2d.richardson` donne l'écart entre les deux maillages).

## Références

Celles de scikit-rf sont dans les docstrings de `skrf.media.MLine` et `skrf.media.CPW` (Hammerstad et Jensen 1980 ; Kirschning et Jansen 1982 ; Ghione et Naldi 1983, 1984 ; Wheeler 1942). Les autres sont citées dans les docstrings des modules : Cohn (stripline) ; Friis 1944 ; Razavi, *RF Microelectronics* ; Edwards et Sinsky 1992 ; Taylor 1955 ; Dolph 1946 ; Pozar, *Microwave Engineering*. Elles sont citées de mémoire : vérifier volume et pages avant de les reprendre dans un document externe. Les formules elles-mêmes sont validées par les tests, pas par la référence.

## Règles d'usage dans l'organisation

- Un chiffre de livrable vient d'un script sauvegardé dans `scripts/` du projet qui appelle rftools, jamais d'une calculette en ligne.
- Paramètres d'entrée et leur source dans un JSON (modèle : `examples/liaison_leo_exemple.json`).
- Pas de fichier Touchstone AGC sur un site tiers ; rftools tourne en local.
