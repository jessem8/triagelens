# Part 4b development diagnostics

These checks use the five published development folds grouped by organisation. They use the analyst's recorded incident grade as the target. The reserved evaluation and the forest recipe remain frozen.

## What improved the forest

| Model | Pooled macro-F1 | Fold 0 | Fold 1 | Fold 2 | Fold 3 | Fold 4 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Detector lookup | 0.5304 | 0.4641 | 0.4718 | 0.4701 | 0.6181 | 0.5007 |
| Original balanced linear SVM | 0.5571 | 0.4632 | 0.4699 | 0.6470 | 0.6096 | 0.4946 |
| Balanced linear SVM with the forest's inputs | 0.5533 | 0.4534 | 0.5020 | 0.6162 | 0.6031 | 0.4906 |
| Forest without ATT&CK counts and rates | 0.5696 | 0.4765 | 0.4979 | 0.6768 | 0.6096 | 0.5408 |
| Frozen forest | **0.5778** | 0.4373 | 0.5243 | 0.7086 | 0.6198 | 0.5418 |

With the same rate-based inputs and preprocessing, the frozen forest gained 0.0245 pooled macro-F1 over the linear SVM. Changing the original SVM's feature recipe to that same rate recipe reduced its pooled macro-F1 by 0.0038. That change includes categorical encoding as well as input features.

Keeping the forest configuration and removing ATT&CK counts and rates reduced the pooled score by 0.0082. The ATT&CK inputs helped in four folds. In fold 0 they reduced macro-F1 by 0.0393. The forest keeps its square-root feature-sampling rule, so the number of features considered at each split also changes when inputs are removed. These comparisons describe the recorded development populations after model selection.

## Where the forest makes mistakes

| Dominant detector in the fit folds | Incidents | Confirmed attacks | Attacks predicted correctly | Attack recall | Attack precision | Macro-F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Seen | 613,708 | 144,996 | 93,830 | 64.71% | 36.71% | 0.5726 |
| Absent | 208,242 | 26,037 | 5,195 | 19.95% | 41.53% | 0.3726 |

On incidents with an unfamiliar dominant detector, the forest assigned an attack grade to just 12,510 of 208,242 incidents. It missed 20,842 confirmed attacks in that group. The higher attack precision on this slice therefore accompanies much lower recall. In the familiar-detector slice it assigned an attack grade to 161,735 incidents with a benign or false-positive grade. Detector familiarity flags a weak part of the grading model. The slices also differ in attack prevalence and incident mix.

| Example | Detector in fit | True grade | Forest grade | Alerts | Evidence rows | Entity types |
| --- | --- | --- | --- | ---: | ---: | ---: |
| Missed attack | Absent | True positive | Benign positive | 1 | 2-5 | 2-5 |
| False attack alert | Seen | Benign positive | True positive | 1 | 2-5 | 2-5 |

Each example is the incident nearest the median log-counts in its error slice, using alert, evidence and entity counts. Counts are reported in bands and identifiers are omitted. These examples illustrate both error directions on similarly sized incidents, even when the analyst can review only a limited number.

## Sensitivity to shuffled features

We refitted the full forest for fold 0 and reproduced its saved predictions exactly. On a fixed sample of 8,000 held-out incidents from that fold, the starting macro-F1 was 0.4247. The columns in each feature group moved together across incidents. The table averages five shuffles for each group.

| Shuffled group | Mean drop in macro-F1 |
| --- | ---: |
| Incident counts and duration | +0.0572 |
| Features from all incident detectors | +0.0347 |
| Dominant-detector features | +0.0011 |
| Category and category rates | -0.0188 |
| ATT&CK counts and rates | -0.0191 |

On this fold, disrupting count and detector-membership information hurt most. Shuffling ATT&CK and category features improved the score. The ATT&CK result agrees in direction with the fold-0 refit without those inputs, while the pooled comparison favours using them. Shuffling can create unusual feature combinations. These values measure sensitivity on this fold and this model.

## Reproduce the diagnostics

Use a Git checkout with the published scoring commit in its history, Python **3.13.14** and the pins in [requirements.txt](../../requirements.txt). Prepare the development incidents and run the Part 4 development evaluation first.

```sh
python -m scripts.part4b_diagnostics
```

The command checks each fold's prediction metadata, byte hash, keys, grades and published macro-F1 before fitting the comparison. To use the original private copies from the Part 4b worktree, pass `--oof ../triagelens-part4b/data/part4b/oof` or copy all five paired `fold_N.json` and `fold_N.parquet` files into `data/part4b/oof/`. If the development hash fails, restore the scoped development export from the same audited GUIDE release and check its SHA-256 against [freeze.json](freeze.json). Keep the metadata paired with each parquet. If the fingerprints disagree or the files are missing, regenerate all folds together into the ignored data directory.

```sh
python -m scripts.part4b_experiment grade --output-dir data/part4b --report-dir data/part4b --threads 2
python -m scripts.part4b_diagnostics
```

[The diagnostic results](diagnostics.json) contain the full fold scores, confusion matrices and provenance. The report prints no organisation, incident, detector or technique identifiers from the development examples.

## Export and verify the forest

```sh
python -m scripts.part4b_bundle export
python -m scripts.part4b_bundle verify
```

The export uses the published hyperparameters, the pinned versions and the checked development data. Every training organisation gets grade-rate features derived from other organisations. For inference, a separate rate table uses all development organisations. The export drops the training organisation IDs from the table object once fitting is done.

The default directory `data/part4b/bundle/` contains `forest.joblib` and `manifest.json`. The manifest records the input columns, class order, file hash and replay check. Git ignores this directory. The verification command loads the trusted bundle and reproduces the digest of 2,048 predictions on a fixed development sample. Those rows only check packaging and reload.

Use `load_bundle` and `predict_grades` from `scripts.part4b_bundle` with prepared incident rows. See [the feature contract](../../docs/data_contract.md) for column definitions. Pass features with the grade and expert rank removed. Load only a bundle you built or obtained from a trusted source. The forest outputs the predicted grade. Every incident remains in analyst review.
