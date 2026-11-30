# TriageLens | Partie 4b

<!-- part4b-holdout:start -->
## Résultats sur les organisations réservées (holdout)

La forêt obtient **0.4734** de macro-F1 poolée contre **0.4324** pour la référence détecteur (detector lookup). L'écart est de **+0.0410** avec un IC 95 % apparié de [+0.0012, +0.0803]. L'objectif ambitieux de 0,60 en macro-F1, fixé au départ, est manqué.

Cette comparaison réutilise les 188 378 incidents des 1 144 organisations réservées de la [partie 4](../04_supervised/final_holdout.md). Ces organisations sont absentes de l'entraînement. Le contrôle par clés confirme la même cohorte et les mêmes grades.

La forêt suit la [recette gelée](freeze.json) et s'entraîne sur l'ensemble du développement. Ses variables incluent le nombre de techniques ATT&CK et, pour chaque grade, la moyenne et le maximum des taux associés à ces techniques. Les taux sont appris sur le développement, avec validation croisée par organisation pour les lignes d'entraînement. Le SVM linéaire d'origine utilise les comptes d'incident, sa durée, le détecteur dominant et la catégorie dominante, sans variable ATT&CK.

Chaque incident reste soumis à la revue d'un analyste. Aucun seuil de fermeture automatique n'est actif.

IC 95 % = intervalle de confiance (confidence interval) par bootstrap sur les organisations.

| méthode | macro-F1 poolée | IC 95 % | macro-F1 moyenne / médiane par organisation |
| --- | --- | --- | --- |
| **forest (4b)** | 0.4734 | [0.3896, 0.5666] | 0.3124 / 0.3333 |
| référence détecteur (detector lookup) | 0.4324 | [0.3419, 0.5327] | 0.2876 / 0.3333 |
| SVM linéaire de la partie 4 (linear SVM) | 0.4261 | [0.3383, 0.5241] | 0.2853 / 0.3333 |

- forest − SVM partie 4 : +0.0473, IC 95 % apparié [+0.0124, +0.0839] → forest meilleure (intervalle entièrement au-dessus de 0).
- Rappel des vrais positifs (TruePositive recall) : forest 0.5009, lookup 0.1972, SVM partie 4 0.2198.
- Développement 0.5778 → holdout 0.4734 (baisse de 0.1044).

Par classe, forest sur le holdout :

| classe | support | précision (precision) | rappel (recall) | F1 |
| --- | --- | --- | --- | --- |
| BenignPositive | 77 221 | 0.4766 | 0.5809 | 0.5236 |
| FalsePositive | 74 064 | 0.7565 | 0.3770 | 0.5032 |
| TruePositive | 37 093 | 0.3240 | 0.5009 | 0.3935 |

Matrice de confusion (confusion matrix) de forest : lignes = vrai grade, colonnes = grade prédit.

| vrai \ prédit | BenignPositive | FalsePositive | TruePositive |
| --- | --- | --- | --- |
| BenignPositive | 44 856 | 6 518 | 25 847 |
| FalsePositive | 33 216 | 27 924 | 12 924 |
| TruePositive | 16 041 | 2 472 | 18 580 |

Régression sur 3 068 paires organisation × détecteur du holdout (au moins 5 incidents), modèles ajustés sur les 10 548 paires du développement :

| méthode | MAE | RMSE | R² |
| --- | --- | --- | --- |
| fit_mean | 0.3857 | 0.4270 | -0.0025 |
| ridge | 0.3816 | 0.4237 | 0.0131 |
| linear | 0.3816 | 0.4237 | 0.0131 |
| polynomial_d2 | 0.3693 | 0.4179 | 0.0398 |
| linear_detector_rate | 0.3141 | 0.3782 | 0.2137 |

Contrôles : la référence détecteur refait les prédictions de la partie 4 (0 ligne(s) différente(s), écart de macro-F1 0.0e+00) ; le SVM de la partie 4 est relu depuis ses prédictions sauvegardées (écart 0.0e+00, intervalle SVM − lookup refait à 0.0e+00 près) ; Ridge et fit_mean refont les scores holdout de la partie 4 (écart max 0.0e+00). Mêmes tirages bootstrap qu'en partie 4 (2 000 tirages d'organisations, graine 42).

Les choix de modèle restent limités au développement. Les prédictions individuelles restent dans `data/part4b/final/`, ignoré par Git.

