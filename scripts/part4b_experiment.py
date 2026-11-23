"""Run the Part 4b development comparison fixed in docs/part4b_protocol.md.

Run from the repository root as a module. Development data only: the reserved
holdout is never read. Big outputs go to data/part4b/ (ignored by git); the small
summary goes to reports/04b_supervised/metrics.json.
"""

import argparse
import ctypes
import sys
import warnings
from pathlib import Path
from time import perf_counter

from scripts.train_supervised import (
    DEVELOPMENT, FOLDS, KEYS, TARGETS, Config, file_sha256, fit_and_score, load_development, provenance,
    read_json, ridge_metrics, score_comparator, signature, write_json, write_parquet,
)

import duckdb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.exceptions import ConvergenceWarning
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, LogisticRegression, Ridge
from sklearn.metrics import confusion_matrix, f1_score, recall_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, PolynomialFeatures, StandardScaler
from sklearn.svm import LinearSVC
from sklearn.tree import DecisionTreeClassifier
from threadpoolctl import threadpool_limits

from scripts.evaluation_data import RIDGE_PREDICTORS, pair_evidence
from scripts.part4b_features import (
    CATEGORY_FEATURES, COUNT_FEATURES, FEATURES, INNER_FOLDS, RATE_FEATURES, SMOOTHING,
    detector_false_alarm_rates, fold_features,
)
from scripts.prepare_guide import ROOT, SEED
from scripts.preprocessing import feature_columns, make_preprocessor
from scripts.reproducibility import recorded_versions, source_sha256, warn_version_drift

CLASSES = TARGETS["grade"]
RUN_DIR = ROOT / "data/part4b"
REPORT_DIR = ROOT / "reports/04b_supervised"
PART4_DIR = ROOT / "data/part4/development"
TARGET_F1 = 0.60
MIN_WINS = 4
LOOKUP_TOLERANCE = 1e-9
MIN_PAIR_INCIDENTS = 5
REFERENCES = ("detector_lookup", "p4_linear_svm_balanced")
CANDIDATES = (
    "linear_svm_det256", "logistic_rates", "linear_svm_rates", "tree_d8", "tree_d12",
    "forest", "hgb_l31", "hgb_l63",
)
REGRESSORS = ("fit_mean", "ridge", "linear", "polynomial_d2", "linear_detector_rate")
SOURCES = (
    "scripts/part4b_experiment.py", "scripts/part4b_features.py", "scripts/train_supervised.py",
    "scripts/preprocessing.py", "scripts/evaluation_data.py",
)


def peak_memory_mb():
    """Peak resident memory of this process in MiB (None if unknown)."""
    if sys.platform == "win32":
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in (
                    "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                    "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
                )
            ]

        kernel = ctypes.WinDLL("kernel32")
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        psapi = ctypes.WinDLL("psapi")
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        if psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return counters.PeakWorkingSetSize / 2**20
        return None
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def rates_preprocessor():
    counts = Pipeline([
        ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
        ("log", FunctionTransformer(np.log1p, feature_names_out="one-to-one")),
        ("scale", StandardScaler()),
    ])
    rates = Pipeline([
        ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
        ("scale", StandardScaler()),
    ])
    category = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    return ColumnTransformer(
        [("counts", counts, COUNT_FEATURES), ("rates", rates, RATE_FEATURES), ("category", category, CATEGORY_FEATURES)],
        remainder="drop", sparse_threshold=0,
    )


