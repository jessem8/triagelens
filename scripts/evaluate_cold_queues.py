"""One final Part 6 cold evaluation, with replay from saved queue orders."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import joblib
import numpy as np

from scripts.evaluation_data import ranking_data
from scripts.prepare_guide import OUTPUTS, ROOT, split_fingerprints
from scripts.ranking_metrics import KEYS, SEED, evaluate_queues, order_queue, queue_ties, summarize
from scripts.recommender import score_rarity
from scripts.reproducibility import source_sha256
from scripts.train_supervised import file_sha256

PRIVATE = ROOT / "data/part6"
SCORES = PRIVATE / "cold_scores.parquet"
EVALUATION = PRIVATE / "cold_evaluation.parquet"
REPORT = ROOT / "reports/06_recommender/cold_evaluation.json"
BUNDLE_SHA256 = "9c5cca9787a34716851acc6a9268ebac794a6befa9e1561b8cf7050f519a48cb"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_table(con, frame, path):
    temp = path.with_suffix(".tmp.parquet")
    con.from_df(frame).write_parquet(str(temp))
    temp.replace(path)


def verify_inputs(project):
    freeze = read_json(ROOT / "reports/04_supervised/final_holdout.json")["freeze"]
    with TemporaryDirectory() as scratch:
        if split_fingerprints(project, Path(scratch)) != freeze["split_sha256"]:
            raise ValueError("Split assignments differ from the audited partitions.")
    if file_sha256(project / OUTPUTS["incidents"]) != freeze["prepared_incidents_sha256"]:
        raise ValueError("Prepared incident snapshots differ from the audited input.")


def load_ranker():
    manifest = read_json(PRIVATE / "ranker_manifest.json")
    development = read_json(REPORT.with_name("metrics.json"))
    bundle = PRIVATE / "ranker.joblib"
    if file_sha256(bundle) != BUNDLE_SHA256 or manifest["bundle_sha256"] != BUNDLE_SHA256:
        raise ValueError("Frozen development bundle digest differs.")
    if manifest["fit_inputs"] != development["provenance"]["inputs"]:
        raise ValueError("Frozen fit inputs differ from the development report.")
    for name, digest in manifest["source_sha256"].items():
        if source_sha256(ROOT / name) != digest:
            raise ValueError(f"Frozen source differs: {name}")
    ranker = joblib.load(bundle)
    if (ranker.warm, ranker.no_history) != ("content", "content"):
        raise ValueError("Expected the content ranker selected during development.")
    return ranker


def score(con, project):
    if REPORT.exists() or EVALUATION.exists():
        raise ValueError("Final evaluation already exists. Use report to verify saved scores.")
    lock = PRIVATE / "cold_scoring.lock"
    with lock.open("x"):
        pass
    try:
        verify_inputs(project)
        cohort = ranking_data(con, project / "data/raw", project, include_final=True)
        if not SCORES.exists():
            ranker = load_ranker()
            candidates = cohort.candidates.filter("evaluation_split = 'cold'").project(
                "OrgId, IncidentId, detector_ids, alert_count, entity_type_count"
            ).order("OrgId, IncidentId").df()
            if candidates.OrgId.nunique() != 111:
                raise ValueError("Expected 111 reserved organisations.")
            ranked = ranker.rank(candidates).rename(columns={"score": "content", "position": "content_position"})
            baseline = candidates[KEYS].assign(rarity=score_rarity(candidates, ranker.model.detector_counts))
            scores = ranked.drop(columns="method").merge(baseline, on=KEYS, validate="one_to_one")
            scores["tie"] = queue_ties(scores)
            save_table(con, scores, SCORES)

        scores = con.read_parquet(str(SCORES)).df()
        labels = cohort.evaluation.filter("evaluation_split = 'cold'").project(
            "OrgId, IncidentId, IncidentGrade, QueueRank"
        ).df()
        joined = scores.merge(labels, on=KEYS, how="outer", validate="one_to_one", indicator=True)
        if not joined["_merge"].eq("both").all():
            raise ValueError("Saved score keys and outcome keys differ.")
        save_table(con, joined.drop(columns="_merge"), EVALUATION)
    finally:
        lock.unlink()


def report(con):
    frame = con.read_parquet(str(EVALUATION)).df()
    ordered = order_queue(frame, "content")
    positions = ordered.groupby("OrgId").cumcount() + 1
    if not ordered.content_position.eq(positions).all() or frame.OrgId.nunique() != 111:
        raise ValueError("Saved positions or queue count differ.")
    outcomes = ["IncidentGrade", "QueueRank"]
    measures, _ = evaluate_queues(frame.drop(columns=outcomes), frame[KEYS + outcomes], ["content", "rarity"])
    summary = summarize(measures.assign(setting="cold"))
    intervals = {}
    for outcome in ("expert_agreement", "attacks_per_ten"):
        paired = measures.pivot(index="OrgId", columns="method", values=outcome)
        draws = np.random.default_rng(SEED).integers(len(paired), size=(2000, len(paired)))
        estimates = {}
        for name, values in [("content", paired.content), ("gain_over_rarity", paired.content - paired.rarity)]:
            low, high = np.quantile(values.to_numpy()[draws].mean(axis=1), [0.025, 0.975])
            estimates[name] = dict(mean=float(values.mean()), low=float(low), high=float(high))
        intervals[outcome] = estimates
    result = dict(queues=111, candidates=len(frame), published_ranks=int(frame.QueueRank.notna().sum()),
                  target_expert_agreement_above=0.38, methods=summary, intervals=intervals,
                  bootstrap=dict(unit="organisation", draws=2000, seed=SEED), bundle_sha256=BUNDLE_SHA256,
                  saved_evaluation_sha256=file_sha256(EVALUATION))
    rendered = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if REPORT.exists():
        if REPORT.read_text(encoding="utf-8") != rendered:
            raise ValueError("Saved inputs do not reproduce the published report.")
    else:
        with REPORT.open("x", encoding="utf-8", newline="\n") as output:
            output.write(rendered)
    print(f"Verified {result['queues']} queues, {len(frame)} candidates, {result['published_ranks']} published ranks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["score", "report"])
    parser.add_argument("--project-root", type=Path, default=ROOT, help="Checkout with full Part 3 inputs")
    args = parser.parse_args()
    with duckdb.connect() as connection:
        if args.action == "score":
            score(connection, args.project_root)
        else:
            report(connection)