Le [commit `02fbd4b`](https://github.com/jessem8/triagelens/tree/02fbd4be174ebef46821e3926232f072f3669c1f) contient le gel exact et le script utilisés pour la notation. Leurs empreintes d'origine figurent dans [holdout.json](holdout.json).

Pour régénérer le rapport à partir des deux fichiers agrégés, sans accès au holdout :

```sh
python -m scripts.part4b_report
```
<!-- part4b-holdout:end -->

## Comparaison en développement

Les 821 950 prédictions hors pli (out-of-fold) viennent des 5 plis par organisation du jeu de développement. Le [protocole](../../docs/part4b_protocol.md) décrit le plan fixé avant les calculs.

### Résultat

- Modèle choisi (macro-F1 poolée la plus haute) : **forest**, macro-F1 poolée 0.5778 contre 0.5304 pour la référence détecteur (detector lookup).
- Il bat la référence sur **4 plis sur 5**. Règle d'arrêt : au moins 4.
- La recette retenue figure dans [freeze.json](freeze.json).
- Objectif initial de 0,60 en macro-F1 poolée manqué en développement.
- Contrôle : la référence détecteur refait les mêmes scores qu'en partie 4 (écart max 0.0e+00).
- Le résumé a été recalculé à partir des prédictions des plis déjà sauvegardées, sans réentraînement (le premier passage s'était arrêté à la lecture parquet).

### Grade (TP / BP / FP), par pli

Macro-F1 de chaque pli. Gain = modèle moins référence détecteur.

| modèle | pli 0 | pli 1 | pli 2 | pli 3 | pli 4 | moyenne des plis | poolée | plis gagnés |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **forest** | 0.4373 | 0.5243 | 0.7086 | 0.6198 | 0.5418 | 0.5663 | 0.5778 | 4/5 |
| linear_svm_det256 | 0.4601 | 0.4713 | 0.6511 | 0.6099 | 0.4996 | 0.5384 | 0.5573 | 1/5 |
| p4_linear_svm_balanced | 0.4632 | 0.4699 | 0.6470 | 0.6096 | 0.4946 | 0.5369 | 0.5571 | 1/5 |
| hgb_l63 | 0.4256 | 0.4930 | 0.6825 | 0.6257 | 0.5093 | 0.5472 | 0.5559 | 4/5 |
| hgb_l31 | 0.4455 | 0.4223 | 0.6854 | 0.6414 | 0.5199 | 0.5429 | 0.5539 | 3/5 |
| linear_svm_rates | 0.4534 | 0.5020 | 0.6162 | 0.6031 | 0.4906 | 0.5331 | 0.5533 | 2/5 |
| detector_lookup | 0.4641 | 0.4718 | 0.4701 | 0.6181 | 0.5007 | 0.5050 | 0.5304 | - |
| logistic_rates | 0.4438 | 0.4679 | 0.5247 | 0.5764 | 0.4839 | 0.4993 | 0.5216 | 1/5 |
| tree_d12 | 0.4132 | 0.4581 | 0.6080 | 0.4432 | 0.5077 | 0.4860 | 0.4978 | 2/5 |
| tree_d8 | 0.3358 | 0.4078 | 0.6592 | 0.5271 | 0.5099 | 0.4880 | 0.4901 | 2/5 |

Gain par pli du modèle choisi : -0.0268, +0.0525, +0.2385, +0.0017, +0.0411.
Gain par pli du SVM de la partie 4 (recalculé) : -0.0009, -0.0018, +0.1769, -0.0085, -0.0061.

Choisir le meilleur de 8 candidats sur les mêmes plis est un peu optimiste. Les scores servent au choix en développement, pas à une promesse sur de nouvelles organisations.

### Régression (part de faux positifs par paire organisation × détecteur)

10 548 paires (au moins 5 incidents chacune), mesures poolées.

| méthode | MAE | RMSE | R² |
| --- | --- | --- | --- |
| fit_mean | 0.3778 | 0.4193 | -0.0028 |
| ridge | 0.3789 | 0.4283 | -0.0466 |
| linear | 0.3789 | 0.4284 | -0.0469 |
| polynomial_d2 | 0.3766 | 0.4682 | -0.2507 |
| linear_detector_rate | 0.3098 | 0.3816 | 0.1693 |

Contrôle : Ridge refait les scores de la partie 4 (écart max 0.0e+00). linear_detector_rate ajoute le taux de faux positifs du détecteur, appris sur le pli d'entraînement seulement.

### Refaire l'expérience de développement

```sh
python -m unittest discover -s tests -t .
python -m scripts.part4b_experiment all
python -m scripts.part4b_report
```

Les prédictions hors pli restent dans `data/part4b/` (ignoré par git). Tous les chiffres viennent de [metrics.json](metrics.json).