def candidate(name, threads):
    """Return (pipeline, input kind). 'raw' uses the Part 4 columns, 'rates' the fold features."""
    if name == "linear_svm_det256":
        classifier = LinearSVC(C=1.0, dual=False, max_iter=2_000, class_weight="balanced")
        return Pipeline([("prepare", make_preprocessor(max_detector_categories=256)), ("classifier", classifier)]), "raw"
    models = {
        "logistic_rates": LogisticRegression(C=1.0, max_iter=400, class_weight="balanced"),
        "linear_svm_rates": LinearSVC(C=1.0, dual=False, max_iter=2_000, class_weight="balanced"),
        "tree_d8": DecisionTreeClassifier(max_depth=8, min_samples_leaf=100, class_weight="balanced", random_state=SEED),
        "tree_d12": DecisionTreeClassifier(max_depth=12, min_samples_leaf=100, class_weight="balanced", random_state=SEED),
        "forest": RandomForestClassifier(
            n_estimators=100, max_depth=16, min_samples_leaf=20, max_samples=0.25, max_features="sqrt",
            class_weight="balanced", n_jobs=threads, random_state=SEED,
        ),
        "hgb_l31": HistGradientBoostingClassifier(
            learning_rate=0.1, max_iter=200, max_leaf_nodes=31, early_stopping=False,
            class_weight="balanced", random_state=SEED,
        ),
        "hgb_l63": HistGradientBoostingClassifier(
            learning_rate=0.1, max_iter=200, max_leaf_nodes=63, early_stopping=False,
            class_weight="balanced", random_state=SEED,
        ),
    }
    return Pipeline([("prepare", rates_preprocessor()), ("classifier", models[name])]), "rates"


def describe(name, threads):
    if name == "detector_lookup":
        return "Part 4 detector lookup"
    if name == "p4_linear_svm_balanced":
        return "Part 4 linear_svm_balanced, 64 detectors"
    model, kind = candidate(name, threads)
    params = model["classifier"].get_params()
    params.pop("n_jobs", None)
    return {"inputs": kind, "model": type(model["classifier"]).__name__, "params": {k: repr(v) for k, v in params.items()}}


def macro_f1(truth, prediction):
    return float(f1_score(truth, prediction, labels=list(CLASSES), average="macro", zero_division=0))


def fingerprint(evidence, threads, stage):
    return signature({
        "stage": stage,
        "sources": {name: source_sha256(ROOT / name) for name in SOURCES},
        "data_sha256": evidence["data_sha256"],
        "environment": {k: v for k, v in evidence["environment"].items() if k not in ("platform", "threads")},
        "seed": SEED, "smoothing": SMOOTHING, "inner_folds": INNER_FOLDS,
        "models": {name: describe(name, threads) for name in (*REFERENCES, *CANDIDATES)} if stage == "grade" else REGRESSORS,
    })


def part4_lookup_scores(part4_dir):
    evaluation = read_json(part4_dir / "evaluation.json")
    folds = evaluation["targets"]["grade"]["configurations"]["detector_lookup"]["folds"]
    return {record["fold"]: record["macro_f1"] for record in folds}


