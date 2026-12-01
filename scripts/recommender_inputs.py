"""Load scoped development queues and reproduce their three matched baselines."""

import argparse
from dataclasses import asdict, dataclass
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from scripts.evaluation_data import ranking_data
from scripts.prepare_guide import DEVELOPMENT_INCIDENTS, DEVELOPMENT_RANKS, GRADES, REFERENCE_AUDIT
from scripts.preprocessing import feature_columns
from scripts.reproducibility import source_sha256
from scripts.run_unsupervised import RANK_DISTANCE_DECIMALS, fit_novelty, novelty_distances
from scripts.train_supervised import (
    FOLDS, KEYS, ROOT, SEED, THREADS, TP, benchmark_configs, file_sha256, fit_classifier, read_json,
    write_json, write_parquet,
)

PART4_METRICS = ROOT / "reports/04_supervised/metrics.json"
PART5_METRICS = ROOT / "reports/05_unsupervised/metrics.json"
SCORE_COLUMNS = ["rarity", "attack_svm", "dbscan"]


@dataclass(frozen=True)
class DevelopmentInputs:
    history: pd.DataFrame
    candidates: pd.DataFrame
    evaluation: pd.DataFrame
    alignment: pd.DataFrame
    provenance: dict


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_development(data_root=ROOT / "data"):
    """Read only the two development exports under a project's data directory."""
    data_root = Path(data_root).resolve()
    require(data_root.name == "data", "The input directory must be named data and contain development/.")
    incidents = data_root.parent / DEVELOPMENT_INCIDENTS
    ranks = data_root.parent / DEVELOPMENT_RANKS
    reference = read_json(PART5_METRICS)
    hashes = {"incidents_sha256": file_sha256(incidents), "development_ranks_sha256": file_sha256(ranks)}
    require(all(reference["provenance"][key] == digest for key, digest in hashes.items()),
            "Development inputs differ from the audited Part 5 exports.")

    with duckdb.connect(config={"threads": THREADS}) as db:
        ranking = ranking_data(db, output_root=data_root.parent)
        ranking.fit_incidents.create_view("history")
        ranking.candidates.create_view("candidates")
        history = db.sql("""
            SELECT h.*, o.validation_fold FROM history h JOIN ranking_org o USING (OrgId)
            ORDER BY OrgId, IncidentId
        """).df()
        candidates = db.sql(f"""
            SELECT c.*, o.validation_fold, md5(concat('{SEED}:', OrgId, ':', IncidentId)) AS tie
            FROM candidates c JOIN ranking_org o USING (OrgId) ORDER BY OrgId, IncidentId
        """).df()
        evaluation = ranking.evaluation.order("OrgId, IncidentId").df()
        alignment = db.read_parquet(str(incidents)).project(
            "OrgId, IncidentId, validation_fold, official_partition, IncidentGrade"
        ).order("OrgId, IncidentId").df()

    fold_columns = KEYS + ["validation_fold"]
    eval_keys = candidates[KEYS + ["evaluation_split"]]
    require(eval_keys.equals(evaluation[eval_keys.columns]), "Queue scoring keys and evaluation keys differ.")
    require(not alignment[fold_columns].isna().any().any()
            and not alignment.duplicated(KEYS).any()
            and alignment.groupby("OrgId").validation_fold.nunique().eq(1).all(),
            "Every scoped incident must have a unique key and one organisation fold.")
    audit = read_json(ROOT / REFERENCE_AUDIT)
    for partition, fold, orgs, rows, *support in audit["org_splits"]:
        if partition == "development":
            subset = alignment.loc[alignment.validation_fold.eq(fold)]
            require(len(subset) == rows and subset.OrgId.nunique() == orgs
                    and subset.IncidentGrade.value_counts().reindex(GRADES, fill_value=0).tolist() == support,
                    f"Fold {fold} differs from the audited development cohort.")
    require(set(alignment.validation_fold) == set(FOLDS), "Expected the five development folds.")

    membership = pd.concat([history[fold_columns].assign(queue_candidate=False),
                            candidates[fold_columns].assign(queue_candidate=True)], ignore_index=True)
    membership = membership.sort_values(KEYS, ignore_index=True)
    require(membership[fold_columns].equals(alignment[fold_columns]),
            "Candidate and history keys must exactly partition the scoped export with identical folds.")
    alignment["queue_candidate"] = membership.queue_candidate
    ranked = evaluation.loc[evaluation.QueueRank.notna(), ["OrgId", "QueueRank"]]
    rank_sets = ranked.groupby("OrgId").QueueRank.agg(lambda ranks: sorted(ranks.tolist()))
    require(len(rank_sets) == candidates.OrgId.nunique()
            and rank_sets.map(lambda ranks: ranks == list(range(1, 21))).all(),
            "Every development queue needs the twenty unique published ranks.")
    official_candidates = alignment.OrgId.isin(ranked.OrgId) & alignment.official_partition.eq("test")
    require(alignment.queue_candidate.equals(official_candidates),
            "Candidates must be the full graded official-test queues of ranked development organisations.")
    warm_orgs = alignment.loc[alignment.official_partition.eq("train"), "OrgId"]
    warm = candidates.OrgId.isin(warm_orgs)
    require(candidates.evaluation_split.eq("warm").equals(warm)
            and candidates.evaluation_split.loc[~warm].eq("development_no_history").all(),
            "Queue cohorts differ from official development history availability.")
    require(len(candidates) == reference["queue_comparison"]["candidates"]
            and len(rank_sets) == reference["queue_comparison"]["queues"],
            "The development queue population differs from Part 5.")
    require(not {"IncidentGrade", "QueueRank"} & set(candidates.columns),
            "Candidate model inputs must exclude outcome fields.")
    return DevelopmentInputs(history, candidates, evaluation, alignment, {
        **hashes, "development_incidents": len(alignment), "history_incidents": len(history),
        "candidate_incidents": len(candidates), "queues": len(rank_sets),
        "published_expert_ranks": len(ranked),
        "queues_by_release_cohort": candidates.groupby("evaluation_split").OrgId.nunique().to_dict(),
    })


