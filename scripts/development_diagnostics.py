"""Quick checks on development organisations before the real models are trained.

A plain logistic regression (the "probe") is fitted on training folds only. It is
not the final model. It shows whether the prepared features carry signal, how
much results change between organisations, and whether an auto-close threshold
can meet the 1% rule. The final holdout is never used here.
"""

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.pipeline import Pipeline

from scripts.prepare_guide import GRADES, SEED
from scripts.preprocessing import FEATURE_COLUMNS, make_preprocessor

DETECTOR_WIDTHS = (None, 64, 128)
RISK_THRESHOLDS = (
    0.001, 0.002, 0.005, 0.01, 0.02, 0.03, 0.05, 0.075, 0.10, 0.15,
    0.20, 0.30, 0.50, 0.75, 1.0,
)
BOOTSTRAP_DRAWS = 2000
RISK_LIMIT = 0.01
MIN_CLOSED = 300
MIN_CLOSING_ORGS = 30
MIN_ERROR_ORGS = 5


def fit_probe(fit, detector_width):
    """Fit preprocessing and logistic regression together on the given training rows."""
    probe = Pipeline([
        ("prepare", make_preprocessor(max_detector_categories=detector_width)),
        ("classify", LogisticRegression(C=1.0, solver="lbfgs", max_iter=400, tol=1e-4)),
    ])
    return probe.fit(fit[FEATURE_COLUMNS], fit["IncidentGrade"])


def score_probe(probe, cohort):
    """Return the predicted grade and the true-positive probability of each incident."""
    probabilities = probe.predict_proba(cohort[FEATURE_COLUMNS])
    grades = probe.classes_[probabilities.argmax(axis=1)]
    true_positive = probabilities[:, list(probe.classes_).index("TruePositive")]
    return grades, true_positive


def detector_support(probe, valid):
    """Count validation incidents whose detector is in the rare bucket, and those never seen in training."""
    detector = probe["prepare"].named_transformers_["detector"]
    known = valid["dominant_detector"].isin(detector.categories_[0])
    infrequent = detector.infrequent_categories_[0]
    pooled = valid["dominant_detector"].isin(infrequent) | ~known if infrequent is not None else np.zeros(len(valid), bool)
    return int(pooled.sum()), int((~known).sum())


def detector_ablation(development):
    """Score the probe on each fold with no detector feature, 64 buckets and 128 buckets.

    Each fold is fitted on the other four folds, so no organisation is scored by a model that saw it.
    """
    rows = []
    out_of_fold = []
    for fold in sorted(development.validation_fold.unique()):
        fit = development.loc[development.validation_fold != fold]
        valid = development.loc[development.validation_fold == fold]
        for width in DETECTOR_WIDTHS:
            probe = fit_probe(fit, width)
            grades, p_true = score_probe(probe, valid)
            pooled, unseen = detector_support(probe, valid) if width is not None else (None, None)
            rows.append({
                "fold": fold,
                "detector": str(width) if width is not None else "none",
                "fit_orgs": fit.OrgId.nunique(),
                "fit_incidents": len(fit),
                "validation_orgs": valid.OrgId.nunique(),
                "validation_incidents": len(valid),
                "macro_f1": f1_score(valid.IncidentGrade, grades, labels=GRADES, average="macro"),
                "pooled_detector_incidents": pooled,
                "unseen_detector_incidents": unseen,
            })
            if width == 64:
                out_of_fold.append(valid[["OrgId", "IncidentGrade"]].assign(grade=grades, p_true=p_true))
    return pd.DataFrame(rows), pd.concat(out_of_fold, ignore_index=True)


def macro_f1_from_confusion(confusion):
    """Macro-F1 from a 3x3 confusion matrix (rows are true grades, columns are predictions)."""
    tp = np.diagonal(confusion, axis1=-2, axis2=-1)
    support = confusion.sum(axis=-1) + confusion.sum(axis=-2)
    return np.mean(np.divide(2 * tp, support, where=support > 0, out=np.zeros_like(tp, dtype=float)), axis=-1)


def organisation_reliability(oof):
    """Score each organisation, then resample whole organisations to get 95% intervals."""
    group, orgs = pd.factorize(oof.OrgId, sort=True)
    actual = pd.Categorical(oof.IncidentGrade, categories=GRADES).codes
    predicted = pd.Categorical(oof.grade, categories=GRADES).codes
    confusion = np.bincount(
        9 * group + 3 * actual + predicted, minlength=9 * len(orgs)
    ).reshape(len(orgs), 3, 3)
    support = confusion.sum(axis=(1, 2))
    squared_error = (oof.p_true - oof.IncidentGrade.eq("TruePositive")) ** 2
    brier = np.bincount(group, weights=squared_error) / support
    rng = np.random.default_rng(SEED)
    brier_samples = np.empty(BOOTSTRAP_DRAWS)
    f1_samples = np.empty(BOOTSTRAP_DRAWS)
    for start in range(0, BOOTSTRAP_DRAWS, 32):
        end = min(start + 32, BOOTSTRAP_DRAWS)
        draw = rng.integers(len(orgs), size=(end - start, len(orgs)))
        brier_samples[start:end] = brier[draw].mean(axis=1)
        f1_samples[start:end] = macro_f1_from_confusion(confusion[draw].sum(axis=1))
    report = pd.DataFrame(
        [
            ("Mean organisation Brier loss", brier.mean(), *np.quantile(brier_samples, [0.025, 0.975])),
            ("Pooled incident macro-F1", macro_f1_from_confusion(confusion.sum(axis=0)),
             *np.quantile(f1_samples, [0.025, 0.975])),
        ],
        columns=["Metric", "Estimate", "95% lower", "95% upper"],
    )
    return pd.DataFrame({"incidents": support, "brier": brier}), report


def risk_curve(cohort, p_true):
    """Estimate incident risk after resampling whole organisations within a cohort."""
    group, orgs = pd.factorize(cohort.OrgId, sort=True)
    actual_true = cohort.IncidentGrade.eq("TruePositive").to_numpy()
    rng = np.random.default_rng(SEED)
    draws = rng.integers(len(orgs), size=(BOOTSTRAP_DRAWS, len(orgs)))
    rows = []
    for threshold in RISK_THRESHOLDS:
        closes = p_true <= threshold
        closed_by_org = np.bincount(group[closes], minlength=len(orgs))
        errors_by_org = np.bincount(group[closes & actual_true], minlength=len(orgs))
        closed = int(closed_by_org.sum())
        errors = int(errors_by_org.sum())
        closing_orgs = int(np.count_nonzero(closed_by_org))
        error_orgs = int(np.count_nonzero(errors_by_org))
        upper = np.nan
        if closed >= MIN_CLOSED and closing_orgs >= MIN_CLOSING_ORGS and error_orgs >= MIN_ERROR_ORGS:
            denominators = closed_by_org[draws].sum(axis=1)
            risk_samples = errors_by_org[draws].sum(axis=1) / denominators
            upper = np.quantile(risk_samples, 0.95)
        rows.append({
            "threshold": threshold,
            "sent_to_analyst": 1 - closed / len(cohort),
            "closed": closed,
            "true_positives_closed": errors,
            "closing_orgs": closing_orgs,
            "error_orgs": error_orgs,
            "risk": errors / closed if closed else np.nan,
            "upper": upper,
        })
    return pd.DataFrame(rows)
