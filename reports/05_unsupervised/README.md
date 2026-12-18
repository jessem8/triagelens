# TriageLens | Part 5 unsupervised learning

The clustering describes patterns in incident snapshots. The queue experiment asks whether distance from familiar incidents surfaces more confirmed attacks within ten reviews per organisation.

## Ten reviews per queue

The matched comparison covers 167,951 candidates in 388 warm development queues. Both methods reviewed ten incidents per queue. Rarity uses the least frequent detector in each incident. Novelty orders incidents by decreasing distance from the nearest training core point. The ranking rounds distances to 10 decimal places so floating-point differences across runtimes cannot decide near-ties. Both orders use the same seeded tie-breaker. The fitted novelty flags use the original distances.

| Order | Confirmed attacks | Other incidents | Mean attacks per ten |
| --- | ---: | ---: | ---: |
| Detector rarity | 847 | 3,033 | 2.183 |
| DBSCAN novelty | 987 | 2,893 | 2.544 |

Novelty minus rarity was +0.361 attacks per ten, with a paired 95% interval of [+0.129, +0.603] from 2,000 organisation resamples. The adoption rule requires a positive lower bound. Carry novelty forward for Part 6 to validate.

These are retrospective attack counts. Expert agreement and the reserved cold queues were outside this evaluation.

## Incident clusters

One 8,000-incident sample from development folds 1 through 4 was used for all three clusterings. PCA retained 10 components, which explained 90.9% of the training variance. The feature set excludes the impact annotation because its availability at the decision time is unverified.

The highest silhouette selected **2 K-Means clusters** and **2 Ward clusters**. The elbow shows the drop in inertia as k increases. The Ward dendrogram shows the hierarchy behind the chosen cut.

![K-Means elbow and silhouette comparison](cluster_selection.png)

![Truncated Ward dendrogram](ward_dendrogram.png)

DBSCAN used `min_samples=5` and `eps=0.640715` after silhouette selection. It found 81 clusters with 95.1% of points assigned. The DBSCAN silhouette uses the non-noise portion of the silhouette sample. Coverage is the share of the full training sample assigned to clusters.

![Clusters projected onto the first two principal components](pca_clusters.png)

Largest groups per method. The notebook shows every profile. Grade counts are attached after clustering.

| Method and group | Incidents | Organisations | Median alerts | Most common category | Attack share |
| --- | ---: | ---: | ---: | --- | ---: |
| K-Means cluster 0 | 7,086 | 948 | 1 | InitialAccess (47%) | 19.4% |
| K-Means cluster 1 | 914 | 313 | 2 | CommandAndControl (32%) | 23.2% |
| Ward CAH cluster 1 | 7,083 | 948 | 1 | InitialAccess (47%) | 19.4% |
| Ward CAH cluster 0 | 917 | 316 | 2 | CommandAndControl (32%) | 23.4% |
| DBSCAN cluster 1 | 1,044 | 215 | 1 | InitialAccess (100%) | 3.9% |
| DBSCAN cluster 2 | 955 | 276 | 1 | InitialAccess (100%) | 29.2% |
| DBSCAN cluster 3 | 792 | 285 | 1 | InitialAccess (100%) | 22.0% |
| DBSCAN cluster 24 | 707 | 63 | 1 | CommandAndControl (100%) | 14.4% |

### How much does the sample change the clusters?

In five refits that replaced half the training sample, K-Means and Ward CAH had adjusted Rand indices of at least 0.998 when compared with the reference on the shared incidents. Both methods found a large group with a common one-alert InitialAccess profile and a smaller group whose most common profile had two alerts, CommandAndControl and at least ten evidence rows. Both groups contain attacks and other incidents.

DBSCAN had higher resolution. Two of its largest groups shared the InitialAccess category and a median of one alert, yet their attack shares were 3.9% and 29.2%. DBSCAN kept 74 to 78 clusters across the repeats versus 81 in the reference. The shared-incident ARI ranged from 0.972 to 0.985, while the exact set of noise incidents was more sensitive. These are patterns within the development training samples. The separate novelty evaluation below measures how the distance score relates to attacks.

See the [stability check and aggregate examples](stability.md), including methods and replay instructions.

## Novelty flags at the fitted threshold

For each validation fold, preprocessing, PCA and DBSCAN are fitted on a sample of benign and false-positive training incidents. The full allowed history supplies detector counts. Fitting excludes the entire validation fold and every warm queue candidate key.

The density grid uses min_samples of 5, 10 and 20 and the 75th and 90th percentiles of positive training neighbour distances, including the query point in the min_samples count. Zero-distance ties are recorded. A positive floor of 1e-9 is used if every distance is zero. Selection maximises silhouette at 50% or higher coverage, with coverage breaking ties. If no fit qualifies the runner uses the highest coverage. Parameters never use validation grades.

| Fold | Incidents | Attacks flagged | Other incidents flagged | Attack recall | False-alarm rate | Workload |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 181,211 | 3,660 | 14,868 | 8.6% | 10.7% | 10.2% |
| 1 | 143,568 | 1,457 | 2,521 | 5.5% | 2.2% | 2.8% |
| 2 | 127,128 | 2,074 | 5,320 | 5.5% | 6.0% | 5.8% |
| 3 | 206,810 | 2,881 | 12,937 | 7.4% | 7.7% | 7.6% |
| 4 | 163,233 | 2,533 | 10,465 | 9.9% | 7.6% | 8.0% |
| Pooled | 821,950 | 12,605 | 46,111 | 7.4% | 7.1% | 7.1% |

A high novelty score means the incident lies far from a fitted core point. The label gives no authority to close or escalate an incident. GUIDE supplies retrospective snapshots and first-alert performance is unverified.

## Reproduce

Use the pinned environment and the development exports from Part 3. Open the [Part 5 notebook](../../notebooks/05_unsupervised.ipynb) for the Colab setup and the complete profiles.

```sh
python -m scripts.run_unsupervised
```

The final development novelty bundle reproduced distances after reload on 512 examples. Bundles and incident-level scores stay in ignored `data/part5/`. [Aggregate metrics](metrics.json) include all folds, parameter candidates and run provenance.