def read_saved_novelty(path, inputs, reference):
    """Verify the released Part 5 score table against the entire development index."""
    with duckdb.connect(config={"threads": THREADS}) as db:
        saved = db.read_parquet(str(path)).order("OrgId, IncidentId").df()
    fields = KEYS + ["validation_fold", "queue_candidate", "IncidentGrade"]
    require(saved[fields].equals(inputs.alignment[fields]),
            "Saved Part 5 OOF rows differ from development keys, folds, queue membership or grades.")
    require(np.isfinite(saved.novelty_distance).all() and saved.novelty_distance.ge(0).all(),
            "Saved Part 5 OOF distances must be finite and nonnegative.")
    eps_by_fold = {row["fold"]: row["fit"]["dbscan"]["selected"]["eps"] for row in reference["folds"]}
    require(saved.novel.eq(saved.novelty_distance.gt(saved.validation_fold.map(eps_by_fold))).all(),
            "Saved Part 5 flags disagree with the committed fold eps values.")
    return saved.loc[saved.queue_candidate].set_index(KEYS)


def compare_novelty_fit(fit, expected, fold):
    fields = ["history_incidents", "history_organisations", "normal_incidents", "sample_incidents",
              "sample_organisations", "sample_grades", "pca_components"]
    require(all(fit[key] == expected[key] for key in fields),
            f"Part 5 history, training sample or PCA differs in fold {fold}.")
    selected = fit["dbscan"]["selected"]
    prior = expected["dbscan"]["selected"]
    fields = ["min_samples", "clusters", "coverage", "core_points", "eps"]
    require(all(selected[key] == prior[key] for key in fields),
            f"Part 5 DBSCAN selection differs in fold {fold}.")
    np.testing.assert_allclose(fit["pca_variance"], expected["pca_variance"], rtol=1e-10, atol=1e-10)


def selected_keys(scores, candidates, column, budget=10):
    keyed = scores.merge(candidates[KEYS + ["tie"]], on=KEYS, validate="one_to_one")
    ranking = keyed.sort_values(["OrgId", column, "tie", "IncidentId"], ascending=[True, False, True, True])
    return ranking.groupby("OrgId").head(budget)[KEYS].reset_index(drop=True)


