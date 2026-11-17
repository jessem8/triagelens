"""Shared inputs for the ranking experiments (Part 6) and the Ridge regression (Part 4).

Both functions work on incidents the caller has already filtered, so the caller
decides which organisations may be used for fitting. Rates are rebuilt from
those incidents and never read from a saved file.
"""

from dataclasses import dataclass
from pathlib import Path

import duckdb

from scripts.prepare_guide import DEVELOPMENT_INCIDENTS, DEVELOPMENT_RANKS, OUTPUTS, RANK_CSV, ROOT

RIDGE_PREDICTORS = [
    "mean_evidence_count",
    "mean_alert_count",
    "mean_detector_count",
    "mean_entity_type_count",
    "mean_duration_seconds",
]


@dataclass(frozen=True)
class RankingData:
    fit_incidents: duckdb.DuckDBPyRelation
    candidates: duckdb.DuckDBPyRelation
    evaluation: duckdb.DuckDBPyRelation


def ranking_data(con, raw_dir=None, output_root=ROOT, *, include_final=False):
    """Read development queues by default. Final evaluation requires explicit opt-in."""
    output_root = Path(output_root)
    if include_final:
        if raw_dir is None:
            raise ValueError("Final ranking evaluation requires an explicit raw_dir.")
        for name in ("incidents", "org", "official"):
            con.read_parquet(str(output_root / OUTPUTS[name])).create_view(f"ranking_{name}", replace=True)
        ranks = con.read_csv(
            str(Path(raw_dir) / RANK_CSV), header=True,
            columns={"OrgId": "BIGINT", "IncidentId": "BIGINT", "QueueRank": "INTEGER"},
        )
    else:
        incidents = con.read_parquet(str(output_root / DEVELOPMENT_INCIDENTS))
        incidents.project("* EXCLUDE (validation_fold, time_partition, official_partition)").create_view(
            "ranking_incidents", replace=True
        )
        incidents.project("OrgId, 'development' AS org_partition, validation_fold").distinct().create_view(
            "ranking_org", replace=True
        )
        incidents.project("OrgId, IncidentId, official_partition").create_view("ranking_official", replace=True)
        ranks = con.read_parquet(str(output_root / DEVELOPMENT_RANKS))
    ranks.create_view("ranking_expert_ranks", replace=True)
    con.execute("""
        CREATE OR REPLACE TEMP VIEW ranking_candidate_keys AS
        WITH ranked_orgs AS (
            SELECT DISTINCT OrgId FROM ranking_expert_ranks
        ), observed_history AS (
            SELECT DISTINCT OrgId FROM ranking_official
            JOIN ranking_org USING (OrgId)
            WHERE org_partition = 'development' AND official_partition = 'train'
        )
        SELECT s.OrgId, s.IncidentId,
               CASE
                   WHEN o.org_partition = 'test' THEN 'cold'
                   WHEN h.OrgId IS NOT NULL THEN 'warm'
                   ELSE 'development_no_history'
               END AS evaluation_split
        FROM ranking_official s
        JOIN ranked_orgs USING (OrgId)
        JOIN ranking_org o USING (OrgId)
        LEFT JOIN observed_history h USING (OrgId)
        WHERE s.official_partition = 'test'
    """)
    invalid_ranks = con.execute("""
        SELECT count(*)
        FROM ranking_expert_ranks r LEFT JOIN ranking_candidate_keys k USING (OrgId, IncidentId)
        WHERE k.IncidentId IS NULL OR r.QueueRank IS NULL OR r.QueueRank <= 0
    """).fetchall()[0][0]
    duplicate_ranks = con.execute("""
        SELECT count(*) - least(count(DISTINCT (OrgId, IncidentId)), count(DISTINCT (OrgId, QueueRank)))
        FROM ranking_expert_ranks
    """).fetchall()[0][0]
    if invalid_ranks or duplicate_ranks:
        raise ValueError("Expert ranks must be positive and unique within each queue on official-test incidents.")

    return RankingData(
        fit_incidents=con.sql("""
            SELECT i.* FROM ranking_incidents i
            JOIN ranking_org o USING (OrgId)
            ANTI JOIN ranking_candidate_keys USING (OrgId, IncidentId)
            WHERE o.org_partition = 'development'
        """),
        candidates=con.sql("""
            SELECT i.* EXCLUDE (IncidentGrade), k.evaluation_split
            FROM ranking_candidate_keys k JOIN ranking_incidents i USING (OrgId, IncidentId)
        """),
        evaluation=con.sql("""
            SELECT k.OrgId, k.IncidentId, k.evaluation_split, i.IncidentGrade, r.QueueRank
            FROM ranking_candidate_keys k JOIN ranking_incidents i USING (OrgId, IncidentId)
            LEFT JOIN ranking_expert_ranks r USING (OrgId, IncidentId)
        """),
    )


def pair_evidence(incidents):
    """Aggregate a caller-selected set of graded incidents for Ridge or pair rates."""
    memberships = incidents.project("""
        OrgId, unnest(detector_ids) AS DetectorId, IncidentGrade,
        evidence_count, alert_count, detector_count, entity_type_count, duration_seconds
    """)
    return memberships.aggregate(
        """
        OrgId, DetectorId, count(*) AS incident_count,
        count(*) FILTER (WHERE IncidentGrade = 'FalsePositive') AS false_positive_count,
        false_positive_count::DOUBLE / incident_count AS false_alarm_rate,
        avg(evidence_count) AS mean_evidence_count,
        avg(alert_count) AS mean_alert_count,
        avg(detector_count) AS mean_detector_count,
        avg(entity_type_count) AS mean_entity_type_count,
        avg(duration_seconds) AS mean_duration_seconds
        """,
        "OrgId, DetectorId",
    )
