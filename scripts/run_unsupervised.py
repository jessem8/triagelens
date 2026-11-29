"""Describe GUIDE development clusters and measure DBSCAN novelty at a fixed review budget."""

import argparse
import hashlib
import json
import os
import platform
import sys
from importlib.metadata import version
from pathlib import Path

THREADS = 2
for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[variable] = str(THREADS)

import duckdb
import joblib
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import cut_tree, linkage
from scipy.sparse import issparse
from sklearn.cluster import DBSCAN, KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score
from sklearn.neighbors import NearestNeighbors
from threadpoolctl import threadpool_limits

from scripts.dbscan_novelty import dbscan_novelty
from scripts.evaluation_data import ranking_data
from scripts.prepare_guide import DEVELOPMENT_INCIDENTS, DEVELOPMENT_RANKS, GRADES, OUTPUTS, REFERENCE_AUDIT, ROOT, SEED
from scripts.preprocessing import feature_columns, make_preprocessor
from scripts.reproducibility import source_sha256

KEYS = ["OrgId", "IncidentId"]
FEATURES = feature_columns(include_impacted=False)
TP = "TruePositive"
FOLDS = tuple(range(5))
SAMPLE_SIZE = 8_000
SILHOUETTE_SIZE = 2_000
BATCH_SIZE = 25_000
K_VALUES = tuple(range(2, 11))
MIN_SAMPLES = (5, 10, 20)
EPS_QUANTILES = (0.75, 0.90)
MIN_DISTANCE = 1e-9
MIN_COVERAGE = 0.50
RANK_DISTANCE_DECIMALS = 10
REVIEW_BUDGET = 10
QUEUE_ORGS = 388
QUEUE_ROWS = 167_951
BOOTSTRAPS = 2_000


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sample_indices(length, cap):
    return np.sort(np.random.default_rng(SEED).choice(length, min(length, cap), replace=False))


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_development(data_root):
    audit = json.loads((ROOT / REFERENCE_AUDIT).read_text(encoding="utf-8"))
    path = data_root / DEVELOPMENT_INCIDENTS
    rank_path = data_root / DEVELOPMENT_RANKS
    with duckdb.connect(config={"threads": THREADS}) as db:
        development = db.read_parquet(str(path)).order("OrgId, IncidentId").df()
        require(not development[KEYS].isna().any().any() and not development.duplicated(KEYS).any(),
                "Development incident keys must be complete and unique.")
        require(set(development.validation_fold) == set(FOLDS)
                and set(development.time_partition) <= {"train", "test", "crosses_cutoff", "missing_timestamp"}
                and set(development.IncidentGrade) == set(GRADES), "Expected the scoped development incident table.")
        manifest = db.read_parquet(str(data_root / OUTPUTS["org"])).filter("org_partition = 'development'")
        expected_folds = manifest.df().set_index("OrgId").validation_fold
        require(expected_folds.index.is_unique and set(development.OrgId) == set(expected_folds.index)
                and development.OrgId.map(expected_folds).eq(development.validation_fold).all(),
                "Development organisations or folds disagree with the split manifest.")
        for partition, fold, orgs, rows, *support in audit["org_splits"]:
            if partition == "development":
                subset = development.loc[development.validation_fold.eq(fold)]
                require(len(subset) == rows and subset.OrgId.nunique() == orgs and
                        subset.IncidentGrade.value_counts().reindex(GRADES, fill_value=0).tolist() == support,
                        f"Development fold {fold} disagrees with the preparation audit.")

        ranking = ranking_data(db, output_root=data_root)
        candidates = ranking.candidates.project("OrgId, IncidentId, evaluation_split").df()
        history = ranking.fit_incidents.project("OrgId, IncidentId").df()
        keys = pd.MultiIndex.from_frame(development[KEYS])
        candidate_keys = pd.MultiIndex.from_frame(candidates[KEYS])
        history_keys = pd.MultiIndex.from_frame(history)
        require(len(candidates) == QUEUE_ROWS and candidates.OrgId.nunique() == QUEUE_ORGS
                and candidates.evaluation_split.eq("warm").all() and candidate_keys.is_unique,
                "The audited warm queue population changed.")
        require(history_keys.is_unique and not len(history_keys.intersection(candidate_keys))
                and len(history_keys.union(candidate_keys)) == len(keys)
                and keys.isin(history_keys.union(candidate_keys)).all(),
                "The queue history and candidates must partition the development incidents.")
        development["queue_candidate"] = keys.isin(candidate_keys)
    return development, {"incidents_sha256": sha256(path), "development_ranks_sha256": sha256(rank_path)}


