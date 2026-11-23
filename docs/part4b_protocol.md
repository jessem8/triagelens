# Partie 4b : protocole (écrit avant toute expérience)

Ce protocole fixe tout le plan avant de lancer le moindre calcul. On ne le change pas après avoir vu un résultat.

## But

Battre la référence détecteur (detector lookup) sur des organisations nouvelles, pour le grade à 3 classes : TruePositive (TP), BenignPositive (BP), FalsePositive (FP). L'objectif du projet reste une macro-F1 de 0,60.

## Données et découpage

- Seulement les données de développement : `data/development/incidents.parquet`.
- Les 5 plis (folds) existants par organisation (GroupKFold sur `OrgId`, colonne `validation_fold`). Une organisation n'est jamais à la fois en entraînement et en validation.
- Le holdout (organisations réservées) reste fermé. On ne le charge pas, on ne le note pas. Il ne s'ouvre qu'avec un « oui » explicite de Jessem.

## Métrique

- **Métrique principale : macro-F1 poolée (pooled macro-F1).** On réunit les prédictions hors pli (out-of-fold) des 5 plis, puis on calcule une seule macro-F1. C'est la même définition que la macro-F1 du holdout, qui est aussi une seule population. On l'utilise pour choisir le modèle et, plus tard, pour le holdout.
- La macro-F1 moyenne des plis (mean-fold macro-F1) est aussi rapportée, à titre d'information.
- Classes fixes (TP, BP, FP). Une précision ou un rappel non défini compte zéro (zero_division=0), comme en partie 4.

## Contrôle de départ

Avant tout, on recalcule la référence détecteur sur les 5 plis. Ses macro-F1 par pli doivent être identiques à celles de la partie 4 (`data/part4/development/evaluation.json`, écart ≤ 1e-9). Sinon on s'arrête : le pipeline n'est pas le même.

## Variables (features)

Ensemble « rates » :

1. **Numériques de la partie 4** : evidence_count, alert_count, detector_count, entity_type_count, impacted_evidence_count, duration_seconds. On ajoute missing_timestamp_count et le nombre de techniques MITRE. Toutes passent par log1p.
2. **Taux du détecteur dominant (target rates)** : pour chaque classe, part de la classe parmi les incidents du détecteur, lissée (smoothing) avec m = 20 vers le taux de la catégorie dominante de l'incident. Un détecteur jamais vu prend ce taux de catégorie (category fallback). On ajoute log1p du nombre d'incidents et du nombre d'organisations du détecteur, et un indicateur « déjà vu ».
3. **Contexte de catégorie** : taux par classe de la catégorie dominante (lissés vers le taux global, m = 20), log1p de sa taille, et la catégorie en one-hot.
4. **Tous les détecteurs de l'incident** (`detector_ids`) : taux par classe de chaque détecteur, lissés vers le taux global (m = 20). On garde la moyenne et le maximum par classe, et la part de détecteurs jamais vus.
5. **Techniques MITRE** (`mitre_techniques`) : même calcul (moyenne et maximum par classe). Sans technique : taux global.

**Règle anti-fuite (leakage) :** tous les taux viennent du pli d'entraînement seulement. Les lignes des organisations de validation n'y contribuent jamais. Pour les lignes d'entraînement elles-mêmes, les taux sont calculés en validation croisée interne (cross-fitting) : 5 groupes internes par organisation (GroupKFold sur `OrgId`). Chaque ligne reçoit des taux calculés sans son organisation, comme une organisation nouvelle. Un test automatique vérifie cette règle.

On teste aussi la limite `max_detector_categories` : 256 au lieu de 64 sur la recette de la partie 4.

## Modèles et grille (tuning grid)

Tous les modèles s'entraînent sur le pli d'entraînement seulement, avec des poids de classe équilibrés (class_weight balanced).

| nom | modèle | variables | réglages |
| --- | --- | --- | --- |
| detector_lookup | référence | détecteur dominant | partie 4 |
| p4_linear_svm_balanced | référence : SVM linéaire (linear SVM) | partie 4, 64 détecteurs | C = 1 |
| linear_svm_det256 | SVM linéaire | partie 4, 256 détecteurs | C = 1 |
| logistic_rates | régression logistique (logistic regression) | rates | C = 1 |
| linear_svm_rates | SVM linéaire | rates | C = 1 |
| tree_d8 | arbre de décision (decision tree) | rates | profondeur 8, 100 lignes min. par feuille |
| tree_d12 | arbre de décision | rates | profondeur 12, 100 lignes min. par feuille |
| forest | forêt aléatoire (random forest) | rates | 100 arbres, profondeur 16, 20 lignes min. par feuille, 25 % des lignes par arbre |
| hgb_l31 | gradient boosting (HistGradientBoosting) | rates | 31 feuilles, taux 0,1, 200 itérations, sans arrêt précoce |
| hgb_l63 | gradient boosting | rates | 63 feuilles, taux 0,1, 200 itérations, sans arrêt précoce |

Les deux références ne sont pas candidates. Parmi les 8 candidats, on choisit celui qui a la plus haute macro-F1 poolée (égalité : ordre alphabétique du nom). Choisir le meilleur de 8 sur les mêmes plis est un peu optimiste ; la règle d'arrêt sert de garde-fou.

## Règle d'arrêt (stop rule)

- On compare le candidat choisi à la référence détecteur, pli par pli (macro-F1 du pli strictement plus haute).
- **S'il gagne sur moins de 4 plis sur 5 : STOP.** Pas de gel (freeze), le holdout reste fermé, et on écrit le résultat honnête.
- S'il gagne sur au moins 4 plis sur 5 : on prépare un nouveau gel (fichier de gel et empreintes avec fins de ligne normalisées), sans ouvrir le holdout. L'ouverture demande le « oui » explicite de Jessem.
- On indique aussi si la macro-F1 poolée atteint 0,60.

## Régression (partie Ridge)

Même tâche qu'en partie 4 : prédire la part de faux positifs (false_alarm_rate) de chaque paire organisation × détecteur ayant au moins 5 incidents, avec les mêmes 5 moyennes de preuves.

| nom | modèle |
| --- | --- |
| fit_mean | moyenne d'entraînement (référence) |
| ridge | Ridge, alpha = 1 (partie 4) |
| linear | régression linéaire (linear regression) |
| polynomial_d2 | régression polynomiale de degré 2 (polynomial regression) |
| linear_detector_rate | régression linéaire + taux de faux positifs du détecteur (cross-fitting, même règle anti-fuite) |

Mesures : MAE, RMSE et R², par pli et poolées. Les prédictions ne sont pas bornées entre 0 et 1, comme en partie 4.

## Sorties

- Petits fichiers suivis par git : `reports/04b_supervised/metrics.json` et `reports/04b_supervised/README.md`.
- Gros fichiers (prédictions hors pli) : `data/part4b/`, ignoré par git.
