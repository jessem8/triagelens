## How the queue is ranked

TriageLens weights detector rarity at **75%** and evidence breadth at **25%**. Breadth combines alert count and the number of entity types. Each measure is compared with the development history.

### How to read a prediction

The random forest predicts a true positive (TP), benign positive (BP) or false positive (FP). Its class estimates are uncalibrated. The linear SVM gives a comparison grade and a decision margin. A separate SVM estimates the attack margin. Neither classifier determines queue position.

### Results on unseen organisations

| Grading method | Macro-F1 |
| --- | ---: |
| Random forest | 0.4734 |
| Detector lookup | 0.4324 |
| Linear SVM | 0.4261 |

These results cover 188,378 incidents across 1,144 organisations. Both classifiers fell short of the 0.60 target. The forest also uses technique features, so the comparison reflects differences in both inputs and algorithms.
