# Validation du tableau « Suivi énergétique » — graine 3509

## Conditions

| Élément | Valeur |
|---|---|
| Commit testé | `8122d1e` (main) |
| CSV | `donnees-3509-20261211-1047.csv`, 840 lignes, SHA-256 `79e2ad2af6b4409f602ef5f16495ecc814c6ffb2630538570ded1e22b82c91c0` |
| Plage UTC | 2026-12-10T09:47:00Z → 2026-12-11T09:42:00Z |
| Pile | projet Compose dédié, volumes vierges, Grafana sur `127.0.0.1:23000` |
| Tableau | UID `smart-campus-mesures`, chargé par le provisionnement |

Le CSV n'est pas versionné. Il se régénère avec la commande de la section « Générer les données » du README ; les horodatages dépendent de l'heure de génération.

## Recette complète

`tests/recette_rejeu.py --complet --env-file .env --csv <csv>`

| Contrôle | Attendu | Observé |
|---|---|---|
| Publications MQTT/TLS | 840 | 840, reçues dans l'ordre du CSV |
| Points dans `mesures` | 839 | 839, identiques au CSV |
| Valeur impossible | 1 événement `valeur_impossible` / `invalide` | cpt-b1-01, 2026-12-10T19:42:00Z, −500 W absent de `mesures` |

## Anomalies du jeu de données

| Anomalie | Compteur | Plage UTC |
|---|---|---|
| Pic (~8 854 W) | cpt-b1-02 | 2026-12-10 19:12 → 19:22 (3 mesures) |
| Silence | cpt-b2-01 | dernière mesure 22:02, reprise 2026-12-11 00:07 |
| Valeur impossible (−500 W) | cpt-b1-01 | 2026-12-10 19:42 |

## Contrôles du tableau

Requêtes des panneaux exécutées via l'API Grafana et comparées au CSV.

| Contrôle | Résultat |
|---|---|
| Filtre Bâtiment | B1, B2 |
| Filtre Compteur | B1 → cpt-b1-01, cpt-b1-02 ; B2 → cpt-b2-01 |
| 01 Puissance par compteur | 287 / 288 / 264 points, égal aux mesures valides du CSV ; unité W |
| 01 Coupure de courbe | `insertNulls` 10 min : courbe de cpt-b2-01 coupée pendant le silence (écart 125 min) ; l'écart de 10 min laissé par la valeur rejetée ne coupe pas la courbe |
| 02 Moyenne par bâtiment | B1 : 96 fenêtres, B2 : 89 fenêtres de 15 min ; écart maximal avec la moyenne recalculée depuis le CSV : 0 W |
| 02 Exclusion de la valeur impossible | fenêtre B1 se terminant à 19:45 : 653,5 W (461,2 W si −500 W était inclus) |
| 03 Dernière mesure | 3636,1 W / 2686,1 W / 4113,5 W à 2026-12-11 09:42, bâtiments corrects, tri par compteur |

Résultat global : conforme.

## Captures

| Vue | Fichier |
|---|---|
| 24 h, tous les compteurs | [mesures-1-vue-24h.jpg](captures/mesures-1-vue-24h.jpg) |
| Filtre Bâtiment = B1 | [mesures-2-filtre-b1.jpg](captures/mesures-2-filtre-b1.jpg) |
| 18:00 → 02:00, pic de cpt-b1-02 | [mesures-3-zoom-pic.jpg](captures/mesures-3-zoom-pic.jpg) |
| 18:00 → 02:00, Bâtiment = B2, silence | [mesures-4-silence-b2.jpg](captures/mesures-4-silence-b2.jpg) |
