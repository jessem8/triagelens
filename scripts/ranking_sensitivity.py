"""Compare breadth alone, detector rarity and the frozen content recipe on development queues."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from scripts.ranking_metrics import KEYS, SEED, evaluate_queues, summarize
from scripts.recommender import BREADTH_COLUMNS, CONTENT_RARITY_WEIGHT, SCORE_DECIMALS, ContentRanker, _midrank
from scripts.recommender_inputs import load_development

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports/06_recommender"
METHODS = ["rarity", "breadth", "content"]


def score_fold(inputs, fold):
    train = inputs.history.loc[inputs.history.validation_fold.ne(fold)]
    valid = inputs.candidates.loc[inputs.candidates.validation_fold.eq(fold)]
    if set(train.OrgId) & set(valid.OrgId):
        raise ValueError(f"Development fit includes evaluation organisations in fold {fold}.")

    if not valid.evaluation_split.eq("warm").all():
        raise ValueError(f"Expected the original warm development queues in fold {fold}.")

    ranker = ContentRanker.fit(train)
    scores = valid[KEYS + ["tie"]].join(ranker.score(valid))
    breadth = np.mean([
        _midrank(valid[column].to_numpy(), ranker.breadth_reference[column])
        for column in BREADTH_COLUMNS
    ], axis=0)
    scores["breadth"] = breadth.round(SCORE_DECIMALS)
    labels = inputs.evaluation.loc[inputs.evaluation.OrgId.isin(valid.OrgId)]
    measures, _ = evaluate_queues(scores, labels, METHODS)
    if not measures.slots.eq(10).all():
        raise ValueError(f"Every order must fill ten review slots in fold {fold}.")
    return measures.assign(setting="warm", fold=int(fold))


def check_reference(rows, expected):
    references = {row["method"]: row for row in expected if row["setting"] == "warm"}
    for row in rows:
        method = row["method"]
        if method == "breadth":
            continue
        fields = [field for field in row if field not in {"method", "setting", "queues_with_usable_profile"}]
        np.testing.assert_allclose(
            [row[field] for field in fields], [references[method][field] for field in fields],
            rtol=0, atol=1e-12, err_msg=f"{method} differs from the original report",
        )


def compare_with_breadth(measures):
    # Use the original paired bootstrap for the new contrast only.
    by_org = measures.pivot(index="OrgId", columns="method", values=["expert_agreement", "attacks_per_ten"])
    if by_org.isna().any().any():
        raise ValueError("Each organisation needs scores for all methods.")
    delta = by_org.xs("content", axis=1, level="method") - by_org.xs("breadth", axis=1, level="method")
    draws = np.random.default_rng(SEED).integers(len(delta), size=(2000, len(delta)))
    low, high = np.quantile(delta.to_numpy()[draws].mean(axis=1), [0.025, 0.975], axis=0)
    return [dict(method="content", reference="breadth", outcome=key, delta=float(delta[key].mean()),
                 low=float(lo), high=float(hi)) for key, lo, hi in zip(delta, low, high)]


def run(input_root):
    original = json.loads((REPORTS / "metrics.json").read_text(encoding="utf-8"))
    inputs = load_development(input_root)
    fold_ids = sorted(inputs.candidates.validation_fold.unique())
    by_fold_measures = [score_fold(inputs, fold) for fold in fold_ids]
    measures = pd.concat(by_fold_measures, ignore_index=True)
    summary = summarize(measures)
    check_reference(summary, original["comparison"])

    by_fold = []
    for fold, observations in zip(fold_ids, by_fold_measures):
        rows = summarize(observations)
        check_reference(rows, [entry for entry in original["comparison_by_fold"] if entry["fold"] == fold])
        by_fold.extend({**row, "fold": int(fold)} for row in rows)

    report = {
        "scope": "Five audited development folds, one score per candidate per method",
        "breadth": {"columns": BREADTH_COLUMNS, "percentile_reference": "population fit history"},
        "content_rarity_weight": CONTENT_RARITY_WEIGHT,
        "comparison": summary,
        "comparison_by_fold": by_fold,
        "paired": compare_with_breadth(measures),
        "inputs": inputs.provenance,
        "original_rarity_and_content_metrics_match": True,
    }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, default=ROOT / "data")
    parser.add_argument("--report", type=Path, default=REPORTS / "sensitivity.json")
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        report = run(args.input_root)
    args.report.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    for row in report["comparison"]:
        print(f'{row["method"]:8} {row["expert_agreement"]:.2%} expert agreement, '
              f'{row["attacks_found"]:,} attacks in {row["queues"]:,} queues')


if __name__ == "__main__":
    main()
