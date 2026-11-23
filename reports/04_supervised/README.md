# TriageLens | Supervised development

On the same five development folds, detector lookup reached 0.5050 mean fold macro-F1 and the selected grade model reached 0.5369. The project target is 0.60 on the reserved final unseen-organisation evaluation. Macro-F1 averages each grade's F1, which balances precision (how often a predicted grade is correct) and recall (how many incidents of that grade the model finds). The selected model beat detector lookup in 1 of 5 folds. Its mean advantage of +0.0319 macro-F1 comes from fold 2 alone (+0.1769); the other folds are at or below zero. The [final holdout report](final_holdout.md) compares the frozen models on the reserved organisations.

On 188,378 incidents from 1,144 reserved organisations, the grade model scored 0.4261 pooled macro-F1 against 0.4324 for detector lookup, so it does not beat the lookup (paired difference -0.0063, 95% interval [-0.0173, +0.0034]). The 0.60 target was missed. Pooled macro-F1 fell from 0.5571 in development to 0.4261 on the reserved organisations.

The binary classifier missed an attack in the explanation fold. It predicted Other with a decision margin of -0.2010, where zero separates the two classes. The incident's dominant detector had appeared in the fitting data.

At the diagnostic cutoff of 0.01, the separate safety model would have proposed 260 closures, including 26 real attacks. No cutoff qualified. Every incident goes to analyst review.

Every core configuration scored all 821,950 development incidents from 4,575 organisations once across five fixed folds. These full-snapshot results support development selection. The reserved final holdout was excluded.

The [development queue comparison](queue_check.md) measures agreement with expert priorities and attack yield in the first ten incidents. It also breaks down the grade-model gain by fold.

## Grade and attack classification

The selected core grade recipe is linear_svm_balanced, with mean fold macro-F1 0.5369 and pooled macro-F1 0.5571. Its development difference from the 0.60 target is -0.0631. The separately fitted attack recipe is linear_svm_undersampled, with mean fold macro-F1 0.5905.

### Three-class grade

| configuration | mean_fold_macro_f1 | pooled_macro_f1 | TP_recall | mean_fold_TP_AP |
| --- | --- | --- | --- | --- |
| linear_svm_balanced | 0.5369 | 0.5571 | 0.3340 | 0.3736 |
| linear_svm_undersampled | 0.5353 | 0.5502 | 0.4217 | 0.3690 |
| logistic_undersampled | 0.5326 | 0.5470 | 0.4249 | 0.3720 |
| logistic_balanced | 0.5256 | 0.5376 | 0.4418 | 0.3694 |
| rbf_c1_g01 | 0.5109 | 0.5342 | 0.2220 | 0.3575 |
| rbf_c3_g003 | 0.5064 | 0.5296 | 0.2099 | 0.3565 |
| detector_lookup | 0.5050 | 0.5304 | 0.2201 | 0.3427 |
| logistic_no_impact | 0.5040 | 0.5298 | 0.2155 | 0.3781 |
| logistic_unweighted | 0.5037 | 0.5295 | 0.2156 | 0.3768 |
| linear_svm_unweighted | 0.5022 | 0.5283 | 0.2114 | 0.3743 |
| linear_svm_no_impact | 0.5019 | 0.5282 | 0.2112 | 0.3748 |
| rbf_c1_g003 | 0.4997 | 0.5239 | 0.1911 | 0.3426 |
| knn_k31_uniform | 0.4313 | 0.4564 | 0.1529 | 0.2745 |
| knn_k15_balanced | 0.4118 | 0.4076 | 0.4126 | 0.2826 |
| knn_k15_distance | 0.3795 | 0.3797 | 0.2178 | 0.2639 |
| knn_k15_uniform | 0.3571 | 0.3499 | 0.2040 | 0.2621 |
| majority | 0.2238 | 0.2246 | 0.0000 | 0.2120 |

### True-positive versus other

| configuration | mean_fold_macro_f1 | pooled_macro_f1 | TP_recall | mean_fold_TP_AP |
| --- | --- | --- | --- | --- |
| linear_svm_undersampled | 0.5905 | 0.5922 | 0.5034 | 0.3667 |
| logistic_balanced | 0.5875 | 0.5881 | 0.5290 | 0.3720 |
| linear_svm_balanced | 0.5871 | 0.5877 | 0.5280 | 0.3720 |
| logistic_undersampled | 0.5806 | 0.5817 | 0.5077 | 0.3673 |
| rbf_c1_g01 | 0.5436 | 0.5603 | 0.1742 | 0.3125 |
| knn_k31_uniform | 0.5356 | 0.5338 | 0.2185 | 0.3010 |
| rbf_c3_g003 | 0.5353 | 0.5580 | 0.1637 | 0.3070 |
| knn_k15_distance | 0.5278 | 0.5234 | 0.2772 | 0.2738 |
| knn_k15_uniform | 0.5265 | 0.5221 | 0.2625 | 0.2754 |
| logistic_unweighted | 0.5226 | 0.5279 | 0.1115 | 0.3738 |
| logistic_no_impact | 0.5225 | 0.5278 | 0.1117 | 0.3745 |
| linear_svm_no_impact | 0.5216 | 0.5271 | 0.1105 | 0.3749 |
| linear_svm_unweighted | 0.5213 | 0.5268 | 0.1107 | 0.3743 |
| detector_lookup | 0.5188 | 0.5253 | 0.1149 | 0.3427 |
| rbf_c1_g003 | 0.5106 | 0.5412 | 0.1344 | 0.3070 |
| knn_k15_balanced | 0.4971 | 0.4885 | 0.4793 | 0.2743 |
| majority | 0.4403 | 0.4419 | 0.0000 | 0.2120 |

