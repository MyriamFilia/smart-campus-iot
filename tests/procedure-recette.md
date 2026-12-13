# Checklist de recette — Smart Campus

Suivre le [README](../README.md) pour le démarrage, la génération du CSV
et les commandes de rejeu. Relever le commit testé avant chaque essai.

## Contrôles d’acceptation

| Contrôle | Critère de réussite | Preuve à conserver |
|---|---|---|
| Démarrage sur une pile propre | Mosquitto, InfluxDB, Node-RED et Grafana sont `Healthy`. Avant le rejeu, le tableau des incidents affiche 0. | Sortie Compose et capture `01-pile-vierge-etat-vide.png`. |
| Test rapide | Les trois relevés du premier horodatage sont reçus via MQTT/TLS et retrouvés dans InfluxDB avec leurs valeurs et leur heure UTC. | Commande, commit testé et sortie du script. |
| Rejeu complet de la graine 3509 | Le journal confirme 840 relevés reçus dans l’ordre du CSV, 288 marqueurs `fin-instant`, 839 mesures stockées et 5 événements. | `recette-complet-3509.log`, CSV exact et empreinte SHA-256. |
| Vérification des tableaux Grafana | Juste après le rejeu `--complet`, dans le même terminal, sur la même pile isolée et avec le même CSV, lancer `.venv/bin/python tests/verifier_grafana.py --env-file .env --csv "$csv"`. Le résultat attendu est de 20 lignes `Grafana OK`. | Conserver la sortie du script. |
| Journal des incidents | Retrouver l’ouverture et la résolution du pic, l’événement `valeur_impossible` au statut `invalide`, puis l’ouverture et la résolution du silence. Chaque ouverture et sa résolution partagent le même `incident_id`. | Captures `02-journal-complet-statuts-colores.png` et `03-clic-incident-pic-historique.png`. |
| Compteur d’incidents ouverts | Pour le silence ouvert à 16 h 53 UTC et résolu à 18 h 38 UTC le 10 décembre, le compteur passe de 1 à 0. Le journal conserve les deux événements. | Captures `05-silence-ouvert-17h-18h.png` et `06-silence-resolu-17h-18h40.png`. |
| Navigation depuis le journal | Le lien du compteur ouvre le suivi énergétique déjà filtré. La courbe de `cpt-b2-01` montre le trou entre le dernier relevé à 16 h 33 UTC et la reprise à 18 h 38 UTC. | Captures `04-clic-compteur-courbe-pic.png` et `07-clic-compteur-courbe-silence.png`. |

## Référence de l’essai Grafana

La fiche de Filia dans `grafana-incidents-20261211.zip` documente un
essai sur `feature/grafana-incidents`, au commit de base `e24dd60`.
Le tableau `incidents.json` était encore local lors de l’essai.
Conserver son empreinte indiquée dans `fiche-recette.md` pour identifier
exactement la version testée.

Le CSV `donnees-3509-recette-alertes.csv` couvre la période du
`2026-12-10T04:18:00Z` au `2026-12-11T04:13:00Z`. Conserver hors Git
le CSV exact, son empreinte, les commandes réellement utilisées,
le journal InfluxDB et les captures. Le ZIP contient la fiche, le
journal et les captures. Le CSV d’origine se conserve avec ces preuves.
