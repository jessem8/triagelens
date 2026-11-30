"""Evaluate the frozen Part 4 recipes or verify the published reports from saved scores."""

import argparse
import hashlib
from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.train_supervised import (
    DEVELOPMENT, KEYS, RUN_DIR, TARGETS, THREADS, TP, Config, calibrated_scores,
    file_sha256, load_development, provenance, read_json, ridge_metrics, risk_metrics,
    score_classifier, score_comparator, signature, write_json, write_parquet,
)

import duckdb
import joblib
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from scripts.development_diagnostics import MIN_CLOSED, MIN_CLOSING_ORGS, MIN_ERROR_ORGS, RISK_LIMIT
from scripts.evaluation_data import RIDGE_PREDICTORS, pair_evidence
from scripts.prepare_guide import GRADES, OUTPUTS, REFERENCE_AUDIT, ROOT, SEED, split_fingerprints
from scripts.preprocessing import feature_columns
from scripts.replay_supervised_holdout import REPLAY_COMMIT, read_predictions, replay_published_reports
from scripts.reproducibility import recorded_versions, source_sha256, warn_version_drift
from scripts.supervised_evaluation import (
    BOOTSTRAP_DRAWS, class_codes, confusion, confusion_summary, f1_from_confusion, fold_curves,
)

