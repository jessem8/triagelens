"""How much does linear regression add to the detector rate on development pairs?"""

import duckdb
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from scripts.evaluation_data import RIDGE_PREDICTORS, pair_evidence
from scripts.part4b_experiment import MIN_PAIR_INCIDENTS, REPORT_DIR
from scripts.part4b_features import SMOOTHING, inner_groups
from scripts.train_supervised import (
    DEVELOPMENT, FOLDS, file_sha256, read_json, ridge_metrics, write_json,
)


def rates(history, pairs, target):
    """Use all training memberships, including pairs below the evaluation cutoff."""
    prior = history.IncidentGrade.eq("FalsePositive").mean()
    counts = pairs.groupby("DetectorId")[["incident_count", "false_positive_count"]].sum()
    rate = (counts.false_positive_count + SMOOTHING * prior) / (counts.incident_count + SMOOTHING)
    return target.DetectorId.map(rate).fillna(prior)


def score_fold(incidents, pairs, fold):
    fit = incidents.loc[incidents.validation_fold != fold]
    history = pairs.loc[pairs.OrgId.isin(fit.OrgId)]
    training = history.loc[history.incident_count >= MIN_PAIR_INCIDENTS]
    valid = pairs.loc[(~pairs.OrgId.isin(fit.OrgId)) & (pairs.incident_count >= MIN_PAIR_INCIDENTS)]

    # The linear model sees the same out-of-group rate feature as in Part 4b.
    group = inner_groups(fit).groupby(fit.OrgId).first()
    train_groups = training.OrgId.map(group)
    feature = pd.Series(index=training.index, dtype=float)
    for g in sorted(group.unique()):
        members = group.index[group != g]
        held = training.loc[train_groups == g]
        feature.loc[held.index] = rates(
            fit.loc[fit.OrgId.isin(members)], history.loc[history.OrgId.isin(members)], held
        )
    if feature.isna().any():
        raise ValueError("Missing cross-fitted detector rate.")

    model = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                          StandardScaler(), LinearRegression())
    model.fit(training[RIDGE_PREDICTORS].assign(rate=feature), training.false_alarm_rate)
    baseline = rates(fit, history, valid)
    prediction = model.predict(valid[RIDGE_PREDICTORS].assign(rate=baseline))
    return valid[["OrgId", "DetectorId", "false_alarm_rate"]].assign(
        fold=fold, seen=valid.DetectorId.isin(history.DetectorId),
        rate=baseline, linear=prediction,
    )


def summary(rows):
    return {"pairs": len(rows), **{
        name: ridge_metrics(rows.false_alarm_rate, rows[name]) for name in ("rate", "linear")
    }}


def main():
    reference = read_json(REPORT_DIR / "metrics.json")
    if file_sha256(DEVELOPMENT) != reference["provenance"]["data_sha256"]:
        raise ValueError("Use the same development export as the Part 4b comparison.")
    with duckdb.connect(config={"threads": 1}) as db:
        data = db.read_parquet(str(DEVELOPMENT))
        incidents = data.order("OrgId, IncidentId").project("OrgId, IncidentGrade, validation_fold").df()
        pairs = pair_evidence(data).order("OrgId, DetectorId").df()
    if incidents.groupby("OrgId").validation_fold.nunique().max() != 1:
        raise ValueError("An organisation spans validation folds.")

    scores = pd.concat([score_fold(incidents, pairs, f) for f in FOLDS], ignore_index=True)
    if scores.duplicated(["OrgId", "DetectorId"]).any():
        raise ValueError("Each validation pair must appear once.")
    folds = []
    for ref in reference["regression"]["folds"]:
        rows = scores.loc[scores.fold == ref["fold"]]
        result = summary(rows)
        if len(rows) != ref["validation_pairs"] or any(
            not np.isclose(value, ref["linear_detector_rate"][key], rtol=0, atol=1e-9)
            for key, value in result["linear"].items()
        ):
            raise ValueError(f"Linear regression drift in fold {ref['fold']}.")
        folds.append({"fold": ref["fold"], **result,
                      "seen": summary(rows.loc[rows.seen]), "unseen": summary(rows.loc[~rows.seen])})
    # Break down the exception by detector familiarity.
    fold3 = scores.loc[scores.fold == 3]
    loss = (fold3.linear - fold3.false_alarm_rate)**2 - (fold3.rate - fold3.false_alarm_rate)**2
    write_json(REPORT_DIR / "rate_baseline.json", {
        "development_sha256": reference["provenance"]["data_sha256"],
        "minimum_incidents": MIN_PAIR_INCIDENTS, "smoothing": SMOOTHING,
        "pooled": summary(scores), "folds": folds,
        "fold_3_unseen_share_of_excess_squared_error": float(loss.loc[~fold3.seen].sum() / loss.sum()),
    })


if __name__ == "__main__":
    main()
