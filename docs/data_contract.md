# Part 3 data contract

[Repository](../README.md) | [Project description](../triagelens.md) | [Documentation](README.md)

| Find... | Go to |
|---|---|
| Build commands and checks | [Start below](#part-3-data-contract), [Build audit](#build-audit) |
| Columns, feature timing and labels | [Incident table](#incident-table), [When each feature is known](#when-each-feature-is-known), [Labels](#labels) |
| Allowed training and evaluation rows | [Split manifests](#split-manifests), [Downstream evaluation](#downstream-evaluation) |
| Ridge targets and ranking inputs | [Organisation and detector pairs](#organisation-and-detector-pairs), [Ridge baseline](#ridge-predictors-and-baseline), [Part 6 ranking inputs](#part-6-ranking-inputs) |
| Model pipeline | [Unfitted preprocessing](#unfitted-preprocessing) |

> The preparation table describes the full evidence snapshot supplied by GUIDE. First-alert performance and analyst grade availability at a historical cutoff are unverified.

Run from the repository root with Python 3.13.

```sh
python -m pip install -r requirements.txt
python scripts/download_guide.py
python scripts/prepare_guide.py
```

For an existing GUIDE download, pass `--raw-dir PATH` to the preparation script. The notebook uses `GUIDE_RAW_DIR` or defaults to `data/raw`. Run it from the repository root or `notebooks/` using the same Python environment. The build reads both incident CSVs in full, limits DuckDB to two threads and uses temporary Parquet partitions under `data/`. It takes several minutes on a laptop and deletes its working files after the run. Git ignores the generated tables and split manifests.

The build checks itself in two ways:

- **Split check.** `check_splits()` runs before any file is written. It stops the build if an organisation sits on both sides of the holdout or of a fold, if a time-split incident has evidence on the wrong side of the cutoff, or if a workflow column reaches the incident table.
- **Reference check.** The CLI builds in fresh ignored staging. It checks the counts and SHA-256 fingerprints of the split assignments ordered by key before it accepts the outputs. The reference fingerprints come from the prior audited manifests and are independent of Parquet encoding. A mismatch leaves the previous files in place.

## Incident table

`data/processed/incidents.parquet` has one row per graded incident, keyed by `(OrgId, IncidentId)`. The build counts exact duplicates within each official file, then deduplicates observations using the original fields with actions, `Usage`, `SuspicionLevel` and `LastVerdict` removed. Original entity fields distinguish evidence rows before aggregation. The build rejects incompatible grades and incidents assigned to both official source files. Time fields are timezone-naive Parquet timestamps whose values represent UTC.

| Column | DuckDB type | Use |
| --- | --- | --- |
| `OrgId` | BIGINT | Organisation key for isolation, joins and pair membership. |
| `IncidentId` | BIGINT | Incident key within the organisation. |
| `IncidentGrade` | VARCHAR | Target with `TruePositive`, `BenignPositive` and `FalsePositive`. |
| `first_event_at`, `last_event_at` | TIMESTAMP | Earliest and latest evidence timestamps. They determine chronological eligibility. |
| `evidence_count` | INTEGER | Retained evidence rows, a measure of incident scope. |
| `alert_count` | INTEGER | Distinct non-null alert IDs, a measure of distinct alerts in the incident. |
| `detector_count` | INTEGER | Distinct non-null detectors, a measure of detection breadth. |
| `entity_type_count` | INTEGER | Distinct non-null entity types, a measure of evidence diversity. |
| `impacted_evidence_count` | INTEGER | Evidence rows with the `Impacted` role, a measure of reported impact. |
| `missing_timestamp_count` | INTEGER | Retained evidence with unknown time, used to exclude incomplete timelines from the time split. |
| `duration_seconds` | DOUBLE | Seconds between the first and last evidence. Null when any evidence timestamp is missing. |
| `dominant_detector` | VARCHAR | Detector with the most distinct alerts. Ties use the lowest numeric detector ID. |
| `dominant_category` | VARCHAR | Category with the most distinct alerts. Ties use alphabetical order. |
| `detector_ids` | INTEGER[] | Sorted distinct detector IDs, used for pair construction and downstream ranking. |
| `mitre_techniques` | VARCHAR[] | Sorted distinct ATT&CK technique IDs for display and for the Part 4b forest's count and training-derived rate features. An empty list means there is no annotation. |

Predictors come from evidence counts, detection and entity breadth, impact, duration and the two dominant categories. The missing token for a dominant value is `__missing__`. The original Part 4 grade SVM's feature allowlist excludes keys, identifiers used only for aggregation, absolute times, ATT&CK annotations and the grade. Post-analysis action fields, `Usage`, `QueueRank`, verdict fields and raw entity identifiers are outside the feature projection.

### When each feature is known

| Feature | Built from | Known when |
| --- | --- | --- |
| `dominant_detector`, `dominant_category` | `DetectorId` and `Category` of the alerts | The source fields describe individual alerts. The dominant value depends on the alerts present in the snapshot. |
| `evidence_count`, `alert_count`, `detector_count`, `entity_type_count` | Rows, alerts, detectors and entity types in the incident | They grow while alerts join the incident. The table holds the final value. |
| `duration_seconds` | First and last evidence timestamp | After the recorded evidence needed to calculate the span is available. |
| `impacted_evidence_count` | `EvidenceRole = 'Impacted'` | Unverified. The release does not say when the role is set. |

The preparation table describes the full evidence snapshot supplied by GUIDE. A single alert can have multiple evidence rows. The release records evidence timestamps and leaves snapshot assembly and annotation availability unverified for all incidents, including the 87.95% with one alert. A first-alert or live model must rebuild its features from the evidence available at the decision time. Removing `impacted_evidence_count` tests sensitivity to that field while retaining the full-snapshot limitation. Analyst grade availability at a historical cutoff is unverified. `AlertTitle` is an anonymised numeric code. Treat it as a categorical identifier if used in an experiment.

Never used as features: `ActionGrouped`, `ActionGranular`, `Usage`, `LastVerdict`, `SuspicionLevel`, expert `QueueRank`, the official train/test membership, `OrgId`, raw timestamps and raw entity identifiers. `LastVerdict` and `SuspicionLevel` shift the grade mix without giving it away (Part 2 notebook, section 5.1), but when they are written is unverified, so they stay out.

### Labels

- An incident keeps the single grade found on its evidence rows.
- The 23,670 incidents with no grade on any row are dropped. The target is never imputed.
- No incident in the release has two different grades, none sits in both official files, and none is graded on only some of its rows. The build stops if the first two ever happen and counts the third in the audit as `partially_graded_keys`.
- The audit gives the grade counts of every organisation fold, of the holdout, of each side of the time split and of the official split.

## Split manifests

| File | Key | Columns and values |
| --- | --- | --- |
| `splits/org.parquet` | `OrgId` BIGINT | `org_partition` VARCHAR is `development` or `test`. `validation_fold` SMALLINT is 0 to 4 for development organisations and null for the final holdout. |
| `splits/time.parquet` | `(OrgId, IncidentId)` BIGINT | `time_partition` VARCHAR is `train`, `test`, `crosses_cutoff`, `missing_timestamp` or `org_holdout`. |
| `splits/official.parquet` | `(OrgId, IncidentId)` BIGINT | `official_partition` VARCHAR is the original `train` or `test` file. |

The build pools the official sources before the primary split and sorts the graded organisation IDs. GroupShuffleSplit selects 20% of organisations, rounded up, with seed 42. GroupKFold with the same seed and shuffling assigns every development organisation to one validation fold. In fold `k`, train on development organisations with `validation_fold != k` and validate on development organisations with `validation_fold == k`.

Development modelling reads `data/development/incidents.parquet`. It contains 821,950 graded incidents from the five development folds, with the incident schema plus `validation_fold`, `time_partition` and `official_partition`. These three columns select cohorts and stay outside the model. `data/development/expert_ranks.parquet` is a separate file for development ranking evaluation. The full tables and rank CSV stay on the preparation and final-evaluation side of the boundary.

### Part 4 development feature probe

`python -m scripts.supervised_feature_probe` builds an additional development table when the core classifier comparison remains below 0.60 mean fold macro-F1. `data/development/feature_probe.parquet` has the same ordered incident keys and adds entity-type evidence counts, the distinct snapshot categories and the dominant numeric AlertTitle code. Ties for the dominant title use the lowest numeric code after counting distinct alerts. The script filters raw rows to the audited development keys before aggregation and uses the preparation deduplication rule. It verifies every incident's retained evidence count against the base table.

`data/development/feature_probe.json` records the input and output hashes, raw source hashes and the reconciliation counts. The base preparation audit and split assignments stay fixed. The experiment fits a category vocabulary and capped title encoding inside each fold, using log-transformed entity-type counts. The fitted expansion describes a released snapshot. Its availability at the first alert is unverified.

The probe compares one combined expansion with the selected core logistic or linear SVM recipe on identical training samples and validation keys. The development evidence rule requires a mean fold macro-F1 gain of at least 0.01 and a positive lower bound on the paired whole-organisation pooled gain interval. The experiment report records whether it met that rule.

The drift experiment uses development organisations and a cutoff of 00:00 UTC on 10 June 2024. Train on incidents whose last evidence is strictly before the cutoff. Test on incidents whose first evidence is on or after it. Exclude incident snapshots that cross the cutoff or contain missing times. The release has evidence timestamps. When analysts assigned the training grades is unverified, so the experiment measures drift across evidence dates. The two drift partitions can share organisations.

The official manifest reproduces the release split for comparison. Keep any official-split training run independent of development, tuning and final evaluation under the organisation split. Part 6 uses the candidate selection below for the ranking benchmark.

## Organisation and detector pairs

`data/processed/org_detector.parquet` is keyed by `(OrgId BIGINT, DetectorId INTEGER)`. Each incident contributes once to every distinct detector in its `detector_ids` list. The file covers every organisation, including the final holdout, and its rates are built from grades. For development, rebuild pairs from the scoped incident file. Validation pair rates are evaluation targets only. Fit rates supply the Ridge targets or a training signal for a ranker. Pair rates never enter the Ridge predictors.

| Column | Type | Meaning |
| --- | --- | --- |
| `OrgId`, `DetectorId` | BIGINT, INTEGER | Organisation and detector keys. |
| `org_partition`, `validation_fold` | VARCHAR, SMALLINT | Copied from the organisation manifest. |
| `incident_count` | INTEGER | Graded incidents for the pair. |
| `false_positive_count`, `benign_positive_count`, `true_positive_count` | INTEGER | Counts by grade. |
| `false_alarm_rate` | DOUBLE | `false_positive_count / incident_count`, the Ridge target and a possible collaborative filtering signal. |

### Ridge predictors and baseline

Part 4 uses the same organisation fold filters as the incident model. Filter the incident rows for each fit and evaluation cohort before calling `pair_evidence(incidents)` from `scripts/evaluation_data.py`. Its Ridge predictor allowlist is `mean_evidence_count`, `mean_alert_count`, `mean_detector_count`, `mean_entity_type_count` and `mean_duration_seconds`. The function averages the evidence fields within each pair. These predictors describe a fixed snapshot of the incident evidence available for the pair. The retrospective experiment estimates the same snapshot's false-positive share using grades acquired for evaluation. Predicting a future period requires an earlier evidence window and a later target window with verified availability.

Keep organisation and detector IDs as keys. Keep `incident_count` for support and the grade counts for target construction and audit. Filter to pairs with at least five graded incidents for the supported-pair comparison. Compare Ridge to a constant equal to the mean false-alarm rate over eligible fit pairs. Report pair-level MAE, RMSE and R2 on the same evaluation pairs for both methods. Fit any imputation, transforms and scaling on fit pairs only.

### Part 6 ranking inputs

<details>
<summary>Expand the Part 6 ranking input example</summary>

```python
import duckdb
from scripts.evaluation_data import pair_evidence, ranking_data

con = duckdb.connect()
ranking = ranking_data(con)
training_pairs = pair_evidence(ranking.fit_incidents)
warm_candidates = ranking.candidates.filter("evaluation_split = 'warm'")
# Join ranking.evaluation to scored candidates on (OrgId, IncidentId) for metrics.
```

</details>

- Cold queues contain all graded official-test incidents of final-holdout organisations in the expert ranking file. The planned final evaluation can request them explicitly with `ranking_data(con, raw_dir=..., include_final=True)` after freezing model and ranking choices. These organisations contribute no fit rows, so a personalised collaborative ranking requires a declared cold-start fallback.
- Warm queues contain all graded official-test incidents of ranked development organisations with graded official-train history. The separate `development_no_history` cohort has no organisation history in the ranking fit set. Report it separately from warm evaluation. This split uses release provenance. For prospective ranking, restrict interaction evidence and label availability to before the queue's decision time.
- The common fit set contains graded development incidents after removing the full candidate queues by composite key. Train any content-based classifier, detector baseline, factor model or hybrid features used for ranking on this fit set, and tune using splits within it. The candidate relation omits grades and ranks. The evaluation relation supplies them for metrics. Unranked candidates remain in the queue with a null rank.
- Recompute rates after applying fit filters. An observed rate of zero represents a pair with observations and no false positives. An absent pair is missing. Preserve an observation mask when representing sparse interactions and report coverage, the support filter and any fallback.

## Unfitted preprocessing

<details>
<summary>Expand the scikit-learn pipeline example</summary>

```python
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from scripts.preprocessing import FEATURE_COLUMNS, make_preprocessor

model = Pipeline([
    ("preprocess", make_preprocessor()),
    ("classifier", LogisticRegression()),
])
model.fit(train[FEATURE_COLUMNS], train["IncidentGrade"])
predictions = model.predict(validation[FEATURE_COLUMNS])
```

</details>

The factory returns an unfitted `ColumnTransformer`. Its numeric branch imputes with training medians, applies `log1p`, then standardises with training means and variances. The detector encoder learns up to 64 buckets including its pooled rare category. Unknown detectors use the rare bucket when it exists. One-hot category encoding ignores unseen values. Keep the transformer inside the estimator pipeline passed to cross-validation.

For the impact ablation, use `feature_columns(include_impacted=False)` to select inputs and `make_preprocessor(include_impacted=False)` to build the matching transformer.

**Class imbalance.** Use `class_weight="balanced"` on the model, or `undersample(training_rows)` from `scripts/preprocessing.py`, which cuts every grade down to the size of the rarest one. Apply either to training rows only. Validation and holdout rows keep their real grade mix.

**PCA.** Add PCA after the preprocessor and fit it on training rows only. The diagnostics notebook shows the variance kept by each component on a training sample and the number of components that reaches 90%.

## Downstream evaluation

Run [the development diagnostics](../notebooks/03_development_diagnostics.ipynb) after generating the Part 3 tables. The notebook compares the detector cap within development GroupKFold, shows organisational variation, and demonstrates an auto-close check on separate development organisations. Its numerical cutoffs refer to that probe. A closure policy needs its own fixed estimator, calibrator and cutoff checked together. Analyst review is the default when evidence fails to support the risk limit.

For Part 5's DBSCAN anomaly check, fit shared preprocessing and PCA on allowed training rows, then fit Euclidean DBSCAN on the designated benign and false-positive training points. Call `dbscan_novelty(fitted_dbscan, transformed_points)` from `scripts/dbscan_novelty.py` on new rows transformed with those same fitted steps. At distance at most `eps` from a training core point, a row is familiar. At greater distance, or with an empty training core, it is novel. Part 5 owns fit settings, support reporting and the grade-based evaluation of the novelty flag.

## Build audit

`data/processed/preparation_audit.json` records raw and graded counts, missing fields, duplicate evidence, output row counts, split sizes, grade counts per split and detector-pair support. A copy from our own run is kept in Git as `docs/preparation_audit.json`, and every build is compared with it. The notebook rebuilds the files, reads the audit, and checks uniqueness, partition coverage, organisation isolation, evidence timestamps, excluded columns and pair counts against the outputs.

[Back to top](#part-3-data-contract)
