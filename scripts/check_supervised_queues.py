"""Measure the existing attack recipe as a queue ordering on development organisations."""

import duckdb
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from scripts.evaluation_data import ranking_data
from scripts.preprocessing import feature_columns
from scripts.train_supervised import (
    FOLDS, KEYS, ROOT, SEED, THREADS, TP, benchmark_configs, fit_classifier, read_json,
)


def rank_candidates(db, recipe):
    ranking = ranking_data(db)
    ranking.fit_incidents.create_view("history")
    ranking.candidates.create_view("candidates")
    history = db.sql("SELECT * FROM history JOIN ranking_org USING (OrgId) ORDER BY OrgId, IncidentId").df()
    candidates = db.sql(f"""
        SELECT *, md5(concat('{SEED}:', OrgId, ':', IncidentId)) AS tie
        FROM candidates JOIN ranking_org USING (OrgId) ORDER BY OrgId, IncidentId
    """).df()
    overlap = history[KEYS].merge(candidates[KEYS], on=KEYS)
    if len(overlap) or candidates.duplicated(KEYS).any():
        raise ValueError("Candidate keys must be unique and absent from training history.")
    scores = []
    for fold in FOLDS:
        train = history.loc[history.validation_fold != fold]
        valid = candidates.loc[candidates.validation_fold == fold]
        if set(train.OrgId) & set(valid.OrgId):
            raise ValueError("An evaluation organisation appears in the fitting history.")
        model, _, stats = fit_classifier(train, "attack", recipe)
        if stats["convergence_warnings"]:
            raise RuntimeError(stats["convergence_warnings"])
        fold_scores = valid[KEYS + ["tie"]].copy()
        fold_scores["attack_score"] = model.decision_function(valid[feature_columns()])
        counts = train.detector_ids.explode().value_counts()
        detectors = valid.detector_ids.explode()
        frequency = detectors.map(counts).fillna(0)
        fold_scores["rarity"] = frequency.groupby(level=0).min()
        scores.append(fold_scores)
    scores = pd.concat(scores)
    if len(scores) != len(candidates) or not np.isfinite(scores[["rarity", "attack_score"]]).all().all():
        raise ValueError("Every candidate needs both scores.")
    return scores, ranking.evaluation.df()


def compare_queues(scores, labels):
    outcomes = scores.merge(labels, on=KEYS, validate="one_to_one", how="outer", indicator=True)
    if not outcomes["_merge"].eq("both").all():
        raise ValueError("Candidate and evaluation keys differ.")
    outcomes["expert"] = outcomes.QueueRank.between(1, 10).fillna(False)
    outcomes["attack"] = outcomes.IncidentGrade.eq(TP)
    queues = outcomes.groupby("OrgId")
    if not queues.expert.sum().eq(10).all():
        raise ValueError("Each evaluated queue needs all ten expert choices.")
    random = pd.DataFrame({"expert": 10 / queues.size(), "attack": queues.attack.mean()})
    results = {"Uniform random (expected)": random}
    for name, column, ascending in [("Detector rarity", "rarity", True), ("Attack SVM", "attack_score", False)]:
        ordered = outcomes.sort_values([column, "tie", "IncidentId"], ascending=[ascending, True, True])
        first_ten = ordered.groupby("OrgId").head(10)
        results[name] = first_ten.groupby("OrgId")[["expert", "attack"]].mean().reindex(random.index)
    return results


def write_report(metrics, results, n_candidates):
    grade = metrics["evaluation"]["targets"]["grade"]
    configs = grade["configurations"]
    selected = configs[grade["selected"]]
    lookup = {f["fold"]: f["macro_f1"] for f in configs["detector_lookup"]["folds"]}
    differences = {f["fold"]: f["macro_f1"] - lookup[f["fold"]] for f in selected["folds"]}
    wins = sum(change > 0 for change in differences.values())
    rows = ["# Can the attack classifier prioritise a queue?", "",
            f"TriageLens compared two ways of choosing ten incidents to read first from {n_candidates:,} "
            f"candidates across {len(results['Attack SVM']):,} development organisations. "
            "Each organisation has equal weight. Expert agreement counts how many of the published expert "
            "top ten appear in the first ten. Attack share counts how many of those ten were graded true positive.",
            "", "| Queue order | Expert agreement | Attack share |", "| --- | ---: | ---: |"]
    for name, queues in results.items():
        rows.append(f"| {name} | {queues.expert.mean():.2%} | {queues.attack.mean():.2%} |")
    delta = results["Attack SVM"] - results["Detector rarity"]
    rng = np.random.default_rng(SEED)
    draws = rng.integers(len(delta), size=(2000, len(delta)))
    lower, upper = np.quantile(delta.to_numpy(dtype=float)[draws].mean(axis=1), [.025, .975], axis=0)
    rows += ["", "### Difference between the two orders", "",
             "SVM minus rarity, in percentage points. The intervals resample the same organisations for "
             "both methods 2,000 times and treat the fitted models as fixed.", "",
             "| Measure | Difference | 95% interval |", "| --- | ---: | ---: |"]
    for i, label in enumerate(["Expert agreement", "Attack share"]):
        rows.append(f"| {label} | {100 * delta.mean().iloc[i]:+.2f} | [{100 * lower[i]:+.2f}, {100 * upper[i]:+.2f}] |")
    rows += ["", "### How the comparison works", "",
             "Each fold starts from the same development history for both methods. It excludes all candidate "
             "incidents and all organisations in that validation fold. The earlier Part 4 classification "
             "comparison selected the binary SVM recipe on these development folds. Each new fit keeps "
             "its training-only class balancing. Rarity uses the least frequent detector in each incident, "
             "with unseen detectors first. A seeded hash breaks ties. Candidate grades and expert ranks are used only "
             "to evaluate the resulting orders. The random row is the exact expectation for each queue.",
             "", "These organisations have historical data, which this experiment withholds when scoring "
             "their queues. Unranked incidents count as outside the expert top ten. Exact agreement between "
             "the released candidate population and the experts' original eligible population is unverified. "
             "This measures retrospective agreement and attack yield. Analyst time saved and final performance "
             "on the reserved organisations remain unmeasured.", "",
             "### How consistent was the grade classifier's gain?", "",
             f"In the original three-class benchmark the selected model beat detector lookup in {wins} of "
             f"{len(differences)} folds. Its mean advantage was {np.mean(list(differences.values())):+.4f} macro-F1. "
             "This is a separate question from ordering a queue by the binary attack score.", "",
             "| Development fold | Selected model minus lookup |", "| --- | ---: |"]
    rows.extend(f"| {fold} | {change:+.4f} |" for fold, change in sorted(differences.items()))
    rows += ["", "Reproduce from the repository root after Part 3 preparation, using the committed Part 4 "
             "metrics and the pinned environment.", "", "```sh", "python -m scripts.check_supervised_queues", "```", ""]
    path = ROOT / "reports/04_supervised/queue_check.md"
    path.write_text("\n".join(rows), encoding="utf-8")


if __name__ == "__main__":
    metrics = read_json(ROOT / "reports/04_supervised/metrics.json")
    name = metrics["evaluation"]["targets"]["attack"]["selected"]
    recipe = next(config for config in benchmark_configs() if config.name == name)
    with duckdb.connect(config={"threads": THREADS}) as db, threadpool_limits(limits=THREADS):
        scores, labels = rank_candidates(db, recipe)
    write_report(metrics, compare_queues(scores, labels), len(scores))
