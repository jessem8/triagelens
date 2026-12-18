# TriageLens | Part 6 queue ranking

Development selected **content ranking** for warm queues and for queues without history. It matched 45.03% of the experts' first ten choices on the development queues, compared with 30.64% for detector rarity. Withholding query profiles gave the same content order.

## Development results at ten reviews per queue

| Order | Expert agreement | Precision@10 | Recall@10 | Native coverage | Attacks per ten | Attacks found |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Detector rarity | 30.64% | 45.64% | 22.82% | 100.00% | 2.183 | 847 |
| Attack SVM | 14.25% | 22.22% | 11.11% | 100.00% | 2.840 | 1,102 |
| DBSCAN novelty | 35.90% | 53.25% | 26.62% | 100.00% | 2.544 | 987 |
| **Content** | **45.03%** | 63.99% | 32.00% | 100.00% | 2.353 | 913 |
| User-based CF | 12.47% | 20.44% | 10.22% | 62.85% | 3.121 | 1,211 |
| Item-based CF | 14.43% | 24.43% | 12.22% | 67.58% | 2.892 | 1,122 |
| TruncatedSVD CF | 14.28% | 24.56% | 12.28% | 68.09% | 3.059 | 1,187 |
| Hybrid | 44.77% | 64.66% | 32.33% | 68.09% | 2.500 | 970 |

Each method filled all 3,880 review slots. Queue coverage was 100% and 2.31% of candidates entered the first ten. Every development queue had release history. To simulate cold start, we withheld the query profiles and scored the same queues again. The three collaborative methods and the hybrid then used content for every candidate, so they reproduced its order with zero native collaborative coverage. Rarity, SVM and DBSCAN also reproduced their warm orders.

Of the 388 organisations with release history, 379 had a query profile with at least one supported detector in its fold's fitted matrix. Content beat detector rarity on expert agreement in all five folds.

| Content minus reference | Expert agreement change (pp) | 95% interval (pp) | Attacks per ten change | 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Detector rarity | +14.38 | [+12.06, +16.70] | +0.170 | [+0.046, +0.296] |
| Attack SVM | +30.77 | [+27.94, +33.69] | -0.487 | [-0.763, -0.198] |
| DBSCAN novelty | +9.12 | [+6.31, +12.09] | -0.191 | [-0.392, +0.010] |

The hybrid scored 0.26 percentage points below content on expert agreement and surfaced 57 more confirmed attacks. User-based collaborative filtering found 1,211 attacks versus 913 for content, while its expert agreement was 12.47% versus 45.03%. It also surfaced 109 more attacks than the attack SVM, a paired gain of 0.281 per ten (95% interval +0.021 to +0.528). A queue optimised for attack yield could choose a different order. We chose expert agreement before evaluating the reserved queues and treated attack yield as a secondary outcome. The collaborative yield comparison applies to these development queues with history.

### Evidence breadth on its own

We ran a post-selection comparison on the same 388 development queues. Breadth alone orders by the mean of the alert-count and entity-type-count percentiles. Both use the original fold's fit history as the reference and the same tie rule as content.

| Order | Expert top-ten agreement | Confirmed attacks at ten reviews per queue |
| --- | ---: | ---: |
| Detector rarity | 30.64% | 847 |
| Breadth alone | 23.53% | 1,037 |
| Frozen content recipe | 45.03% | 913 |

The blend surpassed either component alone on expert agreement in every fold. Its gain over breadth was 21.49 percentage points (paired 95% interval +18.66 to +24.38). Breadth alone found 0.320 more attacks per ten than the blend (paired 95% interval +0.062 to +0.559). Breadth supplies a useful signal alongside rarity for the chosen objective, even though ordering by breadth alone yields a different trade-off. These comparisons are descriptive of the development snapshots and did not update the frozen ranker.

Run the [sensitivity script](../../scripts/ranking_sensitivity.py) from the repository root after preparation. It checks the original rarity and content metrics across all folds, then writes the [aggregate results and paired intervals](sensitivity.json).

```sh
python -m scripts.ranking_sensitivity
```

## Reserved organisations

The frozen content ranker matched 522 of 1,110 expert top-ten choices (47.03%) across 111 organisations excluded from fitting. Detector rarity matched 354 (31.89%), reproducing the historical reference. The content result exceeded the target of 38%. Both methods filled ten review slots in every queue, from 39,499 eligible incident snapshots.

