"""Fit the Part 4 development models. Run from the repository root as a module."""

import argparse
import hashlib
import json
import os
import platform
import subprocess
import warnings
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from time import perf_counter

THREADS = 2
for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[variable] = str(THREADS)

import duckdb
import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn
from sklearn.exceptions import ConvergenceWarning
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import average_precision_score, f1_score, mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import GroupKFold
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC, LinearSVC
from threadpoolctl import threadpool_limits

from scripts.development_diagnostics import (
    BOOTSTRAP_DRAWS,
    MIN_CLOSED,
    MIN_CLOSING_ORGS,
    MIN_ERROR_ORGS,
    RISK_LIMIT,
    RISK_THRESHOLDS,
)
from scripts.evaluation_data import RIDGE_PREDICTORS, pair_evidence
from scripts.prepare_guide import GRADES, ROOT, SEED
from scripts.preprocessing import feature_columns, make_preprocessor, undersample
from scripts.reproducibility import pinned_versions, source_sha256, warn_version_drift

DEVELOPMENT = ROOT / "data/development/incidents.parquet"
RUN_DIR = ROOT / "data/part4/development"
EXPECTED_ROWS = 821_950
EXPECTED_ORGS_PER_FOLD = 915
FOLDS = tuple(range(5))
KEYS = ["OrgId", "IncidentId"]
TP = "TruePositive"
TARGETS = {"grade": tuple(sorted(GRADES)), "attack": ("Other", TP)}
BATCH_ROWS = 25_000
KNN_CAP = 16_000
RBF_CAP = 6_000
SMOKE_CAPS = {"knn": 4_000, "rbf_svm": 2_000}


@dataclass(frozen=True)
class Config:
    name: str
    family: str
    sampling: str = "all"
    class_weight: str | None = None
    include_impacted: bool = True
    cap: int | None = None
    c: float = 1.0
    k: int = 15
    weights: str = "uniform"
    gamma: float = 0.03


def benchmark_configs():
    configs = [Config("majority", "majority"), Config("detector_lookup", "detector_lookup")]
    for family in ("logistic", "linear_svm"):
        configs.extend([
            Config(f"{family}_unweighted", family),
            Config(f"{family}_balanced", family, class_weight="balanced"),
            Config(f"{family}_undersampled", family, sampling="balanced"),
            Config(f"{family}_no_impact", family, include_impacted=False),
        ])
    return configs + [
        Config("knn_k15_uniform", "knn", sampling="representative", cap=KNN_CAP),
        Config("knn_k31_uniform", "knn", sampling="representative", cap=KNN_CAP, k=31),
        Config("knn_k15_distance", "knn", sampling="representative", cap=KNN_CAP, weights="distance"),
        Config("knn_k15_balanced", "knn", sampling="balanced", cap=KNN_CAP),
        Config("rbf_c1_g003", "rbf_svm", sampling="representative", cap=RBF_CAP),
        Config("rbf_c3_g003", "rbf_svm", sampling="representative", cap=RBF_CAP, c=3.0),
        Config("rbf_c1_g01", "rbf_svm", sampling="representative", cap=RBF_CAP, gamma=0.1),
    ]