def fit_geometry(rows):
    preprocess = make_preprocessor(include_impacted=False)
    encoded = preprocess.fit_transform(rows[FEATURES])
    pca = PCA(n_components=0.90, svd_solver="full")
    points = pca.fit_transform(encoded.toarray() if issparse(encoded) else encoded)
    require(points.shape[1] >= 2 and np.isfinite(points).all(), "PCA needs at least two finite components.")
    return preprocess, pca, points


def silhouette(points, labels):
    n_labels = len(np.unique(labels))
    return float(silhouette_score(points, labels)) if 2 <= n_labels < len(labels) else None


def density_search(points):
    subset = sample_indices(len(points), SILHOUETTE_SIZE)
    options = []
    eligible, fallback = None, None
    for n in MIN_SAMPLES:
        distances = NearestNeighbors(n_neighbors=n, algorithm="kd_tree").fit(points).kneighbors(points)[0][:, -1]
        positive = distances[distances > MIN_DISTANCE]
        values = np.quantile(positive, EPS_QUANTILES) if len(positive) else [MIN_DISTANCE]
        for eps in sorted(set(float(round(value, 10)) for value in values)):
            model = DBSCAN(eps=eps, min_samples=n, metric="euclidean", algorithm="kd_tree", n_jobs=1).fit(points)
            labels = model.labels_
            covered = labels != -1
            kept = subset[covered[subset]]
            score = silhouette(points[kept], labels[kept])
            record = {
                "min_samples": n, "eps": eps, "clusters": int(len(np.unique(labels[covered]))),
                "coverage": float(covered.mean()), "core_points": len(model.components_), "silhouette": score,
                "zero_distance_share": float((distances <= MIN_DISTANCE).mean()),
            }
            options.append(record)
            fallback_key = (record["coverage"], -n, -eps)
            if fallback is None or fallback_key > fallback[0]:
                fallback = (fallback_key, model, record)
            if score is not None and record["coverage"] >= MIN_COVERAGE:
                quality = (score, *fallback_key)
                if eligible is None or quality > eligible[0]:
                    eligible = (quality, model, record)
    _, model, selected = eligible or fallback
    return model, {"selected": selected, "selection": "silhouette" if eligible else "coverage fallback", "grid": options}


def cluster_profiles(rows, labels):
    records = []
    for label, group in rows.assign(cluster=labels).groupby("cluster", sort=True):
        category = group.dominant_category.value_counts()
        grades = group.IncidentGrade.value_counts().reindex(GRADES, fill_value=0)
        records.append({
            "cluster": int(label), "incidents": len(group), "organisations": group.OrgId.nunique(),
            "median_alerts": float(group.alert_count.median()), "median_evidence": float(group.evidence_count.median()),
            "median_duration_seconds": None if group.duration_seconds.isna().all() else float(group.duration_seconds.median()),
            "top_category": str(category.index[0]), "top_category_share": float(category.iloc[0] / len(group)),
            "grade_counts": {name: int(value) for name, value in grades.items()},
        })
    return sorted(records, key=lambda record: (-record["incidents"], record["cluster"]))


