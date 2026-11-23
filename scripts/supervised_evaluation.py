"""Reconcile Part 4 development predictions and package candidates."""

import argparse
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from scripts.train_supervised import (
    DEVELOPMENT,
    FOLDS,
    KEYS,
    RUN_DIR,
    TARGETS,
    THREADS,
    TP,
    Config,
    database_path,
    file_sha256,
    fit_and_score,
    fit_classifier,
    load_development,
    outcome,
    provenance,
    read_json,
    save_bundle,
    score_classifier,
    write_json,
    write_parquet,
)

import duckdb
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, f1_score, precision_recall_curve, roc_auc_score, roc_curve
from threadpoolctl import threadpool_limits

from scripts.prepare_guide import ROOT, SEED, TIME_CUTOFF
from scripts.preprocessing import feature_columns
from scripts.reproducibility import source_sha256

BOOTSTRAP_DRAWS = 2_000
PLOT_POINTS = 201
EXPLANATION_FOLD = 0
EXPLANATION_ROWS = 2_048


def read_rows(path):
    with duckdb.connect(config={"threads": THREADS}) as connection:
        return connection.read_parquet(str(path)).df()


def class_codes(values, classes):
    codes = pd.Categorical(values, categories=classes).codes.astype(np.int32)
    if (codes < 0).any():
        raise ValueError(f"Unknown class or missing value in {classes}.")
    return codes


def f1_from_confusion(matrix):
    correct = np.diagonal(matrix, axis1=-2, axis2=-1)
    denom = matrix.sum(axis=-1) + matrix.sum(axis=-2)
    f1 = np.divide(2 * correct, denom, out=np.zeros_like(denom, dtype=float), where=denom > 0)
    return f1.mean(axis=-1)


def confusion_summary(matrix, classes):
    true_support = matrix.sum(axis=1)
    predicted = matrix.sum(axis=0)
    correct = matrix.diagonal()
    precision = np.divide(correct, predicted, out=np.zeros(len(classes)), where=predicted > 0)
    recall = np.divide(correct, true_support, out=np.zeros(len(classes)), where=true_support > 0)
    f1 = np.divide(2 * correct, true_support + predicted, out=np.zeros(len(classes)),
                   where=(true_support + predicted) > 0)
    return {
        "rows": int(true_support.sum()),
        "macro_f1": float(f1.mean()),
        "confusion": matrix.tolist(),
        "per_class": {
            name: {"precision": float(p), "recall": float(r), "f1": float(value), "support": int(count)}
            for name, p, r, value, count in zip(classes, precision, recall, f1, true_support, strict=True)
        },
    }


def confusion(codes, n_classes):
    return np.bincount(codes, minlength=n_classes ** 2).reshape(n_classes, n_classes)


def plot_coordinates(x, y):
    if len(x) > PLOT_POINTS:
        positions = np.linspace(0, len(x) - 1, num=PLOT_POINTS, dtype=int)
        x, y = x[positions], y[positions]
    return {"x": x.tolist(), "y": y.tolist()}


def mean_defined(values):
    usable = [value for value in values if value is not None]
    return float(np.mean(usable)) if usable else None


def fold_curves(actual, scores, classes):
    roc, auc = {}, {}
    for i, label in enumerate(classes):
        is_label = actual == i
        if is_label.all() or not is_label.any():
            roc[label], auc[label] = None, None
        else:
            fpr, tpr, _ = roc_curve(is_label, scores[:, i])
            roc[label] = plot_coordinates(fpr, tpr)
            auc[label] = float(roc_auc_score(is_label, scores[:, i]))
    attack = actual == classes.index(TP)
    attack_scores = scores[:, classes.index(TP)]
    ap, pr = None, None
    if attack.any():
        precision, recall, _ = precision_recall_curve(attack, attack_scores)
        ap = float(average_precision_score(attack, attack_scores))
        pr = plot_coordinates(recall, precision)
    metrics = {"roc_auc_ovr": auc, "attack_average_precision": ap, "attack_prevalence": float(attack.mean())}
    return metrics, {"roc_ovr": roc, "attack_precision_recall": pr}


