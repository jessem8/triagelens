# TriageLens

Advanced Machine Learning course project (CRISP-DM), Cloud computing and cybersecurity track. This brief defines the scope. The [repository guide](README.md) links to the notebooks and measured results. Dataset counts come from the 15 November 2026 GUIDE download.

## 1. The project

A tier-1 security operations centre (SOC) analyst has time to read only part of the queue. TriageLens ranks incidents for review, predicts their grades (true positive, benign positive or false positive), and measures the risk of closing low-scoring incidents. Every incident currently goes to an analyst.

**Planned demo:** a held-out organisation's ranked queue beside the expert top 20. Show the grade, model score, contributing inputs and ATT&CK annotations as incident context. The selected SVM outputs a decision margin. Scores use the supplied incident snapshot. First-alert performance is unverified.

## 2. Why this project

- GUIDE records analyst grades, ATT&CK annotations and expert rankings. This lets us measure agreement with expert priorities and separately count confirmed attacks among the first ten incidents.
- The [reproduced detector lookup](notebooks/02_data_understanding.ipynb) scores 0.6769 macro-F1 on the official split and 0.4324 on the pooled organisation holdout. The two splits use different training and evaluation populations. The primary goal is to improve on the unseen-organisation reference.
- It fits the hardware: a 538 MB download without login. The incident table builds on a laptop in a few minutes with two threads and a 700 MB memory limit.
- The technical backup is CISA KEV + FIRST EPSS (course option C4). Its labels and baseline both use exploitation evidence. The selection notes counted 1,781 KEV rows and 406,543 EPSS rows (0.44% positive). These counts and the licence are unverified.

## 3. Data

| Item | Value |
|---|---|
| Main dataset | Microsoft GUIDE, version 2: https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction |
| Licence | CDLA-Permissive-2.0 (read on the official page) |
| Label | `IncidentGrade`, one per incident, keyed on (`OrgId`, `IncidentId`) |
| Evidence rows | 13,664,829 (9,516,837 train, 4,147,992 test) |
| Incidents | 1,033,998; the 23,670 ungraded ones are dropped |
| Class balance | benign positive 49.0%, false positive 30.4%, true positive 20.6% |
| Expert ranking file | 9,980 rows (499 organisations x 20 ranks), all matching test incidents |

The professor has confirmed that students may bring their own idea and dataset.

## 4. Machine learning plan

**Supervised (Volet A)**
- KNN, linear SVM, RBF SVM (on a subsample) and logistic regression on incident-level features.
- Targets: the 3-class grade, and true-positive-or-not.
- Class weights compared against undersampling.
- Regression: Ridge on each organisation-detector false-alarm rate.

**Unsupervised (Volet B)**
- K-Means, CAH (at most 20,000 sampled incidents) and DBSCAN on PCA features.
- For the anomaly check, fit PCA and DBSCAN on benign and false-positive training incidents. Score evaluation incidents by their distance to the nearest training core point. Flag distances greater than `eps` and report true-positive recall and the false-alarm rate.

**Deeper component (Volet C): which incidents to read first**
- Content-based ranking; collaborative filtering (user-based, item-based, TruncatedSVD) on the organisation x detector false-alarm matrix; a hybrid.
- The primary ranking outcome is the overlap between the predicted and expert top tens, divided by ten and averaged across queues. On 111 cold queues, detector rarity scored 0.3189. The target is above 0.38.
- Also report Precision@K and Recall@K against all 20 expert picks, coverage, and attacks per ten reviews. Withhold candidate interactions when evaluating personalised ranking in development. Use a content or global fallback for organisations with no history.
- The remediation-action recommender is dropped: 96% of training action labels are one class.

