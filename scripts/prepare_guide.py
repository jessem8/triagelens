import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import numpy as np
from sklearn.model_selection import GroupKFold, GroupShuffleSplit

ROOT = Path(__file__).resolve().parents[1]
SEED = 42
HOLDOUT_FRACTION = 0.20
N_FOLDS = 5
TIME_CUTOFF = "2024-06-10 00:00:00"
BUCKETS = 32
RAW_FILES = {"train": "GUIDE_Train.csv", "test": "GUIDE_Test.csv"}
GRADES = ("TruePositive", "BenignPositive", "FalsePositive")
OUTPUTS = {
    "incidents": Path("data/processed/incidents.parquet"),
    "org_detector": Path("data/processed/org_detector.parquet"),
    "org": Path("splits/org.parquet"),
    "time": Path("splits/time.parquet"),
    "official": Path("splits/official.parquet"),
    "audit": Path("data/processed/preparation_audit.json"),
}

RAW_SOURCE = """
SELECT *, '{source}' AS official_partition
FROM read_csv(${source}, all_varchar=true, header=true, delim=',', quote='"', escape='"',
              sample_size=2048)
"""
PROJECTION = """
SELECT Id::BIGINT AS EvidenceId, OrgId::BIGINT AS OrgId, IncidentId::BIGINT AS IncidentId,
       AlertId::BIGINT AS AlertId, DetectorId::INTEGER AS DetectorId,
       CAST(Timestamp AS TIMESTAMPTZ) AT TIME ZONE 'UTC' AS event_at,
       nullif(trim(Category), '') AS category,
       nullif(trim(EntityType), '') AS entity_type,
       nullif(trim(EvidenceRole), '') AS evidence_role,
       nullif(trim(MitreTechniques), '') AS techniques,
       nullif(trim(IncidentGrade), '') AS grade, official_partition
FROM observed_evidence
"""

INCIDENT_AGGREGATE = """
WITH summary AS (
    SELECT OrgId, IncidentId, min(grade) AS IncidentGrade,
           count(DISTINCT grade) AS distinct_grades,
           min(official_partition) AS official_partition,
           count(DISTINCT official_partition) AS distinct_sources,
           min(event_at) AS first_event_at, max(event_at) AS last_event_at,
           count(*)::INTEGER AS evidence_count,
           count(DISTINCT AlertId)::INTEGER AS alert_count,
           count(DISTINCT DetectorId)::INTEGER AS detector_count,
           count(DISTINCT entity_type)::INTEGER AS entity_type_count,
           count(*) FILTER (WHERE evidence_role = 'Impacted')::INTEGER AS impacted_evidence_count,
           count(*) FILTER (WHERE event_at IS NULL)::INTEGER AS missing_timestamp_count,
           coalesce(list(DISTINCT DetectorId ORDER BY DetectorId)
                    FILTER (WHERE DetectorId IS NOT NULL), []) AS detector_ids
    FROM evidence
    GROUP BY OrgId, IncidentId
), detector AS (
    SELECT OrgId, IncidentId, DetectorId
    FROM evidence
    WHERE DetectorId IS NOT NULL
    GROUP BY OrgId, IncidentId, DetectorId
    QUALIFY row_number() OVER (
        PARTITION BY OrgId, IncidentId ORDER BY count(DISTINCT AlertId) DESC, DetectorId
    ) = 1
), category AS (
    SELECT OrgId, IncidentId, category
    FROM evidence
    WHERE category IS NOT NULL
    GROUP BY OrgId, IncidentId, category
    QUALIFY row_number() OVER (
        PARTITION BY OrgId, IncidentId ORDER BY count(DISTINCT AlertId) DESC, category
    ) = 1
), technique_tokens AS (
    SELECT OrgId, IncidentId, trim(unnest(string_split(techniques, ';'))) AS technique
    FROM (
        SELECT DISTINCT OrgId, IncidentId, techniques
        FROM evidence
        WHERE techniques IS NOT NULL
    )
), mitre AS (
    SELECT OrgId, IncidentId, list(DISTINCT technique ORDER BY technique) AS mitre_techniques
    FROM technique_tokens
    WHERE technique <> ''
    GROUP BY OrgId, IncidentId
)
SELECT summary.*,
       CASE WHEN missing_timestamp_count = 0
            THEN date_diff('millisecond', first_event_at, last_event_at) / 1000.0
       END AS duration_seconds,
       coalesce(DetectorId::VARCHAR, '__missing__') AS dominant_detector,
       coalesce(category.category, '__missing__') AS dominant_category,
       coalesce(mitre_techniques, []) AS mitre_techniques
FROM summary
LEFT JOIN detector USING (OrgId, IncidentId)
LEFT JOIN category USING (OrgId, IncidentId)
LEFT JOIN mitre USING (OrgId, IncidentId)
"""
INCIDENT_COLUMNS = """
    OrgId, IncidentId, IncidentGrade, first_event_at, last_event_at, evidence_count,
    alert_count, detector_count, entity_type_count, impacted_evidence_count,
    missing_timestamp_count, duration_seconds, dominant_detector, dominant_category,
    detector_ids, mitre_techniques
"""