def organisation_statistics(oof, codes, classes, org_ids, draws):
    group = pd.Index(org_ids).get_indexer(oof.OrgId)
    if (group < 0).any():
        raise ValueError("OOF organisations differ from the development cohort.")
    width = len(classes) ** 2
    flat = np.bincount(width * group + codes, minlength=width * len(org_ids)).reshape(len(org_ids), width)
    cube = flat.reshape(-1, len(classes), len(classes))
    per_org = f1_from_confusion(cube)
    samples = f1_from_confusion((draws @ flat.astype(np.float32)).reshape(-1, len(classes), len(classes)))
    support = flat.sum(axis=1)
    tp = classes.index(TP)
    tp_support = cube[:, tp, :].sum(axis=1)
    tp_recall = np.divide(cube[:, tp, tp], tp_support, out=np.zeros(len(org_ids)), where=tp_support > 0)
    return {
        "per_org_mean_macro_f1": float(np.mean(per_org)),
        "per_org_median_macro_f1": float(np.median(per_org)),
        "pooled_macro_f1_bootstrap_95": np.quantile(samples, [0.025, 0.975]).tolist(),
    }, pd.DataFrame({
        "OrgId": org_ids, "rows": support, "macro_f1": per_org, "tp_support": tp_support, "tp_recall": tp_recall,
    })


def reconcile_fold(path, valid, manifest, target, config, fold):
    classes = TARGETS[target]
    metadata = read_json(path.with_suffix(".json"))
    if metadata["fingerprint"] != manifest["fingerprint"] or metadata["oof_sha256"] != file_sha256(path):
        raise ValueError(f"Stale or modified predictions at {path}.")
    oof = read_rows(path).sort_values(KEYS, ignore_index=True)
    if not np.array_equal(oof[KEYS].to_numpy(), valid[KEYS].to_numpy()):
        raise ValueError(f"Wrong validation key population at {path}.")
    if not (
        oof.configuration.eq(config).all() and oof.target.eq(target).all() and oof.fold.eq(fold).all()
        and oof.score_type.eq(metadata["score_type"]).all() and metadata["class_order"] == list(classes)
        and oof.class_order.eq("|".join(classes)).all()
        and metadata["validation_rows"] == len(valid)
        and metadata["validation_orgs"] == valid.OrgId.nunique()
        and np.array_equal(oof.truth.to_numpy(), outcome(valid, target).to_numpy())
        and np.array_equal(oof.alert_count.to_numpy(), valid.alert_count.to_numpy())
    ):
        raise ValueError(f"Inconsistent fold metadata or outcome at {path}.")
    scores = oof[[f"score_{label}" for label in classes]].to_numpy()
    if not np.isfinite(scores).all():
        raise ValueError(f"Non-finite predictions at {path}.")
    if metadata["score_type"] in {"probability", "fit_class_frequency", "fit_detector_class_frequency"}:
        if (scores < 0).any() or (scores > 1).any() or not np.allclose(scores.sum(axis=1), 1):
            raise ValueError(f"Invalid class probabilities or frequencies at {path}.")
    return oof, scores, metadata