def run_grade_fold(rows, fold, threads, expected_lookup):
    fit = rows.loc[rows.validation_fold.ne(fold)]
    valid = rows.loc[rows.validation_fold.eq(fold)]
    if set(fit.OrgId) & set(valid.OrgId):
        raise ValueError("Fit and validation organisations overlap.")
    truth = valid.IncidentGrade.to_numpy()
    output = valid[KEYS].assign(fold=fold, truth=truth).reset_index(drop=True)
    record = {"fold": fold, "fit_rows": len(fit), "fit_orgs": int(fit.OrgId.nunique()),
              "validation_rows": len(valid), "validation_orgs": int(valid.OrgId.nunique()), "models": {}}

    start = perf_counter()
    lookup, _, _, _ = score_comparator(fit, valid, "grade", "detector_lookup")
    output["detector_lookup"] = lookup
    lookup_f1 = macro_f1(truth, lookup)
    if abs(lookup_f1 - expected_lookup) > LOOKUP_TOLERANCE:
        raise ValueError(f"Fold {fold}: detector lookup {lookup_f1} differs from Part 4 {expected_lookup}. Stop.")
    record["models"]["detector_lookup"] = {"seconds": perf_counter() - start}
    record["lookup_matches_part4"] = abs(lookup_f1 - expected_lookup)

    start = perf_counter()
    reference, stats = fit_and_score(fit, valid, "grade", Config("linear_svm_balanced", "linear_svm", class_weight="balanced"))
    output["p4_linear_svm_balanced"] = reference.prediction.to_numpy()
    record["models"]["p4_linear_svm_balanced"] = {
        "seconds": perf_counter() - start, "convergence_warnings": len(stats["convergence_warnings"]),
    }
    print(f"fold {fold}: references done, peak {peak_memory_mb():.0f} MiB", flush=True)

    start = perf_counter()
    train_features, valid_features = fold_features(fit, valid)
    record["feature_seconds"] = perf_counter() - start
    labels = fit.IncidentGrade.to_numpy()
    raw_columns = feature_columns()
    for name in CANDIDATES:
        model, kind = candidate(name, threads)
        x_fit, x_valid = (fit[raw_columns], valid[raw_columns]) if kind == "raw" else (train_features, valid_features)
        start = perf_counter()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ConvergenceWarning)
            model.fit(x_fit, labels)
        fit_seconds = perf_counter() - start
        if tuple(model.classes_) != CLASSES:
            raise ValueError(f"{name}: unexpected class order {model.classes_}.")
        output[name] = model.predict(x_valid)
        record["models"][name] = {
            "seconds": perf_counter() - start, "fit_seconds": fit_seconds,
            "convergence_warnings": sum(issubclass(w.category, ConvergenceWarning) for w in caught),
        }
        print(f"fold {fold}: {name} {macro_f1(truth, output[name]):.4f} in {fit_seconds:.0f}s, "
              f"peak {peak_memory_mb():.0f} MiB", flush=True)
    for name in (*REFERENCES, *CANDIDATES):
        record["models"][name]["macro_f1"] = macro_f1(truth, output[name])
    return output, record


def run_grade(rows, evidence, run_dir, threads, part4_dir):
    key = fingerprint(evidence, threads, "grade")
    expected = part4_lookup_scores(part4_dir)
    records = []
    for fold in FOLDS:
        path, meta = run_dir / "oof" / f"fold_{fold}.parquet", run_dir / "oof" / f"fold_{fold}.json"
        if path.is_file() and meta.is_file():
            saved = read_json(meta)
            if saved["fingerprint"] == key and saved["oof_sha256"] == file_sha256(path):
                print(f"fold {fold}: reusing saved predictions", flush=True)
                records.append(saved["record"])
                continue
        output, record = run_grade_fold(rows, fold, threads, expected[fold])
        write_parquet(path, output)
        write_json(meta, {"fingerprint": key, "oof_sha256": file_sha256(path), "record": record})
        records.append(record)
    return summarise_grade(run_dir, records, key, threads)


