"""Write the Part 5 figures and an aggregate report from the measured results."""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from scipy.cluster.hierarchy import dendrogram


def save_plots(directory, clustering, plot_data):
    points, tree, groups = plot_data
    figure, (elbow, quality) = plt.subplots(1, 2, figsize=(10, 3.6), layout="constrained")
    kmeans = clustering["kmeans_grid"]
    elbow.plot([item["k"] for item in kmeans], [item["inertia"] for item in kmeans], "o-", color="#244d87")
    elbow.set(title="K-Means elbow", xlabel="Clusters", ylabel="Within-cluster sum of squares")
    for name, grid, color in (("K-Means", kmeans, "#244d87"), ("Ward CAH", clustering["ward_grid"], "#a85123")):
        quality.plot([item["k"] for item in grid], [item["silhouette"] for item in grid], "o-", color=color, label=name)
        best = next(item for item in grid if item["k"] == clustering["selected_k"][name])
        quality.scatter(best["k"], best["silhouette"], s=105, edgecolors=color, facecolors="none")
    quality.set(title="Silhouette on the same training subsample", xlabel="Clusters", ylabel="Mean silhouette")
    quality.legend(frameon=False)
    figure.savefig(directory / "cluster_selection.png", dpi=150)
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(9, 3.45), layout="constrained")
    dendrogram(tree, truncate_mode="lastp", p=24, ax=axis, color_threshold=0, above_threshold_color="#244d87")
    axis.set(title=f"Ward dendrogram (selected cut k = {clustering['selected_k']['Ward CAH']})",
             xlabel="Collapsed branches (labels show incident counts)", ylabel="Merge distance")
    axis.tick_params(axis="x", labelsize=8)
    figure.savefig(directory / "ward_dendrogram.png", dpi=150)
    plt.close(figure)

    figure, axes = plt.subplots(1, 3, figsize=(11.5, 4), sharex=True, sharey=True, layout="constrained")
    palette = plt.get_cmap("tab20")
    for axis, (name, labels) in zip(axes, groups.items(), strict=True):
        unique = sorted(set(labels), key=lambda label: (label != -1, label))
        for label in unique:
            selected = labels == label
            color = "#9b9b9b" if label == -1 else palette(int(label) % palette.N)
            axis.scatter(points[selected, 0], points[selected, 1], c=[color], s=5, alpha=0.45, linewidths=0)
        count = len(unique) - int(-1 in unique)
        note = " | grey marks noise" if -1 in unique else ""
        axis.set(title=f"{name} | {count} clusters{note}", xlabel="PC 1")
        axis.title.set_fontsize(10)
    axes[0].set_ylabel("PC 2")
    first_two = sum(clustering["pca_variance"][:2])
    figure.suptitle(f"The first two components explain {first_two:.1%} of training variance")
    figure.savefig(directory / "pca_clusters.png", dpi=150)
    plt.close(figure)


