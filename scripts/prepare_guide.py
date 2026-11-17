"""Build the incident table and the split files from the raw GUIDE CSVs.

Usage (from the repository root):

    python scripts/prepare_guide.py

It reads data/raw/GUIDE_Train.csv and GUIDE_Test.csv in full and writes:

    data/processed/incidents.parquet      one row per graded incident
    data/processed/org_detector.parquet   grade counts per organisation and detector
    splits/org.parquet                    20% organisation holdout and 5 folds
    splits/time.parquet                   before or after 10 June 2024
    splits/official.parquet               the release's own train/test file
    data/processed/preparation_audit.json every count behind the tables above

The build stops with an error if a split leaks, and it compares its counts
with docs/preparation_audit.json so a rerun can be checked against ours.
"""

import argparse
import hashlib
import json
import math
import shutil
import sys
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
# Columns written during or after the analyst's work. They never reach the incident table.
WORKFLOW_FIELDS = ("ActionGrouped", "ActionGranular", "Usage", "SuspicionLevel", "LastVerdict")
OUTPUTS = {
    "incidents": Path("data/processed/incidents.parquet"),
    "org_detector": Path("data/processed/org_detector.parquet"),
    "org": Path("splits/org.parquet"),
    "time": Path("splits/time.parquet"),
    "official": Path("splits/official.parquet"),
    "audit": Path("data/processed/preparation_audit.json"),
}
# The working table or view behind each output file.
OUTPUT_VIEWS = {
    "incidents": "graded",
    "org_detector": "detector_pairs",
    "org": "org",
    "time": "time_split",
    "official": "official",
}
# Counts from our own run, kept in Git so that a rerun can be compared with it.
REFERENCE_AUDIT = Path("docs/preparation_audit.json")
DEVELOPMENT_INCIDENTS = Path("data/development/incidents.parquet")
DEVELOPMENT_RANKS = Path("data/development/expert_ranks.parquet")
DEVELOPMENT_RANK_COUNT = 7_760  # Prior audit: 388 development queues with 20 ranks each.
RANK_CSV = "GUIDE_Test_Queue_Rankings.csv"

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
           count(grade)::INTEGER AS graded_evidence_count,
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
    """Turn evidence rows into one row per incident and count what was cleaned."""
    sources = " UNION ALL BY NAME ".join(RAW_SOURCE.format(source=source) for source in RAW_FILES)
    params = {source: str(raw_dir / name) for source, name in RAW_FILES.items()}
    buckets = scratch / "evidence"
    # The raw files do not fit in memory. Write them to disk in 32 buckets first.
    # All rows of one incident land in the same bucket, so buckets can be handled one by one.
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
        # Step 1: drop rows that are exact copies.
        con.execute("CREATE OR REPLACE TEMP TABLE distinct_raw AS SELECT DISTINCT * FROM raw")
        for source, count in con.execute("SELECT official_partition, count(*) FROM distinct_raw GROUP BY 1").fetchall():
            distinct_by_source[source] += count
        # Step 2: drop the workflow columns, then drop rows that only differed in those columns.
        # Otherwise an analyst's annotation would count as extra evidence.
        con.execute(f"""
            CREATE OR REPLACE TEMP VIEW observed_evidence AS
            SELECT DISTINCT * EXCLUDE ({", ".join(WORKFLOW_FIELDS)})
            FROM distinct_raw
        """)
        # Step 3: keep and type only the columns the incident table needs.
        con.execute(f"CREATE OR REPLACE TEMP TABLE evidence AS {PROJECTION}")
        row_count, missing_key, bad_grade, *null_counts = con.execute(
            f"""SELECT count(*),
                       count(*) FILTER (WHERE OrgId IS NULL OR IncidentId IS NULL OR EvidenceId IS NULL),
                       count(*) FILTER (WHERE grade NOT IN {GRADES}),
                       {", ".join(f"count(*) FILTER (WHERE {column} IS NULL)" for column in missing)}
                FROM evidence"""
        ).fetchall()[0]
        if missing_key or bad_grade:
            raise ValueError(f"Evidence has {missing_key} missing keys and {bad_grade} unrecognised grades.")
        observed_rows += row_count
        for column, count in zip(missing, null_counts, strict=True):
            missing[column] += count
        # Step 4: one row per incident.
        statement = "CREATE TEMP TABLE incident_summary AS" if index == 0 else "INSERT INTO incident_summary"
        con.execute(f"{statement} {INCIDENT_AGGREGATE}")
    seen, ungraded, conflicting_grades, conflicting_sources, ungraded_evidence, partially_graded = con.execute("""
        SELECT count(*), count(*) FILTER (WHERE distinct_grades = 0),
               count(*) FILTER (WHERE distinct_grades > 1),
               count(*) FILTER (WHERE distinct_sources > 1),
               coalesce(sum(evidence_count) FILTER (WHERE distinct_grades = 0), 0),
               count(*) FILTER (WHERE distinct_grades = 1 AND graded_evidence_count < evidence_count)
        FROM incident_summary
    """).fetchall()[0]
    # Labels: an incident with two different grades, or one that sits in both official files,
    # has no single answer. The release has none, and the build refuses to guess if that changes.
    if conflicting_grades or conflicting_sources:
        raise ValueError(
            f"Found {conflicting_grades} incidents with conflicting grades and "
            f"{conflicting_sources} present in both official sources."
        )
    # Incidents without any grade are dropped. The target is never imputed.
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
        "partially_graded_keys": partially_graded,
        "conflicting_grade_keys": conflicting_grades,
        "conflicting_source_keys": conflicting_sources,
    }


