# TriageLens

A queue assistant for a security operations centre (SOC), built on Microsoft's GUIDE dataset. Its supervised models were evaluated on reserved organisations. University project for Advanced Machine Learning (4CC2), following CRISP-DM.

[Project brief](triagelens.md) | [Final Part 4 results](reports/04_supervised/final_holdout.md) | [Documentation](docs/README.md) | [Setup](#setup-and-rerun) | [Results](#current-results) | [Limitations](#known-limitations)

> Parts 1-5 are complete, including the [final supervised evaluation](reports/04_supervised/final_holdout.md) and the [development novelty comparison](reports/05_unsupervised/README.md).

| Read to... | Start here |
|---|---|
| Understand the project | [The problem](#the-problem) -> [The 8 parts](#the-8-parts) -> [Project description](triagelens.md) |
| Reproduce the work | [Setup and rerun](#setup-and-rerun) -> [The data](#the-data) -> [Data contract](docs/data_contract.md) |
| Assess the evidence | [Current results](#current-results) -> [The splits](#the-splits) -> [Leakage decisions](#leakage-decisions) -> [Known limitations](#known-limitations) |

## The problem

A SOC receives more security incidents than its analysts can read, and most of them are false alarms. TriageLens grades each incident (true positive, benign positive or false positive), orders the queue so the incidents worth reading come first, and proposes closing an incident unread only where the risk of closing a real attack is controlled.

The full project description is in [triagelens.md](triagelens.md). It is the source of truth.

```mermaid
flowchart LR
    A["GUIDE evidence"] --> B["Incident snapshot"]
    B --> C["Grade the incident"]
    B --> D["Rank the queue"]
    C --> E["Propose safe auto-closes"]
    D --> F["Analyst review"]
    E --> F
```

## The 8 parts

<details open>
<summary>Parts 1-3 | done</summary>

| # | Part | What it does | Status | Where |
|---|---|---|---|---|
| 1 | Problem and data | States the problem, the objectives, the success criteria and the cost of each error. Provides the download script. | Done | [docs/01_business_understanding.md](docs/01_business_understanding.md), [scripts/download_guide.py](scripts/download_guide.py) |
| 2 | Data understanding | Audits the raw files: grade balance, missing values, duplicates, outliers, concentration, dates, and what relates to the grade. Reproduces two reference scores. | Done | [notebooks/02_data_understanding.ipynb](notebooks/02_data_understanding.ipynb) |
| 3 | Preparation | Builds one row per incident, the three splits and the preprocessing step. Checks the splits for leakage in code. | Done | [scripts/prepare_guide.py](scripts/prepare_guide.py), [notebooks/03_preparation.ipynb](notebooks/03_preparation.ipynb), [docs/data_contract.md](docs/data_contract.md) |

</details>

<details>
<summary>Parts 4-8</summary>

| # | Part | What it does | Status | Where |
|---|---|---|---|---|
| 4 | Supervised models | KNN, linear SVM, RBF SVM, logistic regression and Ridge, with confusion matrices, ROC curves and a separate closure-risk pipeline. | Done | [Notebook](notebooks/04_supervised.ipynb), [development](reports/04_supervised/README.md), [final](reports/04_supervised/final_holdout.md) |
| 5 | Unsupervised models | K-Means, Ward CAH and DBSCAN, with cluster profiles and a matched ten-review novelty comparison. | Done | [Notebook](notebooks/05_unsupervised.ipynb), [results](reports/05_unsupervised/README.md) |
| 6 | Deeper component | Three recommenders that order the queue (content-based, collaborative, hybrid), scored against expert ranks. | Not started | |
| 7 | Deployment and demo | A Streamlit app, a model card, a monitoring plan and a user guide. | Not started | |
| 8 | Report and defence | The CRISP-DM report and the slides. | Not started | |

</details>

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
| 2 | Read [the saved audit](notebooks/02_data_understanding.ipynb) | Historical counts and reference scores. Replay requires explicit opt-in because it opens the holdout. |
| 3 | `python scripts/prepare_guide.py` | The incident and pair tables, three split manifests and separate development Parquets. The script checks counts and ordered split fingerprints against [the reference audit](docs/preparation_audit.json) before replacing any files. |
| 3 | `jupyter execute --timeout=3600 --inplace notebooks/03_preparation.ipynb` | The same build, followed by the checks on the saved files. |
| 3 | `jupyter execute --timeout=7200 --inplace notebooks/03_development_diagnostics.ipynb` | First checks on development organisations. Run it after the preparation. |
| 4 | `python -m scripts.train_supervised all` | Smoke, separate safety pipeline, 17 configurations on five folds for both targets, and Ridge. Matching completed benchmark shards are reused. |
| 4 | `python -m scripts.supervised_evaluation` | Reconciled metrics, chronological experiment, explanations and local reload-checked grading bundles. |
| 4 | `python -m scripts.supervised_feature_probe` | One matched development comparison with extra snapshot features when the core comparison stays below 0.60. |
| 4 | `jupyter execute --timeout=7200 --inplace notebooks/04_supervised.ipynb` | Reads the evaluated development run and writes the report, aggregate metrics and figures. |
| 4 | `python -m scripts.evaluate_supervised_holdout --preflight` | Verifies and freezes the inputs using development labels only. Use `--evaluate` for the reserved organisation run. See the [final report](reports/04_supervised/final_holdout.md) for exact runtime versions. |
| 5 | `python -m scripts.run_unsupervised` | Fits the development clustering and novelty models, compares rankings at ten reviews per queue and saves the aggregate report and local novelty bundle. The [notebook](notebooks/05_unsupervised.ipynb) includes the Colab setup. |

If the raw files are somewhere else, pass `--raw-dir PATH` to the script and set the `GUIDE_RAW_DIR` environment variable for the Part 3 notebooks.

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

The script needs no Kaggle account. It saves the files to `data/raw/`, skips files that are already there, counts the rows and prints PASS or FAIL. The data is never committed to this repository.

## Current results

**Headline.** On 188,378 incidents from 1,144 organisations never used in development, the grade SVM scored 0.4261 macro-F1. Detector lookup scored 0.4324 on the same incidents. The model does not beat the lookup: the paired difference is -0.0063 (95% interval -0.0173 to +0.0034, resampling organisations). The 0.60 target was missed. In development the model beat the lookup in only 1 of 5 folds (per-fold differences -0.0009, -0.0018, +0.1769, -0.0085, -0.0061), so its mean development advantage of +0.0319 comes from fold 2 alone.

The Part 4 models were fitted on development organisations only. The [final report](reports/04_supervised/final_holdout.md) gives the uncertainty interval, attack recall and closure diagnostic. The [supervised notebook](notebooks/04_supervised.ipynb) and [development results](reports/04_supervised/README.md) cover training and model selection.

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
| Separately trained attack classifier, mean fold / pooled macro-F1 | 0.5905 / 0.5922, undersampled linear SVM | Part 4 |
| Ridge versus fit-mean baseline, pooled RMSE on 10,548 validation pairs | 0.4283 / 0.4193, R2 -0.0466: a negative result | Part 4 |
| Ridge on the reserved organisations, R2 on 3,068 pairs | 0.0131, close to zero (RMSE 0.4237 against 0.4270 for the fit mean) | Part 4 final |
| Chronological development macro-F1, known organisations (2,701 on both sides), no reference point | 0.6483 on 395,085 post-cutoff incidents; not comparable with the unseen-organisation result | Part 4 |
| Auto-close threshold qualifying in the separate safety pipeline | None; analyst review for every incident | Part 4 |

Targets from the project description: macro-F1 of at least 0.60 on the organisation holdout, and Precision@10 above 0.38 on the held-out queues.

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
- **Also excluded:** expert ranks, the official train/test membership, `OrgId`, raw timestamps and raw entity identifiers. ATT&CK techniques are kept for display only.
- **Duplicates:** rows that differ only in the excluded columns count once, so an analyst's annotation cannot inflate a count.
- **Fitted on training folds only:** medians, scaling and category lists live in an unfitted transformer that goes inside each model pipeline. Detector rates are rebuilt from the training rows of each fold.
- **Organisations:** no organisation is on both sides of the holdout or of a fold. The build checks it on every run.
- **Time:** a time-split training incident has all its evidence before the cutoff. Incidents with evidence on both sides are left out.
- **Holdout:** Part 2 published holdout counts and reference baselines: detector lookup 0.4324, 54,656 incidents with a detector unseen in development, and detector rarity 0.3189 on 111 cold queues. No model, feature or threshold choice used holdout labels. Development code reads separate Parquets containing only development organisations.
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
reports/
  04_supervised/                 Part 4 report, aggregate metrics, curves and figures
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
  evaluate_supervised_holdout.py  Part 4: preflight and score the reserved organisations
  supervised_feature_probe.py Part 4: compare one expanded feature set
  export_supervised_report.py Part 4: write the report and aggregate JSON
data/, splits/                generated locally, never committed
```

</details>

[Back to top](#triagelens)