def evaluate_benchmark(rows, directory, manifest):
    fold_rows = {fold: rows.loc[rows.validation_fold.eq(fold)] for fold in FOLDS}
    org_ids = np.sort(rows.OrgId.unique())
    rng = np.random.default_rng(SEED)
    draws = rng.multinomial(len(org_ids), np.full(len(org_ids), 1 / len(org_ids)), size=BOOTSTRAP_DRAWS)
    draws = draws.astype(np.float32)
    evaluation, curves, org_tables = {}, {}, []
    for target, classes in TARGETS.items():
        curves[target] = {}
        reports = {}
        for config in manifest["configs"]:
            name = config["name"]
            fold_summaries, fold_predictions, curve_results = [], [], []
            for fold in FOLDS:
                path = database_path(directory, target, name, fold)
                oof, scores, metadata = reconcile_fold(path, fold_rows[fold], manifest, target, name, fold)
                actual = class_codes(oof.truth, classes)
                predicted = class_codes(oof.prediction, classes)
                codes = len(classes) * actual + predicted
                metrics, fold_points = fold_curves(actual, scores, classes)
                fold_summaries.append({
                    "fold": fold, **confusion_summary(confusion(codes, len(classes)), classes), **metrics,
                    "execution": metadata,
                })
                curve_results.append({"fold": fold, **fold_points})
                fold_predictions.append(oof[["OrgId", "known_dominant_detector", "alert_count"]].assign(code=codes))
            pooled = pd.concat(fold_predictions, ignore_index=True)
            codes = pooled.code.to_numpy()
            slices = {}
            masks = {
                "single_alert": pooled.alert_count.eq(1),
                "multi_alert": pooled.alert_count.gt(1),
                "zero_alert": pooled.alert_count.eq(0),
                "known_dominant_detector": pooled.known_dominant_detector,
                "unseen_or_missing_dominant_detector": ~pooled.known_dominant_detector,
            }
            for label, mask in masks.items():
                if mask.any():
                    slices[label] = confusion_summary(confusion(codes[mask], len(classes)), classes)
            organisation_summary, per_org = organisation_statistics(pooled, codes, classes, org_ids, draws)
            org_tables.append(per_org.assign(target=target, configuration=name))
            reports[name] = {
                "config": config,
                "folds": fold_summaries,
                "pooled": confusion_summary(confusion(codes, len(classes)), classes),
                "slices": slices,
                "organisations": organisation_summary,
                "mean_fold_macro_f1": float(np.mean([row["macro_f1"] for row in fold_summaries])),
                "mean_fold_attack_average_precision": mean_defined(row["attack_average_precision"] for row in fold_summaries),
                "mean_fold_roc_auc_ovr": {
                    label: mean_defined(row["roc_auc_ovr"][label] for row in fold_summaries)
                    for label in classes
                },
                "total_fit_seconds": float(sum(row["execution"]["fit_seconds"] for row in fold_summaries)),
                "total_score_seconds": float(sum(row["execution"]["score_seconds"] for row in fold_summaries)),
                "convergence_warnings": sum(len(row["execution"]["convergence_warnings"]) for row in fold_summaries),
            }
            curves[target][name] = curve_results
            print(f"reconciled {target} {name}: {len(pooled):,} OOF rows, "
                  f"mean fold macro-F1 {reports[name]['mean_fold_macro_f1']:.4f}", flush=True)
        models = [name for name, report in reports.items() if report["config"]["family"] not in {"majority", "detector_lookup"}]
        selected = min(models, key=lambda name: (-reports[name]["mean_fold_macro_f1"], name))
        evaluation[target] = {"classes": list(classes), "selected": selected, "configurations": reports}
    write_parquet(directory / "org_metrics.parquet", pd.concat(org_tables, ignore_index=True))
    write_json(directory / "curves.json", {"benchmark_fingerprint": manifest["fingerprint"], "targets": curves})
    result = {
        "benchmark_fingerprint": manifest["fingerprint"],
        "evaluation_source_sha256": source_sha256(ROOT / "scripts/supervised_evaluation.py"),
        "provenance": manifest["provenance"],
        "oof_population": {"rows": len(rows), "organisations": len(org_ids)},
        "absent_class": "Fixed target class set; undefined precision, recall and F1 contribute zero.",
        "detector_slices": "Observed dominant detector in the actual sampled fit rows. Missing is grouped with unseen.",
        "uncertainty": "Percentile interval from 2000 whole-organisation OOF resamples, conditional on the fitted models.",
        "score_curves": "One-vs-rest ROC and true-positive PR computed separately within each validation fold; "
                        "AUC and AP use all scores, with coordinates thinned for plotting. "
                        "Undefined values are null and excluded from the corresponding fold mean.",
        "selection": "Highest mean of five validation-fold macro-F1 scores among classifiers; configuration name breaks ties.",
        "targets": evaluation,
    }
    write_json(directory / "evaluation.json", result)
    return result


def selected_config(evaluation, target):
    report = evaluation["targets"][target]
    return Config(**report["configurations"][report["selected"]]["config"])