def assign_splits(con):
    """Give every organisation one role, then derive the time and official splits."""
    # Sorting the organisation IDs first makes the seeded split the same on every run.
    organisations = np.array(con.execute("SELECT DISTINCT OrgId FROM graded ORDER BY OrgId").fetchall()).ravel()
    # Final test: 20% of organisations, never used for fitting or tuning.
    development_idx, test_idx = next(
        GroupShuffleSplit(test_size=HOLDOUT_FRACTION, n_splits=1, random_state=SEED).split(
            organisations, groups=organisations
        )
    )
    development = organisations[development_idx]
    test = organisations[test_idx]
    # Tuning: each remaining organisation validates in exactly one of five folds.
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
    # Drift test, development organisations only. An incident trains only if ALL its evidence
    # is before the cutoff, and tests only if ALL of it is on or after. The rest is left out.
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


def check_splits(con):
    """Stop the build if an organisation or a date crosses a split. Runs on every build."""

    def count(sql):
        return con.execute(sql).fetchall()[0][0]

    problems = []

    # Organisation split: read the role of every organisation that owns a graded incident.
    roles = con.execute("""
        SELECT DISTINCT OrgId, org_partition, validation_fold
        FROM graded LEFT JOIN org USING (OrgId)
    """).fetchall()
    organisations = {org for org, _, _ in roles}
    if len(roles) != len(organisations):
        problems.append("an organisation has more than one role")
    holdout = {org for org, partition, _ in roles if partition == "test"}
    fold_of = {org: fold for org, partition, fold in roles if partition == "development"}
    if holdout | set(fold_of) != organisations:
        problems.append("an organisation has no role")
    if len(holdout) != math.ceil(len(organisations) * HOLDOUT_FRACTION):
        problems.append("the holdout is not 20% of organisations, rounded up")
    if any(fold is not None for org, partition, fold in roles if partition == "test"):
        problems.append("a held-out organisation has a validation fold")
    if set(fold_of.values()) != set(range(N_FOLDS)):
        problems.append("development organisations do not fill folds 0 to 4")
    # No OrgId may sit on both sides of the holdout or of any fold.
    for fold in range(N_FOLDS):
        validation = {org for org, own_fold in fold_of.items() if own_fold == fold}
        training = set(fold_of) - validation
        if not training or not validation or training & validation or (training | validation) & holdout:
            problems.append(f"fold {fold} shares an organisation between training, validation or holdout")

    # Time split: no training incident may hold evidence from the cutoff onwards, and no test
    # incident may hold earlier evidence. Held-out organisations stay out of both sides.
    wrong_side = count(f"""
        SELECT count(*)
        FROM time_split JOIN graded USING (OrgId, IncidentId) JOIN org USING (OrgId)
        WHERE (time_partition = 'train' AND NOT coalesce(last_event_at < TIMESTAMP '{TIME_CUTOFF}', false))
           OR (time_partition = 'test' AND NOT coalesce(first_event_at >= TIMESTAMP '{TIME_CUTOFF}', false))
           OR (time_partition IN ('train', 'test') AND (missing_timestamp_count > 0 OR org_partition = 'test'))
           OR (org_partition = 'test') <> (time_partition = 'org_holdout')
    """)
    if wrong_side:
        problems.append(f"{wrong_side} incidents are on the wrong side of the time split")

    # Every graded incident has exactly one row in each incident-level split.
    graded = count("SELECT count(*) FROM graded")
    for split in ("time_split", "official"):
        rows, keys = con.execute(f"SELECT count(*), count(DISTINCT (OrgId, IncidentId)) FROM {split}").fetchall()[0]
        if not rows == keys == graded:
            problems.append(f"{split} does not hold each graded incident exactly once")

    # Leakage: workflow columns and expert ranks must not be in the incident table.
    incident_columns = {column.strip() for column in INCIDENT_COLUMNS.split(",")}
    leaked = incident_columns & {*WORKFLOW_FIELDS, "QueueRank", "official_partition"}
    if leaked:
        problems.append(f"the incident table contains {sorted(leaked)}")

    if problems:
        raise ValueError("Split check failed: " + "; ".join(problems) + ".")


