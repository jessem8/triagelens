"""Incident content and collaborative queue scores for Part 6."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from sklearn.decomposition import TruncatedSVD
from sklearn.preprocessing import normalize

KEYS = ["OrgId", "IncidentId"]
BREADTH_COLUMNS = ["alert_count", "entity_type_count"]
COLLABORATIVE = ("user_cf", "item_cf", "svd_cf")
MIN_PAIR_INCIDENTS = 5
PRIOR_INCIDENTS = 5
USER_NEIGHBOURS = 20
SVD_COMPONENTS = 16
SVD_RIDGE = 1.0
CONTENT_RARITY_WEIGHT = 0.75
HYBRID_CONTENT_WEIGHT = 0.75
SCORE_DECIMALS = 10
SEED = 42


def _incident_keys(incidents):
    keys = pd.MultiIndex.from_frame(incidents[KEYS])
    if keys.has_duplicates or incidents[KEYS].isna().any().any():
        raise ValueError("Incidents need unique, non-null organisation and incident keys.")
    return keys


def _memberships(incidents):
    # Positional index keeps scores aligned even if the caller has duplicate index labels.
    detectors = incidents["detector_ids"].reset_index(drop=True).explode().dropna().astype("int64")
    positions = detectors.index.to_numpy()
    return pd.DataFrame({
        "OrgId": incidents["OrgId"].to_numpy()[positions],
        "detector": detectors.to_numpy(),
    }, index=positions)


def _rarity(memberships, size, detector_counts):
    frequencies = memberships["detector"].map(detector_counts).fillna(0)
    return -frequencies.groupby(level=0).min().reindex(range(size), fill_value=0).to_numpy()


def score_rarity(candidates, detector_counts):
    """Higher priority for an incident with a detector that was less frequent in fit history."""
    scores = _rarity(_memberships(candidates), len(candidates), detector_counts)
    return pd.Series(scores, index=candidates.index, name="rarity")


def _midrank(values, reference):
    left = reference.searchsorted(values, side="left")
    right = reference.searchsorted(values, side="right")
    return (left + right) / (2 * len(reference))


@dataclass
class ContentRanker:
    detector_counts: pd.Series
    rarity_reference: np.ndarray
    breadth_reference: dict[str, np.ndarray]

    @classmethod
    def fit(cls, history):
        """Learn detector counts and empirical distributions from eligible fit history."""
        return cls._fit(history, _memberships(history))

    @classmethod
    def _fit(cls, history, memberships):
        if history.empty:
            raise ValueError("Content ranking needs eligible fit history.")
        detector_counts = memberships["detector"].value_counts().sort_index()
        rarity = _rarity(memberships, len(history), detector_counts)
        breadth = {column: np.sort(history[column].to_numpy()) for column in BREADTH_COLUMNS}
        return cls(detector_counts, np.sort(rarity), breadth)

    def score(self, candidates):
        """Return rarity and content scores in candidate order."""
        return self._score(candidates, _memberships(candidates))

    def _score(self, candidates, memberships):
        rarity = _rarity(memberships, len(candidates), self.detector_counts)
        rarity_rank = _midrank(rarity, self.rarity_reference)
        breadth = np.mean([
            _midrank(candidates[column].to_numpy(), self.breadth_reference[column])
            for column in BREADTH_COLUMNS
        ], axis=0)
        content = CONTENT_RARITY_WEIGHT * rarity_rank + (1 - CONTENT_RARITY_WEIGHT) * breadth
        return pd.DataFrame({
            "rarity": rarity,
            "content": content.round(SCORE_DECIMALS),
        }, index=candidates.index)


def _pair_counts(history, memberships):
    false_alarms = history["IncidentGrade"].eq("FalsePositive").to_numpy()
    return memberships.assign(false_alarms=false_alarms[memberships.index]).groupby(
        ["OrgId", "detector"]
    ).agg(incidents=("false_alarms", "size"), false_alarms=("false_alarms", "sum"))


def _supported_pairs(pair_counts, detector_prior):
    pairs = pair_counts.loc[pair_counts["incidents"].ge(MIN_PAIR_INCIDENTS)].reset_index()
    rate = pairs["false_alarms"] / pairs["incidents"]
    pairs["offset"] = rate - pairs["detector"].map(detector_prior)
    return pairs


@dataclass
class Recommender:
    content: ContentRanker
    fit_organisations: frozenset
    detector_prior: pd.Series
    global_prior: float
    detectors: pd.Index
    offsets: csr_matrix
    observed: csr_matrix
    user_vectors: csr_matrix
    item_vectors: csr_matrix
    svd_components: np.ndarray | None

    @classmethod
    def fit(cls, history):
        """Fit global, content and collaborative models on the same eligible incidents."""
        keys = _incident_keys(history)
        memberships = _memberships(history)
        content = ContentRanker._fit(history, memberships)
        pairs = _pair_counts(history, memberships)
        global_prior = float(history["IncidentGrade"].eq("FalsePositive").mean())
        detector_counts = pairs.groupby(level="detector").sum()
        detector_prior = (
            (detector_counts["false_alarms"] + PRIOR_INCIDENTS * global_prior)
            / (detector_counts["incidents"] + PRIOR_INCIDENTS)
        )

        pairs = _supported_pairs(pairs, detector_prior)
        organisations = pd.Index(pairs["OrgId"].unique()).sort_values()
        detectors = pd.Index(pairs["detector"].unique()).sort_values()
        row = organisations.get_indexer(pairs["OrgId"])
        col = detectors.get_indexer(pairs["detector"])
        shape = (len(organisations), len(detectors))
        offsets = csr_matrix((pairs["offset"], (row, col)), shape=shape)
        # A measured zero rate is an observation. Unknown pairs have no mask entry.
        observed = csr_matrix((np.ones(len(pairs)), (row, col)), shape=shape)
        user_vectors = normalize(offsets) if len(pairs) else offsets
        item_vectors = normalize(offsets.T.tocsr()) if len(pairs) else offsets.T.tocsr()
        dimensions = min(SVD_COMPONENTS, *shape)
        components = None
        if dimensions >= 2:
            svd = TruncatedSVD(n_components=dimensions, random_state=SEED)
            svd.fit(offsets)
            components = svd.components_
        return cls(
            content, frozenset(keys.get_level_values("OrgId")), detector_prior, global_prior,
            detectors, offsets, observed, user_vectors, item_vectors, components,
        )

    def _user_offsets(self, indices, offsets):
        profile = csr_matrix(
            (offsets, (np.zeros(len(indices), dtype=int), indices)), shape=(1, len(self.detectors))
        )
        similarities = (self.user_vectors @ normalize(profile).T).toarray().ravel()
        neighbours = (-similarities).argsort(kind="stable")[:USER_NEIGHBOURS]
        neighbours = neighbours[similarities[neighbours] > 0]
        weights = similarities[neighbours]
        return (
            self.offsets[neighbours].T @ weights,
            self.observed[neighbours].T @ weights,
        )

    def _item_offsets(self, indices, offsets):
        similarities = (self.item_vectors @ self.item_vectors[indices].T).tocoo()
        keep = (similarities.row != indices[similarities.col]) & (similarities.data > 0)
        positive = csr_matrix(
            (similarities.data[keep], (similarities.row[keep], similarities.col[keep])),
            shape=similarities.shape,
        )
        return positive @ offsets, np.asarray(positive.sum(axis=1)).ravel()

    def _svd_offsets(self, indices, offsets):
        size = len(self.detectors)
        if self.svd_components is None:
            return np.zeros(size), np.zeros(size)
        observed_factors = self.svd_components[:, indices].T
        penalty = SVD_RIDGE * np.eye(observed_factors.shape[1])
        # Fit only the new organisation's coordinates, on its observed detectors.
        coordinates = np.linalg.solve(
            observed_factors.T @ observed_factors + penalty, observed_factors.T @ offsets
        )
        eligible = np.linalg.norm(self.svd_components, axis=0) > 0
        return coordinates @ self.svd_components, eligible.astype(float)

    def _detector_estimates(self, profile):
        indices = self.detectors.get_indexer(profile["detector"])
        known = indices >= 0
        if not known.any():
            return None
        indices = indices[known]
        offsets = profile.loc[known, "offset"].to_numpy()
        prior = self.detector_prior.reindex(self.detectors).to_numpy()
        estimates = {}
        for name, method in zip(
            COLLABORATIVE, (self._user_offsets, self._item_offsets, self._svd_offsets), strict=True
        ):
            numerator, denominator = method(indices, offsets)
            supported = denominator > 0
            adjustment = np.divide(numerator, denominator, out=np.zeros_like(prior), where=supported)
            rates = np.clip(prior + adjustment, 0, 1)
            estimates[name] = pd.Series(rates[supported], index=self.detectors[supported])
        return estimates

    def score(self, candidates, query_history=None):
        """Score full queues with optional eligible, graded history of the candidate organisations."""
        candidate_keys = _incident_keys(candidates)
        candidate_orgs = set(candidate_keys.get_level_values("OrgId"))
        if self.fit_organisations & candidate_orgs:
            raise ValueError("Candidate organisations must be outside the recommender fit.")
        memberships = _memberships(candidates)
        scores = self.content._score(candidates, memberships)
        content = scores["content"].to_numpy()
        personal = {name: content.copy() for name in COLLABORATIVE}
        support = {name: np.zeros(len(candidates), dtype=bool) for name in COLLABORATIVE}
        has_profile = np.zeros(len(candidates), dtype=bool)

        if query_history is not None and not query_history.empty:
            query_keys = _incident_keys(query_history)
            if len(query_keys.intersection(candidate_keys)):
                raise ValueError("Candidate incidents cannot enter the collaborative query profile.")
            if set(query_keys.get_level_values("OrgId")) - candidate_orgs:
                raise ValueError("Query history must belong to candidate organisations.")
            self._score_profiles(candidates, memberships, query_history, personal, support, has_profile)

        for name in COLLABORATIVE:
            scores[name] = personal[name].round(SCORE_DECIMALS)
            scores[f"{name}_supported"] = support[name]
        collaborative = np.mean(list(personal.values()), axis=0)
        hybrid = HYBRID_CONTENT_WEIGHT * content + (1 - HYBRID_CONTENT_WEIGHT) * collaborative
        scores["hybrid"] = np.where(has_profile, hybrid.round(SCORE_DECIMALS), content)
        scores["hybrid_supported"] = np.logical_or.reduce(list(support.values()))
        scores["has_profile"] = has_profile
        return scores

    def _score_profiles(self, candidates, memberships, query_history, personal, support, has_profile):
        pairs = _pair_counts(query_history, _memberships(query_history))
        profiles = _supported_pairs(pairs, self.detector_prior)
        queue_positions = candidates.groupby("OrgId", sort=False).indices
        queue_detectors = memberships.groupby("OrgId", sort=False)
        for org, profile in profiles.groupby("OrgId", sort=False):
            estimates = self._detector_estimates(profile)
            if estimates is None:
                continue
            positions = queue_positions[org]
            has_profile[positions] = True
            if org not in queue_detectors.groups:
                for scores in personal.values():
                    scores[positions] = 1 - self.global_prior
                continue
            detectors = queue_detectors.get_group(org)["detector"]
            prior = detectors.map(self.detector_prior).fillna(self.global_prior)
            for name, rates in estimates.items():
                estimated = detectors.map(rates)
                best_rate = estimated.fillna(prior).groupby(level=0).min()
                supported = estimated.notna().groupby(level=0).any()
                personal[name][positions] = 1 - best_rate.reindex(positions, fill_value=self.global_prior)
                support[name][positions] = supported.reindex(positions, fill_value=False)
