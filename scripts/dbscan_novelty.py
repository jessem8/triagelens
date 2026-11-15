import numpy as np
from sklearn.neighbors import NearestNeighbors
from sklearn.utils.validation import check_array, check_is_fitted


def dbscan_novelty(dbscan, transformed):
    """Flag points with no training core neighbour within eps in PCA space."""
    check_is_fitted(dbscan, ("components_", "n_features_in_"))
    if dbscan.metric != "euclidean":
        raise ValueError("The novelty rule expects DBSCAN with Euclidean distance.")
    points = check_array(transformed, ensure_min_samples=0)
    if points.shape[1] != dbscan.n_features_in_:
        raise ValueError("Use the same fitted preprocessing and PCA as the training core points.")
    if len(dbscan.components_) == 0 or len(points) == 0:
        return np.ones(len(points), dtype=bool)
    neighbours = NearestNeighbors(n_neighbors=1, metric="euclidean").fit(dbscan.components_)
    distance, _ = neighbours.kneighbors(points)
    return distance[:, 0] > dbscan.eps
