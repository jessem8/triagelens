# Fiche modèle

## Usage

TriageLens ordonne la file d'incidents d'une organisation pour aider un analyste à choisir les incidents à examiner en premier. Le score de classement est une priorité de revue, pas une probabilité d'attaque.

## Modèles

- **Classement.** Le ranker de contenu gelé de la partie 6. Pour les files avec historique et sans historique, la méthode retenue est `content` : 75 % du percentile de rareté du détecteur et 25 % de la largeur des preuves. L'empreinte SHA-256 du fichier est `9c5cca9787a34716851acc6a9268ebac794a6befa9e1561b8cf7050f519a48cb`.
- **Notation des grades.** Le SVM linéaire équilibré d'origine de la partie 4 prédit TP, BP ou FP. Le score affiché est une marge de décision, pas une probabilité.
- **Forêt de la partie 4b.** Résultat de suivi, présenté séparément. Elle n'est pas le modèle de notation en direct.

## Artefacts de notation

Les fichiers `grading_grade.joblib` et `grading_attack.joblib` utilisés ici sont des reconstructions. Ils ont été réentraînés sur l'export de développement, avec la configuration sélectionnée enregistrée. Ce ne sont pas les fichiers gelés d'origine. Leurs empreintes diffèrent des empreintes enregistrées `1551791982c33b05587e3d4f484f1dfdbcad32be26bde16d7a89660f47389ac3` et `c33c38d41ffa978935d11e2c2e0889534c01721b6064b991b0d765f0362f403b`.

## Données de démonstration

La file interactive utilise 167 951 incidents éligibles de 388 organisations de développement. Les lignes de rejeu réservées ne sont pas chargées. Les résultats finaux des 111 organisations restent des agrégats enregistrés.

## Limite de décision

La fermeture automatique reste désactivée. Au seuil diagnostique fixe de 0,01, 1 256 fermetures étaient proposées, dont 59 attaques confirmées, soit un risque observé de 4,70 %. Aucun seuil testé n'a respecté la limite de 1 %.
