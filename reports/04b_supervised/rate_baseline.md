# Does regression improve the detector's own estimate?

Suppose we see an organisation for the first time. We want to estimate what fraction of a detector's incidents there will be false positives. How far can we get by using that detector's history in other organisations?

On 10,548 development pairs, the detector rate alone had the lowest pooled root mean squared error (RMSE). The linear model won four of the five folds. Its loss in fold 3 outweighed all four gains.

| Organisation fold | Pairs | Detector rate alone | Linear model with rate |
| --- | ---: | ---: | ---: |
| 0 | 2,305 | 0.3684 | 0.3671 |
| 1 | 2,084 | 0.3739 | 0.3725 |
| 2 | 1,789 | 0.3894 | 0.3867 |
| 3 | 2,325 | 0.3508 | 0.4050 |
| 4 | 2,045 | 0.3831 | 0.3749 |
| **Pooled RMSE** | **10,548** | **0.3723** | **0.3816** |

For comparison, predicting the training mean gave 0.4193 and Ridge on the five incident averages gave 0.4283. Each eligible organisation-detector pair counts once. Pooled RMSE takes the square root after averaging all squared errors.

## What happened in fold 3?

For 711 pairs, the training fold had never seen the detector. The rate estimate fell back to the overall false-positive share in training. In this group the fallback had RMSE 0.3207, compared with 0.4528 for the linear model. For the other 1,614 pairs, the corresponding errors were 0.3632 and 0.3820.

The unseen detectors account for 76.3% of the linear model's excess squared error in this fold. This locates the largest errors. It does not establish why these organisations differ. The result is sensitive to which organisations we evaluate, so we keep the original five folds and the original reserved evaluation.

## How to reproduce the comparison

From the repository root after [Part 3 preparation](../../notebooks/README.md#reproduce-a-run), run `python -m scripts.detector_rate_baseline`. The [script](../../scripts/detector_rate_baseline.py) checks the development file and reproduces the [original linear model](metrics.json) in every fold before writing [the results](rate_baseline.json).

- We score pairs with at least five incidents. All training incidents contribute to detector history, including those in smaller pairs.
- We smooth each detector's false-positive share with the equivalent of 20 incidents at the training population rate. An unseen detector receives that population rate.
- The linear model also uses average evidence, alert, detector and entity-type counts, plus duration. Its training rates exclude the organisation's entire inner group. Validation rates use only organisations in the other four outer folds.

This is a follow-up analysis on development data. It makes no new claim about reserved organisations.
