"""Fold-safe target-rate features for Part 4b.

Every rate is learned from training-fold incidents only. Validation incidents are
transformed without their grade. Training incidents get cross-fitted rates: the
training fold is split into inner groups of whole organisations, and each group is
transformed by tables fitted on the other groups, as if it were a new organisation.
"""

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

CLASSES = ("BenignPositive", "FalsePositive", "TruePositive")
SHORT = {"BenignPositive": "bp", "FalsePositive": "fp", "TruePositive": "tp"}
SMOOTHING = 20.0
INNER_FOLDS = 5
LABEL = "IncidentGrade"

COUNT_FEATURES = [
    "evidence_count", "alert_count", "detector_count", "entity_type_count",
    "impacted_evidence_count", "duration_seconds", "missing_timestamp_count", "mitre_count",
]
RATE_FEATURES = (
    [f"dominant_rate_{SHORT[c]}" for c in CLASSES]
    + ["dominant_log_incidents", "dominant_log_orgs", "dominant_seen"]
    + [f"category_rate_{SHORT[c]}" for c in CLASSES]
    + ["category_log_incidents"]
    + [f"detectors_{stat}_{SHORT[c]}" for stat in ("mean", "max") for c in CLASSES]
    + ["detectors_unseen_share"]
    + [f"mitre_{stat}_{SHORT[c]}" for stat in ("mean", "max") for c in CLASSES]
)
CATEGORY_FEATURES = ["dominant_category"]
FEATURES = COUNT_FEATURES + RATE_FEATURES + CATEGORY_FEATURES


def _counts(keys, labels):
    """Class counts per key, with the fixed class order."""
    table = pd.crosstab(np.asarray(keys), np.asarray(labels))
    return table.reindex(columns=list(CLASSES), fill_value=0).astype(float)


def _explode(rows, column):
    """One row per list member, indexed by the incident's row label."""
    members = rows[column].explode()
    return members[members.notna()].astype(str)


class RateTables:
    """Class-rate tables fitted on one set of graded incidents."""

    def __init__(self, rows, smoothing=SMOOTHING):
        labels = rows[LABEL]
        if labels.isna().any() or not set(labels) <= set(CLASSES):
            raise ValueError("Rate tables need complete grades from the fixed class set.")
        self.smoothing = smoothing
        self.fit_orgs = frozenset(rows.OrgId)
        self.global_rate = labels.value_counts(normalize=True).reindex(list(CLASSES), fill_value=0.0)

        category = _counts(rows.dominant_category, labels)
        self.category_size = category.sum(axis=1)
        self.category_rate = self._smooth(category, self.global_rate)

        self.dominant_counts = _counts(rows.dominant_detector, labels)
        self.dominant_orgs = rows.groupby("dominant_detector").OrgId.nunique()

        self.member_rate = {}
        for column in ("detector_ids", "mitre_techniques"):
            members = _explode(rows, column)
            self.member_rate[column] = self._smooth(_counts(members, labels.loc[members.index]), self.global_rate)

    def _smooth(self, counts, prior):
        total = counts.sum(axis=1)
        return counts.add(self.smoothing * prior, axis="columns").div(total + self.smoothing, axis="index")

    def _members(self, rows, column, prefix, features):
        members = _explode(rows, column)
        table = self.member_rate[column]
        known = members.isin(table.index)
        rates = table.reindex(members.to_numpy())
        rates.index = members.index
        rates = rates.fillna(self.global_rate)
        grouped = rates.groupby(level=0)
        for stat, values in (("mean", grouped.mean()), ("max", grouped.max())):
            values = values.reindex(rows.index)
            for c in CLASSES:
                features[f"{prefix}_{stat}_{SHORT[c]}"] = values[c].fillna(self.global_rate[c]).to_numpy()
        return known.groupby(level=0).mean().reindex(rows.index)

    def transform(self, rows):
        """Features for incidents whose grades are not read."""
        features = pd.DataFrame(index=rows.index)
        for name in COUNT_FEATURES[:-1]:
            features[name] = rows[name].to_numpy()
        features["mitre_count"] = rows.mitre_techniques.map(lambda v: 0 if v is None else len(v)).to_numpy()

        category = self.category_rate.reindex(rows.dominant_category.to_numpy())
        category = category.fillna(self.global_rate)
        category.index = rows.index
        counts = self.dominant_counts.reindex(rows.dominant_detector.to_numpy()).fillna(0.0)
        counts.index = rows.index
        total = counts.sum(axis=1)
        dominant = counts.add(self.smoothing * category).div(total + self.smoothing, axis="index")
        for c in CLASSES:
            features[f"dominant_rate_{SHORT[c]}"] = dominant[c].to_numpy()
        features["dominant_log_incidents"] = np.log1p(total.to_numpy())
        orgs = self.dominant_orgs.reindex(rows.dominant_detector.to_numpy()).fillna(0.0)
        features["dominant_log_orgs"] = np.log1p(orgs.to_numpy())
        features["dominant_seen"] = (total.to_numpy() > 0).astype(float)
        for c in CLASSES:
            features[f"category_rate_{SHORT[c]}"] = category[c].to_numpy()
        size = self.category_size.reindex(rows.dominant_category.to_numpy()).fillna(0.0)
        features["category_log_incidents"] = np.log1p(size.to_numpy())

        unseen = 1.0 - self._members(rows, "detector_ids", "detectors", features)
        features["detectors_unseen_share"] = unseen.fillna(0.0).to_numpy()
        self._members(rows, "mitre_techniques", "mitre", features)
        features["dominant_category"] = rows.dominant_category.to_numpy()
        return features[FEATURES]


