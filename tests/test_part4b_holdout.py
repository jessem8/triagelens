"""Checks for the Part 4b holdout metrics. Run: python -m unittest discover -s tests -t ."""

import unittest

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

from scripts.part4b_holdout import CLASSES, METHODS, organisation_comparison


def synthetic(seed=0, orgs=30, per_org=20):
    rng = np.random.default_rng(seed)
    n = orgs * per_org
    truth = np.asarray(CLASSES)[rng.integers(3, size=n)]
    rows = pd.DataFrame({"OrgId": np.repeat(np.arange(orgs), per_org), "truth": truth})
    for method in METHODS:
        noisy = rng.random(n) < 0.4
        rows[method] = np.where(noisy, np.asarray(CLASSES)[rng.integers(3, size=n)], truth)
    return rows


class OrganisationComparisonTest(unittest.TestCase):
    def test_pooled_macro_f1_matches_sklearn(self):
        rows = synthetic()
        summary = organisation_comparison(rows)
        for method in METHODS:
            expected = f1_score(rows.truth, rows[method], labels=list(CLASSES), average="macro", zero_division=0)
            self.assertAlmostEqual(summary[method]["macro_f1"], expected, places=12)
            low, high = summary[method]["pooled_macro_f1_95"]
            self.assertLessEqual(low, high)

    def test_paired_difference_is_the_difference_of_pooled_scores(self):
        summary = organisation_comparison(synthetic(seed=1))
        diff = summary["forest_minus_lookup"]
        self.assertAlmostEqual(diff["macro_f1"], summary["forest"]["macro_f1"] - summary["lookup"]["macro_f1"], places=12)
        self.assertLessEqual(diff["paired_95"][0], diff["paired_95"][1])

    def test_row_order_does_not_change_the_result(self):
        rows = synthetic(seed=2)
        shuffled = rows.sample(frac=1.0, random_state=3)
        self.assertEqual(organisation_comparison(rows), organisation_comparison(shuffled))


if __name__ == "__main__":
    unittest.main()
