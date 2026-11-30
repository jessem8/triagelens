"""Read the published Part 4b results or run the original scoring workflow.

Regenerate the published report from aggregate JSON at the repository root:

    python -m scripts.part4b_holdout readme

`check` verifies historical source hashes after publication. Before publication it
checks the freeze and reproduces development fold 0.
`evaluate` records a marker before any holdout row is read and fits the frozen forest
on all development organisations. It refuses to run once holdout.json is published.
"""

import argparse
import hashlib
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from scripts.train_supervised import (
    KEYS, TARGETS, file_sha256, load_development, provenance, read_json, ridge_metrics, score_comparator,
    signature, write_json, write_parquet,
)

import duckdb
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import PolynomialFeatures, StandardScaler
from threadpoolctl import threadpool_limits

from scripts.evaluation_data import RIDGE_PREDICTORS, pair_evidence
from scripts.part4b_experiment import (
    CANDIDATES, CLASSES, REFERENCES, SOURCES, candidate, describe, macro_f1, peak_memory_mb,
)
from scripts.part4b_features import INNER_FOLDS, LABEL, SMOOTHING, detector_false_alarm_rates, fold_features
from scripts.prepare_guide import GRADES, OUTPUTS, REFERENCE_AUDIT, ROOT, SEED, split_fingerprints
from scripts.reproducibility import source_sha256
from scripts.supervised_evaluation import BOOTSTRAP_DRAWS, class_codes, confusion, confusion_summary, f1_from_confusion

REPORT_DIR = ROOT / "reports/04b_supervised"
FREEZE = REPORT_DIR / "freeze.json"
METRICS = REPORT_DIR / "metrics.json"
REPORT = REPORT_DIR / "holdout.json"
README = REPORT_DIR / "README.md"
PART4_REPORT = ROOT / "reports/04_supervised/final_holdout.json"
FINAL = ROOT / "data/part4b/final"
SELECTED = "forest"
TARGET_F1 = 0.60
MIN_PAIR_INCIDENTS = 5
PAIR_KEYS = ["OrgId", "DetectorId"]
REGRESSORS = ("fit_mean", "ridge", "linear", "polynomial_d2", "linear_detector_rate")
METHODS = ("forest", "lookup", "p4_svm")
DB_THREADS = 2
TOLERANCE = 1e-9
START, END = "<!-- part4b-holdout:start -->", "<!-- part4b-holdout:end -->"

assert TARGETS["grade"] == CLASSES, "Class order must match Part 4."


def require(condition, message):
    if not condition:
        raise ValueError(message)


def development_path(data_root):
    return data_root / "data/development/incidents.parquet"


def git_source_sha256(revision, name):
    """LF-normalised SHA-256 of a tracked file at a given commit."""
    data = subprocess.run(["git", "show", f"{revision}:{name}"], cwd=ROOT, capture_output=True, check=True).stdout
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def verify_published_sources(report):
    revision = report["run"]["scoring_commit"]
    hashes = read_json(FREEZE)["source_sha256"] | {
        FREEZE.relative_to(ROOT).as_posix(): report["freeze_sha256"],
        Path(__file__).relative_to(ROOT).as_posix(): report["run"]["scoring_source_sha256"],
    }
    changed = [name for name, digest in hashes.items() if git_source_sha256(revision, name) != digest]
    require(not changed, f"Recorded provenance does not match {revision}: {changed}")
    print(f"Verified the published freeze and {len(hashes) - 1} source hashes at {revision}.")


def fold_run_fingerprint(evidence, threads, revision):
    """The Part 4b grade fingerprint, with the runner's source files read at `revision`."""
    return signature({
        "stage": "grade",
        "sources": {name: git_source_sha256(revision, name) for name in SOURCES},
        "data_sha256": evidence["data_sha256"],
        "environment": {k: v for k, v in evidence["environment"].items() if k not in ("platform", "threads")},
        "seed": SEED, "smoothing": SMOOTHING, "inner_folds": INNER_FOLDS,
        "models": {name: describe(name, threads) for name in (*REFERENCES, *CANDIDATES)},
    })