def describe_clusters(development):
    train = development.loc[development.validation_fold.ne(0)]
    sample = train.iloc[sample_indices(len(train), SAMPLE_SIZE)]
    _, pca, points = fit_geometry(sample)
    subset = sample_indices(len(sample), SILHOUETTE_SIZE)
    tree = linkage(points, method="ward")
    tree_labels = cut_tree(tree, n_clusters=list(K_VALUES)).T
    kmeans_labels, kmeans_grid, ward_grid = [], [], []
    for k, labels in zip(K_VALUES, tree_labels, strict=True):
        fit = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit(points)
        kmeans_labels.append(fit.labels_)
        kmeans_grid.append({"k": k, "inertia": float(fit.inertia_),
                            "silhouette": silhouette(points[subset], fit.labels_[subset])})
        ward_grid.append({"k": k, "silhouette": silhouette(points[subset], labels[subset])})

    selected_labels, selected_ks = {}, {}
    for name, grid, outcomes in (("K-Means", kmeans_grid, kmeans_labels), ("Ward CAH", ward_grid, tree_labels)):
        candidates = [(record["silhouette"], -record["k"], idx) for idx, record in enumerate(grid)
                      if record["silhouette"] is not None]
        require(bool(candidates), f"No valid silhouette for {name}.")
        idx = max(candidates)[2]
        selected_ks[name] = grid[idx]["k"]
        selected_labels[name] = outcomes[idx]
    density, search = density_search(points)
    selected_labels["DBSCAN"] = density.labels_
    return {
        "training_folds": [1, 2, 3, 4], "sample_incidents": len(sample),
        "sample_organisations": sample.OrgId.nunique(), "pca_components": int(pca.n_components_),
        "pca_variance": pca.explained_variance_ratio_.tolist(), "silhouette_sample": len(subset),
        "kmeans_grid": kmeans_grid, "ward_grid": ward_grid, "selected_k": selected_ks, "dbscan": search,
        "profiles": {name: cluster_profiles(sample, labels) for name, labels in selected_labels.items()},
    }, (points, tree, selected_labels)


def fit_novelty(history):
    normal = history.loc[history.IncidentGrade.ne(TP)]
    sample = normal.iloc[sample_indices(len(normal), SAMPLE_SIZE)]
    require(len(sample) >= max(MIN_SAMPLES), "Too few training non-attacks for DBSCAN.")
    preprocess, pca, points = fit_geometry(sample)
    model, search = density_search(points)
    return {"preprocess": preprocess, "pca": pca, "dbscan": model, "features": FEATURES}, {
        "history_incidents": len(history), "history_organisations": history.OrgId.nunique(),
        "normal_incidents": len(normal), "sample_incidents": len(sample), "sample_organisations": sample.OrgId.nunique(),
        "sample_grades": sample.IncidentGrade.value_counts().to_dict(), "pca_components": int(pca.n_components_),
        "pca_variance": float(pca.explained_variance_ratio_.sum()), "dbscan": search,
    }


def novelty_distances(bundle, rows):
    core = bundle["dbscan"].components_
    if not len(core):
        return np.full(len(rows), np.inf)
    nearest = NearestNeighbors(n_neighbors=1, algorithm="kd_tree").fit(core)
    scores = []
    for start in range(0, len(rows), BATCH_SIZE):
        features = rows.iloc[start:start + BATCH_SIZE][bundle["features"]]
        encoded = bundle["preprocess"].transform(features)
        points = bundle["pca"].transform(encoded.toarray() if issparse(encoded) else encoded)
        scores.append(nearest.kneighbors(points)[0][:, 0])
        if start == 0:
            examples = points[:512]
            np.testing.assert_array_equal(dbscan_novelty(bundle["dbscan"], examples),
                                          scores[-1][:len(examples)] > bundle["dbscan"].eps)
    return np.concatenate(scores)


