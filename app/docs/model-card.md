# Model card

TriageLens helps analysts decide what to review first. Priority combines detector rarity (75%) with evidence breadth (25%). Both are percentiles against the frozen development history. Breadth averages alert and entity-type percentiles.

The Part 4b random forest predicts true positive (TP), benign positive (BP) or false positive (FP). Its class estimates are uncalibrated. The original linear SVM provides a second grade and a decision margin. A separate binary SVM supplies the attack margin. Neither SVM sets priority.

Across 188,378 incidents from 1,144 reserved organisations, grade macro-F1 was 0.4734 for the forest, 0.4324 for detector lookup and 0.4261 for the grade SVM. Both classifiers missed 0.60. The forest also uses technique features, so this comparison reflects both features and algorithms.

At the fixed diagnostic cutoff, 59 of 1,256 proposed closures were attacks (4.70%). The safety limit was 1%. Keep every incident in analyst review.
