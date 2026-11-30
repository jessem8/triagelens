# TriageLens | Part 6 ranking development

Freeze **content ranking** for warm queues and for queues without history. It matched 45.03% of the experts' first ten choices on the development queues, compared with 30.64% for detector rarity. Withholding query profiles gave the same content order.

## Results at ten reviews per queue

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

Each method filled all 3,880 review slots. Queue coverage was 100% and 2.31% of candidates entered the first ten. In the withheld-history replay, the three collaborative methods and the hybrid all reproduced the content order with zero native collaborative coverage. Rarity, SVM and DBSCAN reproduced their warm orders. There were zero naturally no-history development queues.

Of the 388 organisations with release history, 379 had a query profile with at least one supported detector in its fold's fitted matrix. Content beat detector rarity on expert agreement in all five folds.

| Content minus reference | Expert agreement change (pp) | 95% interval (pp) | Attacks per ten change | 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Detector rarity | +14.38 | [+12.06, +16.70] | +0.170 | [+0.046, +0.296] |
| Attack SVM | +30.77 | [+27.94, +33.69] | -0.487 | [-0.763, -0.198] |
| DBSCAN novelty | +9.12 | [+6.31, +12.09] | -0.191 | [-0.392, +0.010] |

The hybrid scored 0.26 percentage points below content on the primary outcome. It surfaced 57 more confirmed attacks across the warm queues. User-based CF surfaced 109 more attacks than the attack SVM, a paired gain of 0.281 per ten with a 95% interval of [+0.021, +0.528]. It matched 12.47% of expert top-ten choices. These tradeoffs depend on which outcome defines the queue order.

The historical **0.3189** rarity reference and target **above 0.38** apply to the 111 reserved cold queues. The matched development replay does not measure performance on those organisations. The project has already reported the historical rarity benchmark and aggregate supervised holdout results. Part 6 selection used the scoped development exports and earlier development ranking results. Reserved queue access and evaluation are pending review and explicit approval.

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
- **Precision@K and Recall@K** count hits against all 20 published expert choices. Precision divides by K and recall divides by 20. The published list leaves the priority of all other incidents unknown. A candidate outside that list gives no hit.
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

From the repository root, use the pinned Python 3.13 environment and the audited Part 3 development exports. The input directory must be named `data`. The saved Part 5 development scores at `part5/novelty_predictions.parquet` under that root are optional. When absent, the evaluator rebuilds fold novelty scores and reconciles them with the prior report's aggregate evidence. The independent Windows replay without the saved table reproduced every rounded DBSCAN score and the full top-20 order.

```sh
python -m scripts.evaluate_recommenders --input-root /path/to/project/data
```

The [executed Colab notebook](../../notebooks/06_recommender.ipynb) walks through the benchmark. Rebuild its source ZIP from the root of the Part 6 checkout with the code below. Upload the source ZIP and the private development ZIP to the assigned CPU runtime. The private ZIP uses paths relative to `data/` and contains only `development/incidents.parquet`, `development/expert_ranks.parquet` and the optional `part5/novelty_predictions.parquet`.

```python
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

references = ["requirements.txt", "docs/preparation_audit.json",
              "reports/04_supervised/metrics.json", "reports/05_unsupervised/metrics.json"]
with ZipFile("triagelens-part6-source.zip", "w", ZIP_DEFLATED) as archive:
    for source in [*sorted(Path("scripts").glob("*.py")), *map(Path, references)]:
        archive.write(source, source.as_posix())
```

[Aggregate metrics](metrics.json) contain all cutoffs, cohort and fold counts, and paired comparisons against rarity, attack SVM and DBSCAN. The candidate-level scores, selected keys, per-queue outcomes and fitted ranker are private local files under ignored `data/part6/`.

Windows and CPU Colab reproduced the same aggregate scores, paired intervals and frozen selection. They matched 124,128 of 124,160 ordered top-20 slots across methods and history settings. The attack SVM order differed in seven queues in each setting. Its selected sets at five and ten matched in every queue. At twenty, one candidate changed in one queue, repeated in both history settings. The committed order digest records the Windows run.