def run_drift(rows, directory, evaluation):
    config = selected_config(evaluation, "grade")
    cut = pd.Timestamp(TIME_CUTOFF)
    fit = rows.loc[rows.time_partition.eq("train")]
    valid = rows.loc[rows.time_partition.eq("test")]
    if (
        (fit.last_event_at >= cut).any() or (valid.first_event_at < cut).any()
        or fit.last_event_at.isna().any() or valid.first_event_at.isna().any()
        or fit.missing_timestamp_count.gt(0).any() or valid.missing_timestamp_count.gt(0).any()
    ):
        raise ValueError("Snapshots violate the chronological development cutoff.")
    plan = {
        "config": asdict(config),
        "cutoff_utc": TIME_CUTOFF,
        "target": "grade",
        "benchmark_fingerprint": evaluation["benchmark_fingerprint"],
        "interpretation": "Retrospective evidence-date drift. Historical analyst label availability is unverified.",
        "partition_counts": rows.time_partition.value_counts().to_dict(),
        "fit_validation_org_overlap": len(set(fit.OrgId) & set(valid.OrgId)),
    }
    write_json(directory / "drift_plan.json", plan)
    oof, stats = fit_and_score(fit, valid, "grade", config, allow_org_overlap=True)
    classes = TARGETS["grade"]
    actual = class_codes(oof.truth, classes)
    predicted = class_codes(oof.prediction, classes)
    score_columns = [f"score_{label}" for label in classes]
    metrics, points = fold_curves(actual, oof[score_columns].to_numpy(), classes)
    write_parquet(directory / "drift_predictions.parquet", oof.drop(columns="fold"))
    write_json(directory / "drift.json", {
        **plan,
        **confusion_summary(confusion(len(classes) * actual + predicted, len(classes)), classes),
        **metrics, "curves": points, "execution": stats,
    })
    print(f"drift: fit {len(fit):,}, validate {len(valid):,}, {plan['fit_validation_org_overlap']:,} overlapping orgs.",
          flush=True)


def explain_models(rows, directory, evaluation):
    """Replay one grouped fold for feature perturbations and representative mistakes."""
    fit = rows.loc[rows.validation_fold.ne(EXPLANATION_FOLD)]
    valid = rows.loc[rows.validation_fold.eq(EXPLANATION_FOLD)]
    rng = np.random.default_rng(SEED)
    results = {}
    for target, classes in TARGETS.items():
        config = selected_config(evaluation, target)
        model, sampled, stats = fit_classifier(fit, target, config)
        columns = feature_columns(include_impacted=config.include_impacted)
        oof = read_rows(database_path(directory, target, config.name, EXPLANATION_FOLD))
        oof = oof.set_index(KEYS).loc[pd.MultiIndex.from_frame(valid[KEYS])]
        subset = valid.sample(n=EXPLANATION_ROWS, random_state=SEED)
        actual = outcome(subset, target)
        pred, scores, score_type, _ = score_classifier(model, subset[columns])
        expected = oof.loc[pd.MultiIndex.from_frame(subset[KEYS])]
        np.testing.assert_array_equal(pred, expected.prediction.to_numpy())
        np.testing.assert_allclose(scores, expected[[f"score_{label}" for label in classes]], atol=1e-12, rtol=1e-12)
        baseline = float(f1_score(actual, pred, labels=classes, average="macro", zero_division=0))
        importance = {}
        for column in columns:
            permuted = subset[columns].copy()
            permuted[column] = rng.permutation(permuted[column].to_numpy())
            predictions = model.predict(permuted)
            permuted_f1 = float(f1_score(actual, predictions, labels=classes, average="macro", zero_division=0))
            importance[column] = baseline - permuted_f1
        result = {
            "config": config.name,
            "fit": stats,
            "fold": EXPLANATION_FOLD,
            "transformed_features": model["prepare"].get_feature_names_out().tolist(),
            "permutation_rows": len(subset),
            "permutation_baseline_macro_f1": baseline,
            "permutation_macro_f1_drop": importance,
            "score_type": score_type,
            "replayed_predictions_verified": len(subset),
        }
        if target == "attack":
            comparator = pd.DataFrame([
                {name: sampled[name].median() if pd.api.types.is_numeric_dtype(sampled[name]) else sampled[name].mode().iloc[0]
                 for name in columns}
            ])
            examples = {}
            for kind, true, predicted in (("false_positive", "Other", TP), ("false_negative", TP, "Other")):
                mistakes = oof.loc[oof.truth.eq(true) & oof.prediction.eq(predicted)]
                if mistakes.empty:
                    examples[kind] = None
                    continue
                typical = (mistakes[f"score_{TP}"] - mistakes[f"score_{TP}"].median()).abs().idxmin()
                one = valid.loc[valid.OrgId.eq(typical[0]) & valid.IncidentId.eq(typical[1]), columns]
                _, score, _, _ = score_classifier(model, one)
                attack_score = float(score[0, classes.index(TP)])
                changes = {}
                for name in columns:
                    masked = one.copy()
                    masked[name] = comparator[name].iloc[0]
                    _, score, _, _ = score_classifier(model, masked)
                    changes[name] = float(score[0, classes.index(TP)] - attack_score)
                row = mistakes.loc[typical]
                examples[kind] = {
                    "truth": true,
                    "prediction": predicted,
                    "true_positive_score": attack_score,
                    "alert_slice": "single_alert" if row.alert_count == 1 else "multi_or_zero_alert",
                    "known_dominant_detector": bool(row.known_dominant_detector),
                    "tp_score_change_at_fit_reference": changes,
                }
            result["examples"] = examples
        results[target] = result
    write_json(directory / "explanations.json", {
        "benchmark_fingerprint": evaluation["benchmark_fingerprint"],
        "method": "Grouped fold replay. Permute one raw model input on a seeded validation sample. "
                  "For each median-score attack mistake, replace one input by the fit median or mode and rescore. "
                  "Perturbations measure model sensitivity and can break correlations.",
        "targets": results,
    })


