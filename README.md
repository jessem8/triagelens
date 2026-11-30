# TriageLens

TriageLens studies which Microsoft GUIDE incidents a security operations analyst should review first. On 188,378 incidents from 1,144 reserved organisations, **detector lookup scored 0.4324 macro-F1, the original linear SVM scored 0.4261, and the follow-up random forest scored 0.4734**. The forest gained 0.0410 over lookup (paired 95% interval +0.0012 to +0.0803). It used the same cohort after the SVM result had been published. Both models missed the original 0.60 stretch target. [Original evaluation](reports/04_supervised/final_holdout.md) | [Follow-up evaluation](reports/04b_supervised/README.md)

**Every incident goes to an analyst.** At the preset diagnostic cutoff, 59 of 1,256 proposed closures were confirmed attacks (4.70%, above the 1% limit). The models describe the released incident snapshots. First-alert performance and analyst time saved remain unverified.

## Course notebooks and results

Advanced Machine Learning (4CC2), following CRISP-DM. Most graded incidents in GUIDE are benign positives (49.0%) or false positives (30.4%). The other 20.6% are confirmed attacks. [Project brief](triagelens.md) | [Private Colab setup and notebook modes](notebooks/README.md) | [Local reruns](#setup-and-rerun)

| Part | Open the work | Evidence |
|---|---|---|
| 1. Problem and data | [Business brief](docs/01_business_understanding.md) | [Error costs, objectives and figures](docs/README.md) |
| 2. Data understanding | [EDA notebook](notebooks/02_data_understanding.ipynb) | Saved tables, figures and historical reference scores |
| 3. Preparation | [Full release build](notebooks/03_preparation.ipynb) and [development diagnostics](notebooks/03_development_diagnostics.ipynb) | [Schema and split rules](docs/data_contract.md), [reference counts and fingerprints](docs/preparation_audit.json) |
| 4. Supervised models | [Classifier and Ridge notebook](notebooks/04_supervised.ipynb) | [Development report](reports/04_supervised/README.md), [original SVM](reports/04_supervised/final_holdout.md), [follow-up forest](reports/04b_supervised/README.md), [queue comparison](reports/04_supervised/queue_check.md) |
| 5. Unsupervised models | [K-Means, Ward clustering and DBSCAN notebook](notebooks/05_unsupervised.ipynb) | [Cluster profiles, figures and novelty results](reports/05_unsupervised/README.md) |

Part 6 covers the recommender and expert-ranked queues. Parts 7 and 8 cover the demo, final report and defence. Their deliverables are listed in the [project brief](triagelens.md#7-the-8-parts).

## Setup and rerun

Use Python 3.13. From the repository root:

```sh
python -m venv .venv
# Windows: .venv\Scripts\activate      Linux or macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
```

| Part | Command | What you get |
|---|---|---|
| 1 | `python scripts/download_guide.py` | The three CSV files in `data/raw/`, with a row-count check. |
| 1 | `python scripts/generate_part1_figures.py` | The four Part 1 SVG figures in `docs/figures/`. |
| 1 | `node docs/build.js` (optional, needs Node.js) | The HTML pages of the brief, rebuilt from `docs/01_business_understanding.md`. |
| 2 | Open the [EDA notebook](notebooks/02_data_understanding.ipynb) | Inspect the saved historical audit. Recomputing the historical reference scores requires separate access to the reserved cohort. |
| 3 | `python scripts/prepare_guide.py` | Read the full release, including raw expert ranks, verify split fingerprints and publish the prepared tables and scoped development exports. For raw files elsewhere, use `--raw-dir PATH`. |
| 4 | Open the [supervised notebook](notebooks/04_supervised.ipynb) | Inspect committed aggregate development results and figures. Set `TRIAGELENS_PART4_FROM_RUN=1` to export from an existing local development run. The [development report](reports/04_supervised/README.md) documents the original training commands. |
| 4 | `python -m scripts.evaluate_supervised_holdout --replay` | Verify the published SVM reports from existing private predictions. Requires a Git clone with the historical commit and the saved score files listed in the [replay instructions](reports/04_supervised/final_holdout.md). |
| 4b | `python -m scripts.part4b_holdout readme` | Rebuild the follow-up results section from committed aggregate JSON. |
| 5 | `python -m scripts.run_unsupervised` | Fit clustering and novelty models on development inputs, compare rankings and save the report and local novelty bundle. |

For Colab, start with the [notebook guide](notebooks/README.md). Full preparation needs all three raw files. Readers with scoped exports can run development workflows without giving the fitting runtime access to reserved records.

## The data

| Item | Value |
|---|---|
| Source | [Microsoft GUIDE, version 2, on Kaggle](https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction) |
| Licence | CDLA-Permissive-2.0, as stated on the Kaggle page |
| Files | `GUIDE_Train.csv` (9,516,837 rows), `GUIDE_Test.csv` (4,147,992 rows), `GUIDE_Test_Queue_Rankings.csv` (9,980 rows) |
| Size | One zip of about 538 MB, about 3.5 GB unzipped |
| Content | Real security telemetry, anonymised by Microsoft. One row is one piece of evidence. Analysts graded the incidents. |

Download it with:

```sh
python scripts/download_guide.py
```

The script uses Kaggle's public download. It validates the archive before extraction, replaces an incomplete cached archive on retry, and checks the row counts in `data/raw/`. The data is never committed to this repository.

## Current results

The original SVM's paired difference from lookup was -0.0063 macro-F1 (95% interval -0.0173 to +0.0034). It beat lookup in one of five development folds. The follow-up forest beat lookup in four folds before its recipe was frozen. On the reused cohort, its recall for confirmed attacks was 50.09%, compared with 19.72% for lookup and 21.98% for the original grade SVM.

Queue ranking has two distinct outcomes. Across 388 development queues, the attack SVM found more confirmed attacks in ten reviews than detector rarity (28.40% versus 21.83% of reviewed incidents), while rarity agreed more often with the expert top ten (30.64% versus 14.25%). At the same review budget, DBSCAN novelty surfaced 987 attacks versus 847 for rarity. The novelty comparison measured attack yield only. [Queue comparison](reports/04_supervised/queue_check.md) | [Novelty results](reports/05_unsupervised/README.md)

| Result | Value | Source |
|---|---|---|
| Evidence rows | 13,664,829 | Parts 2 and 3 |
| Incidents, graded incidents | 1,033,998 and 1,010,328 | Parts 2 and 3 |
| Grade balance | 49.0% benign positive, 30.4% false positive, 20.6% true positive | Part 2 |
| Exact duplicate rows, and rows differing only in excluded columns | 22,663 and 479,614 | Parts 2 and 3 |
| Detector lookup, macro-F1 on the official split | 0.6769 | Part 2, section 9 |
| Detector lookup, macro-F1 on the organisation holdout | 0.4324 | Part 2, section 9 |
| Holdout incidents whose detector was never seen in development | 54,656 of 188,378 | Part 2, section 9 |
| Detector rarity, predicted top-10 agreement with expert top-10 on 111 cold queues | 0.3189 (picking at random: 0.0688) | Part 2, section 9 |
| Logistic regression probe, mean macro-F1 over the 5 development folds | 0.5037 with the detector feature (0.4656 to 0.6152 per fold), 0.4098 without it | Part 3 diagnostics |
| Same probe, all out-of-fold predictions pooled | 0.5295 (95% interval 0.4450 to 0.5982 when resampling organisations) | Part 3 diagnostics |
| Principal components needed for 90% of the variance | 10 of 89 prepared columns, on a training sample | Part 3 diagnostics |
| Mean-rate baseline for the Ridge target, development fold 0 | MAE 0.3739, RMSE 0.4168, R2 -0.0003 | Part 3 diagnostics |
| Auto-close threshold meeting the 1% rule with the probe | None | Part 3 diagnostics |
| Detector lookup, mean fold macro-F1 on the five development folds | 0.5050 | Part 4 |
| Best core grade model, mean fold / pooled development macro-F1 | 0.5369 / 0.5571, balanced linear SVM | Part 4 |
| Grade model minus detector lookup, per development fold | -0.0009, -0.0018, +0.1769, -0.0085, -0.0061 (better in 1 of 5 folds) | Part 4 |
| **Final holdout, grade SVM pooled macro-F1 on 1,144 unseen organisations** | **0.4261** against 0.4324 for detector lookup; target 0.60 missed. Pooled development was 0.5571. | Part 4 final |
| Follow-up forest, pooled development / reused-cohort macro-F1 | 0.5778 / 0.4734, with 0.4324 for matched holdout lookup | [Part 4b](reports/04b_supervised/README.md) |
| Separately trained attack classifier, mean fold / pooled macro-F1 | 0.5905 / 0.5922, undersampled linear SVM | Part 4 |
| Ridge versus fit-mean baseline, pooled RMSE on 10,548 validation pairs | 0.4283 / 0.4193, R2 -0.0466: a negative result | Part 4 |
| Ridge on the reserved organisations, R2 on 3,068 pairs | 0.0131, close to zero (RMSE 0.4237 against 0.4270 for the fit mean) | Part 4 final |
| Chronological development macro-F1, known organisations (2,701 on both sides), no reference point | 0.6483 on 395,085 post-cutoff incidents; not comparable with the unseen-organisation result | Part 4 |
| Auto-close threshold qualifying in the separate safety pipeline | None; analyst review for every incident | Part 4 |

The original grading stretch target was 0.60 macro-F1 on the organisation holdout. The separate ranking target is expert Precision@10 above 0.38 on the 111 cold queues.

## The splits

```mermaid
flowchart TD
    P["1,010,328 graded incidents, 5,719 organisations"] --> H["Final holdout, 1,144 organisations<br/>188,378 incidents"]
    P --> D["Development, 4,575 organisations<br/>821,950 incidents"]
    D --> G["Tuning, 5 folds by organisation"]
    D --> T["Drift, time split at 10 June 2024, 00:00 UTC"]
```

<details>
<summary>Inspect every split count and boundary</summary>

```text
1,010,328 graded incidents from 5,719 organisations
(official train and test files pooled, 23,670 ungraded incidents dropped)
|
|-- Final holdout: 1,144 organisations (20%), 188,378 incidents
|       never used to fit, tune or pick a threshold
|
`-- Development: 4,575 organisations, 821,950 incidents
        |
        |-- 5 folds by organisation (GroupKFold on OrgId), 915 organisations each
       |      one fold validates, the other four train
        |
        `-- Time split at 10 June 2024, 00:00 UTC
                train     all evidence before the cutoff        424,576 incidents
                test      all evidence on or after the cutoff   395,085 incidents
                left out  evidence on both sides                  2,289 incidents

Official split (reference only): 707,108 train and 303,220 test incidents
```

</details>

| Split | Why it exists |
|---|---|
| Final holdout by organisation | The main test. A new customer has no history, so the model is scored on organisations it never saw. |
| 5 folds by organisation | Tuning. Each fold validates on organisations that the other four folds did not train on, so tuning faces the same difficulty as the final test. |
| Time split | Drift test. Train on the past, test on what came later, to see whether the model ages. |
| Official split | Reference only. 4,021 graded organisations appear on both sides, so its scores mostly describe known organisations. |

The split uses seed 42. The build stops with an error if an organisation sits on both sides of the holdout or of a fold, or if a time-split incident has evidence on the wrong side of the cutoff.

## Leakage decisions

- **Never features:** `ActionGrouped`, `ActionGranular` and `Usage`. Actions record what the analyst did after triage, and `Usage` exists only in the official test file.
- **Audited, then excluded:** `LastVerdict` and `SuspicionLevel`. They shift the grade mix without giving the grade away (Part 2 notebook, section 5.1). When they are written is unverified, so they stay out.
- **Also excluded:** expert ranks, the official train/test membership, `OrgId`, raw timestamps and raw entity identifiers. The original grade SVM excluded ATT&CK annotations. The Part 4b forest uses the technique count and the mean and maximum of training-derived class rates across an incident's techniques. Training incidents receive rates estimated on other organisations. See the [forest feature definition](scripts/part4b_features.py).
- **Duplicates:** rows that differ only in the excluded columns count once, so an analyst's annotation cannot inflate a count.
- **Fitted on training folds only:** medians, scaling and category lists live in an unfitted transformer that goes inside each model pipeline. Detector rates are rebuilt from the training rows of each fold.
- **Organisations:** no organisation is on both sides of the holdout or of a fold. The build checks it on every run.
- **Time:** a time-split training incident has all its evidence before the cutoff. Incidents with evidence on both sides are left out.
- **Holdout:** Part 2 published holdout counts and reference baselines: detector lookup 0.4324, 54,656 incidents with a detector unseen in development, and detector rarity 0.3189 on 111 cold queues. The original SVM results were already known when the forest follow-up was planned. Forest selection used the five development folds. Preparation reads the full release and produces separate development Parquets for fitting.
- **Labels:** incidents without a grade are dropped, never imputed. The build stops if an incident has two different grades.

One limit remains: the features describe each incident as released, with all its evidence. See the known limitations.

## Known limitations

- **Snapshot availability.** Features describe each incident as released. A single alert can have multiple evidence rows. The release gives no time at which all those rows or their annotations became available. First-alert performance is unverified across the dataset.
- **Label timing.** When analysts assigned the grades is unverified, so the time split measures drift across evidence dates, not a live deployment.
- **Timestamps.** The GUIDE authors added noise to timestamps during anonymisation. Recorded dates describe the supplied evidence, and original event dates are unverified. [GUIDE paper, Appendix C](https://arxiv.org/html/2407.09017v4#A3)
- **`impacted_evidence_count`.** When `EvidenceRole` is set is unverified. Part 4 measures matched models with and without the feature.
- **Development performance.** The best core grade mean fold macro-F1 is 0.0631 below 0.60. On unseen or missing dominant detectors, grade-model TP recall is 1.23% and binary-model TP recall is 2.33%. See the [final report](reports/04_supervised/final_holdout.md) for the reserved-organisation results.
- **Closure risk.** No development cutoff qualifies. The prespecified 0.01 diagnostic would have closed 260 incidents, including 26 true positives, on the development risk-check cohort. On the reserved organisations it would have closed 1,256 incidents, including 59 true positives. Every incident stays with the analyst.
- **New detectors.** 29% of holdout incidents come from a detector that never appears in development.
- **Expert ranks.** The ranking paper describes a full sweep of eligible incidents per queue, followed by expert selection of the top 20. Exact equivalence between their eligibility set and the local graded candidate set is unverified. [Ranking paper, section 5.5](https://arxiv.org/html/2607.16963#S5.SS5)
- **Backup dataset.** The KEV and EPSS counts in the project description have no code in this repository and are unverified.

- **Reruns.** Rebuilding gives the same rows and the same counts. The Parquet files are not byte-identical across DuckDB versions.

## Repo map

<details>
<summary>Browse the repository structure</summary>

```text
triagelens.md                 project description, the source of truth
DECISIONS.md                  one line per project-level decision
requirements.txt              pinned packages for every part
docs/
  01_business_understanding.md   Part 1 brief
  index.html, journey.html, poster.html   pages built from the brief
  poster.pdf                      archived Part 1 poster
  figures/                        Part 1 SVG figures
  build.js, build/               the script and sources that build those pages
  data_contract.md               Part 3: columns, splits and rules for Parts 4 to 6
  preparation_audit.json         Part 3: reference counts of our own build
notebooks/
  02_data_understanding.ipynb        Part 2
  03_preparation.ipynb               Part 3: build and checks
  03_development_diagnostics.ipynb   Part 3: first checks on development organisations
  04_supervised.ipynb                Part 4: development experiments and results
  05_unsupervised.ipynb              Part 5: clustering and novelty ranking
reports/
  04_supervised/                 Part 4 report, aggregate metrics, curves and figures
  04b_supervised/                Follow-up forest results and frozen recipe
  05_unsupervised/               Clustering figures and development queue comparison
scripts/
  download_guide.py           Part 1: download and row-count check
  generate_part1_figures.py   Part 1: rebuild the four SVG figures
  prepare_guide.py            Part 3: incident table, splits, split checks
  preprocessing.py            Part 3: feature list, unfitted preprocessing, undersampling
  evaluation_data.py          Part 3: inputs for the ranking and Ridge experiments
  development_diagnostics.py  Part 3: helpers for the diagnostics notebook
  dbscan_novelty.py           Part 3: the rule Part 5 uses for its anomaly check
  train_supervised.py         Part 4: fit and score development models
  supervised_evaluation.py   Part 4: reconcile predictions and evaluate development results
  evaluate_supervised_holdout.py  Part 4: verify the published evaluation from saved scores
  supervised_feature_probe.py Part 4: compare one expanded feature set
  export_supervised_report.py Part 4: write the report and aggregate JSON
data/, splits/                generated locally, never committed
```

</details>

[Back to top](#triagelens)
