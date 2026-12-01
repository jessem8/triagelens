"""Loadable scoring policy for a complete queue of released incident snapshots."""

from dataclasses import dataclass

import pandas as pd

from scripts.ranking_metrics import KEYS, order_queue, queue_ties
from scripts.recommender import score_rarity


@dataclass
class FrozenRanker:
    warm: str
    no_history: str
    model: object

    def rank(self, candidates, query_history=None):
        """Return keys, method, priority score and position within each organisation."""
        if candidates.empty or candidates[KEYS].isna().any().any() or candidates.duplicated(KEYS).any():
            raise ValueError("Supply a nonempty queue of unique organisation and incident keys.")
        if {"IncidentGrade", "QueueRank"}.intersection(candidates.columns):
            raise ValueError("Remove evaluation labels from the queue before scoring.")
        if query_history is None:
            warm_orgs = []
        else:
            if len(query_history[KEYS].merge(candidates[KEYS], on=KEYS)):
                raise ValueError("A queue candidate appears in the supplied query history.")
            warm_orgs = query_history.OrgId.unique()
        ordered = []
        for has_history, group in candidates.groupby(candidates.OrgId.isin(warm_orgs)):
            method = self.warm if has_history else self.no_history
            if isinstance(self.model, pd.Series):
                score = score_rarity(group, self.model)
            elif {self.warm, self.no_history} <= {"content", "rarity"}:
                score = self.model.score(group)[method]
            elif method in {"content", "rarity"}:
                score = self.model.content.score(group)[method]
            else:
                history = query_history[query_history.OrgId.isin(group.OrgId.unique())]
                score = self.model.score(group, history)[method]
            result = group[KEYS].copy()
            result["method"] = method
            result["score"] = score
            result["tie"] = queue_ties(group)
            ordered.append(result)
        result = order_queue(pd.concat(ordered), "score")
        result["position"] = result.groupby("OrgId").cumcount() + 1
        return result.drop(columns="tie").reset_index(drop=True)
