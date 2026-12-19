# Déploiement

L'application est un prototype Streamlit. L'hébergement prévu est Streamlit Community Cloud. Python 3.13 se choisit dans « Advanced settings » au moment du déploiement : Community Cloud n'utilise pas `runtime.txt`, et la version ne peut plus être changée ensuite sans supprimer puis redéployer l'application. Le journal de construction doit confirmer Python 3.13. Le fichier d'entrée est `app/streamlit_app.py`. Les dépendances de l'application sont dans `app/requirements.txt`.

Les modèles et les exports de démonstration restent hors de Git. Ils sont stockés dans deux dépôts Hugging Face privés :

- modèles : `jessem66/triagelens-artifacts`
- exports de démonstration : `jessem66/triagelens-demo` (privé ; `demo_grades.parquet` contient les notes des analystes et ne doit pas devenir public)

Au démarrage, si un fichier manque en local, l'application le télécharge depuis ces dépôts lorsque les variables ci-dessous sont définies. Le ranker figé, les deux pipelines de notation reconstruits et les trois exports de démonstration sont refusés si leur empreinte SHA-256 ne correspond pas.

Variables :

- `TRIAGELENS_ARTIFACT_DIR` : dossier local des modèles.
- `TRIAGELENS_DATA_DIR` : dossier local des exports de démonstration.
- `TRIAGELENS_HF_MODEL_REPO` : `jessem66/triagelens-artifacts`
- `TRIAGELENS_HF_DATA_REPO` : `jessem66/triagelens-demo`
- `HF_TOKEN` : jeton autorisé à lire ces dépôts privés. Il ne doit pas être commité.

Le site vitrine existant n'est pas modifié par ce déploiement. La mise en production publique attend la revue de Codex. L'aperçu hébergé n'est pas encore publié.

Si `TRIAGELENS_ARTIFACT_DIR` ou `TRIAGELENS_DATA_DIR` n'est pas défini et que le dossier local par défaut ne peut pas être écrit, l'application télécharge les fichiers dans un dossier temporaire du système. Les secrets Streamlit sont chargés au démarrage et recopiés dans l'environnement, donc `HF_TOKEN` peut être fourni comme secret de l'hébergeur.
