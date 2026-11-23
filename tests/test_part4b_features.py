"""Leakage tests for the Part 4b rate features. Run: python -m unittest discover -s tests -t ."""

import unittest

import numpy as np
import pandas as pd

from scripts.part4b_features import (
    CLASSES, FEATURES, SMOOTHING, RateTables, detector_false_alarm_rates, fold_features, inner_groups,
)


def synthetic(seed=0, orgs=40, per_org=30):
    rng = np.random.default_rng(seed)
    rows = []
    for org in range(orgs):
        for incident in range(per_org):
            detectors = rng.choice(12, size=rng.integers(1, 4), replace=False)
            rows.append({
                "OrgId": org, "IncidentId": incident,
                "IncidentGrade": CLASSES[rng.integers(3)],
                "evidence_count": int(rng.integers(1, 50)), "alert_count": int(rng.integers(1, 9)),
                "detector_count": len(detectors), "entity_type_count": int(rng.integers(1, 5)),
                "impacted_evidence_count": int(rng.integers(0, 9)), "duration_seconds": float(rng.integers(0, 999)),
                "missing_timestamp_count": 0,
                "dominant_detector": str(detectors[0]), "dominant_category": f"cat{detectors[0] % 3}",
                "detector_ids": np.asarray(detectors, dtype=np.int32),
                "mitre_techniques": np.asarray([f"T{d % 5}" for d in detectors], dtype=object),
            })
    return pd.DataFrame(rows)


class LeakageTest(unittest.TestCase):
    def setUp(self):
        self.rows = synthetic()
        self.valid_mask = self.rows.OrgId % 5 == 0
        self.fit, self.valid = self.rows.loc[~self.valid_mask], self.rows.loc[self.valid_mask]

    def test_validation_grades_never_change_any_feature(self):
        train_a, valid_a = fold_features(self.fit, self.valid)
        flipped = self.valid.assign(IncidentGrade=np.roll(self.valid.IncidentGrade.to_numpy(), 7))
        flipped.loc[flipped.index[:50], "IncidentGrade"] = "TruePositive"
        train_b, valid_b = fold_features(self.fit, flipped)
        pd.testing.assert_frame_equal(train_a, train_b)
        pd.testing.assert_frame_equal(valid_a, valid_b)

    def test_validation_rows_are_transformed_without_grades(self):
        tables = RateTables(self.fit)
        features = tables.transform(self.valid.drop(columns="IncidentGrade"))
        self.assertEqual(list(features.columns), FEATURES)
        self.assertEqual(len(features), len(self.valid))

    def test_training_rows_never_see_their_own_organisation(self):
        train_a, _ = fold_features(self.fit, self.valid)
        org = self.fit.OrgId.iloc[0]
        changed = self.fit.copy()
        changed.loc[changed.OrgId.eq(org), "IncidentGrade"] = "TruePositive"
        train_b, _ = fold_features(changed, self.valid)
        own = self.fit.OrgId.eq(org)
        pd.testing.assert_frame_equal(train_a.loc[own], train_b.loc[own])
        self.assertFalse(train_a.loc[~own].equals(train_b.loc[~own]))

    def test_inner_groups_keep_organisations_whole(self):
        groups = inner_groups(self.fit)
        self.assertTrue(groups.groupby(self.fit.OrgId).nunique().eq(1).all())

    def test_overlapping_organisations_are_rejected(self):
        with self.assertRaises(ValueError):
            fold_features(self.fit, self.rows)

    def test_smoothed_rate_and_category_fallback(self):
        fit = self.fit
        tables = RateTables(fit)
        sample = self.valid.drop(columns="IncidentGrade").iloc[:1].copy()
        detector, category = sample.dominant_detector.iloc[0], sample.dominant_category.iloc[0]
        rows = fit.loc[fit.dominant_detector.eq(detector)]
        category_rows = fit.loc[fit.dominant_category.eq(category)]
        prior = fit.IncidentGrade.value_counts(normalize=True)
        tp = category_rows.IncidentGrade.eq("TruePositive").sum()
        category_tp = (tp + SMOOTHING * prior["TruePositive"]) / (len(category_rows) + SMOOTHING)
        expected = (rows.IncidentGrade.eq("TruePositive").sum() + SMOOTHING * category_tp) / (len(rows) + SMOOTHING)
        self.assertAlmostEqual(tables.transform(sample).dominant_rate_tp.iloc[0], expected)
        sample["dominant_detector"] = "never-seen"
        unseen = tables.transform(sample)
        self.assertAlmostEqual(unseen.dominant_rate_tp.iloc[0], category_tp)
        self.assertEqual(unseen.dominant_seen.iloc[0], 0.0)

    def test_pair_detector_rates_follow_the_same_rule(self):
        pairs = self.rows.explode("detector_ids").rename(columns={"detector_ids": "DetectorId"})
        pairs = pairs[["OrgId", "DetectorId"]].drop_duplicates().reset_index(drop=True)
        fit_pairs, valid_pairs = pairs.loc[pairs.OrgId % 5 != 0], pairs.loc[pairs.OrgId % 5 == 0]
        fit_a, valid_a = detector_false_alarm_rates(self.fit, fit_pairs, valid_pairs)
        flipped = self.fit.copy()
        org = flipped.OrgId.iloc[0]
        flipped.loc[flipped.OrgId.eq(org), "IncidentGrade"] = "FalsePositive"
        fit_b, valid_b = detector_false_alarm_rates(flipped, fit_pairs, valid_pairs)
        own = fit_pairs.OrgId.eq(org).to_numpy()
        np.testing.assert_array_equal(fit_a[own], fit_b[own])
        self.assertFalse(np.isnan(fit_a).any() or np.isnan(valid_a).any())
        with self.assertRaises(ValueError):
            detector_false_alarm_rates(self.fit, fit_pairs, pairs)


if __name__ == "__main__":
    unittest.main()
