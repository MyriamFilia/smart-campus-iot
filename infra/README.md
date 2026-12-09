# Démarrer Smart Campus

Depuis la racine du dépôt, avec Docker en mode conteneurs Linux. Copie `.env.example` dans `.env` lors du premier démarrage. Les valeurs d’exemple sont destinées à l’essai local.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 180
docker compose ps
```

| Service | Accès avec les ports par défaut |
|---|---|
| Mosquitto | `mqtts://localhost:8883` |
| Node-RED | `http://localhost:1880` |
| Grafana | `http://localhost:3000` |
| InfluxDB | `http://influxdb:8086` depuis le réseau Docker de données |

Le compte de démonstration Node-RED est `campus-admin`, avec le mot de passe `node-red-demo-123`. Les identifiants Grafana sont dans `.env`. Au premier démarrage, InfluxDB crée l’organisation et le bucket `smart_campus`, puis deux jetons. Node-RED reçoit celui d’écriture et Grafana celui de lecture. Dans Grafana, la source provisionnée utilise Flux et l’UID `influxdb-smart-campus`.

Si un volume InfluxDB a déjà été initialisé avec `smart-campus`, retrouve son ID avec `influx org list`, puis renomme l’organisation par cet ID. Pour déplacer aussi le profil CLI créé par l’image, utilise `influx config set`. Dans le `.env` local, renseigne `INFLUXDB_ORG=smart_campus` avant de relancer Compose.

```powershell
docker compose exec -T influxdb influx org list --host http://127.0.0.1:8086
$campusOrgId = 'identifiant de smart-campus dans la liste'
docker compose exec -T influxdb influx org update --host http://127.0.0.1:8086 --id $campusOrgId --name smart_campus
docker compose exec -T influxdb influx config set --config-name default --org smart_campus
docker compose up -d --wait --wait-timeout 180
docker compose exec -T influxdb influx bucket list --host http://127.0.0.1:8086 --org smart_campus --name smart_campus
```

Mosquitto génère une autorité de certification locale et un certificat serveur pour `mosquitto`, `localhost` et `127.0.0.1`. Le rejeu lancé sur l’hôte doit faire confiance à cette autorité et se connecter avec le compte du compteur. Pour récupérer le certificat public dans PowerShell, exécute ces commandes.

```powershell
$campusCa = Join-Path ([System.IO.Path]::GetTempPath()) 'smart-campus-mqtt-ca.crt'
docker compose cp mosquitto:/mqtt-ca/ca.crt $campusCa
```

| Compte MQTT | Sujet sur lequel il peut publier |
|---|---|
| `cpt-b1-01` | `campus/b1/energie/cpt-b1-01` |
| `cpt-b1-02` | `campus/b1/energie/cpt-b1-02` |
| `cpt-b2-01` | `campus/b2/energie/cpt-b2-01` |

Le compte `node-red` lit les trois sujets. Le flux de traitement peut utiliser `MQTT_HOST`, `MQTT_PORT`, `MQTT_USERNAME`, `MQTT_PASSWORD` et `MQTT_CA_FILE` pour MQTT. Pour les écritures HTTP dans InfluxDB, il dispose de `INFLUXDB_URL`, `INFLUXDB_ORG`, `INFLUXDB_BUCKET` et `INFLUXDB_TOKEN`. Node-RED lit le jeton au démarrage depuis le volume d’écriture monté en lecture seule.

Dans le dépôt intégré, Compose monte le dossier racine `flows/` en lecture seule. Au démarrage, Node-RED charge une copie de `flows/flows.json` dans `/data/flows-versioned.json` et copie, s’il est fourni, le fichier `flows/flows_cred.json` contenant les références aux variables MQTT. Quand le fichier de flux versionné est absent, Node-RED utilise le flux local `/data/flows.json`. Pour charger une nouvelle version, relance `docker compose restart node-red`, puis exécute la [recette du rejeu](../tests/README.md).

La valeur de développement de `PLAFOND_W` est `20000` W pour l’essai sur le CSV fourni. Le plafond de la recette finale se règle dans `.env` d’après les données du groupe.

Pour consulter les journaux ou arrêter la pile en conservant ses volumes, utilise ces commandes.

```powershell
docker compose logs --tail 100
docker compose down
```
