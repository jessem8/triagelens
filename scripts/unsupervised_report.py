"""Write the Part 5 figures and an aggregate report from the measured results."""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from scipy.cluster.hierarchy import dendrogram, set_link_color_palette

from scripts.chart_style import GREY, TEAL, finish, style

BLUE = "#0043ce"


def save_plots(directory, clustering, plot_data):
    style()
    points, tree, groups = plot_data
    figure, (elbow, quality) = plt.subplots(1, 2, figsize=(10, 3.6), layout="constrained")
    kmeans = clustering["kmeans_grid"]
    ks = [item["k"] for item in kmeans]
    elbow.plot(ks, [item["inertia"] for item in kmeans], "o-", color=TEAL)
    elbow.set(title="K-Means inertia", xlabel="Clusters", xticks=ks)
    elbow.yaxis.set_major_formatter("{x:,.0f}")
    for name, grid, color, line in (("K-Means", kmeans, TEAL, "o-"),
                                    ("Ward CAH", clustering["ward_grid"], BLUE, "s--")):
        quality.plot([item["k"] for item in grid], [item["silhouette"] for item in grid],
                     line, color=color, label=name, markersize=5)
    quality.set(title="Mean silhouette", xlabel="Clusters", xticks=ks)
    quality.legend()
    finish(figure, "05.01", "Choosing the number of clusters",
           "Lower inertia means tighter groups. Higher silhouette means better separation on the same sample.")
    figure.savefig(directory / "cluster_selection.png", dpi=150)
    plt.close(figure)

    k = clustering["selected_k"]["Ward CAH"]
    cut = (tree[-k, 2] + tree[1 - k, 2]) / 2
    figure, axis = plt.subplots(figsize=(10, 3.6), layout="constrained")
    set_link_color_palette([TEAL, BLUE])
    try:
        dendrogram(tree, truncate_mode="lastp", p=24, ax=axis, color_threshold=cut,
                   above_threshold_color=GREY, leaf_rotation=0,
                   leaf_label_func=lambda i: str(int(tree[i - len(points), 3])) if i >= len(points) else "1")
    finally:
        set_link_color_palette(None)
    axis.axhline(cut, color=GREY, linestyle="--", linewidth=1.2)
    axis.text(0.28, cut, f"Selected cut   ·   {k} clusters", transform=axis.get_yaxis_transform(),
              va="center", bbox={"color": "white", "pad": 3})
    axis.set(xlabel="Incidents per branch", ylabel="Merge distance")
    axis.tick_params(axis="x", labelsize=9, length=0)
    finish(figure, "05.02", "How Ward clustering joins incidents",
           "Each branch combines similar incidents. The dashed line separates the selected groups before they merge.")
    figure.savefig(directory / "ward_dendrogram.png", dpi=150)
    plt.close(figure)

    figure, axes = plt.subplots(1, 3, figsize=(11, 3.9), sharex=True, sharey=True, layout="constrained")
    palette = [TEAL, BLUE, "#ba4e00", "#6929c4", "#9f1853", "#0072c3", "#198038"]
    pc1, pc2 = clustering["pca_variance"][:2]
    for axis, (name, labels) in zip(axes, groups.items(), strict=True):
        order = sorted(set(labels) - {-1}, key=lambda label: -(labels == label).sum())
        if -1 in labels:
            axis.scatter(*points[labels == -1, :2].T, color="#8d8d8d", s=8, linewidths=0)
        for i, label in enumerate(order):
            axis.scatter(*points[labels == label, :2].T, color=palette[i % len(palette)],
                         s=7, alpha=0.55, linewidths=0)
        axis.set(title=f"{name}   ·   {len(order)} clusters", xlabel=f"PC 1 ({pc1:.1%})")
    axes[0].set_ylabel(f"PC 2 ({pc2:.1%})")
    finish(figure, "05.03", "Three methods on the same incident sample",
           f"The first two components explain {pc1 + pc2:.1%} of variance. DBSCAN colours repeat and grey marks noise.")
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
