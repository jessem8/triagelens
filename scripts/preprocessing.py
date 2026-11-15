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


def make_preprocessor(*, max_detector_categories=64):
    """Return a fresh transformer to put inside each model pipeline."""
    numeric = Pipeline([
        ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
        ("log", FunctionTransformer(np.log1p, feature_names_out="one-to-one")),
        ("scale", StandardScaler()),
    ])
    transformers = [("numeric", numeric, NUMERIC_FEATURES)]
    if max_detector_categories is not None:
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
