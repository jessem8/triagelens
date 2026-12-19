# Inputs and outputs

The key is (OrgId, IncidentId). Ranking reads the full eligible queue, detector IDs, alert count and entity-type count. It returns content and rarity scores, positions and component percentiles.

Grading uses evidence, alert, detector, entity-type and impacted evidence counts, duration, dominant category and dominant detector. The forest also reads missing timestamp count, detector IDs and ATT&CK techniques. Only the verified demo export receives the known zero timestamp count. The forest supplies three class estimates and one grade. The original SVMs supply decision margins and separate grade and attack predictions.

IncidentGrade and QueueRank are excluded from model input. Replay joins historical evidence by organisation and incident after scoring.
