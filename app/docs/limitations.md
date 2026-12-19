# Limites connues

- L'accord avec le classement expert n'est pas une détection d'attaque confirmée.
- Les pipelines de notation en direct sont des reconstructions.
- La démonstration utilise les files de développement, pas les organisations réservées.
- Les estimations de probabilité de classe de la forêt ne sont pas une confiance calibrée.
- Les marges SVM ne sont pas des probabilités.
- La file de démonstration ne contient pas `missing_timestamp_count`. Cette colonne vaut 0 pour tous les incidents de développement, donc l'application fournit 0 pour ces lignes.
- La fermeture automatique est désactivée.
- L'interface actuelle est un prototype fonctionnel. La direction visuelle appartient à la passe de design.
