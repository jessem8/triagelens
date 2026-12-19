"""Load published aggregate results for the evaluation workspace."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(relative: str) -> dict:
    return json.loads((ROOT / relative).read_text())


def evaluation_tables() -> dict:
    supervised = _read("reports/04_supervised/final_holdout.json")
    forest = _read("reports/04b_supervised/holdout.json")
    unsupervised = _read("reports/05_unsupervised/metrics.json")
    ranking = _read("reports/06_recommender/metrics.json")
    final_ranking = _read("reports/06_recommender/cold_evaluation.json")
    return {
        "supervised": supervised,
        "forest": forest,
        "unsupervised": unsupervised,
        "ranking": ranking,
        "final_ranking": final_ranking,
    }
