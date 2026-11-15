# DECISIONS

One line per decision: date | part | decision | why | what would make us switch.

- 2026-11-15 | all | Project: TriageLens on Microsoft GUIDE | real labels for all three graded angles; measurable known-vs-unseen gap | GUIDE becomes unusable, e.g. access or licence change (technical backup: KEV + EPSS)
- 2026-11-15 | all | One branch per part, pull requests into `main` reviewed by jassem | parallel work without collisions | team agrees on another flow

- 2026-11-15 | Part 3 | Pool both official sources before drawing the seed-42 organisation holdout | the main test measures unseen organisations across the full graded release and the official manifest preserves the reference | revisit if cross-source key conflicts appear or the official split becomes the primary evaluation.
- 2026-11-15 | Part 3 | Exclude workflow annotations from evidence identity before deduplication | annotation changes alone would inflate incident feature counts | reconsider if the release documents these fields as available at the scoring snapshot.
- 2026-11-15 | all | One pinned environment in `requirements.txt` (DuckDB 2.0.0, scikit-learn 1.9.1, pandas 3.1.1, Python 3.13) | Parts 2 and 3 had different pins and Part 3 code failed on DuckDB 2; both now run on the same set and give the same tables | a later part needs a version that conflicts.
- 2026-11-15 | Parts 2–3 | Charts that relate a variable to the grade use development organisations only | the final holdout must not shape feature choices | never; the holdout is opened once, for the final evaluation.
- 2026-11-15 | Part 3 | The build checks the splits itself and compares its counts with `docs/preparation_audit.json` | leakage and silent changes are caught on every run, not only in a notebook | the preparation changes on purpose, then refresh the reference with `--update-reference`.
