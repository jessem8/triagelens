# Part 1: Business understanding

TriageLens is a queue assistant for a security operations centre (SOC), built and tested on Microsoft's GUIDE dataset. This part covers the first CRISP-DM step: context, problem, objectives and success criteria. Anything we could not check is marked "unverified".

## Context

A SOC watches an organisation's security tools and reacts to what they report. Detection products (endpoint, email, identity, cloud) raise **alerts**. Related alerts are grouped into **incidents**, and each incident carries pieces of **evidence**: the devices, accounts, files, IP addresses and URLs involved.

A tier-1 analyst reads incidents one by one and closes or escalates each.

In [Vectra's 2024 survey](https://www.vectra.ai/about/news/research-reveals-growing-distrust-for-threat-detection-tools-as-soc-teams-struggle-to-identify-real-attacks) of 2,000 security professionals, practitioners estimated they could address 38% of their alerts and classified 16% as real attacks.

In [Splunk's *State of Security 2025*](https://newsroom.cisco.com/c/r/newsroom/en/us/a/y2025/m05/global-state-of-security-report-reveals-critical-need-for-connected-security-operations.html), 59% of respondents have too many alerts, 55% too many false positives, 52% an overworked team, and 52% have thought about quitting cybersecurity over stress.

[IBM's *Cost of a Data Breach Report 2026*](https://www.ibm.com/reports/data-breach) reports a global average breach cost of USD 4.99 million across the organisations studied.

[Freitas et al.](https://arxiv.org/html/2407.09017v4#S7.SS2) describe GUIDE as 2024 Defender XDR telemetry graded by customer analysts: over 13 million pieces of evidence, 1.6 million alerts and 1 million incidents from 6.1k organisations, covering 441 MITRE ATT&CK techniques and 33 entity types. [The ranking paper](https://arxiv.org/html/2607.16963#S5.SS5) adds expert ranks for 9,980 test incidents across 499 organisation queues.

In the files we downloaded, 23,670 of the 1,033,998 incidents have no grade. The remaining 1,010,328 split into 49.0% benign positive, 30.4% false positive and 20.6% true positive.

## The business problem

A tier-1 analyst faces a queue that is too long to read in full. Most incidents are false alarms or harmless, and about one in five is a real attack. Three questions follow:

1. Is it real? (true positive, benign positive or false positive)
2. Which incidents should be read first?
3. Which can be closed unread, and at what risk?

A new customer has no history in the training data, yet in GUIDE's official split 4,054 of the 4,400 test organisations also appear in training. The official evaluation mixes mostly known organisations with some unseen organisations.

A per-detector lookup shows the gap: macro-F1 0.68 on the official split, but 0.43 on organisations it has never seen. Closing that gap is the problem TriageLens addresses. The splits also use different training populations, so their difference combines split and training-population effects. Both scores are reproduced in the [Part 2 notebook](https://github.com/jessem8/triagelens/blob/main/notebooks/02_data_understanding.ipynb) (0.6769 and 0.4324).

## Objectives

TriageLens supports a tier-1 SOC analyst. The analyst decides; the tool proposes.

1. **Grade** each incident as true positive (TP), benign positive (BP) or false positive (FP), with a confidence and an explanation based on model inputs such as detectors and categories. Display ATT&CK annotations separately as incident context.
2. **Rank** each organisation's queue so the incidents worth reading come first.
3. **Propose auto-closes** only where the chance of closing a real attack is held below a fixed limit, and send everything else to the analyst.
4. **Measure honestly** on unseen organisations and on newer data, next to the official split.
5. **Describe the groups**: cluster incidents and check whether outliers are more often attacks.

## Problem types

![The three problem types: grade, rank, patterns](figures/01_problem_types.svg)

| Task | What is predicted | ML type | Course algorithms |
|---|---|---|---|
| Incident grade | TP, BP or FP | Multi-class classification | KNN, linear SVM, RBF SVM (on a subsample), logistic regression |
| Real attack or not | TP vs not TP, with a probability for auto-close | Binary classification with a cost-based threshold | Same four; class weights vs undersampling |
| False-alarm rate | FP share per organisation-detector pair | Regression | Ridge regression |
| Incident groups | Groups of similar incidents | Clustering | K-Means, CAH (at most 20,000 sampled incidents), DBSCAN on PCA features |
| Unusual incidents | Are BP/FP outliers more often TP? | Anomaly detection | DBSCAN noise vs TP labels |
| Queue order | Which incidents to read first | Recommender system | Content-based; collaborative filtering (user-based, item-based, TruncatedSVD) on the organisation x detector false-alarm matrix; hybrid |
| Serialized incident experiment (extra) | The grade, from serialized incident fields | Fine-tuned language model | Not a course algorithm: LoRA fine-tune of Qwen3-8B on Tinker vs zero-shot and the best scikit-learn model |

## Questions the model answers

On a single incident:
- Is it TP, BP or FP, and how confident is the model?
- Which model inputs contributed to that grade, and which ATT&CK annotations provide context?
- Can it be closed without review?

On the queue:
- Which incidents should I read first, and how many of the top 10 match the experts' top 10?

On the evaluation:
- How well does it grade unseen organisations versus known ones?
- Does a model trained before 10 June 2024 work after it?
- Which organisation-detector pairs raise the most false alarms?
- Do incidents form groups, and are outliers more often real attacks?

## Success criteria

![Per-detector lookup: macro-F1 0.68 on the official split vs 0.43 on unseen organisations, target 0.60](figures/01_known_vs_unseen.svg)

| Criterion | Target | Reference point |
|---|---|---|
| Grade quality on unseen organisations | Macro-F1 >= 0.60 on the 20% of organisations held out | Per-detector lookup: 0.43 unseen, 0.68 official split |
| Queue ranking | Precision@10 > 0.38, with predicted top 10 compared with expert top 10, macro-averaged across organisation queues | Detector-rarity reference: 0.3189 on 111 held-out queues. Picking 10 incidents at random has expected agreement 0.0688 |
| Safe auto-close | Auto-close only at a threshold fixed on validation data where at most 1% of auto-closed incidents are TP | Everything above the threshold goes to the analyst |
| Drift | Macro-F1 training before 10 June 2024, testing after | Same model on the organisation split |
| Honest reporting | Unseen-organisation scores shown next to the official split | Official split as optimistic reference |

How the splits are built:
- **Final test:** 20% of organisations held out from training and tuning (1,144 organisations with 188,378 graded incidents, seed 42).
- **Tuning:** 5-fold GroupKFold on `OrgId`.
- **Time split:** incidents run from 20 November 2023 to 17 June 2024 (UTC); 534,581 start before 10 June 2024 and 499,417 on or after (ungraded included).

Macro-F1 is the main metric because the classes are unbalanced (the GUIDE authors recommend it too); accuracy would reward always predicting benign positive.

## Error-cost table

![Error-cost matrix: actual grade against tool action, qualitative severity](figures/01_error_cost.svg)

A missed attack is worse than a false alarm. The GUIDE authors agree: they call misclassifying a TP as BP or FP "the more critical incident misclassification".

[Alahmadi et al. (USENIX Security 2022)](https://www.usenix.org/conference/usenixsecurity22/presentation/alahmadi) report that validating false alarms takes analyst time and can lead to burnout and desensitisation. Auto-close exists to cut false-alarm load, and its threshold exists to limit missed attacks.

Severity is qualitative: we have no measured cost per incident, so we invent none.

| Actual grade down / Action -> | Auto-closed (not read) | Sent to analyst, low in queue | Sent to analyst, top of queue |
|---|---|---|---|
| **True positive** (real attack) | **Critical.** The attack goes unseen and keeps running. This is the error the 1% limit controls. | **High.** The attack is seen late, after other work. | Correct. |
| **Benign positive** (real but harmless activity) | Correct. | Low. Some analyst time spent. | Medium. Analyst time spent before real attacks lower in the queue. |
| **False positive** (detector misfired) | Correct. | Low. Some analyst time spent. | Medium. Analyst time spent and trust in the tool drops. |

- The TP-or-not threshold is set from this table, not at 0.5.
- Confusing BP with FP is the mildest error, because both lead to closing the incident. The GUIDE paper reports that 81.1% of its misclassifications involve BP versus TP or FP.

## TriageLens flow

![TriageLens flow: from GUIDE evidence to the analyst's ranked queue](figures/01_flow.svg)

## Data source

| Item | Value |
|---|---|
| Dataset | Microsoft GUIDE on [Kaggle](https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction), version 2, updated 18 July 2026 |
| Paper | Freitas et al., "AI-Driven Guided Response for Security Operation Centers with Microsoft Copilot for Security", arXiv 2407.09017 v4 |
| Ranking labels | Freitas, Gharib, Magenheim, "Adaptive Incident Prioritization for Security Operations at Scale", arXiv 2607.16963 (cite with the ranks) |
| Licence | CDLA-Permissive-2.0, per the Kaggle page |
| Download | One zip of 538,287,656 bytes that unzips to 3,513,509,243 bytes. Kaggle's API serves it without a login. |

All row and incident counts in this part were counted from the Kaggle files.

| File | Size (bytes) | Data rows | Content |
|---|---|---|---|
| `GUIDE_Train.csv` | 2,425,409,087 | 9,516,837 | Training evidence, 45 columns |
| `GUIDE_Test.csv` | 1,087,963,831 | 4,147,992 | Test evidence, same columns plus `Usage` |
| `GUIDE_Test_Queue_Rankings.csv` | 136,325 | 9,980 | `OrgId`, `IncidentId`, `QueueRank`: expert top 20 for each of 499 organisations |

From the repository root:

```bash
python scripts/download_guide.py
```

The script saves the files to `data/raw/`, skips ones already there, counts rows and prints PASS or FAIL. It uses only the standard library; our run passed in under a minute.

Notes on the data:
- Recorded timestamps span 20 November 2023 to 17 June 2024 in the supplied files. The authors added noise to timestamps during anonymisation. Use the supplied dates as evidence-time coordinates. [GUIDE paper, Appendix C](https://arxiv.org/html/2407.09017v4#A3)
- The paper counts 441 ATT&CK techniques overall; `GUIDE_Train.csv` alone has 432.
- The paper and Kaggle card describe a `Rank` and a split column; the file has `QueueRank` and no split.
- `GUIDE_Test.csv` has an extra `Usage` column (2,915,437 rows `Public`, 1,232,555 `Private`). What it marks is unverified (probably a leaderboard split); it is not a feature.
- The ranks are about investigation priority, not about the grade: a top-ranked incident is not always a true positive.

## Ethics

- **Real telemetry.** The data is anonymised customer data; we do not try to re-identify anyone.
- **No raw data in the repository.** Only a download script and aggregated results.
- **The analyst decides.** TriageLens proposes grades, an order and auto-closes. It does not close or escalate anything by itself, and every auto-close proposal shows its confidence and reasons.
- **Known limits are shown.** Unseen-organisation scores sit next to official-split ones.
- **Label quality.** "Benign positive" varies between SOCs, and the model learns those inconsistencies too.

## Risks

| Risk | What we do if it happens |
|---|---|
| Scores on unseen organisations stay below the target. | Present the gap between known and unseen organisations as the main finding and show both numbers in the demo. |
| The organisation x detector matrix is too sparse for collaborative filtering to beat a simple baseline. | Report the negative result. The content-based ranker carries the ranking part. |
| KNN, RBF SVM and CAH do not scale to one million incidents. | Train them on stratified subsamples and report the sample sizes. |
| No auto-close threshold meets the 1% limit. | Propose no auto-closes and send every incident to the analyst. |
| Features describe the whole incident as released, not its first alert. | Say so next to every score. Snapshot availability at the first alert is unverified even for single-alert incidents. First-alert performance stays unverified until it is measured. |
