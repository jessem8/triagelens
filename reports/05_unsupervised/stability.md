# Part 5 cluster stability

This check uses development folds 1 to 4 and the settings selected in the original Part 5 run.
The original 8,000-incident sample is the reference. Each of five repeats keeps 4,000 reference incidents and replaces the other half with incidents sampled from the same training folds, outside the reference. Each repeat refits preprocessing, PCA and the three clusterings. K-Means uses the original seed in the sample comparison.

Adjusted Rand index (ARI) compares same-cluster assignments independent of cluster numbering. One indicates agreement and zero is the expected value under random assignment with fixed group sizes. The subsample comparison uses the shared incidents, which each clustering fitted. It measures sensitivity to changing the other half of the sample. All DBSCAN noise points count as one group in the main ARI. Separate estimates use only incidents both runs assign to clusters.

| Method | Shared-incident ARI range | Median ARI | Clusters across repeats | Full-sample coverage |
| --- | ---: | ---: | ---: | ---: |
| K-Means | 0.998 to 1.000 | 1.000 | 2 | 100.0% |
| Ward CAH | 0.998 | 0.998 | 2 | 100.0% |
| DBSCAN | 0.972 to 0.985 | 0.978 | 74 to 78 | 94.7% to 95.3% |

K-Means gave identical assignments across five seeds on the same sample, with ten starts per fit.
DBSCAN ARI among incidents assigned in both runs was 0.981 to 0.993.
Noise overlap was 80.4% to 83.6% of the incidents marked as noise by either run.

## What the groups tell an analyst

Two large DBSCAN groups have the same broad pattern of one alert in the InitialAccess category. The attack share is 3.9% in cluster 1 and 29.2% in cluster 2. A familiar-looking alert still needs investigation.

Each example is the most frequent combination of coarse fields within a reference group. Examples require at least ten matching incidents. Attack share describes the whole group using recorded grades after fitting. It measures a different property from stability.

| Method and group | Incidents | Attack share | Common profile | Matching incidents |
| --- | ---: | ---: | --- | ---: |
| K-Means cluster 0 | 7,086 | 19.4% | InitialAccess, alerts 1, evidence rows 4 | 1,419 |
| K-Means cluster 1 | 914 | 23.2% | CommandAndControl, alerts 2, evidence rows 10+ | 188 |
| Ward CAH cluster 1 | 7,083 | 19.4% | InitialAccess, alerts 1, evidence rows 4 | 1,419 |
| Ward CAH cluster 0 | 917 | 23.4% | CommandAndControl, alerts 2, evidence rows 10+ | 188 |
| DBSCAN cluster 1 | 1,044 | 3.9% | InitialAccess, alerts 1, evidence rows 4 | 1,042 |
| DBSCAN cluster 2 | 955 | 29.2% | InitialAccess, alerts 1, evidence rows 3 | 675 |
| DBSCAN cluster 3 | 792 | 22.0% | InitialAccess, alerts 1, evidence rows 7 | 319 |
| DBSCAN cluster 24 | 707 | 14.4% | CommandAndControl, alerts 1, evidence rows 5 | 662 |
| DBSCAN noise | 391 | 23.3% | InitialAccess, alerts 4+, evidence rows 10+ | 53 |

DBSCAN noise here describes sparse parts of the reference geometry. Part 5's queue experiment uses a separate novelty model fitted only on training non-attacks. It scores distance to the nearest training core point. Cluster membership, a noise flag and a confirmed attack are three different observations.

## Reproduce

Use the pinned environment and the Part 3 development incident export. The script checks its hash against the Part 5 record and verifies the original cluster profiles before saving the new comparisons.

```sh
python -m scripts.cluster_stability
```

[Aggregate results](stability.json) include each repeat and shared-assignment support.
