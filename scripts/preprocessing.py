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


def make_preprocessor():
    """Return a fresh transformer to put inside each model pipeline."""
    numeric = Pipeline([
        ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
        ("log", FunctionTransformer(np.log1p, feature_names_out="one-to-one")),
        ("scale", StandardScaler()),
    ])
    detector = OneHotEncoder(handle_unknown="infrequent_if_exist", max_categories=64)
    category = OneHotEncoder(handle_unknown="ignore")
    return ColumnTransformer(
        [
            ("numeric", numeric, NUMERIC_FEATURES),
            ("detector", detector, ["dominant_detector"]),
            ("category", category, ["dominant_category"]),
        ],
        remainder="drop",
        sparse_threshold=1.0,
    )
