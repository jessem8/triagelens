# Can the attack classifier prioritise a queue?

TriageLens compared two ways of choosing ten incidents to read first from 167,951 candidates across 388 development organisations. Each organisation has equal weight. Expert agreement counts how many of the published expert top ten appear in the first ten. Attack share counts how many of those ten were graded true positive.

| Queue order | Expert agreement | Attack share |
| --- | ---: | ---: |
| Uniform random (expected) | 7.44% | 22.34% |
| Detector rarity | 30.64% | 21.83% |
| Attack SVM | 14.25% | 28.40% |

### Difference between the two orders

SVM minus rarity, in percentage points. The intervals resample the same organisations for both methods 2,000 times and treat the fitted models as fixed.

| Measure | Difference | 95% interval |
| --- | ---: | ---: |
| Expert agreement | -16.39 | [-19.59, -13.25] |
| Attack share | +6.57 | [+3.40, +9.74] |

### How the comparison works

Each fold starts from the same development history for both methods. It excludes all candidate incidents and all organisations in that validation fold. The earlier Part 4 classification comparison selected the binary SVM recipe on these development folds. Each new fit keeps its training-only class balancing. Rarity uses the least frequent detector in each incident, with unseen detectors first. A seeded hash breaks ties. Candidate grades and expert ranks are used only to evaluate the resulting orders. The random row is the exact expectation for each queue.

These organisations have historical data, which this experiment withholds when scoring their queues. Unranked incidents count as outside the expert top ten. Exact agreement between the released candidate population and the experts' original eligible population is unverified. This measures retrospective agreement and attack yield. Analyst time saved and final performance on the reserved organisations remain unmeasured.

### How consistent was the grade classifier's gain?

In the original three-class benchmark the selected model beat detector lookup in 1 of 5 folds. Its mean advantage was +0.0319 macro-F1. This is a separate question from ordering a queue by the binary attack score.

| Development fold | Selected model minus lookup |
| --- | ---: |
| 0 | -0.0009 |
| 1 | -0.0018 |
| 2 | +0.1769 |
| 3 | -0.0085 |
| 4 | -0.0061 |

Reproduce from the repository root after Part 3 preparation, using the committed Part 4 metrics and the pinned environment.

```sh
python -m scripts.check_supervised_queues
```
