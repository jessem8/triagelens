# Reproductibilité

L'environnement épinglé est Python 3.13, scikit-learn 1.9.1, pandas 3.1.1, joblib 1.6.0 et DuckDB 2.0.0.

Le ranker gelé se charge avec le code du dépôt correspondant à son manifeste. Les pipelines de notation reconstruits se réentraînent avec `scripts/supervised_evaluation.py`, sur l'export de développement uniquement.

Les agrégats d'évaluation viennent des rapports versionnés. Ils ne sont pas recalculés dans l'application.