| Outcome | Content | Detector rarity | Paired gain (95% interval) |
| --- | ---: | ---: | ---: |
| Agreement with the expert top ten | 47.03% | 31.89% | +15.14 percentage points (+10.72 to +19.46) |
| Confirmed attacks per ten reviews | 2.171 | 1.937 | +0.234 (-0.054 to +0.532) |

At the same review budget, content surfaced 241 confirmed attacks and rarity surfaced 215. The interval for attack yield includes zero. Intervals use 2,000 paired bootstrap samples of whole organisations, with seed 42. For content alone, the 95% interval for expert agreement was 42.25% to 51.62%.

Selection used development data. The historical rarity result and earlier supervised holdout aggregates were already known. For this final comparison the frozen model scored complete queues without query history. Positions were saved before joining grades and the 2,220 published expert ranks. An incident outside the published top twenty has unknown expert rank. In the aggregate file, precision and recall at each cutoff use the published top twenty. The primary agreement measure compares the two top tens. These results describe retrospective GUIDE snapshots. All incidents still go to analyst review.

Anyone with repository access can inspect the [final aggregates](cold_evaluation.json). In a checkout with the saved private evidence at `data/part6/cold_evaluation.parquet`, run `python -m scripts.evaluate_cold_queues report` to verify the aggregate file. The [evaluator](../../scripts/evaluate_cold_queues.py) records the scoring and tie rules. The notebook reruns the development benchmark; it does not reproduce the reserved-queue evaluation.

## Benchmark

Each of the 388 development organisations contributes its full graded official-test queue. The comparison includes 167,951 candidates and 7,760 published expert ranks. All 388 organisations have graded official-train history. A second run with the same queues withholds their profiles to simulate zero history.

In each fold, all population fits exclude the validation organisations and every candidate incident in any fold. The warm scorer uses a validation organisation's graded noncandidate history to form its query profile. The population fit stays fixed during scoring. The Part 4 SVM refit uses its selected recipe on ranking history, with class balancing inside each fit. For DBSCAN, the evaluator checks the saved Part 5 table against all 821,950 scoped incident keys, grades, fold assignments and candidate flags. It refits all five novelty models on allowed history and compares the 167,951 candidate distances with the saved out-of-fold scores. The maximum absolute replay difference in Windows was 9.24e-14, and all DBSCAN top-ten positions matched.

| Method | Score |
| --- | --- |
| Detector rarity | Negative training count of the rarest detector in an incident. An unseen detector has count zero. |
| Attack SVM | Decision margin for the true-positive class. |
| DBSCAN novelty | Distance from the nearest training core point, rounded to ten decimal places. |
| Content | 75% detector rarity percentile and 25% evidence breadth. Breadth averages the alert-count and entity-type-count percentiles. Each percentile reference comes from the fit history. |
| User-based CF | Predict a detector's false-alarm rate from up to 20 training organisations with positive cosine similarity to the query profile. |
| Item-based CF | Predict a detector's false-alarm rate from positively related detectors in the same query profile, excluding the detector itself. |
| TruncatedSVD CF | Fit up to 16 components on the training matrix and estimate query coordinates with ridge regression on observed detector offsets. |
| Hybrid | 75% content and 25% mean of the three collaborative scores. |

Collaborative filtering uses organisation-detector pairs with at least five graded incidents. The training matrices held 7,536 to 7,951 observed pairs across folds. We centre observed rates on detector priors shrunk toward the global false-positive rate with five pseudo-observations. The observation mask retains measured zero rates. TruncatedSVD uses zero offsets for missing pairs in the fitted matrix and estimates query coordinates from observed overlaps only. A warm query uses detector or global priors where a candidate detector lacks collaborative estimates. Each collaborative method orders an incident by one minus its lowest estimated detector false-alarm rate. A query without a usable profile uses the content score. All methods use the same seed-42 hash of the two incident keys to break ties.

### Metrics

- **Expert top-ten agreement** divides the overlap of the predicted and expert top tens by ten.
- **Precision@K and Recall@K** count hits against all 20 published expert choices. Precision divides by K and recall divides by 20. An incident ranked 14th by the experts counts toward Precision@10 and Recall@10 if our order places it in the first ten. It contributes zero to expert top-ten agreement. The priority of incidents outside the published list is unknown.
- **Confirmed attacks per ten** counts analyst-graded true positives in the first ten. It measures the yield of that review budget.
- **Coverage** reports the share of queues with ten review slots, the share of eligible candidates selected at ten and the share with a native score. For a collaborative method, native coverage requires an estimate for at least one detector in the candidate. For the hybrid it requires at least one collaborative estimate. The fallback lets each method score every candidate.