def file_sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def signature(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode("utf-8")).hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".tmp")
    pending.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    pending.replace(path)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_parquet(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".parquet.tmp")
    with duckdb.connect(config={"threads": THREADS}) as connection:
        connection.register("output_rows", rows)
        connection.execute("COPY output_rows TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(pending)])
    pending.replace(path)


def load_development(path):
    """Require a physically scoped development export, with one row per saved key."""
    with duckdb.connect(config={"threads": THREADS}) as connection:
        rows = connection.read_parquet(str(path)).order("OrgId, IncidentId").df()
    required = {
        *KEYS, *feature_columns(), "validation_fold", "time_partition", "IncidentGrade", "detector_ids",
        "first_event_at", "last_event_at", "missing_timestamp_count",
    }
    if required - set(rows.columns) or {"QueueRank", "false_alarm_rate"} & set(rows.columns):
        raise ValueError("Expected the scoped development incident export.")
    if rows[KEYS].isna().any().any() or rows.duplicated(KEYS).any() or len(rows) != EXPECTED_ROWS:
        raise ValueError("Development keys must be unique and complete.")
    if set(rows.validation_fold) != set(FOLDS) or rows.groupby("OrgId").validation_fold.nunique().max() != 1:
        raise ValueError("Every development organisation must have exactly one of the five folds.")
    if not rows.groupby("validation_fold").OrgId.nunique().eq(EXPECTED_ORGS_PER_FOLD).all():
        raise ValueError("Development folds have unexpected organisation counts.")
    if rows.time_partition.isna().any() or not set(rows.time_partition) <= {
        "train", "test", "crosses_cutoff", "missing_timestamp",
    }:
        raise ValueError("Unexpected time partition in development data.")
    if rows.IncidentGrade.isna().any() or set(rows.IncidentGrade) != set(GRADES):
        raise ValueError("Development grades must be complete.")
    return rows


def provenance(path):
    paths = [
        "scripts/train_supervised.py", "scripts/preprocessing.py", "scripts/prepare_guide.py",
        "scripts/evaluation_data.py", "scripts/development_diagnostics.py", "requirements.txt",
    ]
    warn_version_drift(pinned_versions(ROOT / "requirements.txt"), "requirements.txt")
    revision = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False,
    )
    return {
        "git_head": revision.stdout.strip() if revision.returncode == 0 else None,
        "source_sha256": {name: source_sha256(ROOT / name) for name in paths},
        "data_sha256": file_sha256(path),
        "environment": {
            "python": platform.python_version(), "platform": platform.platform(),
            "duckdb": duckdb.__version__, "numpy": np.__version__, "pandas": pd.__version__,
            "scipy": scipy.__version__, "scikit_learn": sklearn.__version__, "joblib": joblib.__version__,
            "threads": THREADS,
        },
        "seed": SEED,
    }


def outcome(rows, target):
    return rows.IncidentGrade if target == "grade" else rows.IncidentGrade.where(rows.IncidentGrade.eq(TP), "Other")