def collect_split_audit(con):
    """Count organisations, incidents and grades in every split."""
    grade_counts = ", ".join(f"count(*) FILTER (WHERE IncidentGrade = '{grade}')" for grade in GRADES)
    org_counts = con.execute(f"""
        SELECT org_partition, validation_fold, count(DISTINCT OrgId), count(*), {grade_counts}
        FROM graded JOIN org USING (OrgId)
        GROUP BY ALL ORDER BY org_partition, validation_fold
    """).fetchall()
    time_counts = con.execute(f"""
        SELECT time_partition, count(DISTINCT OrgId), count(*), min(first_event_at), max(last_event_at),
               {grade_counts}
        FROM time_split JOIN graded USING (OrgId, IncidentId)
        GROUP BY time_partition ORDER BY time_partition
    """).fetchall()
    official_counts = con.execute(f"""
        SELECT official_partition, org_partition, count(DISTINCT OrgId), count(*), {grade_counts}
        FROM graded JOIN org USING (OrgId)
        GROUP BY ALL ORDER BY official_partition, org_partition
    """).fetchall()
    output_rows = {
        name: con.execute(f"SELECT count(*) FROM {view}").fetchall()[0][0]
        for name, view in OUTPUT_VIEWS.items()
    }
    official_overlap = con.execute("""
        SELECT count(*) FROM (
            SELECT OrgId FROM official GROUP BY OrgId HAVING count(DISTINCT official_partition) = 2
        )
    """).fetchall()[0][0]
    pair_counts = con.execute("""
        SELECT org_partition, count(*), count(*) FILTER (WHERE incident_count >= 5),
               sum(incident_count)::BIGINT
        FROM detector_pairs GROUP BY 1 ORDER BY 1
    """).fetchall()
    return {
        "seed": SEED,
        "org_holdout_fraction": HOLDOUT_FRACTION,
        "time_cutoff_utc": TIME_CUTOFF,
        "output_rows": output_rows,
        "org_splits": org_counts,
        "time_splits": time_counts,
        "official_splits": official_counts,
        "official_org_overlap": official_overlap,
        "detector_pairs": pair_counts,
    }


def build(raw_dir, output_root=ROOT):
    """Run the whole preparation and return the audit counts."""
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
            check_splits(con)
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
        # json round trip: timestamps become text and tuples become lists, as in the saved file.
        audit = json.loads(json.dumps(audit, default=str))
        (scratch / OUTPUTS["audit"].name).write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
        # Move the finished files into place only after everything succeeded.
        for path in OUTPUTS.values():
            (scratch / path.name).replace(output_root / path)
    return audit


def differences_from_reference(audit, reference_path=ROOT / REFERENCE_AUDIT):
    """List the audit entries that differ from the counts kept in Git."""
    reference = json.loads(Path(reference_path).read_text(encoding="utf-8"))
    return [key for key in sorted(audit.keys() | reference.keys()) if audit.get(key) != reference.get(key)]


def split_fingerprints(output_root, scratch):
    """Hash the sorted assignment values, independent of Parquet encoding."""
    fingerprints = {}
    with duckdb.connect(config={"threads": 1}) as con:
        for name in ("org", "time", "official"):
            order = "OrgId" if name == "org" else "OrgId, IncidentId"
            canonical = scratch / f"{name}.csv"
            con.execute(
                f"COPY (SELECT * FROM read_parquet(?) ORDER BY {order}) TO ? (HEADER, FORMAT CSV)",
                [str(output_root / OUTPUTS[name]), str(canonical)],
            )
            with canonical.open("rb") as source:
                fingerprints[name] = hashlib.file_digest(source, "sha256").hexdigest()
    return fingerprints