**Evaluation**
- **Main metric:** macro-F1 on unseen organisations. The matched detector lookup scores 0.4324. The original stretch target was >= 0.60.
- **Final test:** 20% of organisations held out.
- **Part 4 results:** see the [original SVM evaluation](reports/04_supervised/final_holdout.md) and [follow-up forest on the same reserved organisations](reports/04b_supervised/README.md).
- **Part 6 ranking:** Part 6 selected content ranking on development queues, then evaluated the frozen ranker against the reserved expert ranks. [Results](reports/06_recommender/README.md#reserved-organisations)
- **Tuning:** 5-fold GroupKFold on `OrgId`.
- **Drift test:** time-based, train before 10 June 2024, test after.
- The official split is only the optimistic reference: 4,054 of its 4,400 test organisations also appear in training.

## 5. Security angle

- **Error costs.** The limit is 1% confirmed attacks among proposed closures. Select a threshold on development data and check the missed attacks, workload and uncertainty on separate organisations. No threshold qualified.
- **Mapping:** MITRE ATT&CK through the native `MitreTechniques` column (432 technique IDs in train). CWE does not apply.
- **Ethics:** this is real customer telemetry anonymised by Microsoft. The repository ships a download script, never raw rows. The tool proposes; the analyst decides.

## 6. Stack and resources

| Need | Choice | Fallback |
|---|---|---|
| Training | Local CPU for the Part 4 development runs | Colab CPU if local cost requires it |
| Optional LLM experiment | Tinker: one capped LoRA fine-tune of Qwen3-8B on serialised incidents, compared with the same model zero-shot and the best scikit-learn model. GUIDE has no free text, so it stays out of the demo. | GPT-OSS-20B |
| Hosting | Streamlit Community Cloud, pipelines on a free Hugging Face model repository (no Space: the free account only allows ZeroGPU Gradio Spaces) | Render free web service |
| Interface | Streamlit with three tabs: queue, incident, evaluation | a demo notebook calling the same pipeline |

**Budget**
- **Colab:** cross-validation sweeps for KNN and SVM, CAH and DBSCAN on samples, matrix factorisation. CPU only.
- **Tinker:** a 2,000-incident pilot, then one main fine-tune only if the pilot beats zero-shot, stopping at 60% of the balance. Price read on 15 November 2026: $0.44 per million training tokens. Balance and tokens per incident: unverified.
- All outputs are saved as files before the credits expire.

## 7. The 8 parts

| # | Part | Deliverables | Hands off |
|---|---|---|---|
| 1 | Problem and data | problem statement, success criteria, error costs, download script | `docs/`, `scripts/download_guide.py` |
| 2 | Data understanding | EDA notebook: grade balance, organisation and detector concentration, timestamps, missing values, cleaning findings | cleaning findings table |
| 3 | Preparation | incident-level table, split index files, leakage checklist, pipelines fitted on training folds only | `incidents.parquet`, `splits/`, data contract |
| 4 | Supervised models | the four classifiers and Ridge, confusion matrices, ROC curves, cost-based threshold, saved pipeline | saved pipeline (joblib) |
| 5 | Unsupervised models | the three clusterings with elbow, silhouette and dendrogram plots, cluster profiles, anomaly check | saved pipeline (joblib) |
| 6 | Deeper component | the three recommenders with ranking metrics and cold-start results | saved ranker |
| 7 | Deployment and demo | hosted Streamlit app, model card, monitoring plan, user guide | API with a fixed input/output format |
| 8 | Report and defence | CRISP-DM report and slides, opening on the known-versus-unseen table, with commented errors | final report and deck |

## 8. Scope

The deliverables above define the planned scope. If time runs short, cut the optional Tinker experiment first, then the hybrid recommender, then the RBF SVM.

## 9. Top 3 risks

1. **Scores on unseen organisations stay low.** Fallback: present the gap as the main finding and show both numbers in the demo.
2. **The organisation x detector matrix is too sparse for collaborative filtering to beat popularity** (11,621 pairs with at least 5 incidents in train). Fallback: report the negative result; the content-based ranker carries the component.
3. **KNN, RBF SVM and CAH do not scale to one million incidents.** Fallback: stratified subsamples with sizes reported.
