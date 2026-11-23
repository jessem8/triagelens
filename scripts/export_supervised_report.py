"""Export the aggregate Part 4 report from an existing development run."""

import json
from pathlib import Path

import pandas as pd


def export_report(root):
    run = root / "data/part4/development"
    report_dir = root / "reports/04_supervised"
    report_dir.mkdir(parents=True, exist_ok=True)
    target_f1 = 0.60
    final_link = (
        "The [final holdout report](final_holdout.md) compares the frozen models on the reserved organisations."
        if (report_dir / "final_holdout.md").is_file() and (report_dir / "final_holdout.json").is_file()
        else "The final unseen-organisation evaluation is pending."
    )

    def load(name):
        return json.loads((run / (name + ".json")).read_text(encoding="utf-8"))

    evaluation, manifest, curves = [
        load(name) for name in ["evaluation", "benchmark_manifest", "curves"]
    ]
    ridge, safety, drift, explain, bundles, smoke = [
        load(name) for name in ["ridge", "safety", "drift", "explanations", "bundles", "smoke"]
    ]
    selected = {target: row["selected"] for target, row in evaluation["targets"].items()}
    risk = safety["risk_check"]

    report_tables = {}
    for target, result in evaluation["targets"].items():
        report_tables[target] = pd.DataFrame([
            {"configuration": name, "mean_fold_macro_f1": row["mean_fold_macro_f1"],
             "pooled_macro_f1": row["pooled"]["macro_f1"],
             "TP_recall": row["pooled"]["per_class"]["TruePositive"]["recall"],
             "mean_fold_TP_AP": row["mean_fold_attack_average_precision"]}
            for name, row in result["configurations"].items()
        ]).sort_values("mean_fold_macro_f1", ascending=False)

    def markdown_table(frame):
        lines = ["| " + " | ".join(frame.columns) + " |", "| " + " | ".join(["---"] * len(frame.columns)) + " |"]
        for row in frame.itertuples(index=False, name=None):
            lines.append("| " + " | ".join(f"{v:.4f}" if isinstance(v, float) else str(v) for v in row) + " |")
        return "\n".join(lines)

    snapshot = {"evaluation": evaluation, "ridge": ridge, "safety": safety, "drift": drift,
                "explanations": explain, "bundles": bundles, "smoke": smoke, "manifest": manifest}
    if (run / "feature_probe.json").is_file():
        snapshot["feature_probe"] = load("feature_probe")
    # The committed curves keep only the configurations the notebook plots (the best of each family)
    # plus detector lookup as the reference. The full set stays in data/part4/development/curves.json.
    families = ("logistic", "linear_svm", "knn", "rbf_svm")
    plotted = {}
    for target, result in evaluation["targets"].items():
        configs = result["configurations"]
        best = [
            min((name for name, row in configs.items() if row["config"]["family"] == family),
                key=lambda name: (-configs[name]["mean_fold_macro_f1"], name))
            for family in families
        ]
        plotted[target] = sorted({*best, "detector_lookup"})
    report_curves = {
        "benchmark_fingerprint": curves["benchmark_fingerprint"],
        "kept": "Best configuration of each model family by mean fold macro-F1, plus detector lookup. "
                "All folds and classes for those configurations. The full set is in the local development run.",
        "targets": {target: {name: curves["targets"][target][name] for name in names}
                    for target, names in plotted.items()},
    }
    for name, content in [("metrics", snapshot), ("curves", report_curves)]:
        (report_dir / (name + ".json")).write_text(
            json.dumps(content, ensure_ascii=True, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )

    grade = evaluation["targets"]["grade"]["configurations"][selected["grade"]]
    lookup = evaluation["targets"]["grade"]["configurations"]["detector_lookup"]
    missed = explain["targets"]["attack"]["examples"]["false_negative"]
    attack = evaluation["targets"]["attack"]["configurations"][selected["attack"]]
    fold_gains = [model["macro_f1"] - reference["macro_f1"]
                  for model, reference in zip(grade["folds"], lookup["folds"], strict=True)]
    wins = sum(gain > 0 for gain in fold_gains)
    largest = max(range(len(fold_gains)), key=lambda fold: fold_gains[fold])
    others_not_positive = all(gain <= 0 for fold, gain in enumerate(fold_gains) if fold != largest)
    development_gain = (
        f"The selected model beat detector lookup in {wins} of {len(fold_gains)} folds. Its mean advantage of "
        f"{sum(fold_gains) / len(fold_gains):+.4f} macro-F1 "
        + (f"comes from fold {largest} alone ({fold_gains[largest]:+.4f}); the other folds are at or below zero."
           if others_not_positive else f"is largest in fold {largest} ({fold_gains[largest]:+.4f}).")
    )
    final_result = ""
    final_path = report_dir / "final_holdout.json"
    if final_path.is_file():
        final = json.loads(final_path.read_text(encoding="utf-8"))
        final_f1 = final["grade"]["grade"]["macro_f1"]
        final_lookup = final["grade"]["lookup"]["macro_f1"]
        difference = final["grade"]["grade_minus_lookup"]
        low, high = difference["paired_95"]
        comparison = ("beats" if low > 0 else "is below" if high < 0 else "does not beat")
        final_result = (
            f"On {final['population']['incidents']:,} incidents from {final['population']['organisations']:,} "
            f"reserved organisations, the grade model scored {final_f1:.4f} pooled macro-F1 against "
            f"{final_lookup:.4f} for detector lookup, so it {comparison} the lookup (paired difference "
            f"{difference['macro_f1']:+.4f}, 95% interval [{low:+.4f}, {high:+.4f}]). The {target_f1:.2f} target was "
            + ("met. " if final_f1 >= target_f1 else "missed. ")
            + f"Pooled macro-F1 fell from {grade['pooled']['macro_f1']:.4f} in development to "
            f"{final_f1:.4f} on the reserved organisations."
        )
    parts = [
        "# TriageLens | Supervised development",
        f"On the same five development folds, detector lookup reached "
        f"{lookup['mean_fold_macro_f1']:.4f} mean fold macro-F1 and the selected grade model reached "
        f"{grade['mean_fold_macro_f1']:.4f}. The project target is 0.60 on the reserved final "
        "unseen-organisation evaluation. Macro-F1 averages each grade's F1, "
        "which balances precision (how often a predicted grade is correct) and recall "
        "(how many incidents of that grade the model finds). " + development_gain + " " + final_link,
        *([final_result] if final_result else []),
        f"The binary classifier missed an attack in the explanation fold. It predicted Other with a "
        f"decision margin of {missed['true_positive_score']:.4f}, where zero separates the two classes. "
        "The incident's dominant detector had appeared in the fitting data.",
        f"At the diagnostic cutoff of {risk['cutoff']:g}, the separate safety model would have proposed "
        f"{risk['closed']:,} closures, including {risk['true_positives_closed']} real attacks. "
        "No cutoff qualified. Every incident goes to analyst review.",
        f"Every core configuration scored all {evaluation['oof_population']['rows']:,} development incidents "
        f"from {evaluation['oof_population']['organisations']:,} organisations once across five fixed folds. "
        "These full-snapshot results support development selection. The reserved final holdout was excluded.",
        "The [development queue comparison](queue_check.md) measures agreement with expert priorities "
        "and attack yield in the first ten incidents. It also breaks down the grade-model gain by fold.",
        "## Grade and attack classification",
        f"The selected core grade recipe is {selected['grade']}, with mean fold macro-F1 "
        f"{grade['mean_fold_macro_f1']:.4f} and pooled macro-F1 {grade['pooled']['macro_f1']:.4f}. "
        f"Its development difference from the 0.60 target is {grade['mean_fold_macro_f1'] - target_f1:+.4f}. "
        f"The separately fitted attack recipe is {selected['attack']}, with mean fold macro-F1 "
        f"{attack['mean_fold_macro_f1']:.4f}.",
        "### Three-class grade", markdown_table(report_tables["grade"]),
        "### True-positive versus other", markdown_table(report_tables["attack"]),
        "KNN uses up to 16,000 fitting rows and RBF SVM up to 6,000. Every validation population keeps its real "
        "grade prevalence. Fit sizes differ across families, so scores compare bounded recipes and do not isolate "
        "algorithm effects. Logistic regression and linear SVM compare full unweighted, class-weighted and "
        "training-only undersampled fits. Their no-impact ablations match the full unweighted fits.",
        "![Pooled grade confusion matrices](grade_confusion.png)",
        "![Attack confusion matrices](attack_confusion.png)",
        "![Fold 0 attack curves](attack_curves.png)",
        "ROC/AUC and attack precision-recall metrics are computed within each fold. SVM scores are uncalibrated. "
        "metrics.json contains every class, fold, support, timing and pooled result. curves.json contains the "
        "fold curve coordinates of the plotted configurations and detector lookup.",
        "## Organisation variation and errors",
        "![Per-organisation macro-F1](organisation_f1.png)",
        f"On unseen or missing dominant detectors, the core grade model recovered "
        f"{grade['slices']['unseen_or_missing_dominant_detector']['per_class']['TruePositive']['recall']:.2%} "
        f"of true positives. The binary classifier recovered "
        f"{attack['slices']['unseen_or_missing_dominant_detector']['per_class']['TruePositive']['recall']:.2%}. "
        "Both miss most attacks in this development slice.",

        evaluation["detector_slices"] + " " + evaluation["absent_class"] + " " + evaluation["uncertainty"],
        "The notebook shows single-alert and multi-alert slices, known/unseen dominant detectors, validation-sample "
        "permutation sensitivity and commented binary mistakes. ATT&CK is incident context. Example identities and "
        "telemetry values stay local.",
    ]
    if "feature_probe" in snapshot:
        probe = snapshot["feature_probe"]
        lower, upper = probe["paired_pooled_gain_bootstrap_95"]
        parts += [
            "## Bounded feature comparison",
            "The probe adds log evidence counts by entity type, all snapshot category memberships and a capped "
            "categorical encoding of the dominant anonymised AlertTitle code. It matches training sampling and "
            "all five validation populations of the selected core linear recipe.",
            f"Mean fold gain {probe['mean_fold_gain']:+.4f}. The paired pooled gain interval is "
            f"[{lower:+.4f}, {upper:+.4f}]. " +
            ("The expansion met the adoption rule." if probe["candidate_for_later_freeze"] else
             "The expansion did not meet the adoption rule and was rejected."),
        ]
    fence = chr(96) * 3
    parts += [
        "## Ridge and evidence-date drift",
        f"Ridge evaluated {ridge['pooled_pairs']:,} supported organisation-detector pairs, each with at least five "
        "graded incidents. It uses five evidence averages. Pair grade counts and rates supply targets and audit "
        "fields, with separate fit and validation cohorts.",
        markdown_table(pd.DataFrame(ridge["pooled"]).T.rename_axis("method").reset_index()),
        (f"Ridge is a negative result. Its pooled RMSE {ridge['pooled']['ridge']['rmse']:.4f} is worse than "
         f"{ridge['pooled']['fit_mean_baseline']['rmse']:.4f} for the fit-mean baseline, and its R2 is "
         f"{ridge['pooled']['ridge']['r2']:.4f}. The five evidence averages do not predict the false-positive share."
         if ridge["pooled"]["ridge"]["rmse"] >= ridge["pooled"]["fit_mean_baseline"]["rmse"] else
         f"Ridge pooled RMSE {ridge['pooled']['ridge']['rmse']:.4f} against "
         f"{ridge['pooled']['fit_mean_baseline']['rmse']:.4f} for the fit-mean baseline."),
        f"The frozen chronological run fitted {drift['partition_counts']['train']:,} pre-cutoff incidents and "
        f"evaluated {drift['partition_counts']['test']:,} post-cutoff incidents at {drift['cutoff_utc']} UTC. "
        f"Macro-F1 was {drift['macro_f1']:.4f}, with {drift['fit_validation_org_overlap']:,} organisations on "
        "both sides. Crossing and missing-time cases were excluded. Analyst grade availability at the cutoff "
        "is unverified. Timestamps include anonymisation noise.",
        "## Safety",
        "The distinct safety model uses separate fit/inner selection, probability calibration, threshold selection "
        "and risk-check organisations. The fitted model, calibrator and cutoff were frozen before risk scoring. "
        "Historical probes had already explored these development organisations.",
        ("A cutoff qualified in development. " if safety["development_qualified"] else
         "No cutoff qualified. ") + f"The fixed risk-check cutoff {risk['cutoff']:g} proposed "
        f"{risk['closed']:,}/{risk['incidents']:,} closures ({risk['workload_reduction']:.3%}), including "
        f"{risk['true_positives_closed']} true positives, across {risk['closing_organisations']} closing "
        f"organisations. " + ("The upper estimate was withheld because the closure count was below 300. "
        if risk["one_sided_95_upper"] is None else f"The one-sided upper estimate was {risk['one_sided_95_upper']:.4f}. ") +
        "Analyst review remains active.",
        "The support rules require 300 closures, 30 closing organisations and five organisations with errors "
        "before the one-sided 95% whole-organisation bootstrap estimate. Zero observed errors alone cannot "
        "establish risk below 1%. The development thresholds produced no eligible policy for confirmation.",
        "## Reproduce results",
        "From the repository root, use Python 3.13 and requirements.txt.",
        fence + "sh\npython scripts/prepare_guide.py\npython -m scripts.train_supervised all\n"
        "python -m scripts.supervised_evaluation\npython -m scripts.supervised_feature_probe\n"
        "jupyter execute --timeout=7200 --inplace notebooks/04_supervised.ipynb\n" + fence,
        "The feature probe applies when core grade mean fold macro-F1 is below 0.60. Set TRIAGELENS_RUN_PART4=1 "
        "to invoke the model commands from the notebook. The evaluator checks "
        "the saved prediction keys and outcomes before computing these results.",
        "Candidate grading bundles and the distinct safety bundle stay in ignored data/part4/development/bundles/. "
        "Each grading bundle passed identical prediction and score reload checks on 512 development examples. "
        f"The safety bundle passed {safety['reload_check_rows']} calibration-example checks. Bundles include "
        "fitted preprocessing, schema, class order, versions and provenance.",
        "## Limitations",
        "These scores support development selection. Bootstrap intervals are conditional on fitted models and "
        "omit selection uncertainty. Snapshot availability at the first alert is unverified even for single-alert "
        "incidents. These results describe retrospective snapshots. Clustering, the recommender and the demo "
        "are separate project parts.",
        ""
        "Workflow guidance used Kassis et al., Scientific Agent Skills (2026). "
        "[Reference](https://doi.org/10.48550/arXiv.2609.00065)",
    ]
    (report_dir / "README.md").write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    print("Wrote development report and aggregate JSON to", report_dir.relative_to(root))


if __name__ == "__main__":
    export_report(Path(__file__).resolve().parents[1])
