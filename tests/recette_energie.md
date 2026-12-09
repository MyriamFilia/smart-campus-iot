# Recette énergie — Fatoumata

| Scénario | Résultat attendu | Résultat observé | Verdict |
|---|---|---|---|
| Rejeu du CSV d’essai, graine 42 | Trois relevés transmis via MQTT/TLS et stockés avec leur horodatage d’origine | Trois confirmations MQTT/TLS et trois confirmations InfluxDB à 12 h 15 UTC, le 8 décembre 2026 | Réussi |
| Mesures normales (`fixtures/mesures-normales.csv`) | Trois mesures stockées à 10 h UTC | InfluxDB confirme 800 W, 600 W et 900 W pour les trois compteurs | Réussi |
| Valeur impossible (`fixtures/valeur-impossible.csv`) | Un incident au statut `invalide` et aucun point dans `mesures` pour le relevé à -500 W | MQTT/TLS confirme la réception à 10 h 05 UTC. InfluxDB contient le détail et le statut du même incident, sans point dans `mesures` | Réussi |
| Pic de puissance (`fixtures/pic.csv`) | Avec un seuil de test de 1 000 W, ouvrir un incident à 1 500 W, garder le même incident à 1 600 W, puis le résoudre au retour à 1 000 W | Jeu de test prêt. Détection du pic absente de la version examinée. Le scénario n’a pas été exécuté sur la pile locale | À rejouer après intégration |
| Silence d’un compteur (`fixtures/silence.csv`) | Avec un délai de test de 20 minutes, ouvrir un seul incident `silence` pour `cpt-b1-01` à 11 h 20 UTC, puis le résoudre à 11 h 30 avec le même `incident_id`. Les deux autres compteurs restent actifs | Jeu de test prêt. Détection du silence absente de la version examinée. Scénario non exécuté sur la pile locale | À rejouer après intégration |
