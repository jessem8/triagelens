# Remote collaboration

GitHub is the authoritative source for TriageLens. Do not depend on a personal computer, a private local folder, or shared agent memory.

## Where decisions live

- [README](../README.md) describes the project, the notebooks and how to rerun them.
- [Project brief](../triagelens.md) is the course specification.
- [DECISIONS.md](../DECISIONS.md) records scientific decisions.
- GitHub Issues track the remaining workstreams. Pull requests integrate changes.

## Workflow

1. Open or take one GitHub Issue before starting a workstream.
2. Create a focused branch from the current `main`. Name it for the work, for example `part7-application`.
3. Keep `main` stable. Open a pull request for review before merging.
4. Record progress on the issue. Record a scientific decision in `DECISIONS.md`.
5. Record a blocker on the issue. Do not leave it only in a private conversation.
6. After merge, delete the temporary branch only when its commits are already on `main` or preserved in history.

## Git identity

Author commits as `Jessem Abbedi` with the GitHub noreply address `123088713+jessem8@users.noreply.github.com`. Do not use a personal email address in commit metadata.

[The commit map](commit-map.tsv) links 105 original commit IDs to 103 distinct commits in the public history. Two early Part 1 changes each appeared twice. For `211b4fd` and `6aeffd0`, the map points to the public commits with identical patches, `6043c3d` and `e38b7e8` respectively. Historical reports keep their original IDs.

## Current status

The private analyst app is deployed from the `part7-application` branch. The final academic report is [reports/final/TriageLens_Rapport_Final.pdf](../reports/final/TriageLens_Rapport_Final.pdf). The slides are prepared separately.