def aggregate_incidents(con, raw_dir, scratch):
    sources = " UNION ALL BY NAME ".join(RAW_SOURCE.format(source=source) for source in RAW_FILES)
    params = {source: str(raw_dir / name) for source, name in RAW_FILES.items()}
    buckets = scratch / "evidence"
    con.execute(
        f"""COPY (SELECT *, hash(OrgId::BIGINT, IncidentId::BIGINT) % {BUCKETS} AS bucket FROM ({sources}))
            TO $output (FORMAT PARQUET, PARTITION_BY (bucket))""",
        {**params, "output": str(buckets)},
    )
    raw_by_source = {source: 0 for source in RAW_FILES}
    distinct_by_source = dict.fromkeys(RAW_FILES, 0)
    observed_rows = 0
    missing = dict.fromkeys(
        ("AlertId", "DetectorId", "event_at", "category", "entity_type", "evidence_role", "techniques", "grade"),
        0,
    )
    for index, bucket in enumerate(sorted(buckets.glob("bucket=*"))):
        con.read_parquet(str(bucket / "*.parquet"), hive_partitioning=False).create_view("raw", replace=True)
        for source, count in con.execute("SELECT official_partition, count(*) FROM raw GROUP BY 1").fetchall():
            raw_by_source[source] += count
        con.execute("CREATE OR REPLACE TEMP TABLE distinct_raw AS SELECT DISTINCT * FROM raw")
        for source, count in con.execute("SELECT official_partition, count(*) FROM distinct_raw GROUP BY 1").fetchall():
            distinct_by_source[source] += count
        con.execute("""
            CREATE OR REPLACE TEMP VIEW observed_evidence AS
            SELECT DISTINCT * EXCLUDE (ActionGrouped, ActionGranular, Usage, SuspicionLevel, LastVerdict)
            FROM distinct_raw
        """)
        con.execute(f"CREATE OR REPLACE TEMP TABLE evidence AS {PROJECTION}")
        row_count, missing_key, bad_grade, *null_counts = con.execute(
            f"""SELECT count(*),
                       count(*) FILTER (WHERE OrgId IS NULL OR IncidentId IS NULL OR EvidenceId IS NULL),
                       count(*) FILTER (WHERE grade NOT IN {GRADES}),
                       {", ".join(f"count(*) FILTER (WHERE {column} IS NULL)" for column in missing)}
                FROM evidence"""
        ).fetchone()
        if missing_key or bad_grade:
            raise ValueError(f"Evidence has {missing_key} missing keys and {bad_grade} unrecognised grades.")
        observed_rows += row_count
        for column, count in zip(missing, null_counts, strict=True):
            missing[column] += count
        statement = "CREATE TEMP TABLE incident_summary AS" if index == 0 else "INSERT INTO incident_summary"
        con.execute(f"{statement} {INCIDENT_AGGREGATE}")
    seen, ungraded, conflicting_grades, conflicting_sources, ungraded_evidence = con.execute("""
        SELECT count(*), count(*) FILTER (WHERE distinct_grades = 0),
               count(*) FILTER (WHERE distinct_grades > 1),
               count(*) FILTER (WHERE distinct_sources > 1),
               coalesce(sum(evidence_count) FILTER (WHERE distinct_grades = 0), 0)
        FROM incident_summary
    """).fetchone()
    if conflicting_grades or conflicting_sources:
        raise ValueError(
            f"Found {conflicting_grades} incidents with conflicting grades and "
            f"{conflicting_sources} present in both official sources."
        )
    con.execute("CREATE TEMP VIEW graded AS SELECT * FROM incident_summary WHERE distinct_grades = 1")
    return {
        "raw_evidence_rows": sum(raw_by_source.values()),
        "evidence_rows_by_source": raw_by_source,
        "exact_duplicate_rows_by_source": {
            source: raw_by_source[source] - distinct_by_source[source] for source in RAW_FILES
        },
        "additional_duplicates_without_workflow_fields": sum(distinct_by_source.values()) - observed_rows,
        "retained_evidence_rows": observed_rows,
        "nulls_in_retained_evidence_fields": missing,
        "incident_keys": seen,
        "ungraded_incidents": ungraded,
        "retained_ungraded_evidence_rows": ungraded_evidence,
        "conflicting_grade_keys": conflicting_grades,
        "conflicting_source_keys": conflicting_sources,
    }


