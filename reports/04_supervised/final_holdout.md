# TriageLens | Part 4 final evaluation

The balanced linear SVM scored **0.4261 pooled macro-F1** versus 0.4324 for matched detector lookup on 188,378 incidents from 1,144 reserved organisations. The difference was -0.0063 with a paired 95% interval of [-0.0173, +0.0034]. The SVM missed the original 0.60 stretch target.

## Incident classification

| Three-class method | Pooled macro-F1 | 95% interval | Mean / median organisation macro-F1 |
| --- | ---: | --- | --- |
| Balanced linear SVM | 0.4261 | [0.3383, 0.5241] | 0.2853 / 0.3333 |
| Detector lookup | 0.4324 | [0.3419, 0.5327] | 0.2876 / 0.3333 |
| Development majority | 0.1938 | [0.1630, 0.2222] | 0.0765 / 0.0000 |

The binary attack SVM scored 0.5504 macro-F1 and 0.2788 attack average precision.

| Model and class | Support | Precision | Recall | F1 | ROC AUC |
| --- | ---: | ---: | ---: | ---: | ---: |
| Grade SVM, BenignPositive | 77,221 | 0.4674 | 0.7072 | 0.5628 | 0.6240 |
| Grade SVM, FalsePositive | 74,064 | 0.7484 | 0.3650 | 0.4907 | 0.7808 |
| Grade SVM, TruePositive | 37,093 | 0.2303 | 0.2198 | 0.2249 | 0.6261 |
| Attack SVM, Other | 151,285 | 0.8484 | 0.6614 | 0.7433 | 0.6434 |
| Attack SVM, TruePositive | 37,093 | 0.2728 | 0.5181 | 0.3574 | 0.6434 |

| Slice | Grade SVM attack recall | Binary SVM attack recall |
| --- | --- | --- |
| Known dominant detector | 25.55% (8,117/31,764) | 60.18% (19,111/31,755) |
| Unseen dominant detector | 0.68% (36/5,329) | 2.00% (107/5,338) |
| Missing dominant detector | Undefined (0 true positives) | Undefined (0 true positives) |
| Single alert | 24.64% (7,324/29,721) | 57.22% (17,006/29,721) |
| Multiple alerts | 11.25% (829/7,372) | 30.01% (2,212/7,372) |

Each model's known detector set comes from its own fit. Intervals resample whole organisations 2,000 times and condition on the frozen fits. Each organisation's F1 includes all three grades, with F1 set to zero for an absent and unpredicted grade.

## Detector-pair regression

Ridge evaluated 3,068 organisation-detector pairs with at least five graded incidents.

| Method | MAE | RMSE | R2 |
| --- | ---: | ---: | ---: |
| Ridge | 0.3816 | 0.4237 | 0.0131 |
| Development mean | 0.3857 | 0.4270 | -0.0025 |

## Closure risk

The fixed 0.01 diagnostic would have proposed 1,256 closures across 84 organisations (0.67% of all incidents), including 59 true positives. True positives made up 4.70% of those closures. The one-sided 95% upper estimate was 9.53%.

Development produced no qualifying cutoff. Every incident goes to analyst review.

## Limits and replay

Earlier work published holdout counts and historical reference baselines. This run used the frozen Part 4 recipes and a matched detector lookup on the same prepared rows. The SVM scores are decision margins. Results describe retrospective incident snapshots. First-alert performance, prospective incident scoring, and analyst time saved remain unverified.

Clustering and ranking choices are made on development data. Final expert ranks stay reserved.

The original reports and scoring code are pinned to Git revision `a96c997d98f24339f5f4adb1762dad0277f2860d`. The run used Python 3.13.14 and the package versions in that revision's `requirements.txt`, plus SciPy 1.18.1 and joblib 1.6.0. The current requirements pin both dependencies.

From a Git checkout containing that revision, use the existing private `inputs.json`, `incident_predictions.parquet` and `ridge_predictions.parquet` in `data/part4/final/scored/`.

```sh
python -m scripts.evaluate_supervised_holdout --replay
```

Replay verifies the saved prediction and original scoring-script hashes, recomputes the metrics and compares both original reports byte for byte. [Aggregate JSON](final_holdout.json) contains the confusion matrices, curve points, support, and run provenance.