def novelty_counts(rows):
    attack = rows.IncidentGrade.eq(TP)
    flags = rows.novel
    positives = int(attack.sum())
    negatives = len(rows) - positives
    caught = int((flags & attack).sum())
    false_alarms = int((flags & ~attack).sum())
    return {
        "incidents": len(rows), "organisations": rows.OrgId.nunique(), "attacks": positives, "other": negatives,
        "attacks_flagged": caught, "other_flagged": false_alarms, "flagged": caught + false_alarms,
        "attack_recall": caught / positives, "false_alarm_rate": false_alarms / negatives,
        "workload": float(flags.mean()),
    }


def score_fold(development, fold):
    history = development.loc[development.validation_fold.ne(fold) & ~development.queue_candidate]
    valid = development.loc[development.validation_fold.eq(fold)]
    require(not set(history.OrgId) & set(valid.OrgId), f"Fold {fold} leaks evaluation organisations.")
    bundle, fit = fit_novelty(history)
    scores = novelty_distances(bundle, valid)
    result = valid[[*KEYS, "validation_fold", "queue_candidate"]].assign(
        novelty_distance=scores, novel=scores > bundle["dbscan"].eps,
    )
    detector_counts = history.detector_ids.explode().value_counts()
    queue_rows = valid.loc[valid.queue_candidate]
    queue_frequencies = queue_rows.detector_ids.explode().map(detector_counts).fillna(0)
    result["detector_rarity"] = queue_frequencies.groupby(level=0).min()
    result["IncidentGrade"] = valid.IncidentGrade
    return result, {"fold": fold, "fit": fit, "metrics": novelty_counts(result)}


def queue_comparison(predictions, folds):
    queue = predictions.loc[predictions.queue_candidate].copy()
    require(len(queue) == QUEUE_ROWS and queue.OrgId.nunique() == QUEUE_ORGS
            and queue.detector_rarity.notna().all(), "Incomplete ranking comparison.")
    require(queue.groupby("OrgId").size().ge(REVIEW_BUDGET).all(), "A review queue has fewer than ten candidates.")
    queue["tie"] = [hashlib.md5(f"{SEED}:{org}:{incident}".encode(), usedforsecurity=False).hexdigest()
                    for org, incident in queue[KEYS].itertuples(index=False, name=None)]
    queue["attack"] = queue.IncidentGrade.eq(TP)

    def attacks_at_budget(column, ascending):
        top = queue.sort_values([column, "tie", "IncidentId"], ascending=[ascending, True, True])
        top = top.groupby("OrgId").head(REVIEW_BUDGET)
        by_org = top.groupby("OrgId").attack.agg(["sum", "size"])
        require(by_org["size"].eq(REVIEW_BUDGET).all(), "Each method needs ten scores per queue.")
        return by_org["sum"]

    def totals(hits):
        return {"attacks": int(hits.sum()), "non_attacks": int(REVIEW_BUDGET * len(hits) - hits.sum()),
                "attacks_per_ten": float(hits.mean())}

    rarity = attacks_at_budget("detector_rarity", True)
    all_have_core = all(row["fit"]["dbscan"]["selected"]["core_points"] for row in folds)
    result = {"queues": len(rarity), "candidates": len(queue), "review_budget": REVIEW_BUDGET,
              "rank_distance_decimals": RANK_DISTANCE_DECIMALS,
              "detector_rarity": totals(rarity), "dbscan_novelty": None, "paired_gain_per_ten": None,
              "paired_95_interval": None, "recommend_novelty": False}
    if all_have_core:
        queue["rank_distance"] = queue.novelty_distance.round(RANK_DISTANCE_DECIMALS)
        novelty = attacks_at_budget("rank_distance", False)
        require(novelty.index.equals(rarity.index), "The compared queues must match.")
        gains = (novelty - rarity).to_numpy()
        sampled = np.random.default_rng(SEED).choice(gains, size=(BOOTSTRAPS, len(gains)), replace=True).mean(axis=1)
        interval = np.quantile(sampled, [0.025, 0.975]).tolist()
        result.update(dbscan_novelty=totals(novelty), paired_gain_per_ten=float(gains.mean()),
                      paired_95_interval=interval, recommend_novelty=interval[0] > 0)
    return result


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(path)


