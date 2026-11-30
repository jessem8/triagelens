"""Compare complete incident queues at the same review budgets."""

import hashlib

import numpy as np
import pandas as pd

KEYS = ["OrgId", "IncidentId"]
BUDGETS = (5, 10, 20)
SEED = 42


def queue_ties(keys):
    return [
        hashlib.md5(f"{SEED}:{org}:{incident}".encode(), usedforsecurity=False).hexdigest()
        for org, incident in keys[KEYS].itertuples(index=False, name=None)
    ]


def order_queue(frame, column):
    return frame.sort_values(
        ["OrgId", column, "tie", "IncidentId"], ascending=[True, False, True, True]
    )


def evaluate_queues(scores, labels, methods):
    """Return one observation per queue and method, and the private first 20 keys."""
    if scores.empty or not methods or not np.isfinite(scores[methods].to_numpy()).all():
        raise ValueError("Every eligible candidate needs a finite score for each method.")
    rows = scores.merge(labels[KEYS + ["QueueRank", "IncidentGrade"]], on=KEYS,
                        how="outer", validate="one_to_one", indicator=True)
    if not rows["_merge"].eq("both").all():
        raise ValueError("Score and evaluation keys differ.")
    if not rows.IncidentGrade.isin(["TruePositive", "BenignPositive", "FalsePositive"]).all():
        raise ValueError("Expected a known analyst grade on every eligible candidate.")
    judged = rows.loc[rows.QueueRank.notna(), ["OrgId", "QueueRank"]]
    if (judged.duplicated().any() or not judged.QueueRank.isin(range(1, 21)).all()
            or not judged.groupby("OrgId").size().reindex(rows.OrgId.unique()).eq(20).all()):
        raise ValueError("Each queue must contain the complete published expert ranks 1-20.")
    rows["top_ten"] = rows.QueueRank.le(10).fillna(False)
    rows["published"] = rows.QueueRank.notna()
    rows["attack"] = rows.IncidentGrade.eq("TruePositive")
    groups = rows.groupby("OrgId", sort=True)
    sizes = groups.size().rename("candidates")
    profiles = groups.has_profile.any() if "has_profile" in rows else False
    results, slots = [], []
    for method in methods:
        ordered = order_queue(rows, method).groupby("OrgId", sort=False).head(max(BUDGETS)).copy()
        ordered["position"] = ordered.groupby("OrgId", sort=False).cumcount() + 1
        slot = ordered[KEYS + ["position"]].assign(method=method)
        slots.append(slot)
        queue = sizes.to_frame().assign(method=method, usable_profile=profiles)
        queue["native_candidates"] = (groups[f"{method}_supported"].sum()
                                      if f"{method}_supported" in rows else sizes)
        for k in BUDGETS:
            first = ordered.loc[ordered.position <= k].groupby("OrgId")
            hits = first.published.sum()
            queue[f"precision_at_{k}"] = hits / k
            queue[f"recall_at_{k}"] = hits / 20
            if k == 10:
                queue["expert_agreement"] = first.top_ten.sum() / k
                queue["attacks_per_ten"] = first.attack.sum()
                queue["slots"] = first.size()
        results.append(queue.reset_index())
    return pd.concat(results, ignore_index=True), pd.concat(slots, ignore_index=True)


def summarize(measures):
    rows = []
    for (setting, method), group in measures.groupby(["setting", "method"], sort=False):
        candidates = int(group.candidates.sum())
        summary = {field: float(group[field].mean()) for field in group
                   if field.startswith(("precision_at_", "recall_at_"))}
        rows.append(dict(setting=setting, method=method, queues=len(group), candidates=candidates,
                         expert_agreement=float(group.expert_agreement.mean()),
                         attacks_per_ten=float(group.attacks_per_ten.mean()),
                         attacks_found=int(group.attacks_per_ten.sum()),
                         queues_with_usable_profile=int(group.usable_profile.sum()),
                         native_coverage=float(group.native_candidates.sum() / candidates),
                         candidate_coverage=float(group.slots.sum() / candidates),
                         queue_coverage=float(group.slots.eq(10).mean()), **summary))
    return rows


def paired_comparisons(measures):
    """Paired percentile intervals conditional on the fitted fold models."""
    comparisons = []
    for setting, cohort in measures.groupby("setting", sort=False):
        for outcome in ["expert_agreement", "attacks_per_ten"]:
            pivot = cohort.pivot(index="OrgId", columns="method", values=outcome)
            if pivot.isna().any().any():
                raise ValueError("All methods must contribute to every paired queue.")
            draws = np.random.default_rng(SEED).integers(len(pivot), size=(2000, len(pivot)))
            for reference in ["rarity", "attack_svm", "dbscan"]:
                for method in pivot.columns.drop(reference):
                    change = (pivot[method] - pivot[reference]).to_numpy()
                    low, high = np.quantile(change[draws].mean(axis=1), [0.025, 0.975])
                    comparisons.append(dict(setting=setting, method=method, reference=reference,
                                            outcome=outcome, delta=float(change.mean()),
                                            low=float(low), high=float(high)))
    return comparisons
