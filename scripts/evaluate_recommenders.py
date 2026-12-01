"""Fit and compare fixed ranking recipes on development organisations only."""

import argparse
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from scripts.frozen_ranker import FrozenRanker
from scripts.ranking_metrics import KEYS, evaluate_queues, paired_comparisons, summarize
from scripts.recommender import ContentRanker, Recommender
from scripts.recommender_inputs import baseline_scores, load_development
from scripts.reproducibility import source_sha256

ROOT = Path(__file__).resolve().parents[1]
RECIPES = ["content", "user_cf", "item_cf", "svd_cf", "hybrid"]
BASELINES = ["rarity", "attack_svm", "dbscan"]
METHODS = BASELINES + RECIPES


def choose(comparison, paired, setting, options):
    choices = {r["method"]: r["expert_agreement"] for r in comparison if r["setting"] == setting}
    winner = max(["rarity", *options], key=choices.__getitem__)
    if winner == "rarity":
        return winner
    interval = next(r for r in paired if (r["setting"], r["method"], r["reference"], r["outcome"])
                    == (setting, winner, "rarity", "expert_agreement"))
    return winner if interval["low"] > 0 else "rarity"


def evaluate_fold(inputs, baseline, fold):
    train = inputs.history.loc[inputs.history.validation_fold.ne(fold)]
    valid = inputs.candidates.loc[inputs.candidates.validation_fold.eq(fold)]
    profiles = inputs.history.loc[inputs.history.OrgId.isin(valid.OrgId.unique())]
    if set(train.OrgId) & set(valid.OrgId) or len(profiles[KEYS].merge(valid[KEYS], on=KEYS)):
        raise ValueError("Population fits, query histories and candidate incidents crossed boundaries.")
    baseline = valid[KEYS + ["tie"]].merge(baseline, on=KEYS, validate="one_to_one", how="left")
    labels = inputs.evaluation.loc[inputs.evaluation.OrgId.isin(valid.OrgId)]
    model = Recommender.fit(train)
    measures, slots = [], []
    profile_orgs = set(profiles.OrgId)
    if not valid.evaluation_split.eq("warm").equals(valid.OrgId.isin(profile_orgs)):
        raise ValueError("Declared history cohort disagrees with the available query history.")
    for with_history in (True, False):
        model_scores = model.score(valid, profiles if with_history else None)
        if not model_scores.index.equals(valid.index):
            raise ValueError("Model rows do not match the candidate index.")
        if not np.array_equal(model_scores.rarity, baseline.rarity):
            raise ValueError("Independent rarity scores differ from the Part 4 order.")
        scores = pd.concat([baseline.reset_index(drop=True),
                            model_scores.drop(columns="rarity").reset_index(drop=True)], axis=1)
        if not with_history:
            for name in RECIPES[1:]:
                if not scores[name].equals(scores.content) or scores[f"{name}_supported"].any():
                    raise ValueError("A no-history collaborative score differs from its content fallback.")
        settings = valid.evaluation_split if with_history else pd.Series("withheld_history", index=valid.index)
        for setting in settings.unique():
            group = scores.loc[settings.eq(setting).to_numpy()]
            measured, selected = evaluate_queues(group, labels[labels.OrgId.isin(group.OrgId)], METHODS)
            measures.append(measured.assign(setting=setting, fold=fold))
            slots.append(selected.assign(setting=setting, fold=fold))
    return pd.concat(measures), pd.concat(slots), {
        "fold": int(fold), "population_history_rows": len(train), "profile_rows": len(profiles),
        "population_history_orgs": int(train.OrgId.nunique()), "queues": int(valid.OrgId.nunique()),
        "candidates": len(valid), "fit_candidate_overlap": 0, "fit_validation_org_overlap": 0,
        "supported_pair_count": int(model.observed.nnz),
        "supported_matrix_orgs": model.observed.shape[0],
        "supported_matrix_detectors": model.observed.shape[1],
    }


