# TriageLens

**A SOC queue assistant built on Microsoft GUIDE, with supervised models evaluated on reserved organisations.**

Advanced Machine Learning course project - CRISP-DM - Cloud computing and cybersecurity track.
This file is the single source of truth for what the project is. Every part and every agent works from it. Figures were computed from the downloaded files on 15 November 2026 unless marked "unverified".

---

## 1. The project

A security operations centre (SOC) receives more incidents than its analysts can read. In GUIDE, 49.0% of graded incidents are benign positives and 30.4% are false positives. TriageLens:

1. **grades** each incident as true positive, benign positive or false positive;
2. **ranks** the queue so the incidents worth reading come first;
3. **proposes safe auto-closes**, and only where the risk of closing a real attack is controlled.

**User:** a tier-1 SOC analyst.

**Planned demo:** a held-out organisation's ranked queue beside the expert top 20. Show the grade, model score, contributing inputs and ATT&CK annotations as incident context. The selected SVM outputs a decision margin. Scores use the supplied incident snapshot. First-alert performance is unverified.

## 2. Why this project

- One dataset has real labels for all three graded angles: 1,010,328 analyst-graded incidents, an ATT&CK column and 9,980 expert queue ranks.
- The [reproduced detector lookup](notebooks/02_data_understanding.ipynb) scores 0.6769 macro-F1 on the official split and 0.4324 on the pooled organisation holdout. The two splits use different training and evaluation populations. The primary goal is to improve on the unseen-organisation reference.
- It fits the hardware: a 538 MB download without login. The incident table builds on a laptop in a few minutes with two threads and a 700 MB memory limit.
- The runner-up, exploit prediction on CISA KEV + EPSS, lost because only 0.44% of scored CVEs are positives (counted during project selection, no code in this repository, so unverified) and the EPSS baseline is built from the same exploitation evidence, so the supervised part cannot show an honest gain. It is kept only as a technical backup (section 3).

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
| Technical backup | CISA KEV + FIRST EPSS (catalogue project C4): 1,781 KEV rows, 406,543 EPSS rows (no code in this repository, so unverified); licence unverified |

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
- Score against expert `QueueRank` with Precision@K, Recall@K and coverage. Use a content or global fallback for the zero-history holdout. Measure personalised collaborative filtering in a separate development experiment with candidate interactions withheld from fitting.
- The reproduced detector-rarity reference is 0.3189 for predicted top-10 agreement with the expert top 10, averaged across 111 cold queues. Keep the project target above 0.38 on those same queues.
- The remediation-action recommender is dropped: 96% of training action labels are one class.

**Evaluation**
- **Main metric:** macro-F1 on unseen organisations. The matched detector lookup scores 0.4324. The original stretch target was >= 0.60.
- **Final test:** 20% of organisations held out.
- **Part 4 results:** see the [original SVM evaluation](reports/04_supervised/final_holdout.md) and [follow-up forest on the same reserved organisations](reports/04b_supervised/README.md). Final expert ranks stay reserved for the recommender evaluation.
- **Tuning:** 5-fold GroupKFold on `OrgId`.
- **Drift test:** time-based, train before 10 June 2024, test after.
- The official split is only the optimistic reference: 4,054 of its 4,400 test organisations also appear in training.

## 5. Security angle

- **Error costs:** a missed attack is worse than a false alarm. Fix the auto-close threshold on development data with a 1% limit on the true-positive share among proposed closures. Check the fixed threshold on separate organisations and report support, missed attacks, workload and uncertainty. Send everything else to the analyst.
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

Each part can swap its tools without breaking the others, as long as its handoff files keep their format (see `AGENTS.md`).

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

- **The goal is to finish everything in this file:** the six required algorithms, the unseen-organisation and time-based tests, the three recommenders (content-based, collaborative and hybrid), the RBF SVM, the Tinker experiment, the deployed demo and the report.
- **Only if time runs out, cut in this order:** the Tinker experiment, the hybrid recommender, RBF SVM.

## 9. Top 3 risks

1. **Scores on unseen organisations stay low.** Fallback: present the gap as the main finding and show both numbers in the demo.
2. **The organisation x detector matrix is too sparse for collaborative filtering to beat popularity** (11,621 pairs with at least 5 incidents in train). Fallback: report the negative result; the content-based ranker carries the component.
3. **KNN, RBF SVM and CAH do not scale to one million incidents.** Fallback: stratified subsamples with sizes reported.