def export_development(stage, raw_dir):
    """Export development rows before passing any paths to modelling code."""
    with duckdb.connect(config={"threads": 2}) as con:
        for name in ("org", "incidents", "time", "official"):
            con.read_parquet(str(stage / OUTPUTS[name])).create_view(name)
        destination = stage / DEVELOPMENT_INCIDENTS
        destination.parent.mkdir(parents=True, exist_ok=True)
        con.execute("""
            COPY (
                SELECT i.*, o.validation_fold, t.time_partition, s.official_partition
                FROM incidents i JOIN org o USING (OrgId)
                JOIN time t USING (OrgId, IncidentId)
                JOIN official s USING (OrgId, IncidentId)
                WHERE o.org_partition = 'development'
                ORDER BY OrgId, IncidentId
            ) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)
        """, [str(destination)])
        ranks = con.read_csv(
            str(Path(raw_dir) / RANK_CSV), header=True,
            columns={"OrgId": "BIGINT", "IncidentId": "BIGINT", "QueueRank": "INTEGER"},
        )
        ranks.create_view("expert_ranks")
        con.execute("""
            COPY (
                SELECT r.* FROM expert_ranks r JOIN org USING (OrgId)
                WHERE org_partition = 'development'
                ORDER BY OrgId, IncidentId
            ) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)
        """, [str(stage / DEVELOPMENT_RANKS)])


def check_development_outputs(stage, audit):
    """Check only the physically scoped exports against the recorded totals."""
    expected = sum(row[3] for row in audit["org_splits"] if row[0] == "development")
    with duckdb.connect(config={"threads": 2}) as con:
        con.read_parquet(str(stage / DEVELOPMENT_INCIDENTS)).create_view("incidents")
        con.read_parquet(str(stage / DEVELOPMENT_RANKS)).create_view("ranks")
        rows, keys, invalid = con.sql("""
            SELECT count(*), count(DISTINCT (OrgId, IncidentId)),
                   count(*) FILTER (WHERE validation_fold IS NULL
                                     OR time_partition = 'org_holdout')
            FROM incidents
        """).fetchall()[0]
        if rows != expected or keys != expected or invalid:
            raise ValueError("Development incidents do not match the recorded cohort.")
        ranks, rank_keys, queue_ranks, invalid_ranks = con.sql("""
            SELECT count(*), count(DISTINCT (r.OrgId, r.IncidentId)),
                   count(DISTINCT (r.OrgId, QueueRank)),
                   count(*) FILTER (WHERE official_partition IS DISTINCT FROM 'test'
                                     OR QueueRank IS NULL OR QueueRank NOT BETWEEN 1 AND 20)
            FROM ranks r LEFT JOIN incidents USING (OrgId, IncidentId)
        """).fetchall()[0]
        if not ranks == rank_keys == queue_ranks == DEVELOPMENT_RANK_COUNT or invalid_ranks:
            raise ValueError("Development ranks do not match the recorded official-test ranks.")


def accept_outputs(stage, output_root, paths):
    """Keep the previous files if promotion fails."""
    promoted = []
    backup = stage / "previous"
    backup.mkdir()
    try:
        for path in paths:
            destination = output_root / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                previous = backup / path
                previous.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(destination, previous)
            (stage / path).replace(destination)
            promoted.append(path)
    except OSError:
        for path in reversed(promoted):
            previous = backup / path
            if previous.exists():
                previous.replace(output_root / path)
            else:
                (output_root / path).unlink()
        raise


def build_verified(raw_dir, output_root=ROOT):
    """Check a fresh staging build before replacing local prepared inputs."""
    output_root = Path(output_root).resolve()
    work_dir = output_root / "data"
    work_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="guide-staging-", dir=work_dir) as work:
        stage = Path(work)
        audit = build(raw_dir, stage)
        audit["split_sha256"] = split_fingerprints(stage, stage)
        differences = differences_from_reference(audit)
        if differences:
            raise ValueError(f"Staged preparation differs from {REFERENCE_AUDIT}: {', '.join(differences)}.")
        export_development(stage, raw_dir)
        check_development_outputs(stage, audit)
        (stage / OUTPUTS["audit"]).write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
        lock = work_dir / ".guide-promotion"
        lock.mkdir()
        try:
            accept_outputs(stage, output_root, (*OUTPUTS.values(), DEVELOPMENT_INCIDENTS, DEVELOPMENT_RANKS))
        finally:
            lock.rmdir()
    return audit


def main():
    parser = argparse.ArgumentParser(description="Build incident-level GUIDE data and split manifests.")
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data/raw")
    args = parser.parse_args()
    try:
        audit = build_verified(args.raw_dir)
    except ValueError as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print(f"Loaded {audit['raw_evidence_rows']:,} evidence rows.")
    for name, rows in audit["output_rows"].items():
        print(f"Wrote {rows:,} rows to {OUTPUTS[name]}.")
    print("Split checks passed: no organisation crosses the holdout or a fold, no incident crosses the cutoff.")
    print(f"PASS: counts and ordered split fingerprints match {REFERENCE_AUDIT}.")
    print(f"Exported {DEVELOPMENT_INCIDENTS} and {DEVELOPMENT_RANKS}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
