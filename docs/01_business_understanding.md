# Part 1: Business understanding

TriageLens is a queue assistant for a security operations centre (SOC), built and tested on Microsoft's GUIDE dataset. This section follows the first CRISP-DM step: it sets out the context, the problem, the objectives and how we will judge success. Every figure is either taken from `triagelens.md`, counted by us from the Kaggle files, or quoted from a source listed in [`01_sources.md`](01_sources.md). Anything we could not check is marked "unverified".

## Context

A SOC is the team that watches an organisation's security tools and responds to what they report. Detection products (endpoint, email, identity, cloud) raise **alerts**. Related alerts are grouped into **incidents**, and each incident carries pieces of **evidence**: the devices, accounts, files, IP addresses and URLs involved. A tier-1 analyst opens incidents one by one, decides whether each is a real attack, and either closes it or escalates it.

Analysts receive far more alerts than they can read. Vectra's 2024 survey of 2,000 practitioners found that SOC teams receive an average of 3,832 alerts per day and that 62% of them are ignored; respondents said they can deal with only 38% of the alerts they receive and would classify 16% as real attacks [[S5]](https://cdn.prod.website-files.com/64e50cbe2b6f932c04238c14/66fc600c521b5803c18f0762_V_2024-State-of-Threat-Detection_093024%20(1).pdf) [[S6]](https://www.vectra.ai/about/news/research-reveals-growing-distrust-for-threat-detection-tools-as-soc-teams-struggle-to-identify-real-attacks). A year earlier, Vectra's 2023 survey reported 4,484 alerts per day, 67% ignored, analysts' own estimate that 83% are false positives, and 2.7 hours a day spent triaging by hand [[S7]](https://content.vectra.ai/hubfs/downloadable-assets/V_2023-State-of-Threat-Detection.pdf). The same 2023 survey found 97% of analysts worry about missing a relevant event buried under the flood, and 71% said the same in 2024 [[S7]](https://content.vectra.ai/hubfs/downloadable-assets/V_2023-State-of-Threat-Detection.pdf) [[S6]](https://www.vectra.ai/about/news/research-reveals-growing-distrust-for-threat-detection-tools-as-soc-teams-struggle-to-identify-real-attacks). Splunk's *State of Security 2025* points the same way: 59% of respondents have too many alerts, 55% handle too many false positives, 52% say their team is overworked and 52% have thought about leaving cybersecurity because of stress [[S8]](https://newsroom.cisco.com/c/r/newsroom/en/us/a/y2025/m05/global-state-of-security-report-reveals-critical-need-for-connected-security-operations.html). Missing a real attack is expensive: IBM's *Cost of a Data Breach Report 2026* puts the global average breach at USD 4.99 million, with a mean of 247 days to identify and contain a breach, and breaches whose lifecycle ran past 200 days cost USD 5.65 million on average against USD 4.32 million for shorter ones [[S9]](https://assets.ibm.com/adobe/assets/urn:aaid:aem:21111142-1251-4369-86fb-57b82f5bb108/original/as/Cost%20of%20a%20Data%20Breach%20Report%202026.pdf).

These are survey and vendor figures, so they describe what analysts report rather than measured queues. GUIDE gives us the measured side. Microsoft released it in 2024 from Microsoft Defender XDR telemetry: over 13 million pieces of evidence, 1.6 million alerts and 1 million incidents across 6.1k organisations, 441 MITRE ATT&CK techniques and 33 entity types, each incident graded by the customer's own analysts [[S1]](https://arxiv.org/abs/2407.09017). In version 2 of the Kaggle dataset (July 2026), Microsoft added expert priority ranks for 9,980 test incidents across 499 organisation queues [[S2]](https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction) [[S3]](https://arxiv.org/abs/2607.16963).

In the files we downloaded, 23,670 of the 1,033,998 incidents have no grade; the remaining 1,010,328 split into 49.0% benign positive, 30.4% false positive and 20.6% true positive (counted from Kaggle v2).

## The business problem

A tier-1 analyst faces a queue that is too long to read in full, where most incidents are false alarms or harmless activity and about one in five is a real attack. Three questions decide what happens to every incident:

1. Is it real? (true positive, benign positive or false positive)
2. Which incidents should be read first?
3. Which can be closed without a human reading them, and at what risk?

A model that answers these well on the organisations it was trained on is not enough. A SOC tool is sold to new customers, and a new customer has no history in the training data. In GUIDE's official split, 4,054 of the 4,400 test organisations also appear in training (counted from Kaggle v2), so scores on that split mostly measure organisations the model has already seen. A simple per-detector lookup shows the gap: macro-F1 0.68 on the official split, 0.48 on organisations it has never seen (`triagelens.md`). Closing that gap is the problem TriageLens addresses.

## Objectives

TriageLens supports a tier-1 SOC analyst. The analyst decides; the tool proposes.

1. **Grade** each incident as true positive (TP), benign positive (BP) or false positive (FP), with a confidence and the reasons behind it (detectors, categories, ATT&CK techniques, entity types).
2. **Rank** each organisation's queue so the incidents worth reading come first.
3. **Propose auto-closes** only where the chance of closing a real attack is held below a fixed limit, and send everything else to the analyst.
4. **Measure honestly**: report every score on organisations held out from training, next to the optimistic official-split score, and test whether a model trained on older data still works on newer data.
5. **Explain what the groups look like**: find natural clusters of incidents and check whether unusual incidents are more often real attacks.

## Problem types

![The three problem types: grade, rank, patterns](figures/01_problem_types.svg)

| Task | What is predicted | ML type | Course algorithms |
|---|---|---|---|
| Incident grade | TP, BP or FP for each incident | Supervised, multi-class classification | KNN, linear SVM, RBF SVM (on a subsample), logistic regression |
| Real attack or not | TP vs not TP, with a probability used for auto-close | Supervised, binary classification with a cost-based threshold | Same four classifiers; class weights compared with undersampling |
| False-alarm rate | Share of an organisation-detector pair's incidents that are false positives | Supervised regression | Ridge regression |
| Incident groups | Natural groups of incidents with similar profiles | Unsupervised clustering | K-Means, CAH (at most 20,000 sampled incidents), DBSCAN on PCA features |
| Unusual incidents | Whether outliers among BP and FP incidents are more often TP | Anomaly detection | DBSCAN noise points, checked against TP labels |
| Queue order | Which incidents to read first in each organisation's queue | Ranking / recommender system | Content-based ranking; collaborative filtering (user-based, item-based, TruncatedSVD) on the organisation × detector false-alarm matrix; a hybrid |
| Grade from text (extra) | The grade, from an incident written out as text | Fine-tuned language model classification | Not a course algorithm: one LoRA fine-tune of Qwen3-8B on Tinker, compared with the same model zero-shot and the best scikit-learn model |

## Questions the model answers

For the analyst, on a single incident:
- Is this incident a true positive, a benign positive or a false positive, and how confident is the model?
- Which features pushed it towards that grade?
- Which ATT&CK techniques does it involve?
- Can it be closed without review, or must a person look at it?

For the analyst, on the whole queue:
- Which incidents in my organisation's queue should I read first?
- How many of the model's top 10 match the experts' top 10?

For the team evaluating the tool:
- How well does the model grade incidents from organisations it has never seen, compared with organisations it has seen?
- Does a model trained before 10 June 2024 still work on incidents after that date?
- Which organisation-detector pairs produce the most false alarms?
- Do incidents fall into clear groups, and are the outliers more often real attacks?

## Success criteria

![Per-detector lookup: macro-F1 0.68 on the official split vs 0.48 on unseen organisations, target 0.60](figures/01_known_vs_unseen.svg)

| Criterion | Target | Reference point | Source |
|---|---|---|---|
| Grade quality on unseen organisations | Macro-F1 ≥ 0.60 on the 20% of organisations held out | Per-detector lookup: 0.48 on unseen organisations, 0.68 on the official split | `triagelens.md` |
| Queue ranking | Precision@10 > 0.38 against the expert top-K, macro-averaged across organisation queues | Detector-rarity baseline: Precision@10 of 0.38 | `triagelens.md`; metric definition from [S2] |
| Safe auto-close | Auto-close only at a threshold fixed on validation data where at most 1% of auto-closed incidents are TP | Everything above the threshold goes to the analyst | `triagelens.md` |
| Drift | Report macro-F1 when training on incidents before 10 June 2024 and testing on incidents after | Same model on the random organisation split | `triagelens.md` |
| Honest reporting | Every score shown on unseen organisations next to the official split | Official split is the optimistic reference only | `triagelens.md` |

How the splits are built:
- **Final test:** 20% of organisations are held out and never used for training or tuning.
- **Tuning:** 5-fold GroupKFold on `OrgId`, so no organisation appears on both sides of a fold.
- **Time split:** the incidents in the files run from 20 November 2023 to 17 June 2024 (UTC). Taking each incident's earliest timestamp, 534,581 incidents start before 10 June 2024 and 499,417 on or after it, including the ungraded ones (counted from Kaggle v2).

Macro-F1 is the main metric because the classes are unbalanced and the GUIDE authors recommend it [[S1]](https://arxiv.org/abs/2407.09017). Accuracy would reward a model that mostly predicts benign positive.

## Error-cost table

![Error-cost matrix: actual grade against tool action, qualitative severity](figures/01_error_cost.svg)

A missed attack is worse than a false alarm. The GUIDE authors make the same call: they describe misclassifying a TP as BP or FP as "the more critical incident misclassification" [[S1]](https://arxiv.org/abs/2407.09017). Alahmadi et al. argue the other side, that false positives are equally critical because they bury real alerts and wear analysts down [[S10]](https://www.usenix.org/system/files/sec22-alahmadi.pdf). TriageLens takes both into account: auto-close exists to cut false-alarm load, and its threshold exists to limit missed attacks.

The table uses qualitative severity only. We have no measured cost per incident, so we do not invent one.

| Actual grade ↓ / Action → | Auto-closed (not read) | Sent to analyst, low in queue | Sent to analyst, top of queue |
|---|---|---|---|
| **True positive** (real attack) | **Critical.** The attack goes unseen and keeps running. This is the error the 1% limit controls. | **High.** The attack is seen late, after other work. | Correct. |
| **Benign positive** (real but harmless activity) | Correct. | Low. Some analyst time spent. | Medium. Analyst time spent before real attacks lower in the queue. |
| **False positive** (detector misfired) | Correct. | Low. Some analyst time spent. | Medium. Analyst time spent and trust in the tool drops. |

Two consequences for the later parts:
- The binary TP-or-not threshold is set from this table, not at 0.5.
- Confusing BP with FP is the mildest error, because both lead to closing the incident. The GUIDE authors note most of their errors are of this kind, since "benign positive" has no standard definition across SOCs [[S1]](https://arxiv.org/abs/2407.09017).

## TriageLens flow

![TriageLens flow: from GUIDE evidence to the analyst's ranked queue](figures/01_flow.svg)

## Data source

| Item | Value |
|---|---|
| Dataset | Microsoft GUIDE, Kaggle `Microsoft/microsoft-security-incident-prediction`, version 2 (updated 18 July 2026) [[S2]](https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction) |
| Paper | Freitas et al., "AI-Driven Guided Response for Security Operation Centers with Microsoft Copilot for Security", arXiv 2407.09017 v4 [[S1]](https://arxiv.org/abs/2407.09017) |
| Ranking labels | Freitas, Gharib, Magenheim, "Adaptive Incident Prioritization for Security Operations at Scale", arXiv 2607.16963 (must be cited when using the ranks) [[S3]](https://arxiv.org/abs/2607.16963) |
| Licence | CDLA-Permissive-2.0, from the Kaggle card [[S2]](https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction) |
| Download | One zip of 538,287,656 bytes that unzips to 3,513,509,243 bytes. Kaggle's API serves it without a login. |

| File | Size (bytes) | Data rows | Content |
|---|---|---|---|
| `GUIDE_Train.csv` | 2,425,409,087 | 9,516,837 (counted from Kaggle v2) | Training evidence rows, 45 columns |
| `GUIDE_Test.csv` | 1,087,963,831 | 4,147,992 (counted from Kaggle v2) | Test evidence rows, the same 45 columns plus `Usage` |
| `GUIDE_Test_Queue_Rankings.csv` | 136,325 | 9,980 | Columns `OrgId`, `IncidentId`, `QueueRank`: the expert top 20 for each of 499 organisations [[S3]](https://arxiv.org/abs/2607.16963) |

To download and check the files, from the repository root:

```bash
python scripts/download_guide.py
```

The script saves the three files to `data/raw/`, skips any file already there with the right size, counts the rows and prints PASS or FAIL. It uses only the Python standard library. On our test run it finished in under a minute, and all three files passed. `data/` is never committed.

Things to know about the data:
- The paper describes the data as covering "a two-week period" [[S1]](https://arxiv.org/abs/2407.09017), but the timestamps in the files run from 20 November 2023 to 17 June 2024 (counted from Kaggle v2). Part 2 should look at how the timestamps are spread before the time split is trusted.
- The paper counts 441 ATT&CK techniques in the whole dataset; we count 432 distinct technique IDs in `GUIDE_Train.csv` alone.
- The paper and the Kaggle card name the rank column `Rank` and mention a split column; the released file has `QueueRank` and no split column.
- `GUIDE_Test.csv` has an extra `Usage` column (2,915,437 rows `Public`, 1,232,555 `Private`). What it marks is unverified (probably a leaderboard split); it is not a feature.
- The ranks are about investigation priority, not about the grade: a top-ranked incident is not always a true positive [[S2]](https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction).

## Ethics

- **Real telemetry.** GUIDE comes from real customer environments, anonymised by Microsoft before release. We do not try to re-identify organisations, users or devices.
- **No raw data in the repository.** The licence would allow sharing, but we link to the source and ship a download script instead. Only aggregated results and figures are committed.
- **The analyst decides.** TriageLens proposes grades, an order and auto-closes. It does not close or escalate anything by itself, and every auto-close proposal shows its confidence and reasons.
- **Known limits are shown.** Scores on unseen organisations are reported next to the optimistic official-split scores, so nobody mistakes the second for the first.
- **Label quality.** Grades were assigned by each customer's analysts, and "benign positive" is not defined the same way everywhere [[S1]](https://arxiv.org/abs/2407.09017). The model learns those habits, including their inconsistencies.
