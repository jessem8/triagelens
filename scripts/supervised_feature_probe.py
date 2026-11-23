"""Run one matched development experiment with extra GUIDE snapshot features."""

import argparse
import inspect
import json
import math
import warnings
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from scripts.train_supervised import (
    DEVELOPMENT, EXPECTED_ROWS, FOLDS, KEYS, RUN_DIR, TARGETS, THREADS, Config,
    database_path, file_sha256, load_development, make_classifier, outcome, read_json,
    provenance, sample_fit, save_bundle, score_classifier, signature, write_json, write_parquet,
)

import duckdb
import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.feature_extraction import DictVectorizer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder
from threadpoolctl import threadpool_limits

from scripts.prepare_guide import BUCKETS, RAW_FILES, RAW_SOURCE, ROOT, SEED, WORKFLOW_FIELDS
from scripts.preprocessing import feature_columns
from scripts.reproducibility import source_sha256
from scripts.supervised_evaluation import BOOTSTRAP_DRAWS, class_codes, confusion, f1_from_confusion, reconcile_fold

FEATURE_PROBE = ROOT / "data/development/feature_probe.parquet"
FEATURE_AUDIT = FEATURE_PROBE.with_suffix(".json")
EXTRA_COLUMNS = ["entity_counts", "snapshot_categories", "dominant_title_code"]
TITLE_CAP = 128
MIN_FOLD_GAIN = 0.01


def check_benchmark(development, run_dir):
    """Require the core model recipe, environment and development data before fitting."""
    manifest = read_json(run_dir / "benchmark_manifest.json")
    current = provenance(development)
    for field in ("data_sha256", "source_sha256", "environment", "seed"):
        if current[field] != manifest["provenance"][field]:
            raise ValueError(f"Current {field} differs from the recorded benchmark.")
    evaluation = read_json(run_dir / "evaluation.json")
    if evaluation["evaluation_source_sha256"] != source_sha256(ROOT / "scripts/supervised_evaluation.py"):
        raise ValueError("Current evaluation helpers differ from the recorded benchmark evaluation.")
    return manifest


def feature_recipe_digest():
    """Bind the builder body and its shared SQL constants to each generated table."""
    return signature({
        "builder": inspect.getsource(build_features),
        "raw_source": RAW_SOURCE,
        "raw_files": RAW_FILES,
        "workflow_fields": WORKFLOW_FIELDS,
        "buckets": BUCKETS,
        "preparation_source_sha256": source_sha256(ROOT / "scripts/prepare_guide.py"),
        "duckdb_version": duckdb.__version__,
    })


def check_feature_audit(development, extras, audit):
    """Reject inputs made by a different or unstamped preparation recipe."""
    expected = {
        "data_sha256": file_sha256(development),
        "feature_sha256": file_sha256(extras),
        "feature_recipe_sha256": feature_recipe_digest(),
    }
    if any(audit.get(name) != value for name, value in expected.items()):
        raise ValueError("Feature inputs or builder recipe changed. Run the build stage again.")


