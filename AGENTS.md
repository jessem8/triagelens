# AGENTS.md

Rules for every agent and every person working in this repository (Codex, Claude, Grok Bot, Researchy, Picasso, and teammates).

## Source of truth

- Read `triagelens.md` before starting. It defines the project, the data, the ML plan and the 8 parts. Do not change the project's scope; if something in it looks wrong, say so in your pull request.
- Course requirements: CRISP-DM, the methodology document (deliverables per phase) and the grading grid. When in doubt, follow the methodology's checklist for your phase.

## Git workflow

- One branch per part: `part1-problem`, `part2-eda`, `part3-prep`, `part4-supervised`, `part5-unsupervised`, `part6-recommender`, `part7-demo`, `part8-report`.
- Never push to `main`. Open a pull request into `main`; jassem reviews and merges.
- Start from the latest `main`. Keep commits small with clear messages.
- Write only inside your part's folders (below). Changes elsewhere need a note in the pull request explaining why.

## Folders

| Path | Owner |
|---|---|
| `docs/01_*`, `scripts/download_guide.py` | Part 1 |
| `notebooks/02_*`, `reports/figures/02_*` | Part 2 |
| `notebooks/03_*`, `src/prep/`, `splits/`, `docs/data_contract.md`, `docs/leakage_checklist.md` | Part 3 |
| `notebooks/04_*`, `src/supervised/` | Part 4 |
| `notebooks/05_*`, `src/unsupervised/` | Part 5 |
| `notebooks/06_*`, `src/recommender/` | Part 6 |
| `app/`, `docs/model_card.md` | Part 7 |
| `report/`, `slides/` | Part 8 |
| `models/` | Parts 4 to 6 (saved pipelines) |

## Handoff files (fixed contracts)

Parts only connect through these. Once merged, their format does not change without a note in `DECISIONS.md` and jassem's approval.

- After part 3: `data/processed/incidents.parquet` (rebuilt by a script), the split index files in `splits/`, and `docs/data_contract.md` describing columns and split format.
- After parts 4 to 6: saved pipelines in `models/` (joblib), each with a short README of inputs and outputs.
- Part 7: an API with a fixed input/output format.

## Data rules

- Never commit raw or processed data. `data/` is in `.gitignore`; the repo ships `scripts/download_guide.py` instead.
- Raw data goes in `data/raw/`, derived data in `data/processed/`.
- No data leakage: fit every scaler, encoder, imputer, PCA and model on training folds only. Split by organisation (`OrgId`), never randomly by row. The official split is a reference only.
- Report every subsample size and random seed.

## Decisions log

- Every non-trivial choice gets one line in `DECISIONS.md`: date, part, what was chosen, why, and what would make us switch.

## Quality bar

- Notebooks run top to bottom on a fresh kernel. Clear outputs of secrets; keep result outputs.
- Every figure has a title, labelled axes and a one or two sentence interpretation below it.
- Every number in docs and notebooks comes from code in the repo or a cited source. Mark anything unchecked as "unverified".
- Write in plain English. No filler.
- Pin dependencies in `requirements.txt`.

## Definition of done per part

- **Part 1:** problem statement, objectives, problem types, the questions the model answers, success criteria (macro-F1 ≥ 0.60 on unseen organisations; Precision@10 > 0.38), error-cost table, and a download script that fetches the three GUIDE files and checks their row counts.
- **Part 2:** EDA notebook covering everything in the methodology (source, structure, target, missing values, duplicates, outliers, inconsistencies, descriptive statistics, distributions, correlations), plus organisation and detector concentration, timestamps, the official-split overlap, and a cleaning findings table (problem, evidence, proposed fix).
- **Part 3:** preparation notebook applying the cleaning findings with justifications, `incidents.parquet`, split index files, leakage checklist, pipelines fitted on training folds only, and the data contract.
- **Parts 4 to 8:** as listed in `triagelens.md`, section 7.

## Never

- Commit data, credentials or API keys.
- Spend Colab, Tinker or Render credits beyond what `triagelens.md` budgets.
- Merge your own pull request.