def summarise_grade(run_dir, records, key, threads):
    # duckdb reads parquet; the project environment has no pyarrow, so pandas.read_parquet would fail.
    with duckdb.connect(config={"threads": 2}) as connection:
        oof = pd.concat([connection.read_parquet(str(run_dir / "oof" / f"fold_{fold}.parquet")).df()
                         for fold in FOLDS], ignore_index=True)
    models = {}
    for name in (*REFERENCES, *CANDIDATES):
        folds = [macro_f1(part.truth, part[name]) for _, part in oof.groupby("fold", sort=True)]
        per_class = f1_score(oof.truth, oof[name], labels=list(CLASSES), average=None, zero_division=0)
        models[name] = {
            "description": describe(name, threads),
            "fold_macro_f1": folds,
            "mean_fold_macro_f1": float(np.mean(folds)),
            "pooled_macro_f1": macro_f1(oof.truth, oof[name]),
            "pooled_f1_by_class": dict(zip(CLASSES, map(float, per_class), strict=True)),
            "pooled_tp_recall": float(recall_score(oof.truth, oof[name], labels=["TruePositive"], average="macro",
                                                   zero_division=0)),
            "pooled_confusion": confusion_matrix(oof.truth, oof[name], labels=list(CLASSES)).tolist(),
            "total_seconds": float(sum(r["models"][name]["seconds"] for r in records)),
            "convergence_warnings": int(sum(r["models"][name].get("convergence_warnings", 0) for r in records)),
        }
    lookup = models["detector_lookup"]["fold_macro_f1"]
    for name, result in models.items():
        result["fold_gain_vs_lookup"] = [a - b for a, b in zip(result["fold_macro_f1"], lookup, strict=True)]
        result["folds_beating_lookup"] = int(sum(gain > 0 for gain in result["fold_gain_vs_lookup"]))
    selected = sorted(CANDIDATES, key=lambda name: (-models[name]["pooled_macro_f1"], name))[0]
    wins = models[selected]["folds_beating_lookup"]
    return {
        "fingerprint": key,
        "classes": list(CLASSES),
        "oof_rows": len(oof),
        "metric": "pooled_macro_f1",
        "selection": "Highest pooled out-of-fold macro-F1 among candidates; name breaks ties.",
        "selected": selected,
        "stop_rule": {
            "rule": f"Selected candidate must beat detector lookup on at least {MIN_WINS} of 5 folds.",
            "folds_beating_lookup": wins,
            "passed": wins >= MIN_WINS,
            "decision": "prepare_freeze_holdout_needs_explicit_yes" if wins >= MIN_WINS else "stop_no_freeze",
        },
        "target_macro_f1": TARGET_F1,
        "selected_reaches_target": models[selected]["pooled_macro_f1"] >= TARGET_F1,
        "lookup_matches_part4_max_abs_diff": max(r["lookup_matches_part4"] for r in records),
        "folds": [{k: v for k, v in r.items() if k != "models"} for r in records],
        "models": models,
    }


def summarise_saved_grade(run_dir, threads):
    """Rebuild the grade summary from saved folds, without retraining.

    All five folds must share one fingerprint and their predictions must match the saved hashes.
    """
    saved = [read_json(run_dir / "oof" / f"fold_{fold}.json") for fold in FOLDS]
    keys = {item["fingerprint"] for item in saved}
    if len(keys) != 1:
        raise ValueError("Saved folds come from different runs. Stop.")
    for fold, item in zip(FOLDS, saved, strict=True):
        if item["oof_sha256"] != file_sha256(run_dir / "oof" / f"fold_{fold}.parquet"):
            raise ValueError(f"Fold {fold}: saved predictions changed. Stop.")
    summary = summarise_grade(run_dir, [item["record"] for item in saved], keys.pop(), threads)
    summary["summary_from_saved_folds"] = True
    return summary