KNN uses up to 16,000 fitting rows and RBF SVM up to 6,000. Every validation population keeps its real grade prevalence. Fit sizes differ across families, so scores compare bounded recipes and do not isolate algorithm effects. Logistic regression and linear SVM compare full unweighted, class-weighted and training-only undersampled fits. Their no-impact ablations match the full unweighted fits.

![Pooled grade confusion matrices](grade_confusion.png)

![Attack confusion matrices](attack_confusion.png)

![Fold 0 attack curves](attack_curves.png)

ROC/AUC and attack precision-recall metrics are computed within each fold. SVM scores are uncalibrated. metrics.json contains every class, fold, support, timing and pooled result. curves.json contains the fold curve coordinates of the plotted configurations and detector lookup.

## Organisation variation and errors

![Per-organisation macro-F1](organisation_f1.png)

On unseen or missing dominant detectors, the core grade model recovered 1.23% of true positives. The binary classifier recovered 2.33%. Both miss most attacks in this development slice.

Observed dominant detector in the actual sampled fit rows. Missing is grouped with unseen. Fixed target class set; undefined precision, recall and F1 contribute zero. Percentile interval from 2000 whole-organisation OOF resamples, conditional on the fitted models.

The notebook shows single-alert and multi-alert slices, known/unseen dominant detectors, validation-sample permutation sensitivity and commented binary mistakes. ATT&CK is incident context. Example identities and telemetry values stay local.

## Bounded feature comparison

The probe adds log evidence counts by entity type, all snapshot category memberships and a capped categorical encoding of the dominant anonymised AlertTitle code. It matches training sampling and all five validation populations of the selected core linear recipe.

Mean fold gain +0.0019. The paired pooled gain interval is [-0.0446, +0.0234]. The expansion did not meet the adoption rule and was rejected.

## Ridge and evidence-date drift

Ridge evaluated 10,548 supported organisation-detector pairs, each with at least five graded incidents. It uses five evidence averages. Pair grade counts and rates supply targets and audit fields, with separate fit and validation cohorts.

| method | mae | rmse | r2 |
| --- | --- | --- | --- |
| ridge | 0.3789 | 0.4283 | -0.0466 |
| fit_mean_baseline | 0.3778 | 0.4193 | -0.0028 |

Ridge is a negative result. Its pooled RMSE 0.4283 is worse than 0.4193 for the fit-mean baseline, and its R2 is -0.0466. The five evidence averages do not predict the false-positive share.

The frozen chronological run fitted 424,576 pre-cutoff incidents and evaluated 395,085 post-cutoff incidents at 2024-06-10 00:00:00 UTC. Macro-F1 was 0.6483, with 2,701 organisations on both sides. Crossing and missing-time cases were excluded. Analyst grade availability at the cutoff is unverified. Timestamps include anonymisation noise.

## Safety

The distinct safety model uses separate fit/inner selection, probability calibration, threshold selection and risk-check organisations. The fitted model, calibrator and cutoff were frozen before risk scoring. Historical probes had already explored these development organisations.

No cutoff qualified. The fixed risk-check cutoff 0.01 proposed 260/98,537 closures (0.264%), including 26 true positives, across 42 closing organisations. The upper estimate was withheld because the closure count was below 300. Analyst review remains active.

The support rules require 300 closures, 30 closing organisations and five organisations with errors before the one-sided 95% whole-organisation bootstrap estimate. Zero observed errors alone cannot establish risk below 1%. The development thresholds produced no eligible policy for confirmation.

## Reproduce results

From the repository root, use Python 3.13 and requirements.txt.

```sh
python scripts/prepare_guide.py
python -m scripts.train_supervised all
python -m scripts.supervised_evaluation
python -m scripts.supervised_feature_probe
jupyter execute --timeout=7200 --inplace notebooks/04_supervised.ipynb
```

The feature probe applies when core grade mean fold macro-F1 is below 0.60. Set TRIAGELENS_RUN_PART4=1 to invoke the model commands from the notebook. The evaluator checks the saved prediction keys and outcomes before computing these results.

Candidate grading bundles and the distinct safety bundle stay in ignored data/part4/development/bundles/. Each grading bundle passed identical prediction and score reload checks on 512 development examples. The safety bundle passed 512 calibration-example checks. Bundles include fitted preprocessing, schema, class order, versions and provenance.

## Limitations

These scores support development selection. Bootstrap intervals are conditional on fitted models and omit selection uncertainty. Snapshot availability at the first alert is unverified even for single-alert incidents. These results describe retrospective snapshots. Clustering, the recommender and the demo are separate project parts.

Workflow guidance used Kassis et al., Scientific Agent Skills (2026). [Reference](https://doi.org/10.48550/arXiv.2609.00065)
