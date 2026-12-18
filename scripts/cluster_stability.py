"""Check how the descriptive Part 5 clusters change across samples and starts."""

import argparse
import json
from pathlib import Path

from scripts.run_unsupervised import (
    DEVELOPMENT_INCIDENTS,
    FEATURES,
    KEYS,
    ROOT,
    SAMPLE_SIZE,
    SEED,
    cluster_profiles,
    fit_geometry,
    require,
    sample_indices,
    sha256,
)

import duckdb
import numpy as np
from scipy.cluster.hierarchy import cut_tree, linkage
from sklearn.cluster import DBSCAN, KMeans
from sklearn.metrics import adjusted_rand_score
from threadpoolctl import threadpool_limits

REPEAT_SEEDS = (43, 44, 45, 46, 47)
SHARED_SIZE = SAMPLE_SIZE // 2
TRAIN_FOLDS = (1, 2, 3, 4)
REPORT_DIR = ROOT / "reports/05_unsupervised"


def read_samples(data_root, expected_hash):
    path = data_root / DEVELOPMENT_INCIDENTS
    require(sha256(path) == expected_hash, "The development file differs from the Part 5 input.")
    with duckdb.connect(config={"threads": 1}) as db:
        columns = ", ".join([*KEYS, *FEATURES, "IncidentGrade"])
        data = db.read_parquet(str(path)).filter("validation_fold BETWEEN 1 AND 4")
        training = data.project(columns).order("OrgId, IncidentId").df()

    reference = sample_indices(len(training), SAMPLE_SIZE)
    shared = reference[sample_indices(SAMPLE_SIZE, SHARED_SIZE)]
    remainder = np.setdiff1d(np.arange(len(training)), reference)
    samples = {"reference": reference}
    for seed in REPEAT_SEEDS:
        replacement = np.random.default_rng(seed).choice(remainder, SAMPLE_SIZE - SHARED_SIZE, replace=False)
        samples[seed] = np.sort(np.concatenate([shared, replacement]))
    return {name: (training.iloc[indices].reset_index(drop=True), np.searchsorted(indices, shared))
            for name, indices in samples.items()}


def fit_labels(points, original, seed):
    k = original["selected_k"]
    density = original["dbscan"]["selected"]
    return {
        "K-Means": KMeans(n_clusters=k["K-Means"], n_init=10, random_state=seed).fit_predict(points),
        "Ward CAH": cut_tree(linkage(points, method="ward"), n_clusters=[k["Ward CAH"]]).ravel(),
        "DBSCAN": DBSCAN(
            eps=density["eps"], min_samples=density["min_samples"], algorithm="kd_tree", n_jobs=1,
        ).fit_predict(points),
    }


def compare(reference, repeat):
    reference_noise = reference == -1
    repeat_noise = repeat == -1
    shared_clusters = ~(reference_noise | repeat_noise)
    noise_union = int((reference_noise | repeat_noise).sum())
    # A one-cluster partition cannot show whether separate clusters survive.
    multiple_clusters = min(len(np.unique(reference[shared_clusters])), len(np.unique(repeat[shared_clusters]))) > 1
    return {
        "ari": round(float(adjusted_rand_score(reference, repeat)), 6),
        "ari_both_assigned": round(float(adjusted_rand_score(reference[shared_clusters], repeat[shared_clusters])), 6)
        if multiple_clusters else None,
        "both_assigned": int(shared_clusters.sum()),
        "noise_jaccard": round(int((reference_noise & repeat_noise).sum()) / noise_union, 6) if noise_union else None,
    }


def example_patterns(rows, labels, expected):
    # Report only repeated profiles, without detector identifiers, dates or row keys.
    patterns = rows[["dominant_category", "alert_count", "evidence_count"]].copy()
    patterns["alert_count"] = patterns.alert_count.clip(upper=4)
    patterns["evidence_count"] = patterns.evidence_count.clip(upper=10)
    profiles = []
    for name, assignment in labels.items():
        groups = cluster_profiles(rows, assignment)
        require(groups == expected[name], f"{name} profiles differ from the original Part 5 fit.")
        if name == "DBSCAN":
            assigned = [group for group in groups if group["cluster"] != -1]
            noise = [group for group in groups if group["cluster"] == -1]
            groups = assigned[:4] + noise
        for group in groups:
            common = patterns.loc[assignment == group["cluster"]].value_counts().sort_index()
            category, alerts, evidence = common.idxmax()
            count = int(common.max())
            profile = {"method": name, **group}
            profile["example"] = {
                "category": str(category), "alerts": "4+" if alerts == 4 else str(alerts),
                "evidence": "10+" if evidence == 10 else str(evidence), "matching_incidents": count,
            } if count >= 10 else None
            profiles.append(profile)
    return profiles


def run(data_root):
    report = json.loads((REPORT_DIR / "metrics.json").read_text(encoding="utf-8"))
    original = report["clustering"]
    incidents_sha256 = report["provenance"]["incidents_sha256"]
    samples = read_samples(data_root, incidents_sha256)
    reference, ref_idx = samples.pop("reference")
    with threadpool_limits(limits=1):
        _, pca, points = fit_geometry(reference)
        labels = fit_labels(points, original, SEED)
        initialisations = [
            {"seed": seed, "ari": compare(labels["K-Means"], KMeans(
                n_clusters=original["selected_k"]["K-Means"], n_init=10, random_state=seed,
            ).fit_predict(points))["ari"]}
            for seed in REPEAT_SEEDS
        ]
        repeats = []
        for seed, (rows, shared_idx) in samples.items():
            require(rows.iloc[shared_idx][KEYS].reset_index(drop=True)
                    .equals(reference.iloc[ref_idx][KEYS].reset_index(drop=True)), "Shared incident keys differ.")
            _, repeat_pca, repeat_points = fit_geometry(rows)
            for method, assignment in fit_labels(repeat_points, original, SEED).items():
                repeats.append({
                    "seed": seed, "method": method, "pca_components": int(repeat_pca.n_components_),
                    "clusters": len(set(assignment) - {-1}), "coverage": round(float((assignment != -1).mean()), 6),
                    **compare(labels[method][ref_idx], assignment[shared_idx]),
                })
    return {
        "training_folds": list(TRAIN_FOLDS), "incidents_sha256": incidents_sha256,
        "reference_seed": SEED, "fit_size": len(reference), "shared_size": len(ref_idx),
        "reference_pca_components": int(pca.n_components_),
        "reference_pca_variance": round(float(pca.explained_variance_ratio_.sum()), 6),
        "selected_k": original["selected_k"],
        "dbscan_eps": original["dbscan"]["selected"]["eps"],
        "dbscan_min_samples": original["dbscan"]["selected"]["min_samples"],
        "kmeans_initialisations": initialisations, "sample_repeats": repeats,
        "reference_profiles": example_patterns(reference, labels, original["profiles"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=ROOT)
    parser.add_argument("--report-dir", type=Path, default=REPORT_DIR)
    args = parser.parse_args()
    results = run(args.data_root)
    args.report_dir.mkdir(parents=True, exist_ok=True)
    (args.report_dir / "stability.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote cluster stability results to {args.report_dir}")


if __name__ == "__main__":
    main()
