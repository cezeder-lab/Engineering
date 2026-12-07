# engineering

Dépôt de travail de maestrIA, l'organisation d'ingénierie de Kev (Projet claude.ai « Do My Job »). Il garde les projets, leurs journaux et les outils d'une conversation à l'autre.

## Règles
- Dépôt public pour l'instant : rien de confidentiel (données AGC, clients, partenaires, résultats non publiés). Un projet confidentiel garde son journal dans un Doc claude.ai « JOURNAL · <projet> ».
- Un dossier par projet : `projets/<nom>/`, créé en copiant `projets/_modele/`.
- Fin de chaque étape : entrée dans le `JOURNAL.md` du projet (état courant mis à jour, historique en ajout seul), puis commit `<projet> : <étape>` et push.
- Pas de résultats bruts volumineux (champs EM, dumps de simulation) : seulement les données qui servent un livrable ou une reprise.
- Le journal de l'organisation elle-même reste le document claude.ai « JOURNAL · Système ».

## Structure
| Chemin | Contenu |
| --- | --- |
| `projets/_modele/` | Modèle de projet : `CLAUDE.md` (objet, exigences, contraintes, confidentialité), `JOURNAL.md`, `data/`, `scripts/`, `figures/`, `deliverables/` |
| `projets/<nom>/` | Un projet |
| `outils/rftools/` | Boîte à outils Python RF (lignes, chaîne RX, bilan de liaison, réseaux, S-paramètres) |

## rftools
La copie de référence est ici, avec son historique. Le skill `radiation` en embarque une copie figée : après une évolution de rftools, regénérer le skill depuis ce dossier.

Tests : `cd outils/rftools && pip install numpy scipy matplotlib scikit-rf pytest && python -m pytest -q`.