def verify_freeze(data_root, threads):
    """Check the freeze against sources, data and environment. Development data only."""
    freeze = read_json(FREEZE)
    require(freeze["selected"] == SELECTED and freeze["stop_rule"]["passed"], "The freeze does not hold a passing forest.")
    changed = sorted(name for name, digest in freeze["source_sha256"].items() if source_sha256(ROOT / name) != digest)
    require(not changed, f"Frozen sources changed: {changed}. Stop; do not score.")
    development = development_path(data_root)
    require(file_sha256(development) == freeze["development_data_sha256"], "Development data differs from the freeze.")
    evidence = provenance(development)
    evidence["environment"]["threads"] = threads
    # The five folds ran at the commit recorded in metrics.json. A later commit changed only how
    # part4b_experiment.py reads the saved folds, so the fingerprint is rebuilt from the sources
    # at that commit. The fold-0 smoke in `check` shows that today's code gives the same predictions.
    run_head = read_json(METRICS)["provenance"]["git_head"]
    require(fold_run_fingerprint(evidence, threads, run_head) == freeze["grade_fingerprint"],
            "Sources, development data, package versions or model grid differ from the frozen fold run.")
    require(describe(SELECTED, threads) == freeze["recipe"], "The forest recipe differs from the freeze.")
    grade = read_json(METRICS)["grade"]
    require(grade["selected"] == SELECTED and grade["fingerprint"] == freeze["grade_fingerprint"]
            and grade["models"][SELECTED]["pooled_macro_f1"] == freeze["development_pooled_macro_f1"],
            "metrics.json and freeze.json disagree.")
    part4 = read_json(data_root / "data/part4/final/freeze.json")
    require(file_sha256(data_root / OUTPUTS["incidents"]) == part4["prepared_incidents_sha256"],
            "Prepared incidents differ from the ones scored in Part 4.")
    audit = read_json(ROOT / REFERENCE_AUDIT)
    with TemporaryDirectory(prefix="triagelens-splits-") as scratch:
        splits = split_fingerprints(data_root, Path(scratch))
    require(splits == audit["split_sha256"] == part4["split_sha256"], "Split fingerprints differ from the audit.")
    return freeze, source_sha256(FREEZE), {
        "frozen_sources_match": True, "development_data_matches": True, "fold_run_fingerprint_matches": True,
        "fold_run_commit": run_head,
        "recipe_matches": True, "prepared_incidents_match_part4": True, "splits_match_audit": True,
        "environment": {k: v for k, v in evidence["environment"].items() if k != "platform"},
    }


def supported(relation):
    return pair_evidence(relation).filter(f"incident_count >= {MIN_PAIR_INCIDENTS}")


