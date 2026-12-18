"""Explain the Part 4b forest on the five development folds."""

import argparse
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix
from threadpoolctl import threadpool_limits

from scripts.part4b_bundle import DEFAULT_DEVELOPMENT, REPORT, check_frozen_inputs, environment
from scripts.part4b_experiment import candidate, fingerprint, macro_f1, peak_memory_mb
from scripts.part4b_features import CLASSES, COUNT_FEATURES, LABEL, RATE_FEATURES, fold_features
from scripts.prepare_guide import ROOT, SEED
from scripts.reproducibility import source_sha256
from scripts.train_supervised import FOLDS, KEYS, file_sha256, load_development, read_json, write_json

METHODS = ("detector_lookup", "p4_linear_svm_balanced", "linear_svm_rates", "forest")
ATTACK = "TruePositive"
PERMUTATION_FOLD = 0
SAMPLE = 8000
REPEATS = 5
PERMUTATION_GROUPS = {
    "incident_counts_and_duration": [name for name in COUNT_FEATURES if not name.startswith("mitre_")],
    "dominant_detector": [name for name in RATE_FEATURES if name.startswith("dominant_")],
    "category": [name for name in RATE_FEATURES if name.startswith("category_")] + ["dominant_category"],
    "all_detector_memberships": [name for name in RATE_FEATURES if name.startswith("detectors_")],
    "attack_techniques": [name for name in COUNT_FEATURES + RATE_FEATURES if name.startswith("mitre_")],
}


def load_scores(oof, rows, fold, fingerprint):
    info = read_json(oof / f"fold_{fold}.json")
    path = oof / f"fold_{fold}.parquet"
    digest = file_sha256(path)
    if info["fingerprint"] != fingerprint or info["oof_sha256"] != digest:
        raise ValueError(f"Fold {fold} does not match the published development run.")
    with duckdb.connect(config={"threads": 2}) as con:
        scores = con.read_parquet(str(path)).project(", ".join([*KEYS, "fold", "truth", *METHODS])).df()
    scores = scores.sort_values(KEYS, ignore_index=True)
    expected = rows[[*KEYS, LABEL]].rename(columns={LABEL: "truth"}).reset_index(drop=True)
    if not scores[expected.columns].equals(expected) or not scores.fold.eq(fold).all():
        raise ValueError(f"Fold {fold}: grades, keys or fold assignments differ from development.")
    if not scores[list(METHODS)].isin(CLASSES).all().all():
        raise ValueError(f"Fold {fold} contains unexpected grades.")
    return scores, digest


def forest_without_attack_techniques(threads):
    model, _ = candidate("forest", threads)
    prepare = model["prepare"]
    prepare.set_params(transformers=[
        (name, transform, [column for column in columns if not column.startswith("mitre_")])
        for name, transform, columns in prepare.transformers
    ])
    return model


def permutation(model, features, truth):
    indices = np.random.default_rng(SEED).choice(len(features), SAMPLE, replace=False)
    sample = features.iloc[indices]
    grades = truth[indices]
    original = macro_f1(grades, model.predict(sample))
    rng = np.random.default_rng(SEED)
    orders = [rng.permutation(len(sample)) for _ in range(REPEATS)]
    results = {}
    for group, columns in PERMUTATION_GROUPS.items():
        losses = []
        for order in orders:
            shuffled = sample.copy()
            shuffled[columns] = sample[columns].iloc[order].to_numpy()
            losses.append(original - macro_f1(grades, model.predict(shuffled)))
        results[group] = {"mean_f1_drop": float(np.mean(losses)), "repeat_f1_drop": losses}
    return {"fold": PERMUTATION_FOLD, "rows": len(sample), "baseline_macro_f1": original,
            "repeats": REPEATS, "seed": SEED, "groups": results}


def summarize(truth, predicted):
    matrix = confusion_matrix(truth, predicted, labels=list(CLASSES))
    tp = CLASSES.index(ATTACK)
    true_attacks = int(matrix[tp].sum())
    predicted_attacks = int(matrix[:, tp].sum())
    correct_attacks = int(matrix[tp, tp])
    return {
        "macro_f1": macro_f1(truth, predicted),
        "incidents": len(truth),
        "true_attacks": true_attacks,
        "predicted_attacks": predicted_attacks,
        "correct_attacks": correct_attacks,
        "attack_recall": correct_attacks / true_attacks if true_attacks else None,
        "attack_precision": correct_attacks / predicted_attacks if predicted_attacks else None,
        "confusion": matrix.tolist(),
    }


