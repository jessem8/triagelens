"""Model access for the TriageLens analyst application.

Loads the frozen Part 6 content ranker, the original Part 4 grading
pipelines, and the development-only Part 4b forest export. Scores complete
organisation queues, and keeps expert ranks and analyst grades out of every
model input.
"""

from __future__ import annotations

import hashlib
from huggingface_hub import hf_hub_download
import json
import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from scripts.frozen_ranker import FrozenRanker
from scripts.ranking_metrics import order_queue, queue_ties
from scripts.recommender import CONTENT_RARITY_WEIGHT, _memberships, _midrank, _rarity
from scripts.train_supervised import score_classifier

ROOT = Path(__file__).resolve().parents[1]

MODEL_REVISION = "4ba47aa6e1e5c84f1324019492431c24983ee272"
DATA_REVISION = "1498c657f3c9acb4276d8c9b0809521fcf18443f"
ARTIFACT_DIR = Path(os.getenv("TRIAGELENS_ARTIFACT_DIR", ROOT / "data/part7/models"))
DATA_DIR = Path(os.getenv("TRIAGELENS_DATA_DIR", ROOT / "data/part7/queue"))

RANKER_SHA256 = "9c5cca9787a34716851acc6a9268ebac794a6befa9e1561b8cf7050f519a48cb"
GRADE_FEATURES = [
    "evidence_count",
    "alert_count",
    "detector_count",
    "entity_type_count",
    "impacted_evidence_count",
    "duration_seconds",
    "dominant_detector",
    "dominant_category",
]
GRADE_LABELS = {
    "TruePositive": "TP",
    "BenignPositive": "BP",
    "FalsePositive": "FP",
}


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _require(path: Path) -> Path:
    if path.is_file():
        return path
    dataset = path.parent == DATA_DIR
    filename = path.name
    if filename.startswith("grading_"):
        filename = "original/" + filename
    try:
        return Path(hf_hub_download(
            repo_id="jessem66/triagelens-demo" if dataset else "jessem66/triagelens-artifacts",
            repo_type="dataset" if dataset else "model",
            revision=DATA_REVISION if dataset else MODEL_REVISION,
            filename=filename,
            token=(os.environ.get("HF_TOKEN") or True) if dataset else False,
        ))
    except Exception:
        raise FileNotFoundError(f"Required file unavailable: {path.name}") from None


def load_ranker() -> FrozenRanker:
    path = _require(ARTIFACT_DIR / "ranker.joblib")
    digest = file_sha256(path)
    if digest != RANKER_SHA256 or manifest()["bundle_sha256"] != digest:
        raise ValueError("The frozen ranker checksum does not match the recorded bundle.")
    ranker = joblib.load(path)
    if not isinstance(ranker, FrozenRanker):
        raise TypeError("The ranker artifact is not a FrozenRanker.")
    if ranker.warm != "content" or ranker.no_history != "content":
        raise ValueError("The frozen ranker is not the selected content method.")
    return ranker


GRADING_SHA256 = {
    "grade": "1551791982c33b05587e3d4f484f1dfdbcad32be26bde16d7a89660f47389ac3",
    "attack": "c33c38d41ffa978935d11e2c2e0889534c01721b6064b991b0d765f0362f403b",
}


FOREST_SHA256 = "acc9f1473d55f1b5fa836a2534880117c6d0b6f7befaf484e6d26f3044e17356"
FOREST_INPUTS = (
    "evidence_count",
    "alert_count",
    "detector_count",
    "entity_type_count",
    "impacted_evidence_count",
    "duration_seconds",
    "missing_timestamp_count",
    "dominant_category",
    "dominant_detector",
    "detector_ids",
    "mitre_techniques",
)


def load_forest() -> dict:
    """Load the development-only Part 4b forest export after checking its checksum."""
    path = _require(ARTIFACT_DIR / "forest.joblib")
    if file_sha256(path) != FOREST_SHA256:
        raise ValueError("The Part 4b forest checksum does not match the recorded export.")
    from scripts.part4b_bundle import environment

    recorded = manifest("forest_manifest.json")
    expected = recorded["environment"].copy()
    actual = environment()
    # Community Cloud selects the patch version within Python 3.13.
    if actual.pop("python").split(".")[:2] != expected.pop("python").split(".")[:2] or actual != expected:
        raise ValueError("Incompatible inference environment.")
    if recorded["bundle_sha256"] != FOREST_SHA256 or recorded["inputs"] != list(FOREST_INPUTS):
        raise ValueError("Unexpected forest manifest.")
    bundle = joblib.load(path)
    if not isinstance(bundle, dict) or "pipeline" not in bundle or "rates" not in bundle:
        raise TypeError("The forest artifact is not a Part 4b bundle.")
    classes = tuple(str(value) for value in bundle["pipeline"].classes_)
    if classes != ("BenignPositive", "FalsePositive", "TruePositive"):
        raise ValueError("The forest class order differs from the frozen recipe.")
    return bundle


def score_forest(bundle: dict, frame: pd.DataFrame):
    """Predict grades and class probability estimates. Grades are not model inputs."""
    if "IncidentGrade" in frame.columns or "QueueRank" in frame.columns:
        raise ValueError("Pass incident features with the grade and expert rank removed.")
    prepared = frame.copy()
    missing = [name for name in FOREST_INPUTS if name not in prepared.columns]
    if missing:
        raise ValueError("Missing forest inputs: " + ", ".join(missing))
    raw = prepared.loc[:, list(FOREST_INPUTS)].reset_index(drop=True)
    features = bundle["rates"].transform(raw)
    predictions = bundle["pipeline"].predict(features)
    probabilities = bundle["pipeline"].predict_proba(features)
    return predictions, probabilities


