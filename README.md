# Smart Campus — Supervision énergétique

Supervision de la consommation électrique de trois compteurs répartis dans deux bâtiments. Les compteurs publient leurs relevés en MQTT chiffré par TLS. Node-RED valide chaque relevé, InfluxDB stocke les mesures et les incidents, et Grafana les affiche.

**Graine utilisée : `3509`.** Elle produit le jeu de données de référence, généré et rejoué comme décrit dans [Générer les données](#générer-les-données).

## Architecture

![Architecture : le rejeu Python publie en MQTT/TLS vers Mosquitto, Node-RED valide et écrit dans InfluxDB, Grafana lit InfluxDB](docs/architecture.svg)

Node-RED valide les messages et écrit les mesures ou les incidents dans le bucket `smart_campus`. La mesure conserve l’horodatage UTC d’origine. Les formats MQTT, les champs InfluxDB et les résultats attendus sont décrits dans le [contrat de données](docs/contrat-donnees.md).

| Dossier | Contenu |
|---|---|
| `flows/` | Flux Node-RED de validation et d’écriture |
| `infra/` | Images et configuration de Mosquitto, InfluxDB, Node-RED et Grafana |
| `grafana/` | Provisionnement des tableaux de bord |
| `ressources/` | Simulateur de compteurs : génération du CSV et rejeu MQTT |
| `scripts/` | Rejeu complet du CSV énergie |
| `tests/` | Test de bout en bout du rejeu |
| `docs/` | Contrat de données et schéma d’architecture |

## Prérequis

- Windows avec PowerShell
- Docker Desktop en mode conteneurs Linux
- Python 3

Exécuter toutes les commandes depuis la racine du dépôt.

## Démarrage

```powershell
# Créer .env à partir de l’exemple, seulement s’il n’existe pas encore
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Dans `.env`, remplacer chaque valeur `a-remplacer-…` par un secret local. Le hash du mot de passe Node-RED se génère comme indiqué ci-dessous : tant qu’il n’est pas renseigné, la pile démarre mais l’éditeur Node-RED refuse toute connexion. Les identifiants Grafana sont définis par `GRAFANA_ADMIN_USER` et `GRAFANA_ADMIN_PASSWORD`. Garder `.env`, les jetons et les clés privées hors du dépôt.

### Compte Node-RED

Choisir un mot de passe local pour le compte `NODE_RED_ADMIN_USER`. Générer son hash avec l’outil `node-red admin hash-pw` de l’image Node-RED de la pile.

```powershell
# Lancer l’outil de hash dans un conteneur Node-RED temporaire, sans démarrer les autres services
docker compose run --rm --no-deps --entrypoint node-red node-red admin hash-pw
```

Saisir le mot de passe à l’invite `Password:`. La commande affiche un hash qui commence par `$2y$`. Ne pas transmettre le mot de passe par un pipe PowerShell : PowerShell peut ajouter une marque d’ordre d’octets (BOM) devant le texte, et le hash ne correspond alors plus au mot de passe choisi. Dans `.env`, remplacer la valeur de `NODE_RED_ADMIN_PASSWORD_HASH` par ce hash, entre apostrophes pour que Compose ne lise pas les `$` comme des variables.

```dotenv
NODE_RED_ADMIN_PASSWORD_HASH='$2y$08$…'
```

Se connecter ensuite à Node-RED avec `NODE_RED_ADMIN_USER` et le mot de passe choisi. Si la pile tourne déjà, `docker compose up -d --wait` recrée Node-RED avec le nouveau hash.

### Lancer la pile

```powershell
# Vérifier compose.yaml et .env sans rien démarrer
docker compose config --quiet
# Construire les images, démarrer les quatre services et attendre qu’ils soient prêts (3 min au plus)
docker compose up -d --build --wait --wait-timeout 180
# Afficher l’état de chaque service
docker compose ps
```

| Service | Accès avec les ports par défaut |
|---|---|
| Mosquitto | `mqtts://localhost:8883` |
| Node-RED | `http://localhost:1880` |
| Grafana | `http://localhost:3000` |
| InfluxDB | `http://influxdb:8086` sur le réseau Docker de données |

Au premier démarrage, InfluxDB crée l’organisation et le bucket `smart_campus`. Node-RED lit son jeton d’écriture depuis un volume monté en lecture seule. Grafana reçoit le jeton de lecture et utilise la source Flux `influxdb-smart-campus`.

Le plafond de validité est fixé par `PLAFOND_W=20000`, en watts, dans `.env`. Cette valeur convient au jeu de données de référence.

### Tableau des incidents

Grafana charge le tableau **Incidents** dans le dossier « Smart Campus », depuis [`grafana/dashboards/incidents.json`](grafana/dashboards/incidents.json). Les dates sont en UTC. Les filtres Bâtiment et Compteur proposent les valeurs présentes dans les mesures ou dans les incidents.

- **Incidents ouverts** compte les incidents dont le dernier statut est `ouvert` à la **fin** de la plage sélectionnée, y compris ceux ouverts avant son début. Une `valeur_impossible`, au statut `invalide`, n’est jamais comptée.
- **Incidents en cours** liste ces mêmes incidents avec leur date d’ouverture. Un silence ouvert avant la plage y apparaît, même si le journal est vide.
- **Journal des incidents** affiche les événements de la plage : pics et silences ouverts puis résolus, et valeurs impossibles. Le statut est coloré : rouge pour `ouvert`, vert pour `resolu`, orange pour `invalide`.

Un clic sur la colonne **Compteur** du journal ouvre **Suivi énergétique** sur ce compteur, de 3 h avant à 3 h après l’événement. On y voit le pic ou la coupure du silence.

Un clic sur un identifiant de la colonne **Incident** renseigne le champ Incident et affiche les événements de cet incident jusqu’à la fin de la plage, y compris une ouverture antérieure à son début. Sa résolution n’apparaît qu’une fois la fin de la plage avancée au-delà de son heure. Le bouton **Tous les incidents** vide ce champ en gardant la plage et les filtres. Un champ vide affiche tous les événements de la plage. Un texte qui ne correspond à aucun identifiant n’affiche aucun événement.

## Générer les données

Le dossier `ressources` contient le simulateur de compteurs. `generer_donnees.py` produit un CSV de relevés, `rejeu.py` les publie en MQTT et `Specification_des_donnees.md` décrit le format. Le jeu de référence utilise la graine `3509`.

```powershell
# Créer l’environnement Python du projet (sans effet s’il existe déjà)
python -m venv .venv
# Installer la bibliothèque MQTT utilisée par rejeu.py et par le test
.\.venv\Scripts\python.exe -m pip install 'paho-mqtt>=2,<3'
# Choisir un nom de CSV daté à la minute, pour garder chaque jeu généré
$csv = "ressources\donnees-3509-$(Get-Date -Format yyyyMMdd-HHmm).csv"
# Générer 24 h de relevés, un toutes les 5 minutes par compteur
.\.venv\Scripts\python.exe ressources\generer_donnees.py --cas energie --graine 3509 --sortie $csv
```

Le générateur arrondit les horodatages à la minute. Deux générations dans la même minute donnent donc le même fichier, et une génération ultérieure crée un nouveau fichier sans toucher aux précédents. Git ignore les CSV générés dans `ressources/` : conserver celui du test réussi avec ses résultats. Lancer le test dans la même session PowerShell pour réutiliser `$csv`.

## Test rapide 3/3

Avec la pile démarrée, utiliser le fichier d’environnement de la pile.

```powershell
# Rejouer les trois premiers relevés du CSV et vérifier leur arrivée dans InfluxDB
.\.venv\Scripts\python.exe tests\recette_rejeu.py --env-file .env --csv $csv
```

Le [test automatisé](tests/recette_rejeu.py) rejoue en MQTT/TLS les **trois relevés du premier horodatage**, un par compteur. Il vérifie d’abord leur absence en base. Après le rejeu, il interroge le bucket `smart_campus` avec le jeton de lecture et vérifie les **3/3 points attendus** dans la série `mesures`. Il compare le champ `puissance_w`, les tags `capteur` et `batiment`, ainsi que l’égalité exacte de `_time` avec l’horodatage UTC du CSV. En cas de succès, il affiche une ligne `InfluxDB OK` par compteur. Le test ne fait aucune écriture directe dans InfluxDB : les points vérifiés sont ceux écrits par le flux Node-RED.

L’option `--csv $csv` sélectionne le jeu à rejouer. Conserver le CSV utilisé avec le commit testé et les résultats obtenus.

> **Note de développement.** Sans `--csv`, le script cherche `ressources\donnees-energie-exemple-graine-42.csv`, un jeu de développement généré avec la graine `42` et non versionné. Les puissances générées dépendent de l’heure de génération. Dans le fichier utilisé pendant le développement, le premier horodatage est `2026-12-07T22:32:00Z`, avec 859,5 W pour `cpt-b1-01`, 485,5 W pour `cpt-b1-02` et 978,7 W pour `cpt-b2-01`. Ces valeurs ne servent pas de référence.

## Diagnostic MQTT

En cas d’échec du test rapide, vérifier la réception MQTT/TLS sans interroger InfluxDB.

```powershell
# Rejouer les trois relevés et vérifier seulement leur réception MQTT/TLS
.\.venv\Scripts\python.exe tests\recette_rejeu.py --env-file .env --csv $csv --mqtt-seulement
```

Le diagnostic republie les trois relevés du premier horodatage. Node-RED peut donc les écrire en base, et le test rapide suivant avec le même CSV s’arrête sur « Des points existent déjà à cet instant ». Dans ce cas, générer un nouveau CSV à une autre minute : les horodatages sont arrondis à la minute, donc deux CSV générés dans la même minute commencent au même instant. Conserver le fichier du test réussi.

Le test récupère le certificat public de l’autorité Mosquitto et lance `rejeu.py` avec le port publié, `--cafile` et les identifiants du compteur. `rejeu.py` utilise un compte par exécution et un identifiant client fixe. Le test l’appelle donc trois fois de suite, avec un relevé à chaque appel. Un abonné de contrôle vérifie le sujet et le contenu JSON des trois messages.

Pour récupérer manuellement le certificat public utilisé par le rejeu, lancer la commande suivante.

```powershell
# Copier le certificat de l’autorité Mosquitto dans le dossier temporaire de Windows
docker compose cp mosquitto:/mqtt-ca/ca.crt $env:TEMP\smart-campus-mqtt-ca.crt
```

Mosquitto génère un certificat serveur pour `mosquitto`, `localhost` et `127.0.0.1`. Chaque compte de compteur publie uniquement sur son sujet.

| Compte MQTT | Sujet de publication |
|---|---|
| `cpt-b1-01` | `campus/b1/energie/cpt-b1-01` |
| `cpt-b1-02` | `campus/b1/energie/cpt-b1-02` |
| `cpt-b2-01` | `campus/b2/energie/cpt-b2-01` |

Le compte `node-red` lit les trois sujets. Si le diagnostic réussit et que la vérification InfluxDB échoue, contrôler que le flux est chargé, abonné en TLS à `mosquitto:8883` et capable d’écrire dans le bucket `smart_campus`.

## Rejeu complet sur 24 h

[`scripts/rejeu_complet.py`](scripts/rejeu_complet.py) ouvre trois connexions MQTT 5 sur TLS, chacune avec le compte du compteur et un identifiant client distinct. Une horloge commune cadence la publication dans l’ordre du CSV. Le JSON conserve l’horodatage UTC d’origine. Le dernier relevé de chaque instant porte la propriété MQTT `fin-instant=1`. Node-RED vérifie alors les absences de **20 minutes** après avoir traité tous les relevés de cet instant. Il ouvre un pic au-dessus de **6 000 W** sur une mesure valide et le résout au premier retour au seuil ou en dessous. Les règles figurent dans le [contrat de données](docs/contrat-donnees.md).

L’évaluation du silence dépend de ce marqueur, une propriété utilisateur MQTT 5 : Node-RED s’abonne donc en MQTT 5. Le [test rapide](#test-rapide-33) et `ressources/rejeu.py` publient en MQTT 3.1.1, sans marqueur. Node-RED enregistre alors les mesures, les valeurs impossibles et les pics, mais n’ouvre aucun silence. Les trois compteurs publient sur des connexions distinctes. L’ordre d’un même instant repose donc sur deux points : le rejeu attend l’accusé de réception de chaque relevé avant le suivant, et Node-RED lit les trois sujets sur une seule connexion. Un relevé reçu après le marqueur de son horodatage est écrit dans `mesures`, mais n’est plus pris en compte pour les alertes. Le nœud « Valider la mesure » affiche alors le statut jaune « Horodatage déjà clôturé pour les alertes ».

### Isoler les données

La recette complète exige une plage UTC vierge dans InfluxDB. Le test rapide écrit déjà trois points au premier horodatage du CSV. Utiliser un projet Compose dédié avec des volumes vierges et des ports libres.

```powershell
# Créer des volumes dédiés et laisser les ports par défaut à la pile principale
$env:COMPOSE_PROJECT_NAME = "smart-campus-recette-$(Get-Date -Format yyyyMMddHHmmss)"
$env:MQTT_TLS_PORT = '28883'
$env:NODE_RED_PORT = '21880'
$env:GRAFANA_PORT = '23000'
docker compose --env-file .env up -d --build --wait --wait-timeout 180
```

### Lancer la recette complète

Dans la même session PowerShell, réutiliser `$csv` du [jeu généré avec la graine 3509](#générer-les-données).

```powershell
.\.venv\Scripts\python.exe tests\recette_rejeu.py --complet --env-file .env --csv $csv
```

La recette récupère le certificat de l’autorité et les identifiants depuis Mosquitto, puis lance le rejeu à une vitesse de `6000`. Elle vérifie les **840 publications MQTT** et compare, dans l’ordre, les **840 messages reçus** avec les lignes du CSV. Dans InfluxDB, elle compare les **839 points de `mesures`** au CSV et vérifie que le relevé à **−500 W** produit un seul événement `valeur_impossible` au statut `invalide`, sans point dans `mesures` pour ce compteur à cet horodatage.

La recette vérifie aussi le marqueur de fin de chaque horodatage et compare leur nombre à celui des horodatages distincts du CSV, puis la présence d’une ouverture et d’une résolution pour le pic et pour le silence. Elle affiche leur horodatage UTC et leur `incident_id`, commun aux deux événements de chaque incident.

Pour publier directement, copier le certificat comme indiqué dans [Diagnostic MQTT](#diagnostic-mqtt) et définir les variables d’environnement `MQTT_CPT_B1_01_PASSWORD`, `MQTT_CPT_B1_02_PASSWORD` et `MQTT_CPT_B2_01_PASSWORD` avec les valeurs de la pile visée. Adapter `--port` au port TLS de cette pile. Le facteur `600` rejoue 10 minutes du CSV par seconde et `0` publie sans attente entre les relevés.

```powershell
.\.venv\Scripts\python.exe scripts\rejeu_complet.py --fichier $csv --hote localhost --port 28883 --cafile "$env:TEMP\smart-campus-mqtt-ca.crt" --vitesse 600
```

Conserver le CSV, sa plage UTC et la sortie de la recette avec le commit testé. Pour arrêter la pile de test en gardant ses volumes, exécuter `docker compose --env-file .env down`. Fermer la session PowerShell de recette pour retrouver les ports et le projet habituels.

### Réinitialiser la détection avant une démo

Arrêter le rejeu en cours et redémarrer Node-RED dans le projet Compose de la démo. Le redémarrage réinitialise l’état des alertes : le suivi en mémoire des compteurs, des pics, des silences et de l’horloge du CSV. Sans ce redémarrage, un nouveau rejeu d’une plage déjà jouée écrit les mesures, mais ne produit aucune alerte, et le nœud « Valider la mesure » passe au statut jaune.

Le healthcheck de Node-RED ne teste que son interface HTTP. Les relevés publiés avant son abonnement MQTT sont perdus. Attendre donc la ligne `Connected to broker` dans ses journaux avant de lancer le rejeu :

```powershell
$depuis = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
docker compose --env-file .env restart node-red
$limite = (Get-Date).AddSeconds(60)
while (-not (docker compose --env-file .env logs --since $depuis node-red | Select-String -Quiet 'Connected to broker')) {
    if ((Get-Date) -gt $limite) { throw "Node-RED n’est pas connecté à Mosquitto après 60 s." }
    Start-Sleep -Seconds 1
}
```

InfluxDB conserve les points et les événements déjà écrits. Rejouer le même CSV réécrit les mêmes points et événements aux mêmes dates, sans doublon. La recette `--complet` exige en revanche toujours une plage UTC vide dans InfluxDB : pour la relancer, démarrer une [pile de test](#isoler-les-données) avec des volumes vierges.

## Dépannage

### Points déjà présents dans InfluxDB

Le diagnostic MQTT republie les trois relevés et Node-RED peut les écrire en base. Si des points du premier horodatage existent déjà, générer un CSV à une autre minute et conserver le fichier utilisé, ou reprendre le test sur une [pile de test vierge](#isoler-les-données).

### Journaux et rechargement du flux

```powershell
# Afficher les 100 dernières lignes de journal de chaque service
docker compose logs --tail 100
```

Compose monte `flows/` en lecture seule. Au démarrage, Node-RED copie `flows/flows.json` vers `/data/flows-versioned.json` et, s’il est fourni, `flows/flows_cred.json` vers `/data/flows-versioned_cred.json`. Si le flux versionné est absent, Node-RED charge `/data/flows.json`. Après une modification du flux versionné, redémarrer Node-RED puis lancer le [test rapide](#test-rapide-33).

```powershell
# Redémarrer Node-RED pour recharger flows/flows.json
docker compose restart node-red
```

Le flux reçoit `MQTT_HOST`, `MQTT_PORT`, `MQTT_USERNAME`, `MQTT_PASSWORD` et `MQTT_CA_FILE` pour MQTT. Les écritures HTTP utilisent `INFLUXDB_URL`, `INFLUXDB_ORG`, `INFLUXDB_BUCKET` et `INFLUXDB_TOKEN`.

### Migration d’un ancien volume

Si un volume InfluxDB a déjà été initialisé avec l’organisation `smart-campus`, démarrer le service InfluxDB s’il est arrêté. Relever l’ID de cette organisation, la renommer par son ID et mettre à jour le profil CLI `default`.

```powershell
# Démarrer InfluxDB seul
docker compose up -d influxdb
# Lister les organisations et relever l’ID de smart-campus
docker compose exec -T influxdb influx org list
# Renommer l’organisation (remplacer 0123456789abcdef par l’ID relevé)
docker compose exec -T influxdb influx org update --id 0123456789abcdef --name smart_campus
# Faire pointer le profil CLI par défaut vers l’organisation renommée
docker compose exec -T influxdb influx config set --config-name default --org smart_campus
```

Renseigner `INFLUXDB_ORG=smart_campus` dans `.env`, puis relancer la plateforme et vérifier que le bucket est accessible dans l’organisation renommée.

```powershell
# Relancer toute la pile avec le .env corrigé
docker compose up -d --wait --wait-timeout 180
# Vérifier que le bucket smart_campus est visible dans l’organisation smart_campus
docker compose exec -T influxdb influx bucket list --org smart_campus --name smart_campus
```

### Arrêt de la plateforme

Pour arrêter la pile en conservant ses volumes, exécuter la commande suivante.

```powershell
# Arrêter et supprimer les conteneurs, en gardant les données
docker compose down
```

## Sécurité

Les échanges MQTT sont chiffrés avec TLS. Chaque compteur publie uniquement sur son sujet et Node-RED s’abonne avec un compte dédié. Les droits d’écriture dans InfluxDB et de lecture depuis Grafana sont distincts. InfluxDB reste accessible sur le réseau Docker de données, sans port publié sur l’hôte.

## Répartition du travail

| Nom | Périmètre |
|---|---|
| Filia Da Silva | Plateforme, sécurité MQTT, traitement Node-RED, tableau des incidents et intégration |
| Sandrine Angaye | Provisionnement Grafana et tableau de suivi des mesures |
| Fatoumata Sow | Jeux de test et procédure de recette |
