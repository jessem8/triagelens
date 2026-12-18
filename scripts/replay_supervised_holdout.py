"""Verify the original Part 4 reports using only saved predictions and pinned Git source."""

import json
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from zipfile import ZipFile


REPLAY_COMMIT = "a96c997d98f24339f5f4adb1762dad0277f2860d"
COMMIT_MAP = Path("docs/commit-map.tsv")
REPORT_DIR = Path("reports/04_supervised")


def resolve_replay_commit(root):
    """Use the recorded revision when it is still present.

    Email sanitisation rewrites commit ids and leaves file trees unchanged.
    docs/commit-map.tsv maps each original id to the rewritten id.
    """
    probe = subprocess.run(
        ["git", "cat-file", "-e", f"{REPLAY_COMMIT}^{{commit}}"],
        cwd=root, capture_output=True,
    )
    if probe.returncode == 0:
        return REPLAY_COMMIT
    mapping = root / COMMIT_MAP
    if mapping.is_file():
        for line in mapping.read_text(encoding="utf-8").splitlines():
            if not line or line.startswith("original_commit"):
                continue
            original, rewritten = line.split("\t")
            if original == REPLAY_COMMIT:
                return rewritten
    return REPLAY_COMMIT


def read_predictions(con, scored, inputs, incident_keys, pair_keys):
    from scripts.train_supervised import file_sha256

    frames = []
    for name, keys in (("incident_predictions.parquet", incident_keys), ("ridge_predictions.parquet", pair_keys)):
        path = scored / name
        if file_sha256(path) != inputs["private_predictions_sha256"][name]:
            raise ValueError(f"Saved digest differs for {name}.")
        frames.append(con.read_parquet(str(path)).order(", ".join(keys)).df())
    return frames


def verify_historical_reports(scored):
    """Run inside the archived source tree and compare both original report files."""
    from scripts import evaluate_supervised_holdout as original

    json_path = original.REPORT / "final_holdout.json"
    md_path = original.REPORT / "final_holdout.md"
    published = original.read_json(json_path)
    freeze = published["freeze"]
    inputs = original.read_json(scored / "inputs.json")
    original.require(inputs == published["inputs"] and inputs["freeze_sha256"] == original.signature(freeze),
                     "Saved predictions belong to a different freeze.")
    for name, digest in freeze["scoring_source_sha256"].items():
        path = original.ROOT / "scripts" / name
        original.require(original.file_sha256(path) == digest, f"Historical digest differs for {name}.")

    with (
        original.duckdb.connect(config={"threads": original.THREADS}) as con,
        original.threadpool_limits(limits=original.THREADS),
    ):
        rows, pairs = read_predictions(con, scored, inputs, original.KEYS, original.PAIR_KEYS)
        metrics = original.metric_summary(rows, pairs)
    metrics.update(freeze=freeze, inputs=inputs)
    rebuilt_json = (json.dumps(metrics, indent=2, allow_nan=False) + "\n").encode("utf-8")
    rebuilt_md = original.final_report(metrics).encode("utf-8")
    original.require(rebuilt_json == json_path.read_bytes(), "Rebuilt JSON differs from the historical report.")
    original.require(rebuilt_md == md_path.read_bytes(), "Rebuilt Markdown differs from the historical report.")
    print(f"Reproduced the historical JSON and Markdown byte for byte from {len(rows):,} saved incident "
          f"predictions and {len(pairs):,} saved pair predictions.")


def replay_published_reports(root, scored):
    if not (scored / "inputs.json").is_file():
        raise SystemExit(f"Replay requires the existing private prediction files in {scored}.")
    archive = subprocess.run(
        ["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "archive", "--format=zip", resolve_replay_commit(root), "scripts",
         (REPORT_DIR / "final_holdout.json").as_posix(), (REPORT_DIR / "final_holdout.md").as_posix()],
        cwd=root, capture_output=True,
    )
    if archive.returncode:
        error = archive.stderr.decode(errors="replace").strip()
        raise SystemExit(f"Replay requires Git history containing {REPLAY_COMMIT}.\n{error}")
    with TemporaryDirectory(prefix="triagelens-holdout-replay-") as scratch:
        with ZipFile(BytesIO(archive.stdout)) as source:
            source.extractall(scratch)
        verifier = Path(scratch) / Path(__file__).name
        copyfile(__file__, verifier)
        result = subprocess.run([sys.executable, "-E", "-B", str(verifier), str(scored)], cwd=scratch)
        if result.returncode:
            raise SystemExit(result.returncode)


if __name__ == "__main__":
    verify_historical_reports(Path(sys.argv[1]))
