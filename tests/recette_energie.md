# Fiche de recette — énergie

| Scénario | Résultat attendu | Résultat observé | Verdict |
|---|---|---|---|
| Essai de développement, graine 42 | Trois relevés transmis via MQTT/TLS et stockés avec leur horodatage d’origine | Trois confirmations MQTT/TLS et trois confirmations InfluxDB à 12 h 15 UTC, le 8 décembre 2026 | Réussi |
| Mesures normales (`fixtures/mesures-normales.csv`) | Trois mesures stockées à 10 h 00 UTC. | Sur `2300208`, InfluxDB confirme 800 W, 600 W et 900 W. [Trace InfluxDB](../docs/preuves/recette-energie-2300208-influxdb.txt). | Réussi |
| Valeur impossible (`fixtures/valeur-impossible.csv`) | À −500 W, un événement `valeur_impossible` au statut `invalide` et aucune mesure. | Sur `2300208`, InfluxDB confirme l’événement attendu pour `cpt-b1-01` à 10 h 05 UTC, sans mesure à cet instant. [Trace InfluxDB](../docs/preuves/recette-energie-2300208-influxdb.txt). | Réussi |
| Pic de puissance (`fixtures/pic-seuil-reference.csv`) | Au seuil de 6 000 W, ouvrir un seul incident au-dessus du seuil, puis résoudre le même incident au retour à 6 000 W. | Sur `b1714ba`, le relevé à 7 500 W ouvre l’incident à 15 h 05 UTC, celui à 8 000 W ne crée pas de doublon et le retour à 6 000 W résout le même incident à 15 h 15 UTC. Les quatre mesures sont stockées. | Réussi |
| Silence d’un compteur (`fixtures/silence.csv`) | Avec un délai de 20 minutes, ouvrir un seul incident pour `cpt-b1-01` à 11 h 20 UTC et le résoudre à 11 h 30 avec le même `incident_id`. Les autres compteurs restent actifs. | Sur `b1714ba`, 16 messages publiés. InfluxDB confirme l’ouverture et la résolution de `silence-cpt-b1-01-20261208T1120Z`. La reprise à 810 W est stockée et les deux autres compteurs ont chacun sept mesures. Trace dans `preuve-silence-reprise-valide-influxdb.txt`. | Réussi |
| Puissance au-dessus du plafond (`fixtures/au-dessus-du-plafond.csv`) | Avec un plafond de 20 000 W, le relevé à 25 000 W doit produire un événement `valeur_impossible` au statut `invalide`, sans mesure ni événement `pic`. | Sur `2300208`, à 10 h 10 UTC, InfluxDB confirme un événement `invalide` pour `cpt-b1-01`, aucune mesure et aucun événement `pic`. [Trace InfluxDB](../docs/preuves/recette-energie-2300208-influxdb.txt). | Réussi |
## Commandes de reproduction

Depuis la racine du dépôt, démarrer une pile de test isolée en suivant le [README](../README.md). Utiliser un plafond `PLAFOND_W` de 20 000 W. Dans le même terminal, préparer les trois variables MQTT et la fonction `Wait-NodeRed` comme indiqué dans le README. Les scénarios ci-dessous utilisent les CSV de cette branche.

```powershell
$adresse = docker compose --env-file .env port mosquitto 8883
if ($LASTEXITCODE -ne 0 -or $adresse -notmatch ':(\d+)$') { throw 'Port MQTT/TLS introuvable.' }
$port = [int]($adresse -replace '^.*:', '')

$ca = Join-Path $env:TEMP "$env:COMPOSE_PROJECT_NAME-ca.crt"
docker compose --env-file .env cp mosquitto:/mqtt-ca/ca.crt $ca
if ($LASTEXITCODE -ne 0) { throw 'Copie du certificat impossible.' }

$scenarios = @(
    'mesures-normales.csv'
    'valeur-impossible.csv'
    'au-dessus-du-plafond.csv'
    'pic-seuil-reference.csv'
    'silence.csv'
    'silence-retour-a-20min.csv'
    'silence-reprise-invalide.csv'
)

foreach ($scenario in $scenarios) {
    docker compose --env-file .env restart node-red
    if ($LASTEXITCODE -ne 0) { throw 'Redemarrage de Node-RED impossible.' }
    Wait-NodeRed

    $csv = Join-Path '.\tests\fixtures' $scenario
    & .\.venv\Scripts\python.exe .\scripts\rejeu_complet.py --fichier $csv --cafile $ca --hote localhost --port $port --vitesse 600
    if ($LASTEXITCODE -ne 0) { throw "Echec du rejeu de $scenario." }
}
```

Le redémarrage réinitialise l’état des alertes en mémoire. `Wait-NodeRed` attend que Node-RED soit de nouveau abonné à MQTT avant chaque rejeu. Contrôler ensuite les mesures et les statuts d’incident dans InfluxDB aux heures UTC des CSV et relever le commit testé. Pour les trois scénarios vérifiés sur `2300208`, consulter la [trace InfluxDB](../docs/preuves/recette-energie-2300208-influxdb.txt).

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
d’essai avec le port MQTT/TLS publié par Docker, lancer :

```powershell
& .\.venv\Scripts\python.exe .\scripts\rejeu_complet.py --fichier .\tests\fixtures\silence-retour-a-20min.csv --cafile $ca --hote localhost --port $port --vitesse 600
& .\.venv\Scripts\python.exe .\scripts\rejeu_complet.py --fichier .\tests\fixtures\silence-reprise-invalide.csv --cafile $ca --hote localhost --port $port --vitesse 600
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
& .\.venv\Scripts\python.exe .\scripts\rejeu_complet.py --fichier .\tests\fixtures\pic-seuil-reference.csv --cafile $ca --hote localhost --port $port --vitesse 600
```

Traces : `preuve-pic-seuil-reference-rejeu.txt` et
`preuve-pic-seuil-reference-influxdb.txt`.
