# Fiche de recette — énergie

| Scénario | Résultat attendu | Résultat observé | Verdict |
|---|---|---|---|
| Rejeu du CSV d’essai, graine 42 | Trois relevés transmis via MQTT/TLS et stockés avec leur horodatage d’origine | Trois confirmations MQTT/TLS et trois confirmations InfluxDB à 12 h 15 UTC, le 8 décembre 2026 | Réussi |
| Mesures normales (`fixtures/mesures-normales.csv`) | Trois mesures stockées à 10 h UTC | InfluxDB confirme 800 W, 600 W et 900 W pour les trois compteurs | Réussi |
| Valeur impossible (`fixtures/valeur-impossible.csv`) | Un incident au statut `invalide` et aucun point dans `mesures` pour le relevé à -500 W | MQTT/TLS confirme la réception à 10 h 05 UTC. InfluxDB contient le détail et le statut du même incident, sans point dans `mesures` | Réussi |
| Pic de puissance (`fixtures/pic.csv`) | Avec un seuil de test de 1 000 W, ouvrir un incident à 1 500 W, garder le même incident à 1 600 W, puis le résoudre au retour à 1 000 W | Jeu de test prêt. Détection du pic absente de la version examinée. Le scénario n’a pas été exécuté sur la pile locale | À rejouer après intégration |
| Silence d’un compteur (`fixtures/silence.csv`) | Avec un délai de 20 minutes, ouvrir un seul incident pour `cpt-b1-01` à 11 h 20 UTC et le résoudre à 11 h 30 avec le même `incident_id`. Les autres compteurs restent actifs. | Sur `b1714ba`, 16 messages publiés. InfluxDB confirme l’ouverture et la résolution de `silence-cpt-b1-01-20261208T1120Z`. La reprise à 810 W est stockée et les deux autres compteurs ont chacun sept mesures. Trace dans `preuve-silence-reprise-valide-influxdb.txt`. | Réussi |
| Puissance au-dessus du plafond (`fixtures/au-dessus-du-plafond.csv`) | Avec un plafond de 20 000 W, le relevé à 25 000 W doit produire un incident `valeur_impossible` au statut `invalide`, sans point dans `mesures` pour le même compteur au même instant. | Sur le commit `9cb4608`, MQTT/TLS a reçu le relevé de `cpt-b1-01` le 8 décembre 2026 à 10 h 10 UTC. InfluxDB contient l’incident attendu et aucun point dans `mesures`. Preuve : `preuve-anomalies-recette-propre.txt`. | Réussi |
## Commandes de reproduction

Suivre le README pour le démarrage de la pile, la préparation de Python et
l’emplacement des ressources. Exécuter les commandes depuis la racine du dépôt.

### Mesures normales et essai avec la graine 42

Le test rapide vérifie uniquement le premier horodatage du CSV. Il exige
un relevé de chacun des trois compteurs à cet instant.

```powershell
& .\.venv\Scripts\python.exe .\tests\recette_rejeu.py --env-file .env --csv .\tests\fixtures\mesures-normales.csv
```

Pour reproduire l’essai de démarrage à la graine 42, passer à `--csv`
le chemin du CSV d’essai correspondant. Utiliser une pile de test où
les points du premier instant ne sont pas déjà présents.

### Pic et valeurs impossibles

Lancer séparément chaque scénario. Pour le pic, régler le seuil de test
de `cpt-b1-01` à **1 000 W**. Le seuil de référence du contrat est **6 000 W**.
Pour les deux valeurs impossibles, utiliser le plafond de **20 000 W**.

```powershell
# Choisir un fichier : pic.csv, valeur-impossible.csv ou au-dessus-du-plafond.csv
$scenario = 'pic.csv'
$ca = Join-Path ([System.IO.Path]::GetTempPath()) 'smart-campus-recette-ca.crt'
docker compose cp mosquitto:/mqtt-ca/ca.crt $ca
$port = ((docker compose port mosquitto 8883) -split ':')[-1]
$motDePasse = docker compose exec -T mosquitto printenv MQTT_CPT_B1_01_PASSWORD
& .\.venv\Scripts\python.exe .\ressources\rejeu.py --fichier ".\tests\fixtures\$scenario" --hote localhost --port $port --cafile $ca --utilisateur cpt-b1-01 --mot-de-passe $motDePasse
Remove-Variable motDePasse
```

### Silence d’un compteur

Préparer le certificat `$ca` et les trois variables MQTT comme indiqué dans le README. Depuis la racine du dépôt, sur la pile de test qui expose MQTT/TLS sur le port 18885, lancer le rejeu suivant.

```powershell
& .\.venv\Scripts\python.exe .\scripts\rejeu_complet.py --fichier .\tests\fixtures\silence.csv --cafile $ca --hote localhost --port 18885 --vitesse 600
```

