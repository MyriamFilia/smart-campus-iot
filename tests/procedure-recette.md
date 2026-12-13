# Checklist de recette – Smart Campus

## Recette finale sur une pile isolée

Suivre le [README](../README.md) pour le démarrage, la génération du CSV et les commandes de rejeu. Utiliser un projet Compose dédié avec des volumes neufs et des ports libres. Relever le commit testé, le nom de la pile, les ports publiés, la plage UTC et l’empreinte SHA-256 du CSV. Garder la même pile et le même CSV du rejeu complet à la vérification Grafana. Renseigner la colonne **Observé** pendant le passage.

| Contrôle | Critère de réussite | Observé | Preuve à conserver |
|---|---|---|---|
| Démarrage | Mosquitto, InfluxDB, Node-RED et Grafana sont `Healthy`. Attendre l’abonnement MQTT de Node-RED. Avant le rejeu, le compteur d’incidents ouverts affiche 0. | À renseigner | Sortie Compose et capture de la pile vierge. |
| Test rapide | Les trois relevés du premier horodatage sont reçus via MQTT/TLS et retrouvés dans InfluxDB avec leurs valeurs et leurs heures UTC. Préparer une pile vierge pour le rejeu complet. | À renseigner | Commande, commit testé et sortie du script. |
| Rejeu complet de la graine 3509 | `--complet` confirme 840 relevés reçus dans l’ordre du CSV, 288 marqueurs `fin-instant`, 839 mesures stockées et 5 événements. Relever les heures UTC d’ouverture et de résolution du pic et du silence dans la sortie du script, avec leurs `incident_id`. | À renseigner | Sortie de `--complet`, CSV et empreinte SHA-256. [Journal de référence](../docs/preuves/recette-complet-3509-main-111f481.log). |
| Vérification des tableaux Grafana | Juste après `--complet`, lancer `.\.venv\Scripts\python.exe tests\verifier_grafana.py --env-file .env --csv $csv` dans le même terminal, sur la même pile isolée et avec le même CSV. Résultat attendu de 20 lignes `Grafana OK`. | À renseigner | Sortie du script. |
| Suivi énergétique | Vérifier les courbes sur 24 h, le filtre Bâtiment, les moyennes par bâtiment par tranches de 15 minutes et le dernier relevé. Contrôler le zoom sur le pic et la coupure de la courbe pendant le silence. | À renseigner | [Validation](../docs/validation-suivi-energetique.md), [vue 24 h](../docs/captures/mesures-1-vue-24h.jpg), [filtre B1](../docs/captures/mesures-2-filtre-b1.jpg), [zoom pic](../docs/captures/mesures-3-zoom-pic.jpg), [silence B2](../docs/captures/mesures-4-silence-b2.jpg). |
| Journal des incidents | Retrouver l’ouverture et la résolution du pic, l’événement `valeur_impossible` au statut `invalide`, puis l’ouverture et la résolution du silence. Chaque ouverture et sa résolution partagent le même `incident_id`. Comparer les heures affichées avec la sortie de `--complet`. | À renseigner | Sortie de `--complet` et capture du journal. |
| Compteur d’incidents ouverts | Vérifier le passage de 0 à 1 à l’ouverture du silence, puis de 1 à 0 à sa résolution. Vérifier que le journal conserve les deux événements. | À renseigner | [Silence ouvert](../docs/captures/incidents-1-silence-ouvert.png), [silence résolu](../docs/captures/incidents-2-silence-resolu.png). |
| Navigation depuis le journal | Le lien du compteur ouvre le suivi énergétique filtré sur ce compteur. Relever dans le CSV le dernier relevé avant la coupure et le premier à la reprise, puis vérifier que la courbe montre le trou entre les deux. | À renseigner | CSV et [capture de la coupure](../docs/captures/incidents-3-courbe-silence.png). |
| Dépassement du plafond | À 25 000 W avec un plafond de 20 000 W, vérifier un événement `valeur_impossible` au statut `invalide`, aucune mesure et aucun événement `pic`. | Voir le résultat documenté dans la PR #20. | [Essai à 25 000 W dans la PR #20](https://github.com/MyriamFilia/smart-campus-iot/pull/20/files). |
| Option D — MQTT/TLS | Vérifier qu’un compteur peut publier sur son propre sujet et que le témoin reçoit le message. Vérifier le refus sur le sujet d’un autre compteur, le refus de la connexion anonyme et l’échec TLS avec une CA indépendante. | À renseigner | [Rapport de l’option D](../docs/preuves/option-d-main-111f481.md). |
| Option D — Réseau | Vérifier dans Compose et dans l’inspection du conteneur qu’InfluxDB est sur le réseau interne et qu’aucun port InfluxDB n’est publié sur l’hôte. | À renseigner | [Rapport de l’option D](../docs/preuves/option-d-main-111f481.md). |

## Essai historique

Le 10 décembre 2026, l’incident de silence de `cpt-b2-01` s’est ouvert à 16 h 53 UTC et s’est résolu à 18 h 38 UTC. Le compteur est passé de 1 à 0. Le dernier relevé avant la coupure était à 16 h 33 UTC et la reprise à 18 h 38 UTC. Dans le ZIP de Filia, les captures 05 et 06 montrent l’ouverture et la résolution, et la capture 07 montre la coupure de la courbe.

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