def load_grading(target: str) -> dict:
    path = _require(ARTIFACT_DIR / f"grading_{target}.joblib")
    if file_sha256(path) != GRADING_SHA256[target]:
        raise ValueError(f"The original {target} grading checksum does not match the recorded file.")
    payload = joblib.load(path)
    if payload.get("target") != target:
        raise ValueError(f"The {target} bundle does not match its target.")
    return payload


DATA_SHA256 = {
    "demo_queue.parquet": "a01e971de3586a1aec0375a06173ac8973183981918760e49bae729c87e8171c",
    "demo_grades.parquet": "1f8bd1e9b381bc2da24cb8d9ce481be46fdc8baf8cc80ffde65144bb3788c5eb",
    "expert_ranks.parquet": "463cf6924d954241b641c078452660c73a1f5e417ba4b7671d4e2dea748dcfad",
}


def _checked_data(name: str) -> Path:
    path = _require(DATA_DIR / name)
    if file_sha256(path) != DATA_SHA256[name]:
        raise ValueError(f"The demonstration file {name} does not match its recorded checksum.")
    return path


def load_queue() -> pd.DataFrame:
    queue = pd.read_parquet(_checked_data("demo_queue.parquet"))
    leaked = {"IncidentGrade", "QueueRank"}.intersection(queue.columns)
    if leaked:
        raise ValueError("Demonstration queue contains evaluation labels.")
    keys = ["OrgId", "IncidentId"]
    if len(queue) != 167951 or queue.OrgId.nunique() != 388 or queue.duplicated(keys).any():
        raise ValueError("Unexpected queue population.")
    # Only this hash-verified development export omits the known constant.
    queue["missing_timestamp_count"] = 0
    return queue


def load_replay() -> tuple[pd.DataFrame, pd.DataFrame]:
    grades = pd.read_parquet(_checked_data("demo_grades.parquet"))
    ranks = pd.read_parquet(_checked_data("expert_ranks.parquet"))
    if len(ranks) != 7760 or any(frame.duplicated(["OrgId", "IncidentId"]).any() for frame in (grades, ranks)):
        raise ValueError("Unexpected replay keys.")
    return grades, ranks


def organisations(queue: pd.DataFrame) -> list[int]:
    return sorted(int(value) for value in queue.OrgId.unique())


def _positions(frame: pd.DataFrame, column: str) -> pd.DataFrame:
    ordered = order_queue(frame.assign(tie=queue_ties(frame)), column)
    ordered["position"] = ordered.groupby("OrgId").cumcount() + 1
    return ordered.drop(columns="tie")


def rank_organisation(ranker: FrozenRanker, queue: pd.DataFrame, org_id: int) -> pd.DataFrame:
    """Rank the complete eligible queue of one organisation before any display filter."""
    group = queue.loc[queue.OrgId.eq(org_id)].copy()
    if group.empty:
        raise ValueError(f"Organisation {org_id} has no eligible incidents.")
    # The published final comparison scored complete queues without query history.
    content = ranker.rank(group, query_history=None)
    scores = ranker.model.score(group)
    rarity = group[["OrgId", "IncidentId"]].copy()
    rarity["rarity_score"] = scores["rarity"].to_numpy()
    rarity = _positions(rarity, "rarity_score")
    memberships = _memberships(group)
    rarity_values = _rarity(memberships, len(group), ranker.model.detector_counts)
    rarity_percentile = _midrank(rarity_values, ranker.model.rarity_reference)
    breadth = np.mean(
        [
            _midrank(group[column].to_numpy(), ranker.model.breadth_reference[column])
            for column in ("alert_count", "entity_type_count")
        ],
        axis=0,
    )
    components = group[["OrgId", "IncidentId"]].copy()
    components["rarity_percentile"] = rarity_percentile
    components["breadth_percentile"] = breadth
    components["content_weight_rarity"] = CONTENT_RARITY_WEIGHT
    merged = group.merge(content, on=["OrgId", "IncidentId"], validate="one_to_one")
    merged = merged.merge(
        rarity[["OrgId", "IncidentId", "rarity_score", "position"]].rename(
            columns={"position": "rarity_position"}
        ),
        on=["OrgId", "IncidentId"],
        validate="one_to_one",
    )
    merged = merged.merge(components, on=["OrgId", "IncidentId"], validate="one_to_one")
    return merged.rename(columns={"score": "content_score", "position": "content_position"})


def grade_incidents(bundle: dict, frame: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, str]:
    predictions, scores, score_type, _ = score_classifier(bundle["model"], frame[GRADE_FEATURES])
    return predictions, scores, score_type


def manifest(name="ranker_manifest.json") -> dict:
    expected = {
        "ranker_manifest.json": "e7e281684ceb6edce7cfc886b912bdb8f9ac00cd946bff1618772edb00fabdd7",
        "forest_manifest.json": "761cff1c385335704eb8a682b497256d393d6bfb13427a1ccfe902a914833a5d",
    }
    path = _require(ARTIFACT_DIR / name)
    if file_sha256(path) != expected[name]:
        raise ValueError("Manifest checksum mismatch.")
    return json.loads(path.read_text(encoding="utf-8"))
