# TriageLens

**If an analyst can review only ten incidents, which ten should come first?**

We tested that question on Microsoft GUIDE queues from 111 organisations the ranker had never seen. Across 1,110 review slots, TriageLens matched **522 of the experts' choices**. Sorting by detector rarity alone matched **354**. That is 168 more matches at the same workload.

The [ranker](reports/06_recommender/README.md#reserved-organisations) gives priority to rare detectors and incidents with more alerts and a wider range of affected entity types. Every incident still goes to an analyst.

## Deliverables

| Deliverable | Where to find it |
| --- | --- |
| CRISP-DM report | [TriageLens_Rapport_Final.pdf](reports/final/TriageLens_Rapport_Final.pdf) |
| Course notebooks | [Notebook guide](notebooks/README.md) and the six notebooks listed below |
| Code, README and requirements | This repository, including [requirements.txt](requirements.txt) |
| Trained models | [Trained models on Hugging Face](https://huggingface.co/jessem66/triagelens-artifacts) · [Pinned files and checksums](app/docs/provenance.md) |
| Dataset | [Microsoft GUIDE v2](https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction), licence CDLA-Permissive-2.0. Download steps are in the [notebook guide](notebooks/README.md#reproduce-a-run). |
| Analyst app | [Open TriageLens](https://triagelens-4cc2.streamlit.app/) · [User guide](app/docs/user-guide.md) |
| Slides | [TriageLens presentation (HTML, interactive 3D)](reports/final/TriageLens.html). Click **Download raw file**, then open the downloaded file in Chrome or Edge. Works offline. |

## Try the queue

[Open the app](https://triagelens-4cc2.streamlit.app/) and choose **Examples** in the incident queue. The forest and the SVM agree on incident **119** and disagree on **483**. Select **Investigate incident** to compare their predictions. Clear the filters and turn on **Reveal expert priorities** to see which historical choices each ranking recovers.

The interactive queue uses development data. **Model evaluation** shows saved results for unseen organisations. The demo data files stay private. See the [model card](app/docs/model-card.md), [limitations](app/docs/limitations.md) and [attribution](app/docs/attribution.md).

### Technical references

- [Run locally](app/docs/reproducibility.md) and [deploy the app](app/docs/deployment.md)
- [Check the input and output contract](app/docs/io-contract.md) and [verify model provenance](app/docs/provenance.md)
- [Monitor a release](app/docs/monitoring.md)

## Current results

| Question | What we found |
| --- | --- |
| Can we match expert priorities? | **47.03%** top-ten agreement versus 31.89% for rarity. The gain was 15.14 percentage points, with a paired 95% interval of +10.72 to +19.46. |
| Does that catch more attacks? | The same ten reviews per queue surfaced **241 attacks versus 215**. The interval for the difference includes zero. A consistent increase in attack detection remains unproven. [Queue comparison](reports/06_recommender/README.md#reserved-organisations) |
| Can we predict the analyst's grade? | On 188,378 incidents, the [linear SVM](reports/04_supervised/final_holdout.md) scored 0.4261 macro-F1 and detector lookup scored 0.4324. A [follow-up forest](reports/04b_supervised/README.md) reached **0.4734** on the same organisations. Both models missed the 0.60 target. |
| Can we close low-scoring incidents safely? | **No cutoff qualified.** At the fixed 0.01 cutoff, the safety model would have closed 1,256 incidents, including 59 confirmed attacks. The observed risk of 4.70% exceeded the 1% limit. [Closure analysis](reports/04_supervised/final_holdout.md#closure-risk) |

## Why the split matters

In GUIDE's official split, 4,021 organisations have graded incidents on both sides. A lookup based on the detector's usual grade scored 0.6769 macro-F1 there. In our evaluation, we held out entire organisations and the lookup scored 0.4324. The two populations differ, so overlap alone cannot explain the gap.

We used 821,950 incidents from 4,575 organisations for development, with five folds grouped by organisation. We reserved 188,378 incidents from 1,144 other organisations for grading. Of these, 111 had eligible expert-ranked queues. These are historical incident snapshots. GUIDE publishes only the first 20 expert ranks per queue. An unlisted incident has unknown priority. Performance at the first alert and time saved by analysts are unverified.

## Course notebooks and results

This Advanced Machine Learning project (4CC2) follows CRISP-DM. Start with the [illustrated problem walkthrough](docs/README.md#open-the-site-offline) or read the saved results directly on GitHub. The live site is [triagelens-part1.pages.dev](https://triagelens-part1.pages.dev/).

| Part | Main work | Look closer |
| --- | --- | --- |
| 1. The analyst's decision | [Business problem](docs/01_business_understanding.md) | [Project brief](triagelens.md) |
| 2. What the data contains | [Exploratory analysis](notebooks/02_data_understanding.ipynb) | [Feature availability](docs/data_contract.md#when-each-feature-is-known) |
| 3. How we avoid leakage | [Data preparation](notebooks/03_preparation.ipynb) | [Development checks](notebooks/03_development_diagnostics.ipynb) and [reference counts](docs/preparation_audit.json) |
| 4. Which models work? | [Supervised learning](notebooks/04_supervised.ipynb) | [Model comparison](reports/04_supervised/README.md) and [queue results](reports/04_supervised/queue_check.md) |
| 4b. Where do models fail? | [Forest errors and feature comparisons](reports/04b_supervised/diagnostics.md) | [When a simple detector rate wins](reports/04b_supervised/rate_baseline.md) |
| 5. What makes an incident unusual? | [Clustering and novelty](notebooks/05_unsupervised.ipynb) | [Cluster stability and examples](reports/05_unsupervised/stability.md) |
| 6. Which incidents come first? | [Recommender notebook](notebooks/06_recommender.ipynb) | [Ranking methods and trade-offs](reports/06_recommender/README.md) |

[Optional Tinker experiment](reports/tinker/README.md) · Does fine-tuning improve Qwen’s incident grades? The comparison uses development organisations only.

## Setup and rerun

The [notebook guide](notebooks/README.md) covers Python 3.13, Colab, the pinned packages and which steps need local data. For a quick read, the saved tables and figures open directly in the repository.

[Microsoft GUIDE v2](https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction) contains 13,664,829 evidence rows and 1,010,328 graded incidents. Its licence is CDLA-Permissive-2.0. The [download and preparation steps](notebooks/README.md#reproduce-a-run) verify the three source files. Allow about 538 MB for the ZIP and 3.5 GB for the CSVs, plus working space. Raw data, individual predictions and fitted models stay outside Git.

[Split and feature definitions](docs/data_contract.md) / [Project decisions](DECISIONS.md) / [Remote collaboration](docs/collaboration.md) / [GUIDE paper](https://arxiv.org/html/2407.09017v4#A3) / [Expert ranking protocol](https://arxiv.org/html/2607.16963#S5.SS5)