def freeze(inputs, selection, output):
    warm, cold = selection["warm"], selection["no_history"]
    methods = {warm, cold}
    if methods <= {"content", "rarity"}:
        fitted = ContentRanker.fit(inputs.history)
        if methods == {"rarity"}:
            fitted = fitted.detector_counts
    else:
        fitted = Recommender.fit(inputs.history)
    ranker = FrozenRanker(warm, cold, fitted)
    path = output / "ranker.joblib"
    joblib.dump(ranker, path, compress=3)
    restored = joblib.load(path)
    queue = inputs.candidates.loc[inputs.candidates.OrgId.eq(inputs.candidates.OrgId.iloc[0])]
    before = ranker.rank(queue)
    pd.testing.assert_frame_equal(before, restored.rank(queue), check_exact=True)
    if not before.position.tolist() == list(range(1, len(queue) + 1)) or not before.method.eq(cold).all():
        raise ValueError("The frozen fallback produced an incomplete queue.")
    with path.open("rb") as stream:
        bundle_hash = hashlib.file_digest(stream, "sha256").hexdigest()
    manifest = {
        "selection": selection, "bundle_sha256": bundle_hash, "format": "joblib",
        "fit_scope": "Audited development history with all ranking candidates removed",
        "fit_inputs": inputs.provenance,
        "source_sha256": {name: source_sha256(ROOT / name) for name in (
            "scripts/evaluate_recommenders.py", "scripts/recommender.py", "scripts/frozen_ranker.py",
            "scripts/ranking_metrics.py", "requirements.txt",
        )},
    }
    (output / "ranker_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return {"file": path.name, "no_history_queue_rows": len(queue),
            "exact_reloaded_order_and_scores": True, "fit_rows": len(inputs.history),
            "fit_orgs": int(inputs.history.OrgId.nunique())}


def run(input_root, output_dir, report_dir):
    output_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)
    inputs = load_development(input_root)
    novelty = input_root / "part5/novelty_predictions.parquet"
    baseline, provenance = baseline_scores(inputs, novelty_path=novelty if novelty.is_file() else None,
                                          cache_dir=output_dir)
    observations, orders, folds = [], [], []
    for fold in sorted(inputs.candidates.validation_fold.unique()):
        measure, slots, evidence = evaluate_fold(inputs, baseline, fold)
        observations.append(measure)
        orders.append(slots)
        folds.append(evidence)
        print(f"Fold {fold}: {evidence['queues']} queues, {evidence['candidates']:,} candidates", flush=True)
    measures = pd.concat(observations, ignore_index=True)
    slots = pd.concat(orders, ignore_index=True)
    comparison = summarize(measures)
    paired = paired_comparisons(measures)
    selection = {
        "warm": choose(comparison, paired, "warm", RECIPES),
        "no_history": choose(comparison, paired, "withheld_history", ["content"]),
        "criterion": "Highest mean expert top-ten agreement among eligible recipes. Retain rarity "
                     "unless the winner's paired 95% lower bound versus rarity exceeds zero.",
    }
    slots = slots.sort_values(["setting", "method", "OrgId", "position"])
    digest_columns = ["setting", "method", *KEYS, "position"]
    digest = hashlib.sha256(slots[digest_columns].to_csv(index=False, lineterminator="\n").encode()).hexdigest()
    measures.to_json(output_dir / "queue_metrics.jsonl", orient="records", lines=True)
    slots.to_json(output_dir / "top20.jsonl", orient="records", lines=True)
    by_fold = [{**row, "fold": int(fold)} for fold, group in measures.groupby("fold")
               for row in summarize(group)]
    report = {
        "cohorts": {"warm": int(inputs.candidates.loc[inputs.candidates.evaluation_split.eq("warm"),
                                                      "OrgId"].nunique()),
                    "development_no_history": int(inputs.candidates.loc[
                        inputs.candidates.evaluation_split.eq("development_no_history"), "OrgId"].nunique()),
                    "withheld_history": int(inputs.candidates.OrgId.nunique()),
                    "candidates": len(inputs.candidates), "published_ranks": int(inputs.evaluation.QueueRank.count())},
        "comparison": comparison, "paired": paired, "selection": selection, "folds": folds,
        "comparison_by_fold": by_fold, "top20_order_sha256": digest,
        "provenance": {"inputs": inputs.provenance, "baselines": provenance},
        "reload": freeze(inputs, selection, output_dir),
    }
    (report_dir / "metrics.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(selection, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, default=ROOT / "data",
                        help="Project data directory named data with the Part 3 development exports")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/part6")
    parser.add_argument("--report-dir", type=Path, default=ROOT / "reports/06_recommender")
    args = parser.parse_args()
    with threadpool_limits(limits=2):
        run(args.input_root, args.output_dir, args.report_dir)