def save_novelty_bundle(path, development, provenance):
    history = development.loc[~development.queue_candidate]
    bundle, fit = fit_novelty(history)
    bundle.update({"fit": fit, "provenance": provenance})
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".joblib.tmp")
    joblib.dump(bundle, temp, compress=3)
    reloaded = joblib.load(temp)
    probes = development.loc[development.queue_candidate].iloc[:512]
    np.testing.assert_array_equal(novelty_distances(bundle, probes), novelty_distances(reloaded, probes))
    temp.replace(path)
    return {"fit": fit, "sha256": sha256(path), "reload_rows": len(probes)}


def run(data_root, report_dir, artifact_dir, fold):
    development, hashes = read_development(data_root)
    provenance = {
        "seed": SEED, "thread_limit": THREADS, "python": sys.version.split()[0], "platform": platform.platform(),
        "packages": {name: version(name) for name in ("duckdb", "numpy", "pandas", "scikit-learn", "scipy", "matplotlib", "joblib")},
        "source_sha256": {name: source_sha256(ROOT / name) for name in (
            "scripts/run_unsupervised.py", "scripts/unsupervised_report.py", "scripts/preprocessing.py",
            "scripts/dbscan_novelty.py", "scripts/evaluation_data.py", "scripts/prepare_guide.py", "requirements.txt",
        )}, **hashes,
    }
    with threadpool_limits(limits=THREADS):
        if fold is not None:
            _, record = score_fold(development, fold)
            write_json(artifact_dir / f"fold_{fold}.json", record)
            print(f"Wrote fold {fold} reconciliation with {record['metrics']['incidents']:,} incidents.")
            return
        clustering, plots = describe_clusters(development)
        print("Finished K-Means, Ward CAH and DBSCAN cluster descriptions.", flush=True)
        predictions, folds = [], []
        for index in FOLDS:
            rows, result = score_fold(development, index)
            print(f"Scored development fold {index} on {len(rows):,} incidents.", flush=True)
            predictions.append(rows)
            folds.append(result)
        predictions = pd.concat(predictions).sort_index()
        require(predictions[KEYS].equals(development[KEYS]), "Every development incident needs one out-of-fold prediction.")
        comparison = queue_comparison(predictions, folds)
        bundle = save_novelty_bundle(artifact_dir / "novelty.joblib", development, provenance)
        with duckdb.connect(config={"threads": THREADS}) as db:
            output = artifact_dir / "novelty_predictions.parquet"
            pending = output.with_suffix(".parquet.tmp")
            db.from_df(predictions).write_parquet(str(pending), compression="zstd")
            pending.replace(output)
        metrics = {"provenance": provenance, "clustering": clustering, "anomaly": novelty_counts(predictions),
                   "folds": folds, "queue_comparison": comparison, "bundle": bundle}
        write_json(report_dir / "metrics.json", metrics)
        from scripts.unsupervised_report import write_report
        write_report(report_dir, metrics, plots)
        print(f"Part 5 complete for {len(predictions):,} development incidents and {comparison['queues']} queues.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=ROOT, help="Project folder containing the audited development exports.")
    parser.add_argument("--report-dir", type=Path, default=ROOT / "reports/05_unsupervised")
    parser.add_argument("--artifact-dir", type=Path, default=ROOT / "data/part5")
    parser.add_argument("--fold", type=int, choices=FOLDS, help="Reproduce one fold without rewriting the full report.")
    args = parser.parse_args()
    run(args.data_root, args.report_dir, args.artifact_dir, args.fold)


if __name__ == "__main__":
    main()
