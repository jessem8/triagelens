# Déploiement

L'application est un prototype Streamlit. L'hébergement prévu est Streamlit Community Cloud, avec Python 3.13 (`runtime.txt`). Le fichier d'entrée est `app/streamlit_app.py`. Les dépendances de l'application sont dans `app/requirements.txt`.

Les modèles et les exports de démonstration restent hors de Git. Ils sont stockés dans deux dépôts Hugging Face privés :

- modèles : `jessem66/triagelens-artifacts`
- exports de démonstration : `jessem66/triagelens-demo`

Au démarrage, si un fichier manque en local, l'application le télécharge depuis ces dépôts lorsque les variables ci-dessous sont définies. Le ranker figé et les deux pipelines de notation reconstruits sont refusés si leur empreinte SHA-256 ne correspond pas.

Variables :

- `TRIAGELENS_ARTIFACT_DIR` : dossier local des modèles.
- `TRIAGELENS_DATA_DIR` : dossier local des exports de démonstration.
- `TRIAGELENS_HF_MODEL_REPO` : `jessem66/triagelens-artifacts`
- `TRIAGELENS_HF_DATA_REPO` : `jessem66/triagelens-demo`
- `HF_TOKEN` : jeton autorisé à lire ces dépôts privés. Il ne doit pas être commité.

Le site vitrine existant n'est pas modifié par ce déploiement. La mise en production publique attend la revue de Codex. L'aperçu hébergé n'est pas encore publié.
