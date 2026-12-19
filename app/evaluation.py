"""Load published aggregate results for the evaluation workspace."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

GRADE_LABELS = {
    "BenignPositive": "BP",
    "FalsePositive": "FP",
    "TruePositive": "TP",
    "Other": "Other",
}

RANKING_LABELS = {
    "rarity": "Detector rarity",
    "attack_svm": "Attack SVM",
    "dbscan": "DBSCAN novelty",
    "content": "Content ranking",
    "user_cf": "User-based CF",
    "item_cf": "Item-based CF",
    "svd_cf": "TruncatedSVD CF",
    "hybrid": "Hybrid",
    "breadth": "Breadth alone",
}

CONFIG_LABELS = {
    "majority": "Majority baseline",
    "detector_lookup": "Detector lookup",
    "logistic_unweighted": "Logistic regression, unweighted",
    "logistic_balanced": "Logistic regression, balanced",
    "logistic_undersampled": "Logistic regression, undersampled",
    "logistic_no_impact": "Logistic regression, no impact",
    "linear_svm_unweighted": "Linear SVM, unweighted",
    "linear_svm_balanced": "Linear SVM, balanced",
    "linear_svm_undersampled": "Linear SVM, undersampled",
    "linear_svm_no_impact": "Linear SVM, no impact",
    "knn_k15_uniform": "KNN, k=15, uniform",
    "knn_k31_uniform": "KNN, k=31, uniform",
    "knn_k15_distance": "KNN, k=15, distance",
    "knn_k15_balanced": "KNN, k=15, balanced",
    "rbf_c1_g003": "RBF SVM, C=1, gamma=0.03",
    "rbf_c3_g003": "RBF SVM, C=3, gamma=0.03",
    "rbf_c1_g01": "RBF SVM, C=1, gamma=0.1",
}


def _read(relative: str) -> dict:
    return json.loads((ROOT / relative).read_text())


def evaluation_tables() -> dict:
    supervised = _read("reports/04_supervised/final_holdout.json")
    forest = _read("reports/04b_supervised/holdout.json")
    unsupervised = _read("reports/05_unsupervised/metrics.json")
    ranking = _read("reports/06_recommender/metrics.json")
    final_ranking = _read("reports/06_recommender/cold_evaluation.json")
    development = _read("reports/04_supervised/metrics.json")
    sensitivity = _read("reports/06_recommender/sensitivity.json")
    return {
        "supervised": supervised,
        "forest": forest,
        "unsupervised": unsupervised,
        "ranking": ranking,
        "final_ranking": final_ranking,
        "development": development,
        "sensitivity": sensitivity,
    }


def configuration_rows(development: dict, target: str) -> list[dict]:
    block = development["evaluation"]["targets"][target]
    positive = "TruePositive"
    rows = []
    for name, item in block["configurations"].items():
        per_class = item["pooled"]["per_class"]
        rows.append({
            "Configuration": CONFIG_LABELS.get(name, name),
            "Selected": "Yes" if name == block["selected"] else "",
            "Mean fold macro-F1": round(item["mean_fold_macro_f1"], 4),
            "Pooled macro-F1": round(item["pooled"]["macro_f1"], 4),
            "TP recall": round(per_class[positive]["recall"], 4),
            "Incidents": item["pooled"]["rows"],
        })
    rows.sort(key=lambda row: row["Mean fold macro-F1"], reverse=True)
    return rows


def confusion_frame(confusion: list, classes: list[str]):
    import pandas as pd

    labels = [GRADE_LABELS.get(name, name) for name in classes]
    frame = pd.DataFrame(confusion, index=labels, columns=labels)
    frame.index.name = "Actual"
    frame.columns.name = "Predicted"
    return frame


def ranking_rows(ranking: dict, setting: str) -> list[dict]:
    rows = []
    for item in ranking["comparison"]:
        if item["setting"] != setting:
            continue
        rows.append({
            "Method": RANKING_LABELS.get(item["method"], item["method"]),
            "Expert agreement": round(item["expert_agreement"], 4),
            "Precision@10": round(item["precision_at_10"], 4),
            "Recall@10": round(item["recall_at_10"], 4),
            "Native coverage": round(item["native_coverage"], 4),
            "Attacks per ten": round(item["attacks_per_ten"], 3),
            "Attacks found": item["attacks_found"],
        })
    rows.sort(key=lambda row: row["Expert agreement"], reverse=True)
    return rows


def breadth_rows(sensitivity: dict) -> list[dict]:
    rows = []
    for item in sensitivity["comparison"]:
        if item["setting"] != "warm":
            continue
        rows.append({
            "Order": RANKING_LABELS.get(item["method"], item["method"]),
            "Expert agreement": round(item["expert_agreement"], 4),
            "Attacks found": item["attacks_found"],
        })
    return rows


def cluster_rows(unsupervised: dict) -> list[dict]:
    rows = []
    profiles = unsupervised["clustering"]["profiles"]
    for method in ("K-Means", "Ward CAH", "DBSCAN"):
        groups = sorted(profiles[method], key=lambda group: group["incidents"], reverse=True)
        if method == "DBSCAN":
            chosen = [group for group in groups if group["cluster"] != -1][:4]
            noise = [group for group in groups if group["cluster"] == -1]
            chosen.extend(noise)
        else:
            chosen = groups
        for group in chosen:
            incidents = group["incidents"]
            attacks = group["grade_counts"].get("TruePositive", 0)
            label = "noise" if group["cluster"] == -1 else str(group["cluster"])
            rows.append({
                "Method": method,
                "Group": label,
                "Incidents": incidents,
                "Organisations": group["organisations"],
                "Median alerts": group["median_alerts"],
                "Most common category": group["top_category"],
                "Category share": round(group["top_category_share"], 4),
                "Attack share": round(attacks / incidents, 4) if incidents else None,
            })
    return rows
