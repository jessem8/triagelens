# TriageLens

TriageLens studies which Microsoft GUIDE incidents a security operations analyst should review first. It is an Advanced Machine Learning (4CC2) project following CRISP-DM. [Project brief](triagelens.md)

## Current results

- **Queue order.** On 388 development queues, the content ranker matched 45.03% of the experts' top ten. Detector rarity matched 30.64%. The 111 reserved queues still await evaluation. [Part 6 draft](https://github.com/jessem8/triagelens/pull/14)
- **Incident grades.** On 188,378 incidents from 1,144 reserved organisations, detector lookup scored 0.4324 macro-F1, the linear SVM scored 0.4261, and the follow-up forest scored 0.4734. The forest gained 0.0410 over lookup (paired 95% interval +0.0012 to +0.0803) in a follow-up using the same cohort. Both models missed the original 0.60 stretch target. [Original SVM](reports/04_supervised/final_holdout.md) | [Follow-up forest](reports/04b_supervised/README.md)
- **Analyst review.** Every incident goes to an analyst. At the preset diagnostic cutoff, 59 of 1,256 proposed closures were confirmed attacks (4.70%, above the 1% limit). [Closure risk](reports/04_supervised/final_holdout.md#closure-risk)

## Course notebooks and results

Open a notebook or report on GitHub to read the saved evidence. Use the [setup and rerun guide](#setup-and-rerun) to reproduce a result.

| Part | Coursework | Evidence |
|---|---|---|
| 1. Problem and data | [Business brief](docs/01_business_understanding.md) | [Part 1 site and figures](docs/README.md) |
| 2. Data understanding | [EDA notebook](notebooks/02_data_understanding.ipynb) | Saved audit and historical baselines |
| 3. Preparation | [Full release build](notebooks/03_preparation.ipynb) and [development diagnostics](notebooks/03_development_diagnostics.ipynb) | [Data contract](docs/data_contract.md) and [reference audit](docs/preparation_audit.json) |
| 4. Supervised models | [Classifier and Ridge notebook](notebooks/04_supervised.ipynb) | [Development report](reports/04_supervised/README.md) and [queue comparison](reports/04_supervised/queue_check.md) |
| 5. Unsupervised models | [K-Means, Ward CAH and DBSCAN notebook](notebooks/05_unsupervised.ipynb) | [Clustering and novelty report](reports/05_unsupervised/README.md). Novelty surfaced 987 confirmed attacks versus 847 for rarity with ten reviews per development queue. |
| 6. Recommender | [Draft PR #14](https://github.com/jessem8/triagelens/pull/14) | Development comparison. The historical rarity reference is 0.3189 on the reserved queues. The target is top-ten expert agreement above 0.38 on those queues. |

Parts 7 and 8 cover the demo, final report and defence. [Course deliverables](triagelens.md#7-the-8-parts) | [Project decisions](DECISIONS.md)

## Setup and rerun

With access to the private GitHub repository, you can use the source ZIP in Colab or run from a local checkout with Python 3.13. The notebook guide lists which parts run from saved aggregates and which need GUIDE or development exports. [Colab and local instructions](notebooks/README.md)

## The data

Microsoft GUIDE v2 contains 13,664,829 evidence rows and 1,010,328 graded incidents. A row records one piece of evidence. Analysts assign one grade per incident. Of graded incidents, 49.0% are benign positives, 30.4% are false positives and 20.6% are true positives. [GUIDE on Kaggle](https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction) | [EDA notebook](notebooks/02_data_understanding.ipynb)

The release uses the CDLA-Permissive-2.0 licence. The download script checks the archive and row counts for `GUIDE_Train.csv`, `GUIDE_Test.csv` and `GUIDE_Test_Queue_Rankings.csv`. Allow about 538 MB for the ZIP and 3.5 GB for the extracted files, plus build workspace. Data files stay outside Git. [Download and preparation instructions](notebooks/README.md#reproduce-a-run)

## The splits

```mermaid
flowchart TD
    P["1,010,328 graded incidents, 5,719 organisations"] --> H["Reserved for final evaluation<br/>1,144 organisations, 188,378 incidents"]
    P --> D["Development<br/>4,575 organisations, 821,950 incidents"]
    D --> G["Tuning, 5 folds by organisation"]
    D --> T["Drift, time split at 10 June 2024, 00:00 UTC"]
```

The seed-42 split reserves whole organisations. Model fitting and preprocessing use training rows from the development folds. Full preparation reads the release and writes scoped development exports for model fitting. The official split serves as a reference because it shares 4,021 graded organisations across train and test. [Split rules and leakage checks](docs/data_contract.md#split-manifests) | [Feature timing](docs/data_contract.md#when-each-feature-is-known) | [Forest features](scripts/part4b_features.py)

## Known limitations

- **Retrospective snapshots.** First-alert performance and analyst time saved are unverified. Evidence timestamps include anonymisation noise, and the release leaves analyst grade availability at the historical cutoff unverified. [GUIDE paper, Appendix C](https://arxiv.org/html/2407.09017v4#A3) | [Final supervised report](reports/04_supervised/final_holdout.md)
- **Expert ranks.** Agreement measures overlap with the published priorities. The ranking paper describes experts choosing 20 incidents after a sweep of eligible records. Exact equivalence with the local graded candidate set is unverified. [Ranking paper, section 5.5](https://arxiv.org/html/2607.16963#S5.SS5)