def check_historical_baselines(scores, inputs, reference):
    """Reconcile the committed Part 4/5 queue reports at the common ten-review budget."""
    proof = {}
    for method in SCORE_COLUMNS:
        keys = selected_keys(scores, inputs.candidates, method)
        actual = keys.merge(inputs.evaluation, on=KEYS, validate="one_to_one")
        proof[method] = {"expert_top10_hits": int(actual.QueueRank.between(1, 10).sum()),
                         "confirmed_attacks": int(actual.IncidentGrade.eq(TP).sum())}
    part5_counts = reference["queue_comparison"]
    require(proof["rarity"]["confirmed_attacks"] == part5_counts["detector_rarity"]["attacks"]
            and proof["dbscan"]["confirmed_attacks"] == part5_counts["dbscan_novelty"]["attacks"],
            "Matched attack counts differ from the Part 5 development queue report.")
    slots = reference["queue_comparison"]["queues"] * 10
    expected = {"rarity": ("30.64%", "21.83%"), "attack_svm": ("14.25%", "28.40%")}
    require(all(tuple(f"{count / slots:.2%}" for count in proof[method].values()) == ratios
                for method, ratios in expected.items()),
            "Matched expert or attack shares differ from the Part 4 development queue report.")
    return proof


def rebuild_scores(inputs, recipe, reference, saved):
    by_fold = []
    records = []
    reference_fit = {row["fold"]: row["fit"] for row in reference["folds"]}
    for fold in FOLDS:
        train = inputs.history.loc[inputs.history.validation_fold.ne(fold)]
        valid = inputs.candidates.loc[inputs.candidates.validation_fold.eq(fold)]
        require(not set(train.OrgId) & set(valid.OrgId), f"Baseline fit overlaps validation organisations in fold {fold}.")

        options = feature_columns(include_impacted=recipe.include_impacted)
        model, sampled, svm_fit = fit_classifier(train, "attack", recipe)
        require(not svm_fit["convergence_warnings"], f"Attack SVM did not converge in fold {fold}.")
        fold_scores = valid[KEYS].copy()
        fold_scores["attack_svm"] = model.decision_function(valid[options])
        counts = train.detector_ids.explode().value_counts()
        frequency = valid.detector_ids.explode().map(counts).fillna(0)
        fold_scores["rarity"] = -frequency.groupby(level=0).min()
        del model, sampled

        novelty, novelty_fit = fit_novelty(train)
        compare_novelty_fit(novelty_fit, reference_fit[fold], fold)
        distance = novelty_distances(novelty, valid)
        fold_scores["dbscan"] = np.around(distance, RANK_DISTANCE_DECIMALS)
        max_distance_error = None
        if saved is not None:
            prior = saved.loc[pd.MultiIndex.from_frame(valid[KEYS])]
            np.testing.assert_array_equal(-fold_scores.rarity.to_numpy(), prior.detector_rarity.to_numpy())
            np.testing.assert_allclose(distance, prior.novelty_distance, rtol=1e-10, atol=1e-10)
            max_distance_error = float(np.max(np.abs(distance - prior.novelty_distance)))
            prior_scores = fold_scores.assign(dbscan=prior.novelty_distance.round(RANK_DISTANCE_DECIMALS).to_numpy())
            require(selected_keys(fold_scores, valid, "dbscan").equals(selected_keys(prior_scores, valid, "dbscan")),
                    f"Replayed and saved Part 5 top-ten orders differ in fold {fold}.")
            fold_scores["dbscan"] = prior_scores.dbscan
        by_fold.append(fold_scores)
        records.append({
            "fold": fold, "history_incidents": len(train), "history_organisations": int(train.OrgId.nunique()),
            "candidate_incidents": len(valid), "candidate_organisations": int(valid.OrgId.nunique()),
            "attack_svm_fit_incidents": svm_fit["fit_rows"], "attack_svm_fit_organisations": svm_fit["fit_orgs"],
            "attack_svm_fit_support": svm_fit["fit_support"], "attack_svm_iterations": svm_fit["fit_iterations"],
            "dbscan_training_sample": novelty_fit["sample_incidents"], "dbscan_pca_components": novelty_fit["pca_components"],
            "dbscan_settings": {name: novelty_fit["dbscan"]["selected"][name]
                                for name in ("eps", "min_samples", "core_points")},
            "max_replayed_dbscan_distance_error": max_distance_error,
        })
        print(f"Verified three baselines for development fold {fold} ({len(valid):,} candidates).", flush=True)
    scores = pd.concat(by_fold, ignore_index=True).sort_values(KEYS, ignore_index=True)
    check_scores(scores, inputs)
    return scores, records