def build_features(raw_dir, development, destination):
    """Aggregate additional fields after restricting raw rows to development keys."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="guide-dev-features-", dir=destination.parent) as directory:
        stage = Path(directory)
        buckets = stage / "observed"
        config = {
            "threads": THREADS, "memory_limit": "700MB", "max_temp_directory_size": "4GB",
            "partitioned_write_max_open_files": 12, "temp_directory": str(stage / "spill"),
            "preserve_insertion_order": False,
        }
        with duckdb.connect(config=config) as con:
            con.read_parquet(str(development)).project("OrgId, IncidentId, evidence_count").create_view("development")
            sources = " UNION ALL BY NAME ".join(RAW_SOURCE.format(source=source) for source in RAW_FILES)
            params = {source: str(raw_dir / name) for source, name in RAW_FILES.items()}
            excluded = ", ".join(WORKFLOW_FIELDS)
            con.execute(f"""
                COPY (
                    SELECT r.* EXCLUDE ({excluded}),
                           hash(d.OrgId, d.IncidentId) % {BUCKETS} AS bucket
                    FROM ({sources}) r
                    JOIN development d ON r.OrgId::BIGINT = d.OrgId AND r.IncidentId::BIGINT = d.IncidentId
                ) TO $output (FORMAT PARQUET, PARTITION_BY (bucket), COMPRESSION ZSTD)
            """, {**params, "output": str(buckets)})
            con.execute("""
                CREATE TEMP TABLE extras (
                    OrgId BIGINT, IncidentId BIGINT, probe_evidence_count INTEGER,
                    entity_counts VARCHAR, snapshot_categories VARCHAR[], dominant_title_code VARCHAR
                )
            """)
            for bucket in sorted(buckets.glob("bucket=*")):
                con.read_parquet(str(bucket / "*.parquet"), hive_partitioning=False).create_view("observed", replace=True)
                con.execute("""
                    CREATE OR REPLACE TEMP TABLE evidence AS
                    SELECT OrgId::BIGINT AS OrgId, IncidentId::BIGINT AS IncidentId, AlertId::BIGINT AS alert_id,
                           nullif(trim(EntityType), '') AS entity_type,
                           nullif(trim(Category), '') AS category,
                           nullif(trim(AlertTitle), '')::BIGINT AS title_code
                    FROM (SELECT DISTINCT * FROM observed)
                """)
                con.execute("""
                    INSERT INTO extras
                    WITH counts AS (
                        SELECT OrgId, IncidentId, count(*)::INTEGER AS retained,
                               coalesce(to_json(histogram(entity_type)), '{}')::VARCHAR AS entity_counts,
                               coalesce(list(DISTINCT category ORDER BY category)
                                        FILTER (WHERE category IS NOT NULL), []) AS categories
                        FROM evidence GROUP BY OrgId, IncidentId
                    ), title AS (
                        SELECT OrgId, IncidentId, title_code
                        FROM evidence WHERE title_code IS NOT NULL
                        GROUP BY OrgId, IncidentId, title_code
                        QUALIFY row_number() OVER (
                            PARTITION BY OrgId, IncidentId ORDER BY count(DISTINCT alert_id) DESC, title_code
                        ) = 1
                    )
                    SELECT OrgId, IncidentId, retained, entity_counts, categories,
                           coalesce(title_code::VARCHAR, '__missing__')
                    FROM counts LEFT JOIN title USING (OrgId, IncidentId)
                """)
            total, keys, unmatched = con.sql("""
                SELECT count(*), count(DISTINCT (OrgId, IncidentId)),
                       count(*) FILTER (WHERE evidence_count IS DISTINCT FROM probe_evidence_count)
                FROM extras FULL OUTER JOIN development USING (OrgId, IncidentId)
            """).fetchall()[0]
            if total != EXPECTED_ROWS or keys != EXPECTED_ROWS or unmatched:
                raise ValueError("The feature probe differs from the audited development incident keys or evidence counts.")
            con.execute("""
                COPY (
                    SELECT OrgId, IncidentId, entity_counts, snapshot_categories, dominant_title_code
                    FROM extras ORDER BY OrgId, IncidentId
                ) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)
            """, [str(stage / destination.name)])
        (stage / destination.name).replace(destination)
    return {"incidents": total, "duplicate_keys": total - keys, "mismatched_evidence_counts": unmatched}


def membership_features(rows):
    """Encode counts and category membership as named features for DictVectorizer."""
    result = []
    for entity_counts, categories in rows.itertuples(index=False, name=None):
        values = {f"entity={name}": math.log1p(count) for name, count in json.loads(entity_counts).items()}
        values.update({f"category={name}": 1.0 for name in categories})
        result.append(values)
    return result


def expanded_classifier(config):
    model = make_classifier(config)
    memberships = Pipeline([
        ("memberships", FunctionTransformer(membership_features)),
        ("vectorize", DictVectorizer()),
    ])
    title = OneHotEncoder(max_categories=TITLE_CAP, handle_unknown="infrequent_if_exist")
    model["prepare"].transformers.extend([
        ("additional_memberships", memberships, EXTRA_COLUMNS[:2]),
        ("alert_title_code", title, ["dominant_title_code"]),
    ])
    return model


def org_confusions(actual, predicted, org_codes, count, classes):
    width = len(classes) ** 2
    scores = width * org_codes + len(classes) * actual + predicted
    return np.bincount(scores, minlength=count * width).reshape(count, width)


def evaluate_expansion(development, extras, run_dir, build_checks, folds=FOLDS):
    evaluation = read_json(run_dir / "evaluation.json")
    manifest = check_benchmark(development, run_dir)
    check_feature_audit(development, extras, build_checks)
    if evaluation["benchmark_fingerprint"] != manifest["fingerprint"]:
        raise ValueError("The development inputs and core benchmark do not match.")
    reports = evaluation["targets"]["grade"]["configurations"]
    possible = [name for name, row in reports.items() if row["config"]["family"] in {"logistic", "linear_svm"}]
    base_name = min(possible, key=lambda name: (-reports[name]["mean_fold_macro_f1"], name))
    config = Config(**reports[base_name]["config"])
    classes = TARGETS["grade"]
    expanded_name = f"{base_name}_feature_probe"
    probe_fingerprint = signature({
        "benchmark_fingerprint": manifest["fingerprint"],
        "feature_sha256": build_checks["feature_sha256"],
        "feature_recipe_sha256": build_checks["feature_recipe_sha256"],
        "probe_source_sha256": source_sha256(Path(__file__)),
        "evaluation_source_sha256": evaluation["evaluation_source_sha256"],
        "configuration": reports[base_name]["config"],
        "class_order": list(classes),
    })
    probe_manifest = {"fingerprint": probe_fingerprint}
    rows = load_development(development)
    with duckdb.connect(config={"threads": THREADS}) as con:
        extra_rows = con.read_parquet(str(extras)).order(", ".join(KEYS)).df()
    if not rows[KEYS].equals(extra_rows[KEYS]):
        raise ValueError("Feature probe keys differ from audited development keys.")
    rows[EXTRA_COLUMNS] = extra_rows[EXTRA_COLUMNS]
    columns = feature_columns(include_impacted=config.include_impacted) + EXTRA_COLUMNS
    orgs, org_codes = np.unique(rows.OrgId, return_inverse=True)
    width = len(classes) ** 2
    base_org = np.zeros((len(orgs), width), dtype=np.int64)
    expanded_org = base_org.copy()
    summaries = []
    target = "grade"
    for fold in folds:
        fit = rows.loc[rows.validation_fold.ne(fold)]
        valid = rows.loc[rows.validation_fold.eq(fold)]
        base_path = database_path(run_dir, target, base_name, fold)
        base, _, base_record = reconcile_fold(base_path, valid, manifest, target, base_name, fold)
        sampled = sample_fit(fit, target, config)
        if len(sampled) != base_record["fit_rows"] or not set(sampled.OrgId).isdisjoint(valid.OrgId):
            raise ValueError("The matched feature probe does not have the base model training cohort.")
        prediction_path = run_dir / "feature_probe_oof" / f"fold{fold}.parquet"
        metadata_path = prediction_path.with_suffix(".json")
        cached = metadata_path.is_file() and prediction_path.is_file()
        if cached:
            cached = read_json(metadata_path).get("fingerprint") == probe_fingerprint
        if cached:
            saved, scores, record = reconcile_fold(
                prediction_path, valid, probe_manifest, target, expanded_name, fold
            )
            predictions = saved.prediction.to_numpy()
            print(f"Reused feature probe fold {fold} after verifying its keys and digest.", flush=True)
        else:
            model = expanded_classifier(config)
            start = perf_counter()
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always", ConvergenceWarning)
                model.fit(sampled[columns], outcome(sampled, target))
            fit_seconds = perf_counter() - start
            start = perf_counter()
            predictions, scores, score_type, _ = score_classifier(model, valid[columns])
            score_seconds = perf_counter() - start
            record = {
                "fingerprint": probe_fingerprint,
                "fold": fold,
                "target": target,
                "configuration": expanded_name,
                "class_order": list(classes),
                "score_type": score_type,
                "fit_rows": len(sampled),
                "fit_orgs": int(sampled.OrgId.nunique()),
                "fit_support": outcome(sampled, target).value_counts().to_dict(),
                "validation_rows": len(valid),
                "validation_orgs": int(valid.OrgId.nunique()),
                "validation_support": outcome(valid, target).value_counts().to_dict(),
                "fit_seconds": fit_seconds,
                "score_seconds": score_seconds,
                "fit_iterations": np.asarray(model["classifier"].n_iter_).tolist(),
                "convergence_warnings": [str(w.message) for w in caught if issubclass(w.category, ConvergenceWarning)],
                "other_fit_warnings": [str(w.message) for w in caught if not issubclass(w.category, ConvergenceWarning)],
            }
            saved = base.assign(
                configuration=expanded_name, prediction=predictions, score_type=score_type,
                **{f"score_{label}": scores[:, i] for i, label in enumerate(classes)},
            )
            write_parquet(prediction_path, saved)
            record["oof_sha256"] = file_sha256(prediction_path)
            write_json(metadata_path, record)
            reconcile_fold(prediction_path, valid, probe_manifest, target, expanded_name, fold)
        actual = class_codes(base.truth, classes)
        old_classes = class_codes(base.prediction, classes)
        new_classes = class_codes(predictions, classes)
        base_matrix = confusion(len(classes) * actual + old_classes, len(classes))
        expanded_matrix = confusion(len(classes) * actual + new_classes, len(classes))
        groups = org_codes[valid.index]
        base_org += org_confusions(actual, old_classes, groups, len(orgs), classes)
        expanded_org += org_confusions(actual, new_classes, groups, len(orgs), classes)
        summaries.append({
            **record,
            "base_macro_f1": float(f1_from_confusion(base_matrix)),
            "expanded_macro_f1": float(f1_from_confusion(expanded_matrix)),
        })
        print(f"Feature probe fold {fold}: {summaries[-1]['base_macro_f1']:.4f} -> "
              f"{summaries[-1]['expanded_macro_f1']:.4f}", flush=True)
    if tuple(folds) != FOLDS:
        print("Partial fold execution finished. Run evaluate without --folds for the full comparison.", flush=True)
        return
    rng = np.random.default_rng(SEED)
    draws = rng.multinomial(len(orgs), np.full(len(orgs), 1 / len(orgs)), size=BOOTSTRAP_DRAWS).astype(np.float32)
    size = len(classes)
    changes = (f1_from_confusion((draws @ expanded_org.astype(np.float32)).reshape(-1, size, size))
               - f1_from_confusion((draws @ base_org.astype(np.float32)).reshape(-1, size, size)))
    interval = np.quantile(changes, [0.025, 0.975]).tolist()
    mean_gain = float(np.mean([s["expanded_macro_f1"] - s["base_macro_f1"] for s in summaries]))
    credible_gain = bool(mean_gain >= MIN_FOLD_GAIN and interval[0] > 0)
    bundle_record = None
    if credible_gain:
        sampled = sample_fit(rows, target, config)
        candidate = expanded_classifier(config)
        start = perf_counter()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ConvergenceWarning)
            candidate.fit(sampled[columns], outcome(sampled, target))
        fit_seconds = perf_counter() - start
        check_inputs = rows.sample(n=512, random_state=SEED)[columns]
        path = run_dir / "bundles/grading_feature_probe.joblib"
        payload = {
            "model": candidate, "target": target, "feature_columns": columns,
            "feature_dtypes": {name: str(rows[name].dtype) for name in columns},
            "class_order": list(candidate.classes_), "configuration": reports[base_name]["config"],
            "provenance": evaluation["provenance"], "probe_source_sha256": source_sha256(Path(__file__)),
            "feature_data_sha256": file_sha256(extras),
            "feature_recipe_sha256": build_checks["feature_recipe_sha256"],
            "benchmark_fingerprint": manifest["fingerprint"],
        }

        def check(before, after):
            original = score_classifier(before["model"], check_inputs)
            reloaded = score_classifier(after["model"], check_inputs)
            np.testing.assert_array_equal(original[0], reloaded[0])
            np.testing.assert_array_equal(original[1], reloaded[1])

        save_bundle(path, payload, check)
        bundle_record = {
            "path": path.relative_to(run_dir).as_posix(), "sha256": file_sha256(path),
            "reload_check_rows": len(check_inputs), "fit_rows": len(sampled),
            "fit_seconds": fit_seconds, "class_order": payload["class_order"],
            "fit_warnings": [str(w.message) for w in caught],
        }
    write_json(run_dir / "feature_probe.json", {
        "probe_fingerprint": probe_fingerprint,
        "evaluation_source_sha256": evaluation["evaluation_source_sha256"],
        "benchmark_fingerprint": manifest["fingerprint"],
        "data_sha256": file_sha256(development),
        "development_feature_sha256": file_sha256(extras),
        "probe_source_sha256": source_sha256(Path(__file__)),
        "provenance": evaluation["provenance"],
        "class_order": list(classes),
        "retained_features": EXTRA_COLUMNS,
        "title_category_cap": TITLE_CAP,
        "snapshot_audit": build_checks,
        "base_configuration": reports[base_name]["config"],
        "mean_fold_gain": mean_gain,
        "base_pooled_macro_f1": float(f1_from_confusion(base_org.sum(axis=0).reshape(size, size))),
        "expanded_pooled_macro_f1": float(f1_from_confusion(expanded_org.sum(axis=0).reshape(size, size))),
        "paired_pooled_gain_bootstrap_95": interval,
        "validation_rows": sum(s["validation_rows"] for s in summaries),
        "folds": summaries,
        "candidate_for_later_freeze": credible_gain,
        "bundle": bundle_record,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", nargs="?", default="all", choices=("build", "evaluate", "all"))
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--data", type=Path, default=DEVELOPMENT)
    parser.add_argument("--output-dir", type=Path, default=RUN_DIR)
    parser.add_argument("--folds", type=int, nargs="+", choices=FOLDS, default=list(FOLDS))
    args = parser.parse_args()
    folds = tuple(sorted(set(args.folds)))
    with threadpool_limits(limits=THREADS):
        check_benchmark(args.data, args.output_dir)
        if args.stage in ("build", "all"):
            audit = build_features(args.raw_dir, args.data, FEATURE_PROBE)
            write_json(FEATURE_AUDIT, {
                "data_sha256": file_sha256(args.data),
                "feature_sha256": file_sha256(FEATURE_PROBE),
                "feature_recipe_sha256": feature_recipe_digest(),
                "preparation_source_sha256": source_sha256(ROOT / "scripts/prepare_guide.py"),
                "raw_source_sha256": {name: file_sha256(args.raw_dir / name) for name in RAW_FILES.values()},
                "checks": audit,
            })
            print(f"Built {audit['incidents']:,} development feature rows with matching evidence counts.", flush=True)
        if args.stage in ("evaluate", "all"):
            audit = read_json(FEATURE_AUDIT)
            check_feature_audit(args.data, FEATURE_PROBE, audit)
            evaluate_expansion(args.data, FEATURE_PROBE, args.output_dir, audit, folds)


if __name__ == "__main__":
    from scripts.supervised_feature_probe import main

    main()
