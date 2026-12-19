# Contrat d'entrée et de sortie

## Entrées du classement

La file contient `OrgId`, `IncidentId`, `detector_ids`, `alert_count` et `entity_type_count`. `IncidentGrade` et `QueueRank` sont refusés avant le scoring.

## Sorties du classement

Pour chaque incident : méthode, score de priorité, position TriageLens, position de rareté, percentile de rareté et percentile de largeur.

## Entrées de la notation

`evidence_count`, `alert_count`, `detector_count`, `entity_type_count`, `impacted_evidence_count`, `duration_seconds`, `dominant_detector`, `dominant_category`.

## Sorties de la notation

Grade prédit et marges de décision. Ces marges ne sont pas des probabilités.

## Comparaison rétrospective

Les rangs experts et les grades observés sont joints après le classement, et seulement si l'analyste active la comparaison.