def run_regression(rows, data_path, part4_dir):
    part4 = read_json(part4_dir / "ridge.json")
    records, predictions = [], []
    with duckdb.connect(config={"threads": 2}) as connection:
        development = connection.read_parquet(str(data_path))
        for fold in FOLDS:
            fit_pairs = pair_evidence(development.filter(f"validation_fold <> {fold}")).filter(
                f"incident_count >= {MIN_PAIR_INCIDENTS}").df().sort_values(["OrgId", "DetectorId"])
            valid_pairs = pair_evidence(development.filter(f"validation_fold = {fold}")).filter(
                f"incident_count >= {MIN_PAIR_INCIDENTS}").df().sort_values(["OrgId", "DetectorId"])
            fit_rows = rows.loc[rows.validation_fold.ne(fold)]
            fit_rate, valid_rate = detector_false_alarm_rates(fit_rows, fit_pairs, valid_pairs)
            fit_x = fit_pairs[RIDGE_PREDICTORS].assign(detector_rate=fit_rate)
            valid_x = valid_pairs[RIDGE_PREDICTORS].assign(detector_rate=valid_rate)
            target = fit_pairs.false_alarm_rate

            def pipe(*steps):
                return Pipeline([("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
                                 ("scale", StandardScaler()), *steps])

            estimates = {"fit_mean": np.full(len(valid_pairs), float(target.mean()))}
            for name, model, columns in (
                ("ridge", pipe(("ridge", Ridge(alpha=1.0))), RIDGE_PREDICTORS),
                ("linear", pipe(("linear", LinearRegression())), RIDGE_PREDICTORS),
                ("polynomial_d2", pipe(("poly", PolynomialFeatures(degree=2, include_bias=False)),
                                       ("rescale", StandardScaler()), ("linear", LinearRegression())), RIDGE_PREDICTORS),
                ("linear_detector_rate", pipe(("linear", LinearRegression())), [*RIDGE_PREDICTORS, "detector_rate"]),
            ):
                model.fit(fit_x[columns], target)
                estimates[name] = model.predict(valid_x[columns])
            record = {"fold": fold, "fit_pairs": len(fit_pairs), "validation_pairs": len(valid_pairs)}
            for name in REGRESSORS:
                record[name] = ridge_metrics(valid_pairs.false_alarm_rate, estimates[name])
            p4 = next(r for r in part4["folds"] if r["fold"] == fold)
            record["ridge_matches_part4"] = max(abs(record["ridge"][m] - p4["ridge"][m]) for m in ("mae", "rmse", "r2"))
            records.append(record)
            predictions.append(valid_pairs[["OrgId", "DetectorId", "false_alarm_rate"]].assign(fold=fold, **estimates))
            print(f"regression fold {fold}: {len(valid_pairs):,} pairs", flush=True)
    pooled = pd.concat(predictions, ignore_index=True)
    return {
        "minimum_incidents": MIN_PAIR_INCIDENTS, "predictors": RIDGE_PREDICTORS,
        "extra_predictor": "detector_rate (cross-fitted smoothed false-positive rate of the detector)",
        "pooled_pairs": len(pooled),
        "ridge_matches_part4_max_abs_diff": max(r["ridge_matches_part4"] for r in records),
        "folds": records,
        "pooled": {name: ridge_metrics(pooled.false_alarm_rate, pooled[name]) for name in REGRESSORS},
    }, pooled


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("grade", "summary", "regression", "all"))
    parser.add_argument("--data", type=Path, default=DEVELOPMENT)
    parser.add_argument("--part4-dir", type=Path, default=PART4_DIR)
    parser.add_argument("--output-dir", type=Path, default=RUN_DIR)
    parser.add_argument("--report-dir", type=Path, default=REPORT_DIR)
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()
    started = perf_counter()
    rows = load_development(args.data)
    evidence = provenance(args.data)
    evidence["source_sha256"].update({name: source_sha256(ROOT / name) for name in SOURCES})
    evidence["environment"]["threads"] = args.threads
    part4_environment = read_json(args.part4_dir / "benchmark_manifest.json")["provenance"]["environment"]
    warn_version_drift(recorded_versions(part4_environment), "the Part 4 benchmark")
    metrics_path = args.report_dir / "metrics.json"
    metrics = read_json(metrics_path) if metrics_path.is_file() else {}
    metrics.update({
        "scope": "Part 4b development comparison. Five organisation folds; reserved holdout not read.",
        "protocol": "docs/part4b_protocol.md",
        "provenance": {k: v for k, v in evidence.items() if k != "environment"} | {
            "environment": {k: v for k, v in evidence["environment"].items() if k != "platform"}},
    })
    with threadpool_limits(limits=args.threads):
        if args.stage in ("grade", "all"):
            metrics["grade"] = run_grade(rows, evidence, args.output_dir, args.threads, args.part4_dir)
        if args.stage == "summary":
            metrics["grade"] = summarise_saved_grade(args.output_dir, args.threads)
        if args.stage in ("regression", "all"):
            metrics["regression"], pooled = run_regression(rows, args.data, args.part4_dir)
            write_parquet(args.output_dir / "regression_oof.parquet", pooled)
    metrics.setdefault("runs", []).append({
        "stage": args.stage, "seconds": perf_counter() - started, "peak_memory_mib": peak_memory_mb(),
    })
    write_json(metrics_path, metrics)
    print(f"Wrote {metrics_path}", flush=True)


if __name__ == "__main__":
    main()