def write_report(directory, results, plot_data):
    save_plots(directory, results["clustering"], plot_data)
    cluster = results["clustering"]
    anomaly = results["anomaly"]
    comparison = results["queue_comparison"]
    selected = cluster["dbscan"]["selected"]
    ref = comparison["detector_rarity"]
    novel = comparison["dbscan_novelty"]
    lines = [
        "# TriageLens | Part 5 unsupervised learning", "",
        "The clustering describes patterns in incident snapshots. The queue experiment asks whether distance from "
        "familiar incidents surfaces more confirmed attacks within ten reviews per organisation.", "",
        "## Ten reviews per queue", "",
        f"The matched comparison covers {comparison['candidates']:,} candidates in {comparison['queues']} warm "
        "development queues. Both methods reviewed ten incidents per queue. Rarity uses the least frequent "
        "detector in each incident. Novelty orders incidents by decreasing distance from the nearest training "
        f"core point. The ranking rounds distances to {comparison['rank_distance_decimals']} decimal places so "
        "floating-point differences across runtimes cannot decide near-ties. Both orders use the same seeded "
        "tie-breaker. The fitted novelty flags use the original distances.", "",
        "| Order | Confirmed attacks | Other incidents | Mean attacks per ten |",
        "| --- | ---: | ---: | ---: |",
        f"| Detector rarity | {ref['attacks']:,} | {ref['non_attacks']:,} | {ref['attacks_per_ten']:.3f} |",
    ]
    if novel:
        low, high = comparison["paired_95_interval"]
        decision = "Carry novelty forward for Part 6 to validate." if comparison["recommend_novelty"] else (
            "Keep detector rarity as the comparator and leave novelty out of the Part 6 ranker.")
        lines += [f"| DBSCAN novelty | {novel['attacks']:,} | {novel['non_attacks']:,} | {novel['attacks_per_ten']:.3f} |",
                  "", f"Novelty minus rarity was {comparison['paired_gain_per_ten']:+.3f} attacks per ten, with "
                  f"a paired 95% interval of [{low:+.3f}, {high:+.3f}] from 2,000 organisation resamples. "
                  "The adoption rule requires a positive lower bound. " + decision]
    else:
        lines += ["", "At least one fold had no usable core. The comparison could not support adoption."]
    lines += [
        "", "These are retrospective attack counts. Expert agreement and the reserved cold queues were outside this evaluation.",
        "", "## Incident clusters", "",
        f"One {cluster['sample_incidents']:,}-incident sample from development folds 1 through 4 was used for all "
        f"three clusterings. PCA retained {cluster['pca_components']} components, which explained "
        f"{sum(cluster['pca_variance']):.1%} of the training variance. The feature set excludes the impact "
        "annotation because its availability at the decision time is unverified.", "",
        f"The highest silhouette selected **{cluster['selected_k']['K-Means']} K-Means clusters** and "
        f"**{cluster['selected_k']['Ward CAH']} Ward clusters**. The elbow shows the drop in inertia as k increases. "
        "The Ward dendrogram shows the hierarchy behind the chosen cut.", "",
        "![K-Means elbow and silhouette comparison](cluster_selection.png)", "",
        "![Truncated Ward dendrogram](ward_dendrogram.png)", "",
        f"DBSCAN used `min_samples={selected['min_samples']}` and `eps={selected['eps']:.6g}` after "
        f"{cluster['dbscan']['selection']} selection. It found {selected['clusters']} clusters with "
        f"{selected['coverage']:.1%} of points assigned. The DBSCAN silhouette uses the non-noise portion of the "
        "silhouette sample. Coverage is the share of the full training sample assigned to clusters.", "",
        "![Clusters projected onto the first two principal components](pca_clusters.png)", "",
        "Largest groups per method. The notebook shows every profile. Grade counts are attached after clustering.", "",
        "| Method and group | Incidents | Organisations | Median alerts | Most common category | Attack share |",
        "| --- | ---: | ---: | ---: | --- | ---: |",
    ]
    for method, profiles in cluster["profiles"].items():
        for record in profiles[:4]:
            label = "noise" if record["cluster"] == -1 else f"cluster {record['cluster']}"
            percent = record["grade_counts"]["TruePositive"] / record["incidents"]
            lines.append(f"| {method} {label} | {record['incidents']:,} | {record['organisations']:,} | "
                         f"{record['median_alerts']:g} | {record['top_category']} ({record['top_category_share']:.0%}) | {percent:.1%} |")
    lines += [
        "", "## Novelty flags at the fitted threshold", "",
        "For each validation fold, preprocessing, PCA and DBSCAN are fitted on a sample of benign and "
        "false-positive training incidents. The full allowed history supplies detector counts. Fitting excludes "
        "the entire validation fold and every warm queue candidate key.", "",
        "The density grid uses min_samples of 5, 10 and 20 and the 75th and 90th percentiles of positive "
        "training neighbour distances, including the query point in the min_samples count. Zero-distance "
        "ties are recorded. A positive floor of 1e-9 is used if every distance is zero. Selection maximises "
        "silhouette at 50% or higher coverage, with coverage breaking ties. If no fit qualifies the runner "
        "uses the highest coverage. Parameters never use validation grades.", "",
        "| Fold | Incidents | Attacks flagged | Other incidents flagged | Attack recall | False-alarm rate | Workload |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    fold_rows = [(str(fold["fold"]), fold["metrics"]) for fold in results["folds"]]
    for label, row in [*fold_rows, ("Pooled", anomaly)]:
        lines.append(f"| {label} | {row['incidents']:,} | {row['attacks_flagged']:,} | {row['other_flagged']:,} | "
                     f"{row['attack_recall']:.1%} | {row['false_alarm_rate']:.1%} | {row['workload']:.1%} |")
    lines += [
        "", "A high novelty score means the incident lies far from a fitted core point. The label gives no "
        "authority to close or escalate an incident. GUIDE supplies retrospective snapshots and first-alert "
        "performance is unverified.", "",
        "## Reproduce", "",
        "Use the pinned environment and the development exports from Part 3. Open the "
        "[Part 5 notebook](../../notebooks/05_unsupervised.ipynb) for the Colab setup and the complete profiles.", "",
        "```sh", "python -m scripts.run_unsupervised", "```", "",
        f"The final development novelty bundle reproduced distances after reload on {results['bundle']['reload_rows']} "
        "examples. Bundles and incident-level scores stay in ignored `data/part5/`. [Aggregate metrics](metrics.json) "
        "include all folds, parameter candidates and run provenance.", "",
    ]
    (directory / "README.md").write_text("\n".join(lines), encoding="utf-8")
