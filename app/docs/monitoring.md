# Plan de suivi

- Vérifier l'empreinte du ranker gelé avant chaque chargement. Refuser le fichier si elle diffère de `9c5cca9787a34716851acc6a9268ebac794a6befa9e1561b8cf7050f519a48cb`.
- Distinguer les pipelines de notation reconstruits des artefacts gelés d'origine.
- Surveiller les échecs de chargement, les files vides et les identifiants d'incident dupliqués.
- Ne pas journaliser les grades, les rangs experts, ni des exports de prédictions individuelles.
- La fermeture automatique reste désactivée. Un changement de cette règle demande une nouvelle évaluation, pas un réglage dans l'application.