def assign_splits(con):
    organisations = np.array(con.execute("SELECT DISTINCT OrgId FROM graded ORDER BY OrgId").fetchall()).ravel()
    development_idx, test_idx = next(
        GroupShuffleSplit(test_size=HOLDOUT_FRACTION, n_splits=1, random_state=SEED).split(
            organisations, groups=organisations
        )
    )
    development = organisations[development_idx]
    test = organisations[test_idx]
    cv = GroupKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED)
    assignments = [(int(org), "test", None) for org in test]
    for fold, (_, validate) in enumerate(cv.split(development, groups=development)):
        assignments.extend((int(org), "development", fold) for org in development[validate])

    con.execute("CREATE TEMP TABLE org (OrgId BIGINT PRIMARY KEY, org_partition VARCHAR, validation_fold SMALLINT)")
    con.executemany("INSERT INTO org VALUES (?, ?, ?)", assignments)
    con.execute("""
        CREATE TEMP VIEW official AS
        SELECT OrgId, IncidentId, official_partition FROM graded
    """)
    con.execute(f"""
        CREATE TEMP VIEW time_split AS
        SELECT OrgId, IncidentId,
               CASE
                   WHEN org_partition = 'test' THEN 'org_holdout'
                   WHEN missing_timestamp_count > 0 THEN 'missing_timestamp'
                   WHEN last_event_at < TIMESTAMP '{TIME_CUTOFF}' THEN 'train'
                   WHEN first_event_at >= TIMESTAMP '{TIME_CUTOFF}' THEN 'test'
                   ELSE 'crosses_cutoff'
               END AS time_partition
        FROM graded JOIN org USING (OrgId)
    """)
    con.execute("""
        CREATE TEMP VIEW detector_pairs AS
        SELECT OrgId, DetectorId, org_partition, validation_fold,
               count(*)::INTEGER AS incident_count,
               count(*) FILTER (WHERE IncidentGrade = 'FalsePositive')::INTEGER AS false_positive_count,
               count(*) FILTER (WHERE IncidentGrade = 'BenignPositive')::INTEGER AS benign_positive_count,
               count(*) FILTER (WHERE IncidentGrade = 'TruePositive')::INTEGER AS true_positive_count,
               false_positive_count::DOUBLE / incident_count AS false_alarm_rate
        FROM graded JOIN org USING (OrgId), unnest(detector_ids) AS detectors(DetectorId)
        GROUP BY OrgId, DetectorId, org_partition, validation_fold
    """)


