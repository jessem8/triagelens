"""Model access for the TriageLens analyst application.

Loads the frozen Part 6 content ranker and reconstructed Part 4 grading
pipelines, scores complete organisation queues, and keeps expert ranks and
analyst grades out of every model input.
"""

from __future__ import annotations

import hashlib
import tempfile
import urllib.request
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
def _writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write-check"
        probe.write_text("")
        probe.unlink()
        return True
    except OSError:
        return False


def _storage_dir(env_name: str, preferred: Path) -> Path:
    """Use the configured directory, or a temporary directory when the local default cannot be written."""
    configured = os.environ.get(env_name, "").strip()
    if configured:
        return Path(configured)
    if _writable_dir(preferred):
        return preferred
    fallback = Path(tempfile.gettempdir()) / "triagelens" / preferred.name
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


ARTIFACT_DIR = _storage_dir("TRIAGELENS_ARTIFACT_DIR", Path("/workspace/ml-app/artifacts"))
DATA_DIR = _storage_dir("TRIAGELENS_DATA_DIR", Path("/workspace/ml-app/data"))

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


def _download(name: str, destination: Path) -> None:
    """Fetch one approved file from a private Hugging Face repository when it is not local."""
    if destination.parent.resolve() == DATA_DIR.resolve() or destination.parent == DATA_DIR:
        repo = os.environ.get("TRIAGELENS_HF_DATA_REPO", "").strip()
        repo_type = "dataset"
    else:
        repo = os.environ.get("TRIAGELENS_HF_MODEL_REPO", "").strip()
        repo_type = "model"
    if not repo:
        return
    prefix = "datasets/" if repo_type == "dataset" else ""
    url = f"https://huggingface.co/{prefix}{repo}/resolve/main/{name}"
    headers = {}
    token = os.environ.get("HF_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=120) as response:
        destination.write_bytes(response.read())


def _require(path: Path) -> Path:
    if not path.is_file():
        try:
            _download(path.name, path)
        except Exception as error:
            raise FileNotFoundError(f"Required artifact is missing: {path.name}") from error
    if not path.is_file():
        raise FileNotFoundError(f"Required artifact is missing: {path.name}")
    return path


def load_ranker() -> FrozenRanker:
    path = _require(ARTIFACT_DIR / "ranker.joblib")
    digest = file_sha256(path)
    if digest != RANKER_SHA256:
        raise ValueError("The frozen ranker checksum does not match the recorded bundle.")
    ranker = joblib.load(path)
    if not isinstance(ranker, FrozenRanker):
        raise TypeError("The ranker artifact is not a FrozenRanker.")
    if ranker.warm != "content" or ranker.no_history != "content":
        raise ValueError("The frozen ranker is not the selected content method.")
    return ranker


GRADING_SHA256 = {
    "grade": "b6121919f0073d8c3136e313534ffb8e0b37e7a201d64845c52b3bc932150039",
    "attack": "eae8c03d370f9d7597516a82ed563ffb1843b33bd2e59c1bb9e642cf2e315ee4",
}


def load_grading(target: str) -> dict:
    path = _require(ARTIFACT_DIR / f"grading_{target}.joblib")
    if file_sha256(path) != GRADING_SHA256[target]:
        raise ValueError(f"The reconstructed {target} grading checksum does not match the recorded file.")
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
    return queue


def load_replay() -> tuple[pd.DataFrame, pd.DataFrame]:
    grades = pd.read_parquet(_checked_data("demo_grades.parquet"))
    ranks = pd.read_parquet(_checked_data("expert_ranks.parquet"))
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


def artifact_status() -> list[dict]:
    rows = []
    ranker = ARTIFACT_DIR / "ranker.joblib"
    rows.append({
        "artifact": "Frozen Part 6 content ranker",
        "present": ranker.is_file(),
        "sha256": file_sha256(ranker) if ranker.is_file() else None,
        "expected": RANKER_SHA256,
        "origin": "Earlier remote development rerun; checksum matches the frozen manifest.",
    })
    for target, original in (
        ("grade", "1551791982c33b05587e3d4f484f1dfdbcad32be26bde16d7a89660f47389ac3"),
        ("attack", "c33c38d41ffa978935d11e2c2e0889534c01721b6064b991b0d765f0362f403b"),
    ):
        path = ARTIFACT_DIR / f"grading_{target}.joblib"
        rows.append({
            "artifact": f"Part 4 {target} grading pipeline",
            "present": path.is_file(),
            "sha256": file_sha256(path) if path.is_file() else None,
            "expected": original,
            "origin": "Reconstructed on this computer from the development export and the recorded selected configuration. Not the original frozen file.",
        })
    return rows


def manifest() -> dict:
    return json.loads(_require(ARTIFACT_DIR / "ranker_manifest.json").read_text())