def bundle_candidates(rows, directory, evaluation):
    bundles = {}
    for target in TARGETS:
        config = selected_config(evaluation, target)
        model, _, stats = fit_classifier(rows, target, config)
        columns = feature_columns(include_impacted=config.include_impacted)
        sample = rows.sample(n=512, random_state=SEED)[columns]
        path = directory / "bundles" / f"grading_{target}.joblib"
        payload = {
            "model": model,
            "target": target,
            "feature_columns": columns,
            "feature_dtypes": {name: str(rows[name].dtype) for name in columns},
            "transformed_features": model["prepare"].get_feature_names_out().tolist(),
            "class_order": list(model.classes_),
            "configuration": asdict(config),
            "fit": stats,
            "provenance": evaluation["provenance"],
            "benchmark_fingerprint": evaluation["benchmark_fingerprint"],
        }

        def check(original, reloaded):
            before = score_classifier(original["model"], sample)
            after = score_classifier(reloaded["model"], sample)
            np.testing.assert_array_equal(before[0], after[0])
            np.testing.assert_array_equal(before[1], after[1])

        save_bundle(path, payload, check)
        bundles[target] = {
            "path": path.relative_to(directory).as_posix(), "sha256": file_sha256(path),
            "class_order": payload["class_order"], "feature_columns": columns,
            "feature_dtypes": payload["feature_dtypes"], "configuration": asdict(config),
            "fit": stats, "reload_check_rows": len(sample),
        }
    write_json(directory / "bundles.json", {
        "benchmark_fingerprint": evaluation["benchmark_fingerprint"],
        "scope": "Fits use the development cohort or the configured training sample within it. "
                 "Reload checks reuse permitted development inputs and do not estimate generalisation.",
        "targets": bundles,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEVELOPMENT)
    parser.add_argument("--output-dir", type=Path, default=RUN_DIR)
    args = parser.parse_args()
    started = perf_counter()
    manifest = read_json(args.output_dir / "benchmark_manifest.json")
    current = provenance(args.data)
    for field in ("data_sha256", "source_sha256", "environment", "seed"):
        if current[field] != manifest["provenance"][field]:
            raise ValueError(f"Current {field} differs from the recorded benchmark. Rebuild matching predictions before refitting.")
    rows = load_development(args.data)
    with threadpool_limits(limits=THREADS):
        evaluation = evaluate_benchmark(rows, args.output_dir, manifest)
        run_drift(rows, args.output_dir, evaluation)
        explain_models(rows, args.output_dir, evaluation)
        bundle_candidates(rows, args.output_dir, evaluation)
    print(f"evaluation and reload checks completed in {perf_counter() - started:.1f}s.", flush=True)


if __name__ == "__main__":
    main()