def collect_split_audit(con):
    org_counts = con.execute("""
        SELECT org_partition, validation_fold, count(DISTINCT OrgId), count(*),
               count(*) FILTER (WHERE IncidentGrade = 'TruePositive'),
               count(*) FILTER (WHERE IncidentGrade = 'BenignPositive'),
               count(*) FILTER (WHERE IncidentGrade = 'FalsePositive')
        FROM graded JOIN org USING (OrgId)
        GROUP BY ALL ORDER BY org_partition, validation_fold
    """).fetchall()
    time_counts = con.execute("""
        SELECT time_partition, count(DISTINCT OrgId), count(*), min(first_event_at), max(last_event_at)
        FROM time_split JOIN graded USING (OrgId, IncidentId)
        GROUP BY time_partition ORDER BY time_partition
    """).fetchall()
    official_counts = con.execute("""
        SELECT official_partition, org_partition, count(DISTINCT OrgId), count(*)
        FROM graded JOIN org USING (OrgId)
        GROUP BY ALL ORDER BY official_partition, org_partition
    """).fetchall()
    official_overlap = con.execute("""
        SELECT count(*) FROM (
            SELECT OrgId FROM official GROUP BY OrgId HAVING count(DISTINCT official_partition) = 2
        )
    """).fetchone()[0]
    pair_counts = con.execute("""
        SELECT org_partition, count(*), count(*) FILTER (WHERE incident_count >= 5),
               sum(incident_count)::BIGINT
        FROM detector_pairs GROUP BY 1 ORDER BY 1
    """).fetchall()
    return {
        "seed": SEED,
        "org_holdout_fraction": HOLDOUT_FRACTION,
        "time_cutoff_utc": TIME_CUTOFF,
        "org_splits": org_counts,
        "time_splits": time_counts,
        "official_splits": official_counts,
        "official_org_overlap": official_overlap,
        "detector_pairs": pair_counts,
    }


def build(raw_dir, output_root=ROOT):
    raw_dir = Path(raw_dir).resolve()
    output_root = Path(output_root).resolve()
    for name in RAW_FILES.values():
        if not (raw_dir / name).is_file():
            raise FileNotFoundError(raw_dir / name)
    for relative_path in OUTPUTS.values():
        (output_root / relative_path).parent.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(prefix="guide-prep-", dir=output_root / "data") as work:
        scratch = Path(work)
        config = {
            "threads": 2,
            "memory_limit": "700MB",
            "max_temp_directory_size": "4GB",
            "partitioned_write_max_open_files": 12,
            "temp_directory": str(scratch / "spill"),
            "preserve_insertion_order": False,
            "TimeZone": "UTC",
        }
        with duckdb.connect(str(scratch / "work.duckdb"), config=config) as con:
            audit = aggregate_incidents(con, raw_dir, scratch)
            assign_splits(con)
            audit.update(collect_split_audit(con))
            queries = {
                "incidents": f"SELECT {INCIDENT_COLUMNS} FROM graded ORDER BY OrgId, IncidentId",
                "org_detector": "SELECT * FROM detector_pairs ORDER BY OrgId, DetectorId",
                "org": "SELECT * FROM org ORDER BY OrgId",
                "time": "SELECT * FROM time_split ORDER BY OrgId, IncidentId",
                "official": "SELECT * FROM official ORDER BY OrgId, IncidentId",
            }
            for name, query in queries.items():
                con.execute(f"COPY ({query}) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(scratch / OUTPUTS[name].name)])
        (scratch / OUTPUTS["audit"].name).write_text(
            json.dumps(audit, default=str, indent=2) + "\n", encoding="utf-8"
        )
        for path in OUTPUTS.values():
            (scratch / path.name).replace(output_root / path)
    return audit


def main():
    parser = argparse.ArgumentParser(description="Build incident-level GUIDE data and split manifests.")
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data/raw")
    args = parser.parse_args()
    audit = build(args.raw_dir)
    print(f"Loaded {audit['raw_evidence_rows']:,} evidence rows.")
    print(f"Wrote {audit['incident_keys'] - audit['ungraded_incidents']:,} graded incidents.")
    print(f"Audit: {ROOT / OUTPUTS['audit']}")


if __name__ == "__main__":
    main()