FINAL = ROOT / "data/part4/final"
REPORT = ROOT / "reports/04_supervised"
TARGET_F1 = 0.60
DIAGNOSTIC_CUTOFF = 0.01
MIN_PAIR_INCIDENTS = 5
CONFIGS = {
    "grade": Config("linear_svm_balanced", "linear_svm", class_weight="balanced"),
    "attack": Config("linear_svm_undersampled", "linear_svm", sampling="balanced"),
    "safety": Config("safety_logistic_c1.0", "logistic", c=1.0, include_impacted=False),
}
PAIR_KEYS = ["OrgId", "DetectorId"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verified_bundle(name, expected_hash, config, recorded, target):
    path = RUN_DIR / "bundles" / f"{name}.joblib"
    require(file_sha256(path) == expected_hash, f"Bundle digest differs for {name}.")
    bundle = joblib.load(path)
    columns = feature_columns(include_impacted=config.include_impacted)
    require(bundle["provenance"] == recorded, f"Bundle provenance differs for {name}.")
    require(bundle["feature_columns"] == columns and list(bundle["model"].feature_names_in_) == columns,
            f"Feature schema differs for {name}.")
    require(tuple(bundle["class_order"]) == tuple(bundle["model"].classes_) == TARGETS[target],
            f"Class order differs for {name}.")
    return bundle


def prepare_run(con):
    manifest = read_json(RUN_DIR / "benchmark_manifest.json")
    recorded = manifest["provenance"]
    current = provenance(DEVELOPMENT)
    for field in ("data_sha256", "source_sha256", "seed"):
        require(current[field] == recorded[field], f"Development {field} differs from the benchmark.")
    warn_version_drift(recorded_versions(recorded["environment"]), "the recorded benchmark")
    for field, value in recorded["environment"].items():
        if field != "platform":
            require(current["environment"][field] == value, f"Development runtime differs for {field}.")

    audit_path = ROOT / REFERENCE_AUDIT
    audit = read_json(audit_path)
    require(audit == read_json(ROOT / OUTPUTS["audit"]), "Local preparation audit differs from the reference.")
    with TemporaryDirectory(prefix="triagelens-splits-") as scratch:
        assignments = split_fingerprints(ROOT, Path(scratch))
    require(assignments == audit["split_sha256"], "Organisation, time or official split fingerprint differs.")
    orgs = con.read_parquet(str(ROOT / OUTPUTS["org"])).df().set_index("OrgId")
    require(orgs.index.is_unique and not orgs.index.hasnans, "Audited organisation keys must be complete and unique.")
    dev = load_development(DEVELOPMENT)
    dev_orgs = orgs.loc[orgs.org_partition.eq("development"), "validation_fold"]
    require(set(dev.OrgId) == set(dev_orgs.index) and dev.OrgId.map(dev_orgs).eq(dev.validation_fold).all(),
            "Development organisations or folds differ from the audited split.")

    bundles = {}
    hashes = {}
    grading = read_json(RUN_DIR / "bundles.json")
    fingerprint = manifest["fingerprint"]
    require(grading["benchmark_fingerprint"] == fingerprint, "Grading bundles belong to a different benchmark.")
    for target in TARGETS:
        entry = grading["targets"][target]
        name = f"grading_{target}"
        hashes[name] = entry["sha256"]
        bundle = verified_bundle(name, hashes[name], CONFIGS[target], recorded, target)
        require(bundle["configuration"] == entry["configuration"] == asdict(CONFIGS[target])
                and bundle["benchmark_fingerprint"] == fingerprint, f"Recipe differs for {name}.")
        bundles[target] = bundle

    frozen = read_json(RUN_DIR / "safety_frozen.json")
    safety = read_json(RUN_DIR / "safety.json")
    protocol = read_json(RUN_DIR / "safety_protocol.json")
    require(frozen == safety["frozen"] and signature(protocol) == frozen["protocol_sha256"],
            "Safety freeze differs from the recorded protocol.")
    require(frozen["config"] == asdict(CONFIGS["safety"]) and frozen["diagnostic_only"]
            and frozen["cutoff_selected"] is None and frozen["risk_check_cutoff"] == DIAGNOSTIC_CUTOFF
            and not safety["development_qualified"], "Expected the frozen diagnostic-only safety policy.")
    hashes["safety_frozen"] = frozen["bundle_sha256_before_risk"]
    bundle = verified_bundle("safety_frozen", hashes["safety_frozen"], CONFIGS["safety"], recorded, "attack")
    require(bundle["frozen_policy"] == {k: v for k, v in frozen.items() if k != "bundle_sha256_before_risk"}
            and tuple(bundle["calibrator"].classes_) == TARGETS["attack"], "Safety bundle policy or classes differ.")
    bundles["safety"] = bundle

    detector_values = dev[["dominant_detector"]].drop_duplicates().sort_values("dominant_detector")
    _, lookup, _, _ = score_comparator(dev, detector_values, "grade", "detector_lookup")
    _, majority, _, _ = score_comparator(dev, detector_values.iloc[:1], "grade", "majority")
    lookup = pd.DataFrame(lookup, index=detector_values.dominant_detector, columns=TARGETS["grade"])
    majority = dict(zip(TARGETS["grade"], majority[0], strict=True))
    fit_pairs = supported_pairs(con.from_df(dev)).df()
    ridge = Pipeline([
        ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
        ("scale", StandardScaler()), ("ridge", Ridge(alpha=1.0)),
    ]).fit(fit_pairs[RIDGE_PREDICTORS], fit_pairs.false_alarm_rate)
    ridge_bytes = BytesIO()
    joblib.dump(ridge, ridge_bytes)
    freeze = {
        "benchmark_fingerprint": fingerprint,
        "development": {**current, "git_head": recorded["git_head"]},
        "scoring_source_sha256": {
            name: source_sha256(ROOT / "scripts" / name)
            for name in ("evaluate_supervised_holdout.py", "supervised_evaluation.py")
        },
        "preparation_audit_sha256": source_sha256(audit_path),
        "prepared_incidents_sha256": file_sha256(ROOT / OUTPUTS["incidents"]),
        "split_sha256": assignments,
        "bundle_sha256": hashes,
        "detector_lookup_sha256": signature(lookup.to_dict()),
        "ridge_sha256": hashlib.sha256(ridge_bytes.getvalue()).hexdigest(),
        "models": {
            name: {"configuration": asdict(CONFIGS[name]), "feature_columns": bundle["feature_columns"],
                   "feature_dtypes": bundle["feature_dtypes"], "class_order": bundle["class_order"]}
            for name, bundle in bundles.items()
        },
        "ridge": {"alpha": 1.0, "minimum_incidents": MIN_PAIR_INCIDENTS, "predictors": RIDGE_PREDICTORS,
                  "development_pairs": len(fit_pairs)},
        "scoring": {"seed": SEED, "primary": "pooled_grade_macro_f1", "target": TARGET_F1,
                    "bootstrap_unit": "organisation", "bootstrap_draws": BOOTSTRAP_DRAWS,
                    "diagnostic_cutoff": DIAGNOSTIC_CUTOFF, "closure_risk_limit": RISK_LIMIT,
                    "bootstrap_minimum_support": [MIN_CLOSED, MIN_CLOSING_ORGS, MIN_ERROR_ORGS],
                    "classification": ["confusion", "precision", "recall", "f1", "roc_auc_ovr", "attack_ap"],
                    "slices": ["known_detector", "unseen_detector", "missing_detector", "single_alert", "multi_alert"],
                    "ridge_metrics": ["mae", "rmse", "r2"], "active_cutoff": None},
    }
    return freeze, dev, orgs, audit, bundles, lookup, majority, ridge, float(fit_pairs.false_alarm_rate.mean())


def supported_pairs(rows):
    return pair_evidence(rows).filter(f"incident_count >= {MIN_PAIR_INCIDENTS}").order("OrgId, DetectorId")


def score_population(source, expected_orgs, bundles, lookup, majority, ridge, ridge_mean):
    features = source.project(", ".join([*KEYS, *feature_columns()])).order("OrgId, IncidentId").df()
    require(not features[KEYS].isna().any().any() and not features.duplicated(KEYS).any()
            and set(features.OrgId) == set(expected_orgs), "Unexpected population or duplicate incident keys.")
    result = features[[*KEYS, "alert_count"]].copy()
    for name, bundle in bundles.items():
        inputs = features[bundle["feature_columns"]]
        require(inputs.dtypes.astype(str).to_dict() == bundle["feature_dtypes"], f"Input dtypes differ for {name}.")
        if name == "safety":
            result["safety_probability"] = calibrated_scores(bundle["model"], bundle["calibrator"], inputs)
            continue
        prediction, scores, score_type, _ = score_classifier(bundle["model"], inputs)
        require(score_type == "decision_margin", f"Unexpected score type for {name}.")
        result[f"{name}_prediction"] = prediction
        for label, column in zip(TARGETS[name], scores.T, strict=True):
            result[f"{name}_{label}"] = column
        trained = bundle["model"]["prepare"].named_transformers_["detector"].categories_[0]
        missing = features.dominant_detector.isna() | features.dominant_detector.eq("__missing__")
        result[f"{name}_detector"] = np.where(
            missing, "missing", np.where(features.dominant_detector.isin(trained), "known", "unseen"),
        )
    reference_scores = lookup.reindex(features.dominant_detector).fillna(majority).to_numpy()
    result["lookup_prediction"] = np.asarray(TARGETS["grade"])[reference_scores.argmax(axis=1)]
    result["majority_prediction"] = max(majority, key=majority.get)
    require(np.isfinite(result.select_dtypes(include="number")).all().all(), "Nonfinite predictions or scores.")

    pair_features = supported_pairs(source.project("* EXCLUDE (IncidentGrade), NULL AS IncidentGrade"))
    pair_features = pair_features.project(", ".join([*PAIR_KEYS, "incident_count", *RIDGE_PREDICTORS])).df()
    pairs = pair_features[[*PAIR_KEYS, "incident_count"]].copy()
    pairs["ridge_prediction"] = ridge.predict(pair_features[RIDGE_PREDICTORS])
    pairs["mean_prediction"] = ridge_mean
    labels = source.project("OrgId, IncidentId, IncidentGrade").df()
    result = result.merge(labels, on=KEYS, how="left", validate="one_to_one")
    truth = supported_pairs(source).project("OrgId, DetectorId, false_alarm_rate").df()
    pairs = pairs.merge(truth, on=PAIR_KEYS, how="left", validate="one_to_one")
    require(not result.IncidentGrade.isna().any() and not pairs.false_alarm_rate.isna().any(),
            "Every prediction must have one matching label.")
    return result, pairs


def organisation_comparison(rows, actual):
    groups, orgs = pd.factorize(rows.OrgId, sort=True)
    n_classes = len(TARGETS["grade"])
    width = n_classes ** 2
    draws = np.random.default_rng(SEED).multinomial(
        len(orgs), np.full(len(orgs), 1 / len(orgs)), size=BOOTSTRAP_DRAWS,
    )
    summaries, bootstraps = {}, {}
    for method in ("grade", "lookup", "majority"):
        predicted = class_codes(rows[f"{method}_prediction"], TARGETS["grade"])
        codes = actual * n_classes + predicted
        counts = np.bincount(width * groups + codes, minlength=width * len(orgs)).reshape(len(orgs), width)
        org_f1 = f1_from_confusion(counts.reshape(-1, n_classes, n_classes))
        sampled_counts = draws.astype(float) @ counts
        sampled_f1 = f1_from_confusion(sampled_counts.reshape(-1, n_classes, n_classes))
        bootstraps[method] = sampled_f1
        summaries[method] = {
            **confusion_summary(confusion(codes, n_classes), TARGETS["grade"]),
            "mean_org_macro_f1": float(org_f1.mean()), "median_org_macro_f1": float(np.median(org_f1)),
            "pooled_macro_f1_95": np.quantile(sampled_f1, [0.025, 0.975]).tolist(),
        }
    summaries["grade_minus_lookup"] = {
        "macro_f1": summaries["grade"]["macro_f1"] - summaries["lookup"]["macro_f1"],
        "paired_95": np.quantile(bootstraps["grade"] - bootstraps["lookup"], [0.025, 0.975]).tolist(),
    }
    return summaries


def metric_summary(rows, pairs):
    grade_codes = class_codes(rows.IncidentGrade, TARGETS["grade"])
    grade = organisation_comparison(rows, grade_codes)
    tp = rows.IncidentGrade.eq(TP)
    attack_codes = tp.to_numpy(dtype=np.int32)
    attack_prediction = class_codes(rows.attack_prediction, TARGETS["attack"])
    attack = confusion_summary(confusion(2 * attack_codes + attack_prediction, 2), TARGETS["attack"])
    slices = {}
    for target, actual in (("grade", grade_codes), ("attack", attack_codes)):
        labels = TARGETS[target]
        stats, curves = fold_curves(actual, rows[[f"{target}_{label}" for label in labels]].to_numpy(), labels)
        (grade["grade"] if target == "grade" else attack).update(stats, curves=curves)
        subset_masks = {name + "_detector": rows[f"{target}_detector"].eq(name)
                        for name in ("known", "unseen", "missing")}
        subset_masks.update(single_alert=rows.alert_count.eq(1), multi_alert=rows.alert_count.gt(1))
        found = rows[f"{target}_prediction"].eq(TP)
        slices[target] = {}
        for name, mask in subset_masks.items():
            positives = int((mask & tp).sum())
            hits = int((mask & tp & found).sum())
            slices[target][name] = {"incidents": int(mask.sum()), "tp_support": positives,
                                    "tp_detected": hits, "tp_recall": hits / positives if positives else None}
    safety = risk_metrics(rows, rows.safety_probability.to_numpy(), DIAGNOSTIC_CUTOFF)
    safety["passes_numeric_risk_gates"] = safety.pop("qualifies")
    safety.update(diagnostic_only=True, active_cutoff=None, default_action="analyst_review")
    return {
        "population": {"incidents": len(rows), "organisations": rows.OrgId.nunique()},
        "grade": grade, "attack": attack, "tp_recall_slices": slices, "safety": safety,
        "ridge": {"pairs": len(pairs), "organisations": pairs.OrgId.nunique(),
                  "ridge": ridge_metrics(pairs.false_alarm_rate, pairs.ridge_prediction),
                  "fit_mean": ridge_metrics(pairs.false_alarm_rate, pairs.mean_prediction)},
    }


def persist_scores(con, orgs, audit, freeze, predictors):
    scored = FINAL / "scored"
    if not scored.exists():
        input_path = ROOT / OUTPUTS["incidents"]
        input_hash = file_sha256(input_path)
        require(input_hash == freeze["prepared_incidents_sha256"], "Prepared incidents differ from the freeze.")
        expected_orgs = orgs.index[orgs.org_partition.eq("test")]
        source = con.read_parquet(str(input_path)).join(
            con.from_df(pd.DataFrame({"OrgId": expected_orgs})), "OrgId",
        )
        expected_keys = con.read_parquet(str(ROOT / OUTPUTS["time"])).filter("time_partition = 'org_holdout'")
        key_columns = ", ".join(KEYS)
        expected_keys = expected_keys.project(key_columns).set_alias("expected_holdout_keys")
        actual_keys = source.project(key_columns).set_alias("actual_holdout_keys")
        require(not actual_keys.join(expected_keys, key_columns, how="anti").limit(1).fetchall()
                and not expected_keys.join(actual_keys, key_columns, how="anti").limit(1).fetchall(),
                "Prepared holdout incident keys differ from the audited split.")
        rows, pairs = score_population(source, expected_orgs, *predictors)
        _, _, num_orgs, total, *label_support = next(row for row in audit["org_splits"] if row[0] == "test")
        require(len(rows) == total and rows.OrgId.nunique() == num_orgs
                and rows.IncidentGrade.value_counts().reindex(GRADES, fill_value=0).tolist() == label_support,
                "Holdout population differs from the audited counts.")
        expected_pairs = next(row[2] for row in audit["detector_pairs"] if row[0] == "test")
        require(len(pairs) == expected_pairs and not pairs.duplicated(PAIR_KEYS).any(),
                "Holdout Ridge pair population differs from the audit.")
        require(file_sha256(input_path) == input_hash, "Prepared incidents changed during scoring.")
        with TemporaryDirectory(dir=FINAL, prefix="scoring-") as work:
            staging = Path(work) / "scored"
            staging.mkdir()
            write_parquet(staging / "incident_predictions.parquet", rows)
            write_parquet(staging / "ridge_predictions.parquet", pairs)
            write_json(staging / "inputs.json", {
                "freeze_sha256": signature(freeze), "prepared_incidents_sha256": input_hash,
                "private_predictions_sha256": {p.name: file_sha256(p) for p in sorted(staging.glob("*.parquet"))},
            })
            staging.rename(scored)
    inputs = read_json(scored / "inputs.json")
    require(inputs["freeze_sha256"] == signature(freeze)
            and inputs["prepared_incidents_sha256"] == freeze["prepared_incidents_sha256"],
            "Saved predictions belong to a different freeze.")
    return inputs, *read_predictions(con, scored, inputs, KEYS, PAIR_KEYS)


def final_report(metrics):
    grade, attack, ridge, risk = [metrics[key] for key in ("grade", "attack", "ridge", "safety")]
    population = metrics["population"]
    f1 = grade["grade"]["macro_f1"]
    gain = grade["grade_minus_lookup"]
    low, high = gain["paired_95"]
    verdict = "met" if f1 >= TARGET_F1 else "missed"
    upper = risk["one_sided_95_upper"]
    risk_sentence = f"The one-sided 95% upper estimate was {upper:.2%}." if upper is not None else (
        "The count or organisation support was too low for a one-sided upper estimate."
    )
    lines = [
        "# TriageLens | Part 4 final evaluation", "",
        f"The balanced linear SVM scored **{f1:.4f} pooled macro-F1** versus "
        f"{grade['lookup']['macro_f1']:.4f} for matched detector lookup on {population['incidents']:,} incidents "
        f"from {population['organisations']:,} reserved organisations. The difference was {gain['macro_f1']:+.4f} "
        f"with a paired 95% interval of [{low:+.4f}, {high:+.4f}]. The SVM {verdict} the original "
        f"{TARGET_F1:.2f} stretch target.", "",
        "## Incident classification", "",
        "| Three-class method | Pooled macro-F1 | 95% interval | Mean / median organisation macro-F1 |",
        "| --- | ---: | --- | --- |",
    ]
    for name, method in (("Balanced linear SVM", "grade"), ("Detector lookup", "lookup"),
                         ("Development majority", "majority")):
        scores = grade[method]
        a, b = scores["pooled_macro_f1_95"]
        lines.append(f"| {name} | {scores['macro_f1']:.4f} | [{a:.4f}, {b:.4f}] | "
                     f"{scores['mean_org_macro_f1']:.4f} / {scores['median_org_macro_f1']:.4f} |")
    lines += ["", f"The binary attack SVM scored {attack['macro_f1']:.4f} macro-F1 and "
              f"{attack['attack_average_precision']:.4f} attack average precision.", "",
              "| Model and class | Support | Precision | Recall | F1 | ROC AUC |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for name, scores in (("Grade SVM", grade["grade"]), ("Attack SVM", attack)):
        for label, row in scores["per_class"].items():
            lines.append(f"| {name}, {label} | {row['support']:,} | {row['precision']:.4f} | "
                         f"{row['recall']:.4f} | {row['f1']:.4f} | {scores['roc_auc_ovr'][label]:.4f} |")
    lines += ["", "| Slice | Grade SVM attack recall | Binary SVM attack recall |",
              "| --- | --- | --- |"]
    for key, label in (("known_detector", "Known dominant detector"), ("unseen_detector", "Unseen dominant detector"),
                       ("missing_detector", "Missing dominant detector"), ("single_alert", "Single alert"),
                       ("multi_alert", "Multiple alerts")):
        cells = []
        for target in TARGETS:
            row = metrics["tp_recall_slices"][target][key]
            recall = row["tp_recall"]
            cells.append(f"{recall:.2%} ({row['tp_detected']:,}/{row['tp_support']:,})" if recall is not None
                         else "Undefined (0 true positives)")
        lines.append(f"| {label} | {cells[0]} | {cells[1]} |")
    lines += ["", "Each model's known detector set comes from its own fit. Intervals resample whole organisations "
              "2,000 times and condition on the frozen fits. Each organisation's F1 includes all three grades, "
              "with F1 set to zero for an absent and unpredicted grade.", "", "## Detector-pair regression", "",
              f"Ridge evaluated {ridge['pairs']:,} organisation-detector pairs with at least five graded incidents.",
              "", "| Method | MAE | RMSE | R2 |", "| --- | ---: | ---: | ---: |"]
    for name, method in (("Ridge", "ridge"), ("Development mean", "fit_mean")):
        scores = ridge[method]
        lines.append(f"| {name} | {scores['mae']:.4f} | {scores['rmse']:.4f} | {scores['r2']:.4f} |")
    lines += ["", "## Closure risk", "",
              f"The fixed {DIAGNOSTIC_CUTOFF:g} diagnostic would have proposed {risk['closed']:,} closures "
              f"across {risk['closing_organisations']:,} organisations ({risk['workload_reduction']:.2%} of all incidents), "
              f"including {risk['true_positives_closed']:,} true positives. " +
              (f"True positives made up {risk['risk']:.2%} of those closures. " if risk['risk'] is not None else "") +
              risk_sentence, "", "Development produced no qualifying cutoff. Every incident goes to analyst review.",
              "", "## Limits and replay", "",
              "Earlier work published holdout counts and historical reference baselines. This run used the frozen "
              "Part 4 recipes and a matched detector lookup on the same prepared rows. The SVM scores are decision "
              "margins. Results describe retrospective incident snapshots. First-alert performance, prospective "
              "incident scoring, and analyst time saved remain unverified.", "",
              "Clustering and ranking choices are made on development data. Final expert ranks stay reserved.", "",
              f"The original reports and scoring code are pinned to Git revision `{REPLAY_COMMIT}`. The run used "
              "Python 3.13.14 and the package versions in that revision's `requirements.txt`, plus SciPy 1.18.1 "
              "and joblib 1.6.0. The current requirements pin both dependencies.", "",
              "From a Git checkout containing that revision, use the existing private `inputs.json`, "
              "`incident_predictions.parquet` and `ridge_predictions.parquet` in `data/part4/final/scored/`.", "",
              "```sh", "python -m scripts.evaluate_supervised_holdout --replay", "```", "",
              "Replay verifies the saved prediction and original scoring-script hashes, recomputes the metrics and "
              "compares both original reports byte for byte. [Aggregate JSON](final_holdout.json) contains the confusion "
              "matrices, curve points, support, and run provenance.", ""]
    return "\n".join(lines)


def require_unpublished(parser):
    if any((REPORT / name).exists() for name in ("final_holdout.json", "final_holdout.md")):
        parser.error("Part 4 holdout results are already published. Use --replay with the existing private predictions.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight", action="store_true", help="Validate and freeze using development data only.")
    mode.add_argument("--evaluate", action="store_true", help="Score the reserved organisations before publication.")
    mode.add_argument("--replay", action="store_true", help="Verify the historical reports from saved predictions.")
    args = parser.parse_args()
    if args.replay:
        replay_published_reports(ROOT, FINAL / "scored")
        return
    require_unpublished(parser)
    FINAL.mkdir(parents=True, exist_ok=True)
    lock = FINAL / "run.lock"
    lock.mkdir()
    try:
        require_unpublished(parser)
        with duckdb.connect(config={"threads": THREADS}) as con, threadpool_limits(limits=THREADS):
            freeze, dev, orgs, audit, *predictors = prepare_run(con)
            freeze_path = FINAL / "freeze.json"
            started = FINAL / "evaluation_started.json"
            run_signature = signature(freeze)
            if started.exists():
                require(read_json(started)["freeze_sha256"] == run_signature, "The reserved run is already frozen.")
                if args.evaluate:
                    require((FINAL / "scored").is_dir(), "A reserved run already started without saved predictions.")
            if not args.preflight or started.exists():
                require(freeze_path.is_file(), "Run --preflight before --evaluate.")
                require(freeze == read_json(freeze_path), "Current inputs or recipe differ from the frozen run.")
            if args.preflight:
                smoke = dev.loc[dev.validation_fold.eq(0)]
                rows, pairs = score_population(con.from_df(smoke), smoke.OrgId.unique(), *predictors)
                require(len(rows) == len(smoke) and len(pairs) > 0, "Development smoke lost incidents or pairs.")
                summary = metric_summary(rows, pairs)
                write_json(freeze_path, freeze)
                print(f"Frozen preflight passed on {len(rows):,} development incidents and {len(pairs):,} pairs. "
                      f"Signature {run_signature}. Grade macro-F1 {summary['grade']['grade']['macro_f1']:.4f} "
                      "is a smoke diagnostic on training data.")
                return
            if not started.exists():
                write_json(started, {"freeze_sha256": run_signature})
            inputs, rows, pairs = persist_scores(con, orgs, audit, freeze, predictors)
            metrics = metric_summary(rows, pairs)
            metrics.update(freeze=freeze, inputs=inputs)
            write_json(REPORT / "final_holdout.json", metrics)
            pending = FINAL / "report.md.tmp"
            pending.write_text(final_report(metrics), encoding="utf-8")
            pending.replace(REPORT / "final_holdout.md")
            print(f"Final evaluation complete on {len(rows):,} incidents and {len(pairs):,} pairs. "
                  f"Grade macro-F1 {metrics['grade']['grade']['macro_f1']:.4f}.")
    finally:
        lock.rmdir()


if __name__ == "__main__":
    main()