Vérifier dans InfluxDB une seule ouverture à 11 h 20 UTC et une résolution à 11 h 30 UTC pour `cpt-b1-01`, avec le même `incident_id`. Vérifier que la reprise à 810 W est stockée et que les deux autres compteurs ont chacun sept mesures.

Les traces de l’essai sur `b1714ba` sont `preuve-silence-reprise-valide-rejeu.txt` et `preuve-silence-reprise-valide-influxdb.txt`.

## Preuves des essais sur la copie propre

Essais réalisés sur Windows avec Docker Desktop, au commit `9cb4608`.

- Graine 42 (`preuve-recette-propre.txt`) : trois lignes `MQTT/TLS OK`,
  puis trois lignes `InfluxDB OK` le 8 décembre 2026 à 12 h 15 UTC.
- Mesures normales (`preuve-mesures-normales-recette-propre.txt`) :

  ```text
  InfluxDB OK  cpt-b1-01  B1  2026-12-08T10:00:00Z  800 W
  InfluxDB OK  cpt-b1-02  B1  2026-12-08T10:00:00Z  600 W
  InfluxDB OK  cpt-b2-01  B2  2026-12-08T10:00:00Z  900 W
  ```

- Valeurs impossibles (`preuve-anomalies-recette-propre.txt`) : deux
  incidents `valeur_impossible` pour `cpt-b1-01`, à 10 h 05 UTC (−500 W)
  et à 10 h 10 UTC (25 000 W), tous deux au statut `invalide`.
  Aucun point dans `mesures` pour ce compteur à ces deux instants.

## Cas limites du silence

Essais réussis le 11 décembre 2026 sur `b1714ba`, dans la pile isolée
`smart-campus-tests-silence`. Les horodatages ci-dessous sont ceux du CSV,
en UTC, le 8 décembre 2026.

| Scénario | Résultat observé dans InfluxDB | Verdict |
|---|---|---|
| `silence-retour-a-20min.csv` | `cpt-b1-01` revient à 13 h 20 avec 810 W, après son relevé de 800 W à 13 h 00. Les deux points sont stockés et aucun incident `silence` n’est ouvert. | Réussi |
| `silence-reprise-invalide.csv` | Pour `cpt-b1-01`, un silence s’ouvre à 14 h 20 et se résout à 14 h 25 avec le même `incident_id`. À 14 h 25, les −500 W donnent un événement distinct `valeur_impossible` au statut `invalide`. Aucun point `mesures` pour ce compteur à 14 h 25. Les deux autres compteurs ont chacun six mesures. | Réussi |

Pour reproduire, préparer le certificat et les trois variables MQTT
comme indiqué dans le README. Depuis la racine du dépôt, sur la pile
d’essai dont le port MQTT/TLS est 18885, lancer :

```powershell
& .\.venv\Scripts\python.exe .\scripts\rejeu_complet.py --fichier .\tests\fixtures\silence-retour-a-20min.csv --cafile $ca --hote localhost --port 18885 --vitesse 600
& .\.venv\Scripts\python.exe .\scripts\rejeu_complet.py --fichier .\tests\fixtures\silence-reprise-invalide.csv --cafile $ca --hote localhost --port 18885 --vitesse 600
```

Les sorties de rejeu confirment 12 et 14 messages publiés. Les contrôles
InfluxDB sont conservés dans `preuve-silence-retour-20min-influxdb.txt`
et `preuve-silence-reprise-invalide-influxdb.txt`.

## Pic au seuil de référence de 6 000 W

Scénario `fixtures/pic-seuil-reference.csv`, réussi sur le commit `b1714ba`.
Le 8 décembre 2026 à 15 h 00 UTC, la mesure de 6 000 W ne déclenche aucun pic.
À 15 h 05, 7 500 W ouvre l’incident `pic-cpt-b1-01-20261208T1505Z`.
À 15 h 10, 8 000 W ne déclenche aucune nouvelle ouverture.
À 15 h 15, le retour à 6 000 W résout le même incident.
Les quatre mesures de `cpt-b1-01` sont présentes dans InfluxDB.

Avec la même préparation du certificat et des variables MQTT que pour
les cas limites du silence, lancer sur la pile de test :

```powershell
& .\.venv\Scripts\python.exe .\scripts\rejeu_complet.py --fichier .\tests\fixtures\pic-seuil-reference.csv --cafile $ca --hote localhost --port 18885 --vitesse 600
```

Traces : `preuve-pic-seuil-reference-rejeu.txt` et
`preuve-pic-seuil-reference-influxdb.txt`.
Le scénario `pic.csv` reste un essai distinct prévu pour un seuil de 1 000 W.
