# Part 1 sources

All sources were read on 15 November 2026.

| ID | Source | Used for |
|---|---|---|
| S1 | Scott Freitas, Jovan Kalajdjieski, Amir Gharib, Robert McCann. "AI-Driven Guided Response for Security Operation Centers with Microsoft Copilot for Security." arXiv 2407.09017 v4, 26 November 2024. https://arxiv.org/abs/2407.09017. Peer-reviewed version: Companion Proceedings of the ACM Web Conference 2025, pp. 191–200, DOI 10.1145/3701716.3715209 | GUIDE size (over 13M evidence rows, 1.6M alerts, 1M incidents, 6.1k organisations, 441 techniques, 33 entity types), "two-week period", macro-F1 as the recommended metric, "the more critical incident misclassification of TP as BP or FP", BP definition issues |
| S2 | Microsoft. "Microsoft Security Incident Prediction" (GUIDE), Kaggle dataset, version 2, updated 18 July 2026. https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction | Licence (CDLA-Permissive-2.0), file list and sizes, Precision@K definition, meaning of the ranks |
| S3 | Scott Freitas, Amir Gharib, Maayan Magenheim. "Adaptive Incident Prioritization for Security Operations at Scale." arXiv 2607.16963 v1, 18 July 2026. https://arxiv.org/abs/2607.16963 | Expert queue-rank file: 9,980 incidents, 499 organisation queues, top 20 each |
| S4 | Kaggle public API, `https://www.kaggle.com/api/v1/datasets/download/microsoft/microsoft-security-incident-prediction` | Anonymous download (538,287,656-byte zip); row counts and sizes counted by `scripts/download_guide.py` on 15 November 2026 |
| S5 | Vectra AI. *2024 State of Threat Detection and Response: The Defenders' Dilemma*, 30 September 2024. https://cdn.prod.website-files.com/64e50cbe2b6f932c04238c14/66fc600c521b5803c18f0762_V_2024-State-of-Threat-Detection_093024%20(1).pdf | 3,832 alerts per day, 62% ignored |
| S6 | Vectra AI press release, 3 October 2024. https://www.vectra.ai/about/news/research-reveals-growing-distrust-for-threat-detection-tools-as-soc-teams-struggle-to-identify-real-attacks | 38% of alerts handled, 16% real attacks, 71% worry about missing a real attack |
| S7 | Vectra AI / Sapio Research. *2023 State of Threat Detection*, July 2023. https://content.vectra.ai/hubfs/downloadable-assets/V_2023-State-of-Threat-Detection.pdf | 4,484 alerts per day, 67% ignored, 83% false positives (analysts' estimate), 2.7 hours a day triaging, 97% worry about missing an event |
| S8 | Splunk (Cisco). *State of Security 2025* press release, 20 May 2025. https://newsroom.cisco.com/c/r/newsroom/en/us/a/y2025/m05/global-state-of-security-report-reveals-critical-need-for-connected-security-operations.html | 59% too many alerts, 55% too many false positives, 52% overworked, 52% considered leaving |
| S9 | IBM / Ponemon Institute. *Cost of a Data Breach Report 2026*, 29 July 2026. https://assets.ibm.com/adobe/assets/urn:aaid:aem:21111142-1251-4369-86fb-57b82f5bb108/original/as/Cost%20of%20a%20Data%20Breach%20Report%202026.pdf | USD 4.99M average breach, 247 days to identify and contain, USD 5.65M vs 4.32M by lifecycle length |
| S10 | Bushra A. Alahmadi, Louise Axon, Ivan Martinovic. "99% False Positives: A Qualitative Study of SOC Analysts' Perspectives on Security Alarms." 31st USENIX Security Symposium, 2022. https://www.usenix.org/system/files/sec22-alahmadi.pdf | Counterpoint: false positives are "equally critical" |

Figures taken from `triagelens.md` and not re-checked here: the per-detector lookup macro-F1 (0.68 official split, 0.48 unseen organisations) and the detector-rarity Precision@10 baseline (0.38).