def error_example(scores, kind, seen):
    truth_attack = scores.truth.eq(ATTACK)
    predicted_attack = scores.forest.eq(ATTACK)
    errors = truth_attack & ~predicted_attack if kind == "missed_attack" else ~truth_attack & predicted_attack
    examples = scores.loc[errors & scores.dominant_seen.eq(seen)]
    # Pick the error closest to the median log-counts in the slice. Row order breaks ties.
    size = np.log1p(examples[["alert_count", "evidence_count", "entity_type_count"]])
    position = (size - size.median()).abs().sum(axis=1).to_numpy().argmin()
    row = examples.iloc[position]
    bands = {}
    for column in size.columns:
        value = int(row[column])
        bands[column] = ("0" if value == 0 else "1" if value == 1 else "2-5" if value <= 5
                         else "6-20" if value <= 20 else "21+")
    return {"error": kind, "detector_seen": seen, "slice_count": len(examples),
            "true_grade": row.truth, "predicted_grade": row.forest, "count_bands": bands}


def run(development, oof, output, threads):
    freeze = check_frozen_inputs(development, threads)
    rows = load_development(development)
    published = read_json(REPORT / "metrics.json")["grade"]["models"]
    current_fingerprint = fingerprint({
        "data_sha256": freeze["development_data_sha256"], "environment": environment(),
    }, threads, "grade")
    oof_fingerprint = read_json(oof / "fold_0.json")["fingerprint"]
    if oof_fingerprint not in {freeze["grade_fingerprint"], current_fingerprint}:
        raise ValueError("Expected the original saved folds or a rerun of the current runner.")
    results, hashes = [], {}
    perm = None

    for fold in FOLDS:
        fit = rows.loc[rows.validation_fold.ne(fold)]
        valid = rows.loc[rows.validation_fold.eq(fold)]
        scores, hashes[str(fold)] = load_scores(oof, valid, fold, oof_fingerprint)
        for name in METHODS:
            if abs(macro_f1(scores.truth, scores[name]) - published[name]["fold_macro_f1"][fold]) > 1e-12:
                raise ValueError(f"Fold {fold}: {name} does not reproduce the published score.")
        print(f"Fold {fold}: saved predictions, keys and grades checked. Building fit-only rates.", flush=True)
        train_x, valid_x = fold_features(fit, valid)
        ablation = forest_without_attack_techniques(threads)
        ablation.fit(train_x, fit[LABEL].to_numpy())
        scores["forest_without_attack_techniques"] = ablation.predict(valid_x)
        in_fit = valid.dominant_detector.isin(fit.dominant_detector.dropna().unique()).to_numpy()
        if not np.array_equal(in_fit, valid_x.dominant_seen.to_numpy(dtype=bool)):
            raise ValueError(f"Fold {fold}: detector familiarity differs from the fitted feature.")
        scores["dominant_seen"] = in_fit
        for column in ("alert_count", "evidence_count", "entity_type_count"):
            scores[column] = valid[column].to_numpy()

        if fold == PERMUTATION_FOLD:
            model, _ = candidate("forest", threads)
            model.fit(train_x, fit[LABEL].to_numpy())
            if not np.array_equal(model.predict(valid_x), scores.forest.to_numpy()):
                raise ValueError("Refitted forest differs from the saved out-of-fold grades.")
            perm = permutation(model, valid_x, scores.truth.to_numpy())
            del model
        del fit, valid, train_x, valid_x, ablation
        results.append(scores.drop(columns=KEYS))
        print(f"Fold {fold}: ablation complete. Peak {peak_memory_mb():.0f} MiB.", flush=True)

    scores = pd.concat(results, ignore_index=True)
    models = (*METHODS, "forest_without_attack_techniques")
    detector_slices = {"seen_in_fit": scores.loc[scores.dominant_seen],
                       "absent_from_fit": scores.loc[~scores.dominant_seen]}
    write_json(output, {
        "scope": "Five organisation-separated development folds. No reserved data.",
        "development_sha256": freeze["development_data_sha256"],
        "prediction_fingerprint": oof_fingerprint,
        "prediction_sha256_by_fold": hashes,
        "source_sha256": source_sha256(Path(__file__)),
        "class_order": list(CLASSES),
        "models": {name: {
            "pooled": summarize(scores.truth, scores[name]),
            "fold_macro_f1": [
                macro_f1(part.truth, part[name]) for _, part in scores.groupby("fold", sort=True)
            ],
        } for name in models},
        "familiarity": {
            label: {name: summarize(part.truth, part[name]) for name in ("forest", "linear_svm_rates")}
            for label, part in detector_slices.items()
        },
        "examples": [
            error_example(scores, "missed_attack", False),
            error_example(scores, "false_attack_alert", True),
        ],
        "permutation": perm,
    })
    print(f"Wrote {output}. Analysed {len(scores):,} out-of-fold incidents.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", type=Path, default=DEFAULT_DEVELOPMENT)
    parser.add_argument("--oof", type=Path, default=ROOT / "data/part4b/oof")
    parser.add_argument("--output", type=Path, default=REPORT / "diagnostics.json")
    parser.add_argument("--threads", type=int, default=2)
    args = parser.parse_args()
    with threadpool_limits(limits=args.threads):
        run(args.development, args.oof, args.output, args.threads)


if __name__ == "__main__":
    main()
