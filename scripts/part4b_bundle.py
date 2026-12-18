"""Export and verify the frozen Part 4b forest using the scoped development file."""

import argparse
import ast
import platform
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
from threadpoolctl import threadpool_limits

from scripts.part4b_experiment import candidate, describe, peak_memory_mb
from scripts.part4b_features import CLASSES, COUNT_FEATURES, LABEL, RateTables, fold_features
from scripts.part4b_holdout import verify_published_sources
from scripts.prepare_guide import ROOT, SEED
from scripts.reproducibility import ENVIRONMENT_PACKAGES, installed_version, source_sha256
from scripts.train_supervised import file_sha256, load_development, read_json, signature, write_json

REPORT = ROOT / "reports/04b_supervised"
DEFAULT_BUNDLE = ROOT / "data/part4b/bundle"
DEFAULT_DEVELOPMENT = ROOT / "data/development/incidents.parquet"
RAW_INPUTS = (*COUNT_FEATURES[:-1], "dominant_category", "dominant_detector", "detector_ids", "mitre_techniques")
BUNDLE_FILE = "forest.joblib"
MANIFEST_FILE = "manifest.json"
FORMAT_VERSION = 1


def environment():
    return {"python": platform.python_version(), **{
        name: installed_version(package) for name, package in ENVIRONMENT_PACKAGES.items()
    }}


def check_frozen_inputs(development, threads):
    freeze = read_json(REPORT / "freeze.json")
    published = read_json(REPORT / "holdout.json")
    verify_published_sources(published)
    # The current runner also contains reporting code revised after publication.
    # Check the two functions used to construct the model against the scored revision.
    runner = "scripts/part4b_experiment.py"
    revision = published["run"]["scoring_commit"]
    original = subprocess.check_output(["git", "show", f"{revision}:{runner}"], cwd=ROOT).decode("utf-8")
    current = (ROOT / runner).read_text(encoding="utf-8")
    def model_functions(source):
        return {node.name: ast.dump(node) for node in ast.parse(source).body
                if isinstance(node, ast.FunctionDef) and node.name in {"candidate", "rates_preprocessor"}}

    if model_functions(original) != model_functions(current):
        raise ValueError("The model constructor or preprocessing differs from the scored recipe.")
    for name, digest in freeze["source_sha256"].items():
        if name not in (runner, "docs/part4b_protocol.md", "scripts/part4b_report.py"):
            if source_sha256(ROOT / name) != digest:
                raise ValueError(f"Frozen input {name} differs from the published recipe.")
    recorded = read_json(REPORT / "metrics.json")["provenance"]["environment"]
    actual = environment()
    if actual != {name: recorded[name] for name in actual}:
        raise ValueError("Use the pinned Part 4b environment.")
    if freeze["selected"] != "forest" or freeze["recipe"] != describe("forest", threads):
        raise ValueError("The available forest recipe differs from the frozen one.")
    if file_sha256(development) != freeze["development_data_sha256"]:
        raise ValueError("Expected the development parquet with the byte hash in freeze.json.")
    return freeze


def predict_grades(bundle, incidents):
    """Return grades in input row order from the prepared incident columns."""
    if LABEL in incidents or "QueueRank" in incidents:
        raise ValueError("Pass incident features with the grade and expert rank removed.")
    missing = set(RAW_INPUTS) - set(incidents.columns)
    if missing:
        raise ValueError(f"Missing forest inputs: {', '.join(sorted(missing))}")
    raw = incidents.loc[:, list(RAW_INPUTS)].reset_index(drop=True)
    return bundle["pipeline"].predict(bundle["rates"].transform(raw))


def load_bundle(directory=DEFAULT_BUNDLE):
    """Load a trusted local export after checking the manifest and file hash."""
    manifest = read_json(directory / MANIFEST_FILE)
    if manifest["format_version"] != FORMAT_VERSION or manifest["environment"] != environment():
        raise ValueError("Bundle format or package versions differ from this environment.")
    if manifest["inputs"] != list(RAW_INPUTS) or manifest["classes"] != list(CLASSES):
        raise ValueError("Bundle input or class order differs from this code.")
    if file_sha256(directory / BUNDLE_FILE) != manifest["bundle_sha256"]:
        raise ValueError("Forest bundle byte hash differs from its manifest.")
    return joblib.load(directory / BUNDLE_FILE)


def probe_rows(rows):
    return rows.sample(n=2048, random_state=SEED).loc[:, list(RAW_INPUTS)]


def export(development, directory, threads):
    if directory.exists():
        raise FileExistsError(f"{directory} already exists. Use verify or choose a new --output path.")
    freeze = check_frozen_inputs(development, threads)
    rows = load_development(development)
    # The empty validation frame supplies no extra incidents. fold_features still cross-fits
    # the training rates exactly as in the published forest recipe.
    training, _ = fold_features(rows, rows.iloc[:0])
    pipeline, _ = candidate("forest", threads)
    pipeline.fit(training, rows[LABEL].to_numpy())
    if tuple(pipeline.classes_) != CLASSES:
        raise ValueError("The fitted forest has an unexpected class order.")
    del training

    rates = RateTables(rows)
    rates.fit_orgs = frozenset()
    bundle = {"pipeline": pipeline, "rates": rates}
    probe = probe_rows(rows)
    expected = pipeline.predict(rates.transform(probe))
    directory.parent.mkdir(parents=True, exist_ok=True)
    # Publish the pair only after hashes and reload agree.
    with TemporaryDirectory(prefix="forest-", dir=directory.parent) as scratch:
        staged = Path(scratch) / "bundle"
        staged.mkdir()
        joblib.dump(bundle, staged / BUNDLE_FILE, compress=3)
        write_json(staged / MANIFEST_FILE, {
            "format_version": FORMAT_VERSION,
            "bundle_sha256": file_sha256(staged / BUNDLE_FILE),
            "recipe_sha256": signature(freeze["recipe"]),
            "exporter_sha256": source_sha256(Path(__file__)),
            "development_sha256": freeze["development_data_sha256"],
            "development_incidents": len(rows),
            "development_organisations": int(rows.OrgId.nunique()),
            "environment": environment(),
            "inputs": list(RAW_INPUTS),
            "classes": list(CLASSES),
            "probe": {"rows": len(probe), "seed": SEED, "grade_sha256": signature(expected.tolist())},
        })
        reloaded = predict_grades(load_bundle(staged), probe)
        if not np.array_equal(expected, reloaded):
            raise ValueError("Forest predictions differ after reload.")
        staged.rename(directory)
    print(f"Saved {directory}. Reload matched {len(probe):,} grades. Peak {peak_memory_mb():.0f} MiB.")


def verify(development, directory):
    manifest = read_json(directory / MANIFEST_FILE)
    if file_sha256(development) != manifest["development_sha256"]:
        raise ValueError("Development parquet differs from the one used in the bundle.")
    probe = probe_rows(load_development(development))
    predictions = predict_grades(load_bundle(directory), probe)
    if signature(predictions.tolist()) != manifest["probe"]["grade_sha256"]:
        raise ValueError("Replayed grades differ from the export.")
    print(f"Replayed {len(probe):,} development grades from the saved forest.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("export", "verify"))
    parser.add_argument("--development", type=Path, default=DEFAULT_DEVELOPMENT)
    parser.add_argument("--output", type=Path, default=DEFAULT_BUNDLE)
    parser.add_argument("--threads", type=int, default=2)
    args = parser.parse_args()
    with threadpool_limits(limits=args.threads):
        if args.mode == "export":
            export(args.development, args.output, args.threads)
        else:
            verify(args.development, args.output)


if __name__ == "__main__":
    main()