def inner_groups(fit, n_groups=INNER_FOLDS):
    """Assign every training organisation to one inner group (deterministic GroupKFold)."""
    groups = np.empty(len(fit), dtype=int)
    for group, (_, held) in enumerate(GroupKFold(n_splits=n_groups).split(fit, groups=fit.OrgId)):
        groups[held] = group
    return pd.Series(groups, index=fit.index)


def fold_features(fit, valid, n_groups=INNER_FOLDS):
    """Return (training features, validation features) for one outer fold."""
    if set(fit.OrgId) & set(valid.OrgId):
        raise ValueError("Training and validation organisations overlap.")
    groups = inner_groups(fit, n_groups)
    parts = []
    for group in range(n_groups):
        held = groups.eq(group).to_numpy()
        tables = RateTables(fit.loc[~held])
        if tables.fit_orgs & set(fit.loc[held].OrgId):
            raise ValueError("Inner rate tables saw the organisations they transform.")
        parts.append(tables.transform(fit.loc[held].drop(columns=LABEL)))
    train = pd.concat(parts).loc[fit.index]
    valid_features = RateTables(fit).transform(valid.drop(columns=LABEL))
    return train, valid_features


def detector_false_alarm_rates(fit, fit_pairs, valid_pairs, n_groups=INNER_FOLDS):
    """Smoothed false-positive rate of each pair's detector, for the regression part.

    Validation pairs use tables from the whole training fold. Training pairs use
    tables fitted without their own organisation's inner group.
    """
    if set(fit.OrgId) & set(valid_pairs.OrgId) or set(fit_pairs.OrgId) - set(fit.OrgId):
        raise ValueError("Pair cohorts must follow the outer fold.")
    groups = inner_groups(fit, n_groups)
    org_group = pd.Series(groups.to_numpy(), index=fit.OrgId.to_numpy()).groupby(level=0).first()

    def lookup(tables, detectors):
        table = tables.member_rate["detector_ids"]["FalsePositive"]
        return detectors.astype(str).map(table).fillna(tables.global_rate["FalsePositive"]).to_numpy()

    fit_rates = np.full(len(fit_pairs), np.nan)
    pair_group = fit_pairs.OrgId.map(org_group).to_numpy()
    for group in range(n_groups):
        tables = RateTables(fit.loc[groups.ne(group).to_numpy()])
        mask = pair_group == group
        fit_rates[mask] = lookup(tables, fit_pairs.DetectorId.loc[mask])
    valid_rates = lookup(RateTables(fit), valid_pairs.DetectorId)
    return fit_rates, valid_rates
