"""The feature list and the preprocessing step shared by every model.

make_preprocessor() returns an UNFITTED transformer. Put it inside the model
pipeline, so that medians, scaling and category lists are learned from the
training fold only and never from validation or test organisations.
"""

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

NUMERIC_FEATURES = [
    "evidence_count",
    "alert_count",
    "detector_count",
    "entity_type_count",
    "impacted_evidence_count",
    "duration_seconds",
]
CATEGORICAL_FEATURES = ["dominant_detector", "dominant_category"]
FEATURE_COLUMNS = NUMERIC_FEATURES + CATEGORICAL_FEATURES


def feature_columns(*, include_impacted=True, max_detector_categories=64):
    """Return the columns consumed by the matching preprocessing configuration."""
    numeric = [name for name in NUMERIC_FEATURES if include_impacted or name != "impacted_evidence_count"]
    categorical = CATEGORICAL_FEATURES if max_detector_categories is not None else ["dominant_category"]
    return numeric + categorical


def make_preprocessor(*, max_detector_categories=64, include_impacted=True):
    """Return a fresh transformer to put inside each model pipeline."""
    # Numbers: fill gaps with the training median, log1p to tame the long tail, then standardise.
    numeric = Pipeline([
        ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
        ("log", FunctionTransformer(np.log1p, feature_names_out="one-to-one")),
        ("scale", StandardScaler()),
    ])
    selected = feature_columns(
        include_impacted=include_impacted, max_detector_categories=max_detector_categories
    )
    transformers = [("numeric", numeric, [name for name in selected if name in NUMERIC_FEATURES])]
    if max_detector_categories is not None:
        # Detectors: one-hot the most frequent training detectors. Rare ones share one
        # bucket, and a detector never seen in training also falls into that bucket.
        detector = OneHotEncoder(
            handle_unknown="infrequent_if_exist", max_categories=max_detector_categories
        )
        transformers.append(("detector", detector, ["dominant_detector"]))
    transformers.append(("category", OneHotEncoder(handle_unknown="ignore"), ["dominant_category"]))
    return ColumnTransformer(
        transformers,
        remainder="drop",
        sparse_threshold=1.0,
    )


def undersample(training_rows, target="IncidentGrade", seed=42):
    """Cut every grade down to the size of the rarest grade.

    Use it on training rows only. Validation and test rows keep their real grade mix.
    The other option for imbalance is class_weight="balanced" on the model.
    """
    smallest = training_rows[target].value_counts().min()
    return training_rows.groupby(target, group_keys=False).sample(n=smallest, random_state=seed)