Queue averages give each organisation the same weight. Paired 95% percentile intervals resample the same organisations 2,000 times for both methods. They describe queue variation with the fitted models held fixed. The intervals are pointwise and the same development results guide selection.

## Demo handoff

The frozen order uses the rarity percentile plus snapshot breadth formula above in both history conditions. We picked the highest development expert agreement from the recommenders and rarity, requiring a positive lower paired bound against rarity for an alternative to replace it. The attack SVM and DBSCAN are benchmark orders. The full fit uses 653,999 noncandidate development incidents. The local manifest records the exact bundle digest, source digests and scoped input digests.

```python
from pathlib import Path

import joblib

bundle = Path("data/part6/ranker.joblib")
ranker = joblib.load(bundle)
first_ten = ranker.rank(queue).groupby("OrgId", sort=False).head(10)
```

`queue` holds the full eligible incident snapshots with `OrgId`, `IncidentId`, `detector_ids`, `alert_count` and `entity_type_count`. Load the trusted bundle from the matching code checkout and pinned environment. The return value contains both keys, the chosen method, its priority score and the one-based position within each organisation. An unseen detector has fit count zero, and its rarity percentile uses the same training reference as other incidents. Every candidate stays in the ranked queue.

Use the retained incident keys to show the detector and breadth inputs behind the order. Show the Part 4 grade and ATT&CK annotations separately. The ranking score expresses review priority. Analyst review stays active for every incident. GUIDE uses released snapshots and the availability of their features and labels at first alert is unverified.

## Reproduce

The GitHub preview of the [Part 6 notebook](../../notebooks/06_recommender.ipynb) shows the saved results with repo access alone. [Aggregate metrics](metrics.json) include all cutoffs and paired comparisons.

To rebuild the two required development exports from the public GUIDE release, run the [Part 3 notebook](../../notebooks/03_preparation.ipynb) or use these commands from the repository root in the pinned Python 3.13 environment.

```sh
python scripts/download_guide.py
python scripts/prepare_guide.py
```

Part 3 verifies the split and creates `data/development/incidents.parquet` and `data/development/expert_ranks.parquet`. Point Part 6 to that `data` directory. The evaluator can also rebuild the Part 5 novelty scores from the development exports. The independent Windows replay without the saved novelty table reproduced every rounded DBSCAN score and the full top-20 order.

```sh
python -m scripts.evaluate_recommenders --input-root /path/to/project/data
```

### Run in Colab

Open the notebook in a fresh CPU runtime. From the root of the same checkout, make the two ZIPs below. Set `data_root` to the directory with the audited development exports. Upload both ZIPs in Colab's Files panel and choose **Run all**. Keep the data ZIP private.

```python
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

def write_bundle(filename, root, files):
    with ZipFile(filename, "w", ZIP_DEFLATED) as archive:
        for file in files:
            archive.write(root / file, file.as_posix())


references = ["requirements.txt", "docs/preparation_audit.json",
              "scripts/fonts/SourceSans3-Regular.ttf", "scripts/fonts/SourceSans3-Semibold.ttf",
              "scripts/fonts/OFL.txt",
              "reports/04_supervised/metrics.json", "reports/05_unsupervised/metrics.json"]
source_files = [*sorted(Path("scripts").glob("*.py")), *map(Path, references)]
write_bundle("triagelens-part6-source.zip", Path("."), source_files)

data_root = Path("/path/to/project/data")
development = [Path("development/incidents.parquet"), Path("development/expert_ranks.parquet")]
novelty = Path("part5/novelty_predictions.parquet")
if (data_root / novelty).is_file():
    development.append(novelty)
write_bundle("triagelens-part6-data.zip", data_root, development)
```

The candidate scores, per-queue outcomes, selected incident keys and fitted ranker go to the ignored `data/part6/` directory.

The benchmark at `c784322` ran on Windows and CPU Colab. Both environments reproduced the same aggregate scores, paired intervals and frozen selection. They matched 124,128 of 124,160 ordered top-20 slots across methods and history settings. The attack SVM order differed in seven queues in each setting. Its selected sets at five and ten matched in every queue. At twenty, one candidate changed in one queue, repeated in both history settings. The committed order digest records the Windows run.

The revised notebook ran all seven code cells on a Colab CPU. Its aggregate results, selected ranker and ranking-order digest matched the original Colab run across all nine sections of the metrics file.
