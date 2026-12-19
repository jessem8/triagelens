# Plan de suivi

- Vérifier l'empreinte du ranker gelé avant chaque chargement. Refuser le fichier si elle diffère de `9c5cca9787a34716851acc6a9268ebac794a6befa9e1561b8cf7050f519a48cb`.
- Vérifier l'empreinte de la forêt avant chaque chargement. Refuser le fichier si elle diffère de `acc9f1473d55f1b5fa836a2534880117c6d0b6f7befaf484e6d26f3044e17356`.
- Distinguer les pipelines SVM reconstruits, conservés pour la comparaison, de l'export de la forêt.
- Distinguer les estimations de probabilité de classe de la forêt des marges de décision du SVM. Ne présenter ni l'une ni l'autre comme une confiance calibrée.
- Surveiller les échecs de chargement, les files vides et les identifiants d'incident dupliqués.
- Ne pas journaliser les grades, les rangs experts, ni des exports de prédictions individuelles.
- La fermeture automatique reste désactivée. Un changement de cette règle demande une nouvelle évaluation, pas un réglage dans l'application.