def regression(dev, dev_relation, holdout_pairs):
    """Fit the five Part 4b regressors on all development pairs; predict holdout pairs."""
    fit_pairs = supported(dev_relation).df().sort_values(PAIR_KEYS)
    fit_rate, holdout_rate = detector_false_alarm_rates(dev, fit_pairs, holdout_pairs)
    fit_x = fit_pairs[RIDGE_PREDICTORS].assign(detector_rate=fit_rate)
    holdout_x = holdout_pairs[RIDGE_PREDICTORS].assign(detector_rate=holdout_rate)
    target = fit_pairs.false_alarm_rate

    def pipe(*steps):
        return Pipeline([("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
                         ("scale", StandardScaler()), *steps])

    estimates = {"fit_mean": np.full(len(holdout_pairs), float(target.mean()))}
    for name, model, columns in (
        ("ridge", pipe(("ridge", Ridge(alpha=1.0))), RIDGE_PREDICTORS),
        ("linear", pipe(("linear", LinearRegression())), RIDGE_PREDICTORS),
        ("polynomial_d2", pipe(("poly", PolynomialFeatures(degree=2, include_bias=False)),
                               ("rescale", StandardScaler()), ("linear", LinearRegression())), RIDGE_PREDICTORS),
        ("linear_detector_rate", pipe(("linear", LinearRegression())), [*RIDGE_PREDICTORS, "detector_rate"]),
    ):
        model.fit(fit_x[columns], target)
        estimates[name] = model.predict(holdout_x[columns])
    return estimates, len(fit_pairs)


def predict(fit_rows, fit_relation, unlabeled, blind, threads, timings):
    """Fit the lookup, the frozen forest and the regressors on fit_rows; predict a population without grades."""
    start = perf_counter()
    lookup, _, _, _ = score_comparator(fit_rows, unlabeled, "grade", "detector_lookup")
    train_x, population_x = fold_features(fit_rows, unlabeled)
    timings["feature_seconds"] = perf_counter() - start
    start = perf_counter()
    model, kind = candidate(SELECTED, threads)
    require(kind == "rates", "The frozen forest uses the rates inputs.")
    model.fit(train_x, fit_rows[LABEL].to_numpy())
    require(tuple(model.classes_) == CLASSES, f"Unexpected class order {model.classes_}.")
    rows = unlabeled[KEYS].assign(forest=model.predict(population_x), lookup=lookup).reset_index(drop=True)
    timings["forest_fit_predict_seconds"] = perf_counter() - start

    start = perf_counter()
    pairs = supported(blind).project(", ".join([*PAIR_KEYS, "incident_count", *RIDGE_PREDICTORS])).df()
    pairs = pairs.sort_values(PAIR_KEYS).reset_index(drop=True)
    estimates, timings["development_pairs"] = regression(fit_rows, fit_relation, pairs)
    timings["regression_seconds"] = perf_counter() - start
    return rows, pairs.assign(**estimates)


def attach_labels(rows, pairs, labelled):
    labels = labelled.project(f"OrgId, IncidentId, {LABEL} AS truth").df()
    rows = rows.merge(labels, on=KEYS, how="left", validate="one_to_one")
    truth = supported(labelled).project("OrgId, DetectorId, false_alarm_rate").df()
    pairs = pairs.merge(truth, on=PAIR_KEYS, how="left", validate="one_to_one")
    require(not rows.truth.isna().any() and not pairs.false_alarm_rate.isna().any(),
            "Every prediction must have exactly one label.")
    return rows, pairs


def blind_view(relation):
    """The same incidents with the grade replaced by NULL."""
    return relation.project(f"* EXCLUDE ({LABEL}), NULL AS {LABEL}")


def smoke(con, data_root, threads):
    """Rebuild development fold 0 with this script's code path. Must equal the frozen fold run."""
    dev = load_development(development_path(data_root))
    development = con.read_parquet(str(development_path(data_root)))
    fit, valid = dev.loc[dev.validation_fold.ne(0)], dev.loc[dev.validation_fold.eq(0)]
    unlabeled = valid.drop(columns=LABEL).assign(**{LABEL: None})
    timings = {}
    rows, pairs = predict(fit, development.filter("validation_fold <> 0"), unlabeled,
                          blind_view(development.filter("validation_fold = 0")), threads, timings)
    rows, pairs = attach_labels(rows, pairs, development.filter("validation_fold = 0"))
    saved = read_json(METRICS)
    grade = saved["grade"]["models"]
    folds = next(r for r in saved["regression"]["folds"] if r["fold"] == 0)
    diffs = {
        "forest": abs(macro_f1(rows.truth, rows.forest) - grade[SELECTED]["fold_macro_f1"][0]),
        "lookup": abs(macro_f1(rows.truth, rows.lookup) - grade["detector_lookup"]["fold_macro_f1"][0]),
    }
    for name in REGRESSORS:
        scores = ridge_metrics(pairs.false_alarm_rate, pairs[name])
        diffs[name] = max(abs(scores[m] - folds[name][m]) for m in ("mae", "rmse", "r2"))
    print(f"Smoke on development fold 0 ({len(rows):,} incidents, {len(pairs):,} pairs): {timings}", flush=True)
    print(f"Absolute differences from the frozen fold run: {diffs}", flush=True)
    require(max(diffs.values()) <= TOLERANCE, "This script does not reproduce the frozen fold run. Stop.")
    return diffs


def score_holdout(con, data_root, threads, timings):
    """Fit on all development organisations, score the reserved ones, then attach their labels."""
    start = perf_counter()
    dev = load_development(development_path(data_root))
    orgs = con.read_parquet(str(data_root / OUTPUTS["org"])).df().set_index("OrgId")
    require(orgs.index.is_unique and not orgs.index.hasnans, "Organisation keys must be complete and unique.")
    dev_orgs = orgs.loc[orgs.org_partition.eq("development"), "validation_fold"]
    require(set(dev.OrgId) == set(dev_orgs.index) and dev.OrgId.map(dev_orgs).eq(dev.validation_fold).all(),
            "Development organisations or folds differ from the audited split.")
    holdout_orgs = pd.DataFrame({"OrgId": orgs.index[orgs.org_partition.eq("test")]})
    require(len(holdout_orgs) > 0 and not set(holdout_orgs.OrgId) & set(dev.OrgId),
            "Holdout organisations overlap development.")

    source = con.read_parquet(str(data_root / OUTPUTS["incidents"])).join(con.from_df(holdout_orgs), "OrgId")
    key_columns = ", ".join(KEYS)
    expected = con.read_parquet(str(data_root / OUTPUTS["time"])).filter("time_partition = 'org_holdout'")
    expected = expected.project(key_columns).set_alias("expected_holdout_keys")
    actual = source.project(key_columns).set_alias("actual_holdout_keys")
    require(not actual.join(expected, key_columns, how="anti").limit(1).fetchall()
            and not expected.join(actual, key_columns, how="anti").limit(1).fetchall(),
            "Holdout incident keys differ from the audited split.")

    # Grades are removed before any feature or prediction is built.
    blind = blind_view(source)
    unlabeled = blind.order("OrgId, IncidentId").df()
    require(not unlabeled[KEYS].isna().any().any() and not unlabeled.duplicated(KEYS).any()
            and set(unlabeled.OrgId) == set(holdout_orgs.OrgId), "Unexpected holdout population or duplicate keys.")
    timings["load_seconds"] = perf_counter() - start
    rows, pairs = predict(dev, con.read_parquet(str(development_path(data_root))), unlabeled, blind, threads, timings)

    # Labels are read only now, after every prediction exists.
    rows, pairs = attach_labels(rows, pairs, source)
    audit = read_json(ROOT / REFERENCE_AUDIT)
    _, _, num_orgs, total, *support = next(row for row in audit["org_splits"] if row[0] == "test")
    require(len(rows) == total and rows.OrgId.nunique() == num_orgs
            and rows.truth.value_counts().reindex(GRADES, fill_value=0).tolist() == support,
            "Holdout population differs from the audited counts.")
    expected_pairs = next(row[2] for row in audit["detector_pairs"] if row[0] == "test")
    require(len(pairs) == expected_pairs and not pairs.duplicated(PAIR_KEYS).any(),
            "Holdout pair population differs from the audit.")
    return rows, pairs


def persist(rows, pairs, freeze_sha, run):
    with TemporaryDirectory(dir=FINAL, prefix="scoring-") as work:
        staging = Path(work) / "scored"
        staging.mkdir()
        write_parquet(staging / "incident_predictions.parquet", rows)
        write_parquet(staging / "pair_predictions.parquet", pairs)
        write_json(staging / "inputs.json", {
            "freeze_sha256": freeze_sha, "run": run,
            "private_predictions_sha256": {p.name: file_sha256(p) for p in sorted(staging.glob("*.parquet"))},
        })
        staging.rename(FINAL / "scored")


def load_saved(con, directory, freeze_sha=None):
    inputs = read_json(directory / "inputs.json")
    if freeze_sha is not None:
        require(inputs["freeze_sha256"] == freeze_sha, "Saved predictions belong to a different freeze.")
    frames = {}
    for name, digest in inputs["private_predictions_sha256"].items():
        path = directory / name
        require(file_sha256(path) == digest, f"Saved digest differs for {path}.")
        frames[name] = con.read_parquet(str(path)).df()
    return inputs, frames


def organisation_comparison(rows):
    """Pooled metrics and paired bootstrap over organisations, as in Part 4 (same seed and draws)."""
    groups, orgs = pd.factorize(rows.OrgId, sort=True)
    n_classes = len(CLASSES)
    width = n_classes ** 2
    actual = class_codes(rows.truth, CLASSES)
    draws = np.random.default_rng(SEED).multinomial(len(orgs), np.full(len(orgs), 1 / len(orgs)), size=BOOTSTRAP_DRAWS)
    summaries, sampled = {}, {}
    for method in METHODS:
        codes = actual * n_classes + class_codes(rows[method], CLASSES)
        counts = np.bincount(width * groups + codes, minlength=width * len(orgs)).reshape(len(orgs), width)
        org_f1 = f1_from_confusion(counts.reshape(-1, n_classes, n_classes))
        sampled[method] = f1_from_confusion((draws.astype(float) @ counts).reshape(-1, n_classes, n_classes))
        summaries[method] = {
            **confusion_summary(confusion(codes, n_classes), CLASSES),
            "mean_org_macro_f1": float(org_f1.mean()), "median_org_macro_f1": float(np.median(org_f1)),
            "pooled_macro_f1_95": np.quantile(sampled[method], [0.025, 0.975]).tolist(),
        }
    for first, second in (("forest", "lookup"), ("forest", "p4_svm"), ("p4_svm", "lookup")):
        summaries[f"{first}_minus_{second}"] = {
            "macro_f1": summaries[first]["macro_f1"] - summaries[second]["macro_f1"],
            "paired_95": np.quantile(sampled[first] - sampled[second], [0.025, 0.975]).tolist(),
        }
    return summaries


def summarise(con, data_root, freeze, freeze_sha, checks):
    inputs, frames = load_saved(con, FINAL / "scored", freeze_sha)
    rows = frames["incident_predictions.parquet"].sort_values(KEYS).reset_index(drop=True)
    pairs = frames["pair_predictions.parquet"]
    _, part4_frames = load_saved(con, data_root / "data/part4/final/scored")
    part4 = part4_frames["incident_predictions.parquet"][[*KEYS, "IncidentGrade", "grade_prediction", "lookup_prediction"]]
    rows = rows.merge(part4, on=KEYS, how="outer", validate="one_to_one", indicator=True)
    require(rows._merge.eq("both").all() and rows.truth.eq(rows.IncidentGrade).all(),
            "Part 4 holdout predictions cover different incidents or labels.")
    rows = rows.rename(columns={"grade_prediction": "p4_svm"})
    grade = organisation_comparison(rows)

    reported = read_json(PART4_REPORT)
    p4 = reported["grade"]
    checks.update({
        "lookup_rows_differing_from_part4": int(rows.lookup.ne(rows.lookup_prediction).sum()),
        "lookup_macro_f1_abs_diff_vs_part4": abs(grade["lookup"]["macro_f1"] - p4["lookup"]["macro_f1"]),
        "p4_svm_macro_f1_abs_diff_vs_part4": abs(grade["p4_svm"]["macro_f1"] - p4["grade"]["macro_f1"]),
        "p4_svm_minus_lookup_ci_abs_diff_vs_part4": max(
            abs(a - b) for a, b in zip(grade["p4_svm_minus_lookup"]["paired_95"],
                                       p4["grade_minus_lookup"]["paired_95"], strict=True)),
    })
    scores = {name: ridge_metrics(pairs.false_alarm_rate, pairs[name]) for name in REGRESSORS}
    checks["ridge_abs_diff_vs_part4"] = max(
        abs(scores[name][m] - reported["ridge"][name][m]) for name in ("ridge", "fit_mean") for m in ("mae", "rmse", "r2"))
    forest_f1 = grade["forest"]["macro_f1"]
    return {
        "scope": "Part 4b follow-up on the same reserved incidents as Part 4. The frozen forest was scored once.",
        "protocol": "docs/part4b_protocol.md",
        "freeze_sha256": freeze_sha,
        "selected": SELECTED,
        "classes": list(CLASSES),
        "metric": "pooled_macro_f1",
        "population": {"incidents": len(rows), "organisations": int(rows.OrgId.nunique()),
                       "pairs": len(pairs), "pair_organisations": int(pairs.OrgId.nunique())},
        "target_macro_f1": TARGET_F1,
        "forest_reaches_target": forest_f1 >= TARGET_F1,
        "development_pooled_macro_f1": freeze["development_pooled_macro_f1"],
        "development_minus_holdout": freeze["development_pooled_macro_f1"] - forest_f1,
        "bootstrap": {"unit": "organisation", "draws": BOOTSTRAP_DRAWS, "seed": SEED, "interval": [0.025, 0.975]},
        "grade": grade,
        "regression": {"minimum_incidents": MIN_PAIR_INCIDENTS, "predictors": RIDGE_PREDICTORS,
                       "development_pairs": inputs["run"]["development_pairs"], "holdout": scores},
        "checks": checks,
        "run": inputs["run"],
    }


def evaluate(data_root, threads):
    require(not REPORT.exists(), "The Part 4b holdout result is already published. Use 'readme' to rebuild the report.")
    FINAL.mkdir(parents=True, exist_ok=True)
    lock = FINAL / "run.lock"
    lock.mkdir()
    try:
        with threadpool_limits(limits=threads), duckdb.connect(config={"threads": DB_THREADS}) as con:
            freeze, freeze_sha, checks = verify_freeze(data_root, threads)
            started = FINAL / "evaluation_started.json"
            scored = FINAL / "scored"
            if started.exists():
                require(read_json(started)["freeze_sha256"] == freeze_sha, "The holdout was opened for another freeze.")
                require(scored.exists(), "The holdout was opened and saved predictions are missing. Scoring is disabled.")
                print("Holdout already scored for this freeze; rebuilding the summary from saved predictions.")
            else:
                require(not REPORT.exists() and not scored.exists(),
                        "holdout.json already exists: this freeze was scored elsewhere. Stop.")
                begun = perf_counter()
                write_json(started, {
                    "freeze_sha256": freeze_sha, "scoring_source_sha256": source_sha256(Path(__file__)),
                    "started_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                })
                timings = {}
                rows, pairs = score_holdout(con, data_root, threads, timings)
                run = {**timings, "threads": threads, "seconds": perf_counter() - begun,
                       "peak_memory_mib": peak_memory_mb(), "environment": checks.pop("environment"),
                       "scoring_source_sha256": source_sha256(Path(__file__)),
                       "scoring_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()}
                persist(rows, pairs, freeze_sha, run)
            checks.pop("environment", None)
            metrics = summarise(con, data_root, freeze, freeze_sha, checks)
            write_json(REPORT, metrics)
            grade = metrics["grade"]
            print(f"Holdout: forest {grade['forest']['macro_f1']:.4f}, lookup {grade['lookup']['macro_f1']:.4f}, "
                  f"Part 4 SVM {grade['p4_svm']['macro_f1']:.4f} on {metrics['population']['incidents']:,} incidents. "
                  f"Wrote {REPORT}", flush=True)
    finally:
        lock.rmdir()


def f4(value):
    return f"{value:.4f}"


def signed(value):
    return f"{value:+.4f}"


def count(value):
    return f"{value:,}".replace(",", " ")


def interval(values, sign=False):
    fmt = signed if sign else f4
    return f"[{fmt(values[0])}, {fmt(values[1])}]"


def verdict(diff):
    low, high = diff["paired_95"]
    if low > 0:
        return "forest meilleure (intervalle entièrement au-dessus de 0)"
    if high < 0:
        return "forest moins bonne (intervalle entièrement au-dessous de 0)"
    return "pas de différence nette (l'intervalle contient 0)"


def readme_section(m):
    grade, population, checks = m["grade"], m["population"], m["checks"]
    forest, lookup = grade["forest"], grade["lookup"]
    fl, fp = grade["forest_minus_lookup"], grade["forest_minus_p4_svm"]
    target = f"{m['target_macro_f1']:.2f}".replace(".", ",")
    target_outcome = "atteint" if m["forest_reaches_target"] else "manqué"
    revision = m["run"].get("scoring_commit")
    lines = [
        START,
        "## Résultats sur les organisations réservées (holdout)",
        "",
        f"La forêt obtient **{f4(forest['macro_f1'])}** de macro-F1 poolée contre **{f4(lookup['macro_f1'])}** "
        f"pour la référence détecteur (detector lookup). L'écart est de **{signed(fl['macro_f1'])}** "
        f"avec un IC 95 % apparié de {interval(fl['paired_95'], True)}. L'objectif ambitieux de {target} "
        f"en macro-F1, fixé au départ, est {target_outcome}.",
        "",
        f"Cette comparaison réutilise les {count(population['incidents'])} incidents des "
        f"{count(population['organisations'])} organisations réservées de la [partie 4](../04_supervised/final_holdout.md). "
        "Ces organisations sont absentes de l'entraînement. Le contrôle par clés confirme la même cohorte et les mêmes grades.",
        "",
        "La forêt suit la [recette gelée](freeze.json) et s'entraîne sur l'ensemble du développement. Ses variables "
        "incluent le nombre de techniques ATT&CK et, pour chaque grade, la moyenne et le maximum des taux associés à "
        "ces techniques. Les taux sont appris sur le développement, avec validation croisée par organisation pour les "
        "lignes d'entraînement. Le SVM linéaire d'origine utilise les comptes d'incident, sa durée, le détecteur dominant "
        "et la catégorie dominante, sans variable ATT&CK.",
        "",
        "Chaque incident reste soumis à la revue d'un analyste. Aucun seuil de fermeture automatique n'est actif.",
        "",
        "IC 95 % = intervalle de confiance (confidence interval) par bootstrap sur les organisations.",
        "",
        "| méthode | macro-F1 poolée | IC 95 % | macro-F1 moyenne / médiane par organisation |",
        "| --- | --- | --- | --- |",
    ]
    for name, label in (("forest", "**forest (4b)**"), ("lookup", "référence détecteur (detector lookup)"),
                        ("p4_svm", "SVM linéaire de la partie 4 (linear SVM)")):
        s = grade[name]
        lines.append(f"| {label} | {f4(s['macro_f1'])} | {interval(s['pooled_macro_f1_95'])} | "
                     f"{f4(s['mean_org_macro_f1'])} / {f4(s['median_org_macro_f1'])} |")
    lines += [
        "",
        f"- forest − SVM partie 4 : {signed(fp['macro_f1'])}, IC 95 % apparié {interval(fp['paired_95'], True)} → "
        f"{verdict(fp)}.",
        "- Rappel des vrais positifs (TruePositive recall) : forest "
        f"{f4(forest['per_class']['TruePositive']['recall'])}, lookup "
        f"{f4(grade['lookup']['per_class']['TruePositive']['recall'])}, SVM partie 4 "
        f"{f4(grade['p4_svm']['per_class']['TruePositive']['recall'])}.",
        f"- Développement {f4(m['development_pooled_macro_f1'])} → holdout {f4(forest['macro_f1'])} "
        f"(baisse de {f4(m['development_minus_holdout'])}).",
        "",
        "Par classe, forest sur le holdout :",
        "",
        "| classe | support | précision (precision) | rappel (recall) | F1 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for label, row in forest["per_class"].items():
        lines.append(f"| {label} | {count(row['support'])} | {f4(row['precision'])} | {f4(row['recall'])} | {f4(row['f1'])} |")
    lines += ["", "Matrice de confusion (confusion matrix) de forest : lignes = vrai grade, colonnes = grade prédit.", "",
              "| vrai \\ prédit | " + " | ".join(m["classes"]) + " |", "| --- |" + " --- |" * len(m["classes"])]
    for label, row in zip(m["classes"], forest["confusion"], strict=True):
        lines.append(f"| {label} | " + " | ".join(count(v) for v in row) + " |")
    reg = m["regression"]
    lines += ["", f"Régression sur {count(population['pairs'])} paires organisation × détecteur du holdout "
              f"(au moins {reg['minimum_incidents']} incidents), modèles ajustés sur les "
              f"{count(reg['development_pairs'])} paires du développement :", "",
              "| méthode | MAE | RMSE | R² |", "| --- | --- | --- | --- |"]
    for name in REGRESSORS:
        s = reg["holdout"][name]
        lines.append(f"| {name} | {f4(s['mae'])} | {f4(s['rmse'])} | {f4(s['r2'])} |")
    lines += [
        "",
        f"Contrôles : la référence détecteur refait les prédictions de la partie 4 "
        f"({checks['lookup_rows_differing_from_part4']} ligne(s) différente(s), écart de macro-F1 "
        f"{checks['lookup_macro_f1_abs_diff_vs_part4']:.1e}) ; le SVM de la partie 4 est relu depuis ses prédictions "
        f"sauvegardées (écart {checks['p4_svm_macro_f1_abs_diff_vs_part4']:.1e}, intervalle SVM − lookup refait à "
        f"{checks['p4_svm_minus_lookup_ci_abs_diff_vs_part4']:.1e} près) ; Ridge et fit_mean refont les scores holdout "
        f"de la partie 4 (écart max {checks['ridge_abs_diff_vs_part4']:.1e}). Mêmes tirages bootstrap qu'en partie 4 "
        f"({count(m['bootstrap']['draws'])} tirages d'organisations, graine {m['bootstrap']['seed']}).",
        "",
        "Les choix de modèle restent limités au développement. Les prédictions individuelles restent dans "
        "`data/part4b/final/`, ignoré par Git.",
        "",
    ]
    if revision:
        lines += [
            f"Le [commit `{revision[:7]}`](https://github.com/jessem8/triagelens/tree/{revision}) contient le gel exact "
            "et le script utilisés pour la notation. Leurs empreintes d'origine figurent dans [holdout.json](holdout.json).",
            "",
        ]
    lines += [
        "Pour régénérer le rapport à partir des deux fichiers agrégés, sans accès au holdout :",
        "",
        "```sh",
        "python -m scripts.part4b_report",
        "```",
        END,
    ]
    return "\n".join(lines)


def write_readme():
    section = readme_section(read_json(REPORT))
    text = README.read_text(encoding="utf-8")
    if START in text:
        head, rest = text.split(START, 1)
        _, tail = rest.split(END, 1)
        text = head + section + tail
    else:
        heading, separator, body = text.partition("\n\n")
        text = f"{heading}\n\n{section}\n\n{body}" if separator else f"{heading}\n\n{section}\n"
    README.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {README}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=("check", "evaluate", "readme"))
    parser.add_argument("--data-root", type=Path, default=ROOT, help="Checkout that holds data/ and splits/.")
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if args.mode == "readme":
        write_readme()
    elif args.mode == "check" and REPORT.is_file():
        verify_published_sources(read_json(REPORT))
    elif args.mode == "check":
        data_root = args.data_root.resolve()
        with threadpool_limits(limits=args.threads), duckdb.connect(config={"threads": DB_THREADS}) as con:
            _, freeze_sha, checks = verify_freeze(data_root, args.threads)
            print(f"Freeze verified (sha256 {freeze_sha}): {checks}", flush=True)
            smoke(con, data_root, args.threads)
        print(f"Check passed with development data only; holdout not read. Peak {peak_memory_mb():.0f} MiB.")
    else:
        evaluate(args.data_root.resolve(), args.threads)


if __name__ == "__main__":
    main()
