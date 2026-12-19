"""Check that queue positions stay attached to incident identity."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.engine import load_queue, load_ranker, rank_organisation


def main():
    ranker = load_ranker()
    queue = load_queue()
    org = int(queue.OrgId.iloc[0])
    ranked = rank_organisation(ranker, queue, org)
    if ranked.IncidentId.duplicated().any():
        raise SystemExit("Duplicate incident ids in one organisation queue.")
    if ranked.content_position.min() != 1 or ranked.content_position.max() != len(ranked):
        raise SystemExit("Content positions are not a complete ranking.")
    filtered = ranked.loc[ranked.dominant_category.eq(ranked.dominant_category.iloc[0])]
    before = ranked.set_index("IncidentId").content_position
    after = filtered.set_index("IncidentId").content_position
    if not before.loc[after.index].equals(after):
        raise SystemExit("A display filter changed ranking positions.")
    print(f"organisation {org}: {len(ranked)} incidents, positions stable under a category filter")


if __name__ == "__main__":
    main()
