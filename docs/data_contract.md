# Part 3 data contract

Run from the repository root with Python 3.13.

```sh
python -m pip install -r requirements.txt
python scripts/download_guide.py
python scripts/prepare_guide.py
```

For an existing GUIDE download, pass `--raw-dir PATH` to the preparation script. The notebook uses `GUIDE_RAW_DIR` or defaults to `data/raw`. Run it from the repository root or `notebooks/` using the same Python environment. The build reads both incident CSVs in full, limits DuckDB to two threads and uses temporary Parquet partitions under `data/`. It deletes its working files after the run. Git ignores the generated tables and split manifests.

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
| `mitre_techniques` | VARCHAR[] | Sorted distinct ATT&CK technique IDs for display. An empty list means there is no annotation. |

Predictors come from evidence counts, detection and entity breadth, impact, duration and the two dominant categories. The missing token for a dominant value is `__missing__`. The feature allowlist excludes keys, identifiers used only for aggregation, absolute times, ATT&CK annotations and the grade. Post-analysis action fields, `Usage`, `QueueRank`, verdict fields and raw entity identifiers are outside the feature projection. The model scores the incident at the end of the supplied evidence snapshot. Prediction at the first alert would require building features from evidence available at that earlier time.

## Split manifests

| File | Key | Columns and values |
| --- | --- | --- |
| `splits/org.parquet` | `OrgId` BIGINT | `org_partition` VARCHAR is `development` or `test`. `validation_fold` SMALLINT is 0 to 4 for development organisations and null for the final holdout. |
| `splits/time.parquet` | `(OrgId, IncidentId)` BIGINT | `time_partition` VARCHAR is `train`, `test`, `crosses_cutoff`, `missing_timestamp` or `org_holdout`. |
| `splits/official.parquet` | `(OrgId, IncidentId)` BIGINT | `official_partition` VARCHAR is the original `train` or `test` file. |

The build pools the official sources before the primary split and sorts the graded organisation IDs. GroupShuffleSplit selects 20% of organisations, rounded up, with seed 42. GroupKFold with the same seed and shuffling assigns every development organisation to one validation fold. In fold `k`, train on development organisations with `validation_fold != k` and validate on development organisations with `validation_fold == k`.

The drift experiment uses development organisations and a cutoff of 00:00 UTC on 10 June 2024. Train on incidents whose last evidence is strictly before the cutoff. Test on incidents whose first evidence is on or after it. Exclude incident snapshots that cross the cutoff or contain missing times. The release has evidence timestamps. When analysts assigned the training grades is unverified, so the experiment measures drift across evidence dates. The two drift partitions can share organisations.

The official manifest reproduces the release split for comparison. Keep any official-split training run independent of development, tuning and final evaluation under the organisation split. For Part 6's final queue, score all graded official-test incidents in the held-out organisation and join expert ranks on both key fields for evaluation. Keep `QueueRank` and the grades of scored incidents out of fitting and tuning.

## Organisation and detector pairs

`data/processed/org_detector.parquet` is keyed by `(OrgId BIGINT, DetectorId INTEGER)`. Each incident contributes once to every distinct detector in its `detector_ids` list.

| Column | Type | Meaning |
| --- | --- | --- |
| `OrgId`, `DetectorId` | BIGINT, INTEGER | Organisation and detector keys. |
| `org_partition`, `validation_fold` | VARCHAR, SMALLINT | Copied from the organisation manifest. |
| `incident_count` | INTEGER | Graded incidents for the pair. |
| `false_positive_count`, `benign_positive_count`, `true_positive_count` | INTEGER | Counts by grade. |
| `false_alarm_rate` | DOUBLE | `false_positive_count / incident_count`, the Ridge target and a possible collaborative filtering signal. |

For Ridge under the group split, use the same organisation fold filters as the incident model and keep the pair rate and grade counts out of predictors. Use `incident_count >= 5` when the experiment requires five observations. For collaborative filtering, build the matrix from the allowed training interactions only. Holdout rates and expert-ranked evaluation rows contain outcomes. When the evaluation excludes particular incidents or dates within an organisation, filter incident rows first, then unnest `detector_ids` and recompute the pair counts and rates.

## Unfitted preprocessing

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

The factory returns an unfitted `ColumnTransformer`. Its numeric branch imputes with training medians, applies `log1p`, then standardises with training means and variances. The detector encoder learns up to 64 buckets including its pooled rare category. Unknown detectors use the rare bucket when it exists. One-hot category encoding ignores unseen values. Keep the transformer inside the estimator pipeline passed to cross-validation. Part 5 can add a fold-fitted dimensionality reduction step after preprocessing.

## Build audit

`data/processed/preparation_audit.json` records raw and graded counts, missing fields, duplicate evidence, split sizes, grade distributions and detector-pair support. The notebook rebuilds the files, reads the audit, and checks uniqueness, partition coverage, organisation isolation, evidence timestamps, excluded columns and pair counts against the outputs.