def check_scores(scores, inputs):
    require(scores[KEYS].equals(inputs.candidates[KEYS]) and np.isfinite(scores[SCORE_COLUMNS]).all().all(),
            "Every eligible development candidate needs exactly one finite score per baseline.")


def baseline_scores(inputs, *, novelty_path=None, cache_dir=None, rebuild=False):
    """Return matched higher-is-better scores and aggregate provenance for the run."""
    reference = read_json(PART5_METRICS)
    part4 = read_json(PART4_METRICS)
    name = part4["evaluation"]["targets"]["attack"]["selected"]
    recipe = next(config for config in benchmark_configs() if config.name == name)
    sources = {*reference["provenance"]["source_sha256"],
               "scripts/recommender_inputs.py", "scripts/check_supervised_queues.py", "scripts/train_supervised.py",
               "reports/04_supervised/metrics.json", "reports/05_unsupervised/metrics.json"}
    source_hashes = {name: source_sha256(ROOT / name) for name in sorted(sources)}
    novelty_path = Path(novelty_path) if novelty_path is not None else None
    request = {
        "development_inputs": inputs.provenance, "attack_svm_recipe": asdict(recipe),
        "dbscan_rank_decimals": RANK_DISTANCE_DECIMALS, "tie_breaker_seed": SEED,
        "saved_part5_oof_sha256": file_sha256(novelty_path) if novelty_path is not None else None,
        "source_sha256": source_hashes,
        "part5_source_matches_reference": all(source_hashes[name] == digest
                                             for name, digest in reference["provenance"]["source_sha256"].items()),
        "packages": {name: version(name) for name in ("duckdb", "numpy", "pandas", "scikit-learn", "scipy")},
    }
    if cache_dir is not None:
        cache_dir = Path(cache_dir)
        score_path = cache_dir / "baseline_scores.parquet"
        meta_path = cache_dir / "baseline_provenance.json"
        if not rebuild and score_path.is_file() and meta_path.is_file():
            metadata = read_json(meta_path)
            if metadata["inputs"] == request and metadata["parquet_sha256"] == file_sha256(score_path):
                with duckdb.connect(config={"threads": THREADS}) as db:
                    scores = db.read_parquet(str(score_path)).df()
                check_scores(scores, inputs)
                require(metadata["provenance"]["historical_baseline_check"] ==
                        check_historical_baselines(scores, inputs, reference), "Baseline cache reconciliation failed.")
                return scores, metadata["provenance"]

    saved = read_saved_novelty(novelty_path, inputs, reference) if novelty_path is not None else None
    with threadpool_limits(limits=THREADS):
        scores, folds = rebuild_scores(inputs, recipe, reference, saved)
    provenance = {
        **request, "folds": folds, "saved_part5_oof_rows_checked": len(inputs.alignment) if saved is not None else 0,
        "part5_distances_replayed": len(scores),
        "historical_baseline_check": check_historical_baselines(scores, inputs, reference),
    }
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=cache_dir) as staging:
            pending = Path(staging) / score_path.name
            write_parquet(pending, scores)
            metadata = {"inputs": request, "parquet_sha256": file_sha256(pending), "provenance": provenance}
            write_json(Path(staging) / meta_path.name, metadata)
            pending.replace(score_path)
            (Path(staging) / meta_path.name).replace(meta_path)
    return scores, provenance


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=ROOT / "data",
                        help="Directory named data containing the audited development/ exports.")
    parser.add_argument("--novelty-path", type=Path, help="Optional saved Part 5 development OOF Parquet.")
    parser.add_argument("--cache-dir", type=Path, default=ROOT / "data/part6")
    parser.add_argument("--rebuild", action="store_true", help="Recompute scores even if a matching cache exists.")
    args = parser.parse_args()
    inputs = load_development(args.data_root)
    scores, provenance = baseline_scores(inputs, novelty_path=args.novelty_path,
                                         cache_dir=args.cache_dir, rebuild=args.rebuild)
    print(f"Verified {len(scores):,} candidate rows. {provenance['historical_baseline_check']}")


if __name__ == "__main__":
    main()
