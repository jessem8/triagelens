# Can fine-tuning improve incident grading?

On 1,000 development incidents from 189 organisations excluded from fitting, fine-tuning Qwen3.5-4B improved macro-F1 by **+0.1762** compared with the same model zero-shot. It finished **0.0567 below** the random forest on the same incidents.

## Main comparison

| Method | Macro-F1 | Confirmed attacks found | Attack recall | False positives classified correctly | Benign positives classified correctly |
|---|---:|---:|---:|---:|---:|
| Part 4b forest | 0.5007 | 92/157 | 58.6% | 58/196 | 447/647 |
| Qwen zero-shot | 0.2679 | 60/157 | 38.2% | 12/196 | 278/647 |
| Qwen + LoRA | 0.4440 | 26/157 | 16.6% | 56/196 | 550/647 |

**Keep the tuned model out of live triage.** It assigned the benign grade to 788 of 1,000 incidents, including 118 confirmed attacks. Its overall accuracy reached 63.2%, higher than the forest’s 59.7%, but it missed 131 of the 157 attacks. All three methods returned a valid label for every incident.

This experiment asks which grade an analyst assigned to a snapshot. The separate [queue ranking study](../06_recommender/README.md) asks which ten incidents to investigate first. The app continues to use the existing ranking and grading pipelines. Tinker has no role in live predictions or closure decisions.

## Why we continued after the pilot

| Method | Macro-F1 | Confirmed attacks found | Attack recall | False positives classified correctly | Benign positives classified correctly |
|---|---:|---:|---:|---:|---:|
| Part 4b forest | 0.6248 | 22/78 | 28.2% | 107/127 | 148/195 |
| Qwen zero-shot | 0.2595 | 22/78 | 28.2% | 2/127 | 108/195 |
| Qwen + LoRA | 0.5690 | 10/78 | 12.8% | 96/127 | 165/195 |

The pilot included 432 training organisations and 104 separate evaluation organisations. LoRA improved macro-F1 by 0.3095 over zero-shot, clearing the threshold for a second run. It recognised 94 more false positives but identified 12 fewer confirmed attacks. The main comparison used a fresh evaluation fold and a new adapter trained from the same base model.

## Reading the evidence

- [Pilot aggregates](pilot.json) and [main aggregates](main.json) record membership digests, support, token counts and confusion matrices. No organisation appears on both sides of either comparison.
- The main training set spans 1,140 organisations. Because the evaluation populations differ, a score change between stages cannot be attributed to training size alone.
- The original Part 4b score of 0.4734 came from [a different evaluation on reserved organisations](../04b_supervised/README.md). Here we refit that forest on the same training rows as LoRA. This is a single development comparison with no claim of statistical significance or prospective performance.

## Protocol

The experiment uses [Part 3 development incidents](../../docs/data_contract.md) only. Within each eligible pool, sort by the MD5 digest of `OrgId:IncidentId:42` and take the first rows. Organisation and incident IDs define membership and never enter the prompt.

| Stage | Fit | Evaluation | Decision |
| --- | --- | --- | --- |
| Pilot | 1,600 rows from folds 0–2 | 400 from fold 3 | Continue only if LoRA beats zero-shot on three-class macro-F1 |
| Main | 16,000 rows from folds 0–2, including the pilot training sample | 1,000 from fold 4 | Compare all three models once |

The forest reuses the [Part 4b recipe](../../scripts/part4b_experiment.py), fitted anew on each training sample with organisation-grouped cross-fitting. Its inputs include smoothed class rates. Qwen sees a text representation of the snapshot counts, duration, detector, category and ATT&CK codes. These are comparisons of complete methods, with different feature representations.

The zero-shot and tuned models receive identical questions. Greedy decoding requests one letter. A, B and C mean benign positive, false positive and true positive respectively. Each saved confusion matrix follows that order for the actual rows and predicted columns, with a fourth column for invalid outputs. Invalid answers count as misses. The adapter trains for one epoch with rank 8, batch size 32, Adam at 0.0001 and seed 42. Only the answer token contributes to loss.

The three models use the same evaluation rows within a stage. The experiment does not change production ranking, historical reserved-organisation results or closure policy.

## Cost and model choice

Tinker [retired both originally planned models](https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/#retired-models) on 14 December 2026. We used the 64K version of Qwen3.5-4B.

| Stage | Training tokens | Prompt tokens per evaluation pass | Estimated USD |
|---|---:|---:|---:|
| Pilot | 167,284 | 42,610 | 0.1322 |
| Main | 1,672,229 | 105,056 | 1.2544 |

Total estimated token cost was **$1.3867**. The [published rates](https://thinkingmachines.ai/tinker/pricing/) used here were $0.737 per million training tokens, $0.10 per million uncached input tokens and $0.50 per million output tokens. Each stage has two evaluation passes with one output token per incident. The calculation excludes cache discounts, retries and storage. It is an estimate, not a bill.

## Reproduction

Use Python 3.13 with the repository requirements and the optional dependencies below. Follow [Part 3](../../docs/data_contract.md) first. The recorded runs used Python 3.13.18 on a Colab CPU for preparation, with extra DuckDB working memory during staging. All repository split fingerprints matched. Tinker ran training and sampling. The main run queued ten successive optimiser steps at a time, preserving batch order and size. A dry run fits the forest and counts tokens without sending prompts to Tinker.

```sh
python -m pip install tinker==0.43.0 transformers==5.24.1
python -m scripts.tinker_experiment
```

For a paid run, verify [current prices](https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/) and the remaining balance. Run `tinker auth login` in a private terminal. Pass `--allowance` with the approved dollar amount for this stage, then add `--main` for the second stage only if the pilot qualifies. The script checks a token estimate with 25% headroom. It cannot enforce a provider-side spending limit. Deduct prior usage from the total budget before each stage.

The training script uses a transient sampler. Reproducing the tuned scores requires a new paid run. Aggregate run files go to `data/tinker/`. Tinker receives the tokenised features and training answers. Keep all credentials, individual records and private outputs out of Git. Exact provider outputs can vary between runs.