def sample_fit(rows, target, config):
    labels = outcome(rows, target)
    if config.sampling == "balanced" and config.cap is None:
        return undersample(rows.assign(_target=labels), target="_target", seed=SEED).drop(columns="_target")
    if config.cap is None or len(rows) <= config.cap:
        return rows
    counts = labels.value_counts().sort_index()
    if config.sampling == "balanced":
        sizes = pd.Series(min(counts.min(), config.cap // len(counts)), index=counts.index)
    else:
        expected = counts * (config.cap / len(rows))
        sizes = np.floor(expected).astype(int)
        remaining = config.cap - int(sizes.sum())
        largest_remainders = (expected - sizes).sort_values(ascending=False, kind="stable").index[:remaining]
        sizes.loc[largest_remainders] += 1
    samples = [rows.loc[labels.eq(label)].sample(n=int(size), random_state=SEED) for label, size in sizes.items()]
    return pd.concat(samples).sort_index()


def make_classifier(config):
    prepare = make_preprocessor(include_impacted=config.include_impacted)
    if config.family == "logistic":
        classifier = LogisticRegression(C=config.c, max_iter=400, class_weight=config.class_weight)
    elif config.family == "linear_svm":
        classifier = LinearSVC(C=config.c, dual=False, max_iter=2_000, class_weight=config.class_weight)
    elif config.family == "knn":
        prepare.set_params(sparse_threshold=0)
        classifier = KNeighborsClassifier(n_neighbors=config.k, weights=config.weights, algorithm="brute", n_jobs=THREADS)
    elif config.family == "rbf_svm":
        prepare.set_params(sparse_threshold=0)
        classifier = SVC(C=config.c, gamma=config.gamma, kernel="rbf", decision_function_shape="ovr", cache_size=256)
    else:
        raise ValueError(f"Unknown classifier {config.family}")
    return Pipeline([("prepare", prepare), ("classifier", classifier)])


def fit_classifier(rows, target, config):
    """Fit only on the supplied, optionally sampled training incidents."""
    sampled = sample_fit(rows, target, config)
    columns = feature_columns(include_impacted=config.include_impacted)
    model = make_classifier(config)
    start = perf_counter()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ConvergenceWarning)
        model.fit(sampled[columns], outcome(sampled, target))
    estimator = model["classifier"]
    if tuple(model.classes_) != TARGETS[target]:
        raise ValueError(f"{config.name} training cohort did not contain every {target} class.")
    stats = {
        "fit_seconds": perf_counter() - start,
        "fit_rows": len(sampled),
        "fit_orgs": sampled.OrgId.nunique(),
        "fit_support": outcome(sampled, target).value_counts().to_dict(),
        "fit_iterations": np.asarray(estimator.n_iter_).tolist() if hasattr(estimator, "n_iter_") else None,
        "convergence_warnings": [str(w.message) for w in caught if issubclass(w.category, ConvergenceWarning)],
        "other_fit_warnings": [str(w.message) for w in caught if not issubclass(w.category, ConvergenceWarning)],
    }
    return model, sampled, stats


def score_classifier(model, features, *, deduplicate=False):
    """Score every input, reusing computations for identical feature vectors within a batch."""
    score_type = "probability" if hasattr(model, "predict_proba") else "decision_margin"
    if isinstance(model["classifier"], SVC) and len(model.classes_) > 2:
        score_type = "ovr_decision_score"
    scored, predictions, scores = 0, [], []
    for start in range(0, len(features), BATCH_ROWS):
        batch = features.iloc[start:start + BATCH_ROWS]
        if deduplicate:
            groups = batch.groupby(list(batch.columns), sort=False, dropna=False, observed=True).ngroup()
            _, first, inverse = np.unique(groups.to_numpy(), return_index=True, return_inverse=True)
            batch = batch.iloc[first]
        scored += len(batch)
        if score_type == "probability":
            batch_scores = model.predict_proba(batch)
            batch_predictions = model.classes_[batch_scores.argmax(axis=1)]
        else:
            batch_scores = model.decision_function(batch)
            if batch_scores.ndim == 1:
                batch_scores = np.column_stack((-batch_scores, batch_scores))
            batch_predictions = model.predict(batch)
        if deduplicate:
            batch_scores, batch_predictions = batch_scores[inverse], batch_predictions[inverse]
        scores.append(batch_scores)
        predictions.append(batch_predictions)
    return np.concatenate(predictions), np.concatenate(scores), score_type, scored


def score_comparator(fit, valid, target, family):
    classes = TARGETS[target]
    labels = outcome(fit, target)
    start = perf_counter()
    counts = labels.value_counts().reindex(classes, fill_value=0)
    reference = counts.to_numpy() / len(fit)
    if family == "detector_lookup":
        by_detector = pd.crosstab(fit.dominant_detector, labels, normalize="index").reindex(columns=classes, fill_value=0)
    elapsed = perf_counter() - start
    start = perf_counter()
    scores = np.broadcast_to(reference, (len(valid), len(classes)))
    score_type = "fit_class_frequency"
    if family == "detector_lookup":
        scores = by_detector.reindex(valid.dominant_detector).fillna(counts / len(fit)).to_numpy()
        score_type = "fit_detector_class_frequency"
    predictions = np.asarray(classes)[scores.argmax(axis=1)]
    return predictions, scores, score_type, {
        "fit_seconds": elapsed,
        "score_seconds": perf_counter() - start,
        "fit_rows": len(fit),
        "fit_orgs": fit.OrgId.nunique(),
        "fit_support": counts.to_dict(),
        "convergence_warnings": [],
        "other_fit_warnings": [],
        "fit_iterations": None,
        "computed_score_rows": len(valid),
    }


def fit_and_score(fit, valid, target, config, *, allow_org_overlap=False):
    if not allow_org_overlap and set(fit.OrgId) & set(valid.OrgId):
        raise ValueError("A development grading fold shares fit and validation organisations.")
    if config.family in {"majority", "detector_lookup"}:
        predictions, scores, score_type, stats = score_comparator(fit, valid, target, config.family)
        sampled = fit
    else:
        model, sampled, stats = fit_classifier(fit, target, config)
        columns = feature_columns(include_impacted=config.include_impacted)
        start = perf_counter()
        predictions, scores, score_type, computed = score_classifier(
            model, valid[columns], deduplicate=config.family in {"knn", "rbf_svm"},
        )
        stats["score_seconds"] = perf_counter() - start
        stats["computed_score_rows"] = computed
    result = valid[KEYS].copy()
    result["configuration"] = config.name
    result["target"] = target
    result["fold"] = valid.validation_fold
    result["truth"] = outcome(valid, target)
    result["prediction"] = predictions
    result["class_order"] = "|".join(TARGETS[target])
    result["score_type"] = score_type
    result["alert_count"] = valid.alert_count
    result["known_dominant_detector"] = (
        valid.dominant_detector.ne("__missing__") & valid.dominant_detector.isin(sampled.dominant_detector)
    )
    for i, label in enumerate(TARGETS[target]):
        result[f"score_{label}"] = scores[:, i]
    stats.update({
        "available_fit_rows": len(fit),
        "available_fit_orgs": fit.OrgId.nunique(),
        "available_fit_support": outcome(fit, target).value_counts().to_dict(),
        "validation_rows": len(valid),
        "validation_orgs": valid.OrgId.nunique(),
        "validation_support": outcome(valid, target).value_counts().to_dict(),
        "class_order": list(TARGETS[target]),
        "score_type": score_type,
    })
    return result, stats


def database_path(directory, target, config, fold):
    return directory / "oof" / target / config / f"fold_{fold}.parquet"


def run_smoke(rows, directory, evidence):
    fit = rows.loc[rows.validation_fold.ne(0)].sample(n=15_000, random_state=SEED).sort_index()
    valid = rows.loc[rows.validation_fold.eq(0)].sample(n=5_000, random_state=SEED).sort_index()
    results = {}
    names = {"logistic_unweighted", "linear_svm_unweighted", "knn_k15_uniform", "rbf_c1_g003"}
    for config in benchmark_configs():
        if config.name not in names:
            continue
        config = replace(config, cap=SMOKE_CAPS.get(config.family))
        predictions, stats = fit_and_score(fit, valid, "grade", config)
        stats["config"] = asdict(config)
        stats["macro_f1"] = f1_score(
            predictions.truth, predictions.prediction, labels=TARGETS["grade"], average="macro", zero_division=0,
        )
        results[config.name] = stats
        print(f"smoke {config.name}: fit {stats['fit_seconds']:.2f}s, score {stats['score_seconds']:.2f}s", flush=True)
    write_json(directory / "smoke.json", {
        "scope": "Partial development smoke only. Fold 0 validation sample; no selection metrics.",
        "provenance": evidence, "sampled_fit_rows": len(fit), "sampled_validation_rows": len(valid),
        "results": results,
    })


def run_benchmark(rows, directory, evidence):
    smoke = read_json(directory / "smoke.json")
    safety = read_json(directory / "safety.json")
    for stage in (smoke, safety):
        if stage["provenance"]["data_sha256"] != evidence["data_sha256"]:
            raise ValueError("Run the smoke and independent safety stages on this development export first.")
    configs = benchmark_configs()
    manifest = {
        "scope": "Full five-fold development comparison. Each configuration scores every incident once.",
        "provenance": evidence,
        "configs": [asdict(config) for config in configs],
        "targets": {target: list(labels) for target, labels in TARGETS.items()},
        "validation_folds": {str(fold): int(rows.validation_fold.eq(fold).sum()) for fold in FOLDS},
        "batch_rows": BATCH_ROWS,
        "sampling_budget": "Local smoke scored 5,000 rows in under one second for each sampled family. "
                           "The full comparison uses larger fixed train caps, emits every validation row, "
                           "and reuses scores for exact feature duplicates within each batch.",
    }
    fingerprint = signature({**manifest, "provenance": {k: v for k, v in evidence.items() if k != "git_head"}})
    manifest["fingerprint"] = fingerprint
    manifest["smoke_sha256"] = file_sha256(directory / "smoke.json")
    manifest["safety_protocol_sha256"] = safety["frozen"]["protocol_sha256"]
    write_json(directory / "benchmark_manifest.json", manifest)
    for target in TARGETS:
        for fold in FOLDS:
            fit = rows.loc[rows.validation_fold.ne(fold)]
            valid = rows.loc[rows.validation_fold.eq(fold)]
            for config in configs:
                path = database_path(directory, target, config.name, fold)
                metadata = path.with_suffix(".json")
                if (
                    path.is_file() and metadata.is_file()
                    and read_json(metadata).get("fingerprint") == fingerprint
                    and read_json(metadata).get("oof_sha256") == file_sha256(path)
                ):
                    continue
                predictions, stats = fit_and_score(fit, valid, target, config)
                write_parquet(path, predictions)
                write_json(metadata, {
                    **stats, "fold": fold, "target": target, "configuration": config.name,
                    "fingerprint": fingerprint, "oof_sha256": file_sha256(path), "git_head": evidence["git_head"],
                })
                print(f"{target} fold {fold} {config.name}: {len(valid):,} rows, "
                      f"fit {stats['fit_seconds']:.2f}s, score {stats['score_seconds']:.2f}s", flush=True)


def save_bundle(path, payload, check):
    """Reload a local trusted artifact and check predictions before accepting it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".joblib.tmp")
    joblib.dump(payload, pending, compress=3)
    reloaded = joblib.load(pending)
    check(payload, reloaded)
    pending.replace(path)


def risk_metrics(rows, probability, cutoff):
    groups, orgs = pd.factorize(rows.OrgId, sort=True)
    closed = probability <= cutoff
    missed = closed & outcome(rows, "attack").eq(TP).to_numpy()
    closed_by_org = np.bincount(groups[closed], minlength=len(orgs))
    errors_by_org = np.bincount(groups[missed], minlength=len(orgs))
    closures, errors = int(closed.sum()), int(missed.sum())
    closing_orgs = int(np.count_nonzero(closed_by_org))
    error_orgs = int(np.count_nonzero(errors_by_org))
    upper = None
    if closures >= MIN_CLOSED and closing_orgs >= MIN_CLOSING_ORGS and error_orgs >= MIN_ERROR_ORGS:
        rng = np.random.default_rng(SEED)
        draw = rng.integers(len(orgs), size=(BOOTSTRAP_DRAWS, len(orgs)))
        denominators = closed_by_org[draw].sum(axis=1)
        numerators = errors_by_org[draw].sum(axis=1)
        # A bootstrap draw with no closures carries no evidence about the rate.
        risk = np.divide(numerators, denominators, where=denominators > 0, out=np.ones(BOOTSTRAP_DRAWS))
        upper = float(np.quantile(risk, 0.95))
    return {
        "cutoff": cutoff,
        "incidents": len(rows),
        "organisations": len(orgs),
        "closed": closures,
        "true_positives_closed": errors,
        "workload_reduction": closures / len(rows),
        "closing_organisations": closing_orgs,
        "largest_organisation_closure_share": float(closed_by_org.max() / closures) if closures else None,
        "error_organisations": error_orgs,
        "risk": errors / closures if closures else None,
        "one_sided_95_upper": upper,
        "qualifies": upper is not None and upper <= RISK_LIMIT and errors / closures <= RISK_LIMIT,
    }


def calibrated_scores(model, calibrator, inputs):
    margin = model.decision_function(inputs).reshape(-1, 1)
    return calibrator.predict_proba(margin)[:, list(calibrator.classes_).index(TP)]


def run_safety(rows, directory, evidence):
    """Select a binary model and freeze a closure rule before the risk check."""
    names = ("fit_selection", "probability_calibration", "threshold_selection", "risk_check")
    rng = np.random.default_rng(SEED)
    orgs = rng.permutation(np.sort(rows.OrgId.unique()))
    fit_end, calibration_size = int(0.55 * len(orgs)), int(0.15 * len(orgs))
    role_orgs = np.split(orgs, [fit_end, fit_end + calibration_size, fit_end + 2 * calibration_size])
    cohorts = [rows.loc[rows.OrgId.isin(org_cohort)] for org_cohort in role_orgs]
    fit, calibration, threshold, risk = cohorts
    candidates = [Config(f"safety_logistic_c{c}", "logistic", c=c, include_impacted=False) for c in (0.1, 1.0)]
    protocol = {
        "historical_exposure": (
            "Historical development probes saw some outcomes from these organisations. "
            "The new broad comparison is kept separate from the new safety choices."
        ),
        "provenance": evidence,
        "organisation_assignment": "Sort OrgId, shuffle with numpy.default_rng(42). First floor(55%) fit; "
                                   "next floor(15%) calibration, next floor(15%) threshold, remainder risk.",
        "role_org_assignment_sha256": signature({name: [int(v) for v in org_list]
                                                  for name, org_list in zip(names, role_orgs, strict=True)}),
        "cohorts": {name: {"incidents": len(cohort), "organisations": cohort.OrgId.nunique()}
                    for name, cohort in zip(names, cohorts, strict=True)},
        "inner_selection": "Mean TP average precision across three grouped fit folds; smaller C breaks ties.",
        "candidates": [asdict(config) for config in candidates],
        "calibration": "Logistic sigmoid of the fitted binary classifier decision score on calibration organisations.",
        "threshold_grid": list(RISK_THRESHOLDS),
        "risk_limit": RISK_LIMIT,
        "bootstrap": {"draws": BOOTSTRAP_DRAWS, "unit": "whole organisation", "upper_quantile": 0.95},
        "minimum_closed": MIN_CLOSED,
        "minimum_closing_organisations": MIN_CLOSING_ORGS,
        "minimum_error_organisations_for_bootstrap": MIN_ERROR_ORGS,
        "selection_rule": "Use maximum observed closure count among qualifying cutoffs, smaller cutoff on ties. "
                          "Then check the fixed cutoff against the same gates on separate risk organisations.",
        "fallback": "When no selection cutoff qualifies, check 0.01 as a diagnostic only and disable auto-close.",
        "final_confirmation": "pending",
    }
    write_json(directory / "safety_protocol.json", protocol)
    if len(set().union(*(set(org_set) for org_set in role_orgs))) != sum(map(len, role_orgs)):
        raise ValueError("Safety cohorts share organisations.")
    split = GroupKFold(n_splits=3, shuffle=True, random_state=SEED)
    fold_indices = list(split.split(fit, groups=fit.OrgId))
    columns = feature_columns(include_impacted=False)
    inner = {}
    for config in candidates:
        scores = []
        for train_idx, valid_idx in fold_indices:
            train, valid = fit.iloc[train_idx], fit.iloc[valid_idx]
            candidate, _, stats = fit_classifier(train, "attack", config)
            score = candidate.decision_function(valid[columns])
            scores.append({
                "average_precision": float(average_precision_score(outcome(valid, "attack").eq(TP), score)),
                "validation_rows": len(valid),
                "validation_orgs": valid.OrgId.nunique(),
                **stats,
            })
        inner[config.name] = scores
    selected = max(
        candidates, key=lambda config: (np.mean([row["average_precision"] for row in inner[config.name]]), -config.c),
    )
    classifier, _, fit_stats = fit_classifier(fit, "attack", selected)
    calibration_input = classifier.decision_function(calibration[columns]).reshape(-1, 1)
    start = perf_counter()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ConvergenceWarning)
        calibrator = LogisticRegression(C=1e6, max_iter=400).fit(calibration_input, outcome(calibration, "attack"))
    calibration_stats = {
        "fit_seconds": perf_counter() - start,
        "fit_iterations": calibrator.n_iter_.tolist(),
        "fit_warnings": [str(w.message) for w in caught],
        "support": outcome(calibration, "attack").value_counts().to_dict(),
    }
    threshold_scores = calibrated_scores(classifier, calibrator, threshold[columns])
    threshold_results = [risk_metrics(threshold, threshold_scores, cutoff) for cutoff in RISK_THRESHOLDS]
    qualifying = [result for result in threshold_results if result["qualifies"]]
    selected_cutoff = (
        max(qualifying, key=lambda result: (result["closed"], -result["cutoff"]))["cutoff"] if qualifying else None
    )
    diagnostic_cutoff = selected_cutoff if selected_cutoff is not None else 0.01
    frozen = {
        "protocol_sha256": signature(protocol),
        "config": asdict(selected),
        "cutoff_selected": selected_cutoff,
        "risk_check_cutoff": diagnostic_cutoff,
        "diagnostic_only": selected_cutoff is None,
    }
    pending_bundle = directory / "bundles" / "safety_frozen.joblib"
    payload = {
        "model": classifier, "calibrator": calibrator,
        "feature_columns": columns, "feature_dtypes": {name: str(fit[name].dtype) for name in columns},
        "class_order": list(classifier.classes_), "calibration_class_order": list(calibrator.classes_),
        "frozen_policy": frozen, "provenance": evidence,
    }
    check_examples = calibration[columns].iloc[:512]

    def check(before, after):
        np.testing.assert_array_equal(before["model"].predict(check_examples), after["model"].predict(check_examples))
        np.testing.assert_array_equal(
            calibrated_scores(before["model"], before["calibrator"], check_examples),
            calibrated_scores(after["model"], after["calibrator"], check_examples),
        )

    save_bundle(pending_bundle, payload, check)
    frozen["bundle_sha256_before_risk"] = file_sha256(pending_bundle)
    write_json(directory / "safety_frozen.json", frozen)
    # The risk cohort can assess only this serialized classifier, calibrator and cutoff.
    reloaded = joblib.load(pending_bundle)
    risk_scores = calibrated_scores(reloaded["model"], reloaded["calibrator"], risk[columns])
    risk_result = risk_metrics(risk, risk_scores, diagnostic_cutoff)
    dev_qualified = selected_cutoff is not None and risk_result["qualifies"]
    payload["development_qualified_cutoff"] = selected_cutoff if dev_qualified else None
    payload["active_cutoff"] = None  # Deployment needs the separate final confirmation.
    bundle = directory / "bundles" / "safety.joblib"
    save_bundle(bundle, payload, check)
    write_json(directory / "safety.json", {
        "provenance": evidence, "protocol": protocol, "inner_results": inner, "fit": fit_stats,
        "calibration": calibration_stats, "frozen": frozen, "threshold_selection": threshold_results,
        "risk_check": risk_result, "development_qualified": dev_qualified,
        "default_action": "analyst_review", "bundle_sha256": file_sha256(bundle), "reload_check_rows": len(check_examples),
    })
    print(f"safety: selected cutoff {selected_cutoff}, risk check {risk_result['closed']:,} proposed "
          f"closures at {diagnostic_cutoff}, development qualified {dev_qualified}", flush=True)


def ridge_metrics(truth, prediction):
    return {
        "mae": float(mean_absolute_error(truth, prediction)),
        "rmse": float(root_mean_squared_error(truth, prediction)),
        "r2": float(r2_score(truth, prediction)),
    }


def run_ridge(path, directory, evidence):
    records, predictions = [], []
    with duckdb.connect(config={"threads": THREADS}) as connection:
        development = connection.read_parquet(str(path))
        for fold in FOLDS:
            fit = pair_evidence(development.filter(f"validation_fold <> {fold}")).filter("incident_count >= 5").df()
            valid = pair_evidence(development.filter(f"validation_fold = {fold}")).filter("incident_count >= 5").df()
            fit = fit.sort_values(["OrgId", "DetectorId"])
            valid = valid.sort_values(["OrgId", "DetectorId"])
            if set(fit.OrgId) & set(valid.OrgId):
                raise ValueError("Ridge pair cohorts overlap by organisation.")
            model = Pipeline([
                ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
                ("scale", StandardScaler()), ("ridge", Ridge(alpha=1.0)),
            ])
            start = perf_counter()
            model.fit(fit[RIDGE_PREDICTORS], fit.false_alarm_rate)
            fit_seconds = perf_counter() - start
            start = perf_counter()
            estimated = model.predict(valid[RIDGE_PREDICTORS])
            score_seconds = perf_counter() - start
            fit_mean = float(fit.false_alarm_rate.mean())
            base = np.full(len(valid), fit_mean)
            records.append({
                "fold": fold, "fit_pairs": len(fit), "validation_pairs": len(valid),
                "fit_orgs": fit.OrgId.nunique(), "validation_orgs": valid.OrgId.nunique(),
                "fit_mean": fit_mean, "fit_seconds": fit_seconds, "score_seconds": score_seconds,
                "ridge": ridge_metrics(valid.false_alarm_rate, estimated),
                "fit_mean_baseline": ridge_metrics(valid.false_alarm_rate, base),
            })
            predictions.append(valid[["OrgId", "DetectorId", "incident_count", "false_alarm_rate"]].assign(
                fold=fold, ridge_prediction=estimated, fit_mean_prediction=base,
            ))
    oof = pd.concat(predictions, ignore_index=True)
    if oof.duplicated(["OrgId", "DetectorId"]).any():
        raise ValueError("Ridge OOF pairs must appear only once.")
    write_parquet(directory / "ridge_oof.parquet", oof)
    write_json(directory / "ridge.json", {
        "provenance": evidence, "minimum_incidents": 5, "alpha": 1.0, "predictors": RIDGE_PREDICTORS,
        "folds": records, "pooled_pairs": len(oof),
        "pooled": {
            "ridge": ridge_metrics(oof.false_alarm_rate, oof.ridge_prediction),
            "fit_mean_baseline": ridge_metrics(oof.false_alarm_rate, oof.fit_mean_prediction),
        },
    })
    print(f"Ridge: {len(oof):,} supported validation pairs across five folds.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("smoke", "safety", "benchmark", "ridge", "all"))
    parser.add_argument("--data", type=Path, default=DEVELOPMENT)
    parser.add_argument("--output-dir", type=Path, default=RUN_DIR)
    args = parser.parse_args()
    rows = load_development(args.data)
    evidence = provenance(args.data)
    with threadpool_limits(limits=THREADS):
        if args.stage in ("smoke", "all"):
            run_smoke(rows, args.output_dir, evidence)
        if args.stage in ("safety", "all"):
            run_safety(rows, args.output_dir, evidence)
        if args.stage in ("benchmark", "all"):
            run_benchmark(rows, args.output_dir, evidence)
        if args.stage in ("ridge", "all"):
            run_ridge(args.data, args.output_dir, evidence)


if __name__ == "__main__":
    main()
