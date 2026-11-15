# DECISIONS

One line per decision: date | part | decision | why | what would make us switch.

- 2026-11-15 | all | Project: TriageLens on Microsoft GUIDE | real labels for all three graded angles; measurable known-vs-unseen gap | GUIDE becomes unusable, e.g. access or licence change (technical backup: KEV + EPSS)
- 2026-11-15 | all | One branch per part, pull requests into `main` reviewed by jassem | parallel work without collisions | team agrees on another flow

- 2026-11-15 | Part 3 | Pool both official sources before drawing the seed-42 organisation holdout | the main test measures unseen organisations across the full graded release and the official manifest preserves the reference | revisit if cross-source key conflicts appear or the official split becomes the primary evaluation.
- 2026-11-15 | Part 3 | Exclude workflow annotations from evidence identity before deduplication | annotation changes alone would inflate incident feature counts | reconsider if the release documents these fields as available at the scoring snapshot.
