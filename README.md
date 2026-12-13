# Smart Campus — Supervision énergétique

Supervision de la consommation électrique de trois compteurs répartis dans deux bâtiments. Les compteurs publient leurs relevés en MQTT chiffré par TLS. Node-RED valide chaque relevé, InfluxDB stocke les mesures et les incidents, et Grafana les affiche.

Groupe G8 : cas A (supervision énergétique) et option D (sécurité réseau).

**Graine utilisée : `3509`.** Elle produit le jeu de données de référence, généré et rejoué comme décrit dans [Générer les données](#générer-les-données).

## Architecture

![Architecture : le rejeu Python publie en MQTT/TLS vers Mosquitto, publié sur 127.0.0.1:8883. Node-RED, sur les réseaux mqtt et data, valide les relevés et écrit dans InfluxDB. Grafana lit InfluxDB sur le réseau interne data et est publié sur 127.0.0.1:3000.](docs/architecture.svg)

Node-RED valide les messages et écrit les mesures ou les incidents dans le bucket `smart_campus`. La mesure conserve l’horodatage UTC d’origine. Les formats MQTT, les champs InfluxDB et les résultats attendus sont décrits dans le [contrat de données](docs/contrat-donnees.md).

| Service | Image | Rôle | Réseaux | Port publié sur l’hôte |
|---|---|---|---|---|
| Mosquitto | `eclipse-mosquitto:2.0.23-openssl`, complétée par `infra/mosquitto/` | Broker MQTT : TLS, comptes et ACL | `mqtt` | `127.0.0.1:8883` |
| Node-RED | `nodered/node-red:4.1.18-22` | Validation, détection des anomalies, écriture dans InfluxDB | `mqtt`, `data` | `127.0.0.1:1880` |
| InfluxDB | `influxdb:2.8.0-alpine`, complétée par `infra/influxdb/` | Stockage des mesures et des incidents | `data` | aucun |
| Grafana | `grafana/grafana:12.4.16` | Tableaux de bord | `data`, `web` | `127.0.0.1:3000` |

Le réseau `data` est interne : InfluxDB n’est joignable que par Node-RED et Grafana. Les ports publiés écoutent uniquement sur `127.0.0.1`.

| Dossier | Contenu |
|---|---|
| `flows/` | Flux Node-RED de validation et d’écriture |
| `infra/` | Images et configuration de Mosquitto, InfluxDB, Node-RED et Grafana |
| `grafana/` | Provisionnement des tableaux de bord |
| `ressources/` | Simulateur de compteurs : génération du CSV et rejeu MQTT |
| `scripts/` | Rejeu complet du CSV énergie |
| `tests/` | Tests de bout en bout, jeux de test, fiche et checklist de recette |
| `docs/` | Contrat de données, schéma d’architecture, captures et preuves de recette |

## Prérequis

- Docker avec Docker Compose v2 : Docker Desktop sous Windows ou macOS, ou Docker Engine 25 ou plus récent avec le plugin Compose sous Linux.
- Python 3 avec le module `venv`. Sous Debian ou Ubuntu, installer le paquet `python3-venv`.

Les commandes ci-dessous sont écrites pour Windows PowerShell, où la procédure complète a été validée. Pour macOS et Linux, voir la [variante macOS et Linux](#variante-macos-et-linux). Exécuter toutes les commandes depuis la racine du dépôt.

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

Le healthcheck de Node-RED ne teste que son interface HTTP, et les relevés publiés avant son abonnement MQTT sont perdus. Avant chaque rejeu, la procédure attend donc la ligne `Connected to broker` dans le journal du conteneur Node-RED **en service**, lue depuis son heure de démarrage : une connexion d’un démarrage précédent ne compte pas. Définir la fonction suivante dans la session de recette, à refaire dans toute nouvelle session :

```powershell
# Attendre au plus 60 s l’abonnement MQTT de Node-RED depuis le démarrage de son conteneur actuel
function Wait-NodeRed {
    $id = docker compose ps -q node-red
    if (-not $id) { throw "Node-RED n’est pas démarré dans ce projet Compose : rejeu annulé." }
    $depuis = docker inspect --format '{{.State.StartedAt}}' $id
    $limite = (Get-Date).AddSeconds(60)
    while (-not (docker compose logs --since $depuis node-red | Select-String -Quiet 'Connected to broker')) {
        if ((Get-Date) -gt $limite) { throw "Node-RED n’est pas connecté à Mosquitto 60 s après son démarrage ($depuis) : rejeu annulé. Consulter docker compose logs node-red." }
        Start-Sleep -Seconds 1
    }
}
```

Les rejeux appellent `Wait-NodeRed` sur la même ligne : si l’attente expire, l’erreur arrête la ligne et le rejeu n’est pas lancé.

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
# Installer la version testée de paho-mqtt, utilisée par les scripts de rejeu et par le test
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# Choisir un nom de CSV daté à la minute, pour garder chaque jeu généré
$csv = "ressources\donnees-3509-$(Get-Date -Format yyyyMMdd-HHmm).csv"
# Générer 24 h de relevés, un toutes les 5 minutes par compteur
.\.venv\Scripts\python.exe ressources\generer_donnees.py --cas energie --graine 3509 --sortie $csv
```

Le générateur arrondit les horodatages à la minute. Deux générations dans la même minute donnent donc le même fichier, et une génération ultérieure crée un nouveau fichier sans toucher aux précédents. Git ignore les CSV générés dans `ressources/` : conserver celui du test réussi avec ses résultats. Lancer le test dans la même session PowerShell pour réutiliser `$csv`.

## Test rapide 3/3

Avec la pile démarrée, utiliser le fichier d’environnement de la pile.

```powershell
# Attendre l’abonnement de Node-RED, puis rejouer les trois premiers relevés du CSV et vérifier leur arrivée dans InfluxDB
Wait-NodeRed; .\.venv\Scripts\python.exe tests\recette_rejeu.py --env-file .env --csv $csv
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

Dans la même session PowerShell, réutiliser `$csv` du [jeu généré avec la graine 3509](#générer-les-données) et la fonction [`Wait-NodeRed`](#lancer-la-pile). Elle vise le projet isolé grâce à `COMPOSE_PROJECT_NAME`.

```powershell
Wait-NodeRed; .\.venv\Scripts\python.exe tests\recette_rejeu.py --complet --env-file .env --csv $csv
```

La recette récupère le certificat de l’autorité et les identifiants depuis Mosquitto, puis lance le rejeu à une vitesse de `6000`. Elle vérifie les **840 publications MQTT** et compare, dans l’ordre, les **840 messages reçus** avec les lignes du CSV. Dans InfluxDB, elle compare les **839 points de `mesures`** au CSV et vérifie que le relevé à **−500 W** produit un seul événement `valeur_impossible` au statut `invalide`, sans point dans `mesures` pour ce compteur à cet horodatage.

La recette vérifie aussi le marqueur de fin de chaque horodatage et compare leur nombre à celui des horodatages distincts du CSV, puis la présence d’une ouverture et d’une résolution pour le pic et pour le silence. Elle affiche leur horodatage UTC et leur `incident_id`, commun aux deux événements de chaque incident.

Vérifier ensuite les deux tableaux Grafana sur la même pile et avec le même CSV :

```powershell
.\.venv\Scripts\python.exe tests\verifier_grafana.py --env-file .env --csv $csv
```

Le [script](tests/verifier_grafana.py) lit les requêtes des panneaux provisionnés et les exécute par l’API Grafana, avec le compte administrateur de la pile. Il vérifie la source InfluxDB, les 839 points du panneau 01, chaque moyenne de 15 minutes du panneau 02 recalculée depuis le CSV, le dernier relevé du panneau 03, le passage du compteur d’incidents ouverts de 0 à 1 puis à 0 aux heures attendues (ouverture antérieure à la plage comprise), le journal, le filtre par incident limité à la fin de la plage, une saisie piégée et le filtre Bâtiment. Chaque contrôle réussi affiche une ligne `Grafana OK`.

Pour publier directement, copier le certificat comme indiqué dans [Diagnostic MQTT](#diagnostic-mqtt) et définir les variables d’environnement `MQTT_CPT_B1_01_PASSWORD`, `MQTT_CPT_B1_02_PASSWORD` et `MQTT_CPT_B2_01_PASSWORD` avec les valeurs de la pile visée. Adapter `--port` au port TLS de cette pile. Le facteur `600` rejoue 10 minutes du CSV par seconde et `0` publie sans attente entre les relevés.

```powershell
.\.venv\Scripts\python.exe scripts\rejeu_complet.py --fichier $csv --hote localhost --port 28883 --cafile "$env:TEMP\smart-campus-mqtt-ca.crt" --vitesse 600
```

Conserver le CSV, sa plage UTC et la sortie de la recette avec le commit testé. Pour arrêter la pile de test en gardant ses volumes, exécuter `docker compose --env-file .env down`. Fermer la session PowerShell de recette pour retrouver les ports et le projet habituels.

### Réinitialiser la détection avant une démo

Arrêter le rejeu en cours et redémarrer Node-RED dans le projet Compose de la démo. Le redémarrage réinitialise l’état des alertes : le suivi en mémoire des compteurs, des pics, des silences et de l’horloge du CSV. Sans ce redémarrage, un nouveau rejeu d’une plage déjà jouée écrit les mesures, mais ne produit aucune alerte, et le nœud « Valider la mesure » passe au statut jaune.

Les relevés publiés avant son abonnement MQTT sont perdus. Après le redémarrage, attendre cet abonnement avec la fonction [`Wait-NodeRed`](#lancer-la-pile) avant de lancer le rejeu. Elle lit le journal depuis le nouveau démarrage et s’arrête en erreur après 60 s :

```powershell
docker compose --env-file .env restart node-red; Wait-NodeRed
```

InfluxDB conserve les points et les événements déjà écrits. Rejouer le même CSV réécrit les mêmes points et événements aux mêmes dates, sans doublon. La recette `--complet` exige en revanche toujours une plage UTC vide dans InfluxDB : pour la relancer, démarrer une [pile de test](#isoler-les-données) avec des volumes vierges.

## Variante macOS et Linux

Les scripts Python et les fichiers Compose ne dépendent pas de Windows. Seule la syntaxe du shell change.

| Windows PowerShell | macOS et Linux (bash ou zsh) |
|---|---|
| `if (-not (Test-Path .env)) { Copy-Item .env.example .env }` | `[ -f .env ] \|\| cp .env.example .env` |
| `python -m venv .venv` | `python3 -m venv .venv` |
| `.\.venv\Scripts\python.exe` | `.venv/bin/python` |
| `$csv = "ressources\donnees-3509-$(Get-Date -Format yyyyMMdd-HHmm).csv"` | `csv="ressources/donnees-3509-$(date +%Y%m%d-%H%M).csv"` |
| `$env:NOM = 'valeur'` | `export NOM=valeur` |
| `$env:TEMP\smart-campus-mqtt-ca.crt` | `"${TMPDIR:-/tmp}/smart-campus-mqtt-ca.crt"` |

Les commandes `docker compose` sont identiques. Le hash Node-RED se génère avec la même commande, sans la précaution sur le BOM propre à PowerShell.

```bash
# Configuration locale, puis remplacer chaque valeur a-remplacer-… dans .env
[ -f .env ] || cp .env.example .env
docker compose run --rm --no-deps --entrypoint node-red node-red admin hash-pw
# Démarrer la pile
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 180
# Attendre au plus 60 s l’abonnement MQTT de Node-RED depuis le démarrage de son conteneur actuel
attendre_node_red() {
  id=$(docker compose ps -q node-red)
  [ -n "$id" ] || { echo "Node-RED n’est pas démarré dans ce projet Compose : rejeu annulé." >&2; return 1; }
  depuis=$(docker inspect --format '{{.State.StartedAt}}' "$id")
  limite=$((SECONDS + 60))
  until docker compose logs --since "$depuis" node-red | grep -q 'Connected to broker'; do
    [ "$SECONDS" -lt "$limite" ] || { echo "Node-RED n’est pas connecté à Mosquitto 60 s après son démarrage ($depuis) : rejeu annulé. Consulter docker compose logs node-red." >&2; return 1; }
    sleep 1
  done
}
# Environnement Python et jeu de la graine 3509
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
csv="ressources/donnees-3509-$(date +%Y%m%d-%H%M).csv"
.venv/bin/python ressources/generer_donnees.py --cas energie --graine 3509 --sortie "$csv"
# Test rapide 3/3, lancé seulement si Node-RED est abonné
attendre_node_red && .venv/bin/python tests/recette_rejeu.py --env-file .env --csv "$csv"
```

Recette complète sur une pile isolée, dans le même terminal :

```bash
export COMPOSE_PROJECT_NAME="smart-campus-recette-$(date +%Y%m%d%H%M%S)" MQTT_TLS_PORT=28883 NODE_RED_PORT=21880 GRAFANA_PORT=23000
docker compose --env-file .env up -d --build --wait --wait-timeout 180
# Chaque étape ne part que si la précédente a réussi
attendre_node_red &&
  .venv/bin/python tests/recette_rejeu.py --complet --env-file .env --csv "$csv" &&
  .venv/bin/python tests/verifier_grafana.py --env-file .env --csv "$csv"
```

Réinitialiser la détection avant une démo, avec la même fonction d’attente (code de sortie non nul si Node-RED ne se reconnecte pas) :

```bash
docker compose --env-file .env restart node-red && attendre_node_red
```

**Ce qui a été testé.** La procédure Windows a été validée de bout en bout sur un clone propre du commit `111f481`. Les commandes en syntaxe bash (`docker compose`, variables exportées, hash Node-RED) ont été exécutées sous Windows avec Git Bash. Sous Linux, un conteneur Debian (Python 3.12, x86_64) relié au réseau `mqtt` de la pile a installé `requirements.txt` dans un environnement `venv`, généré le jeu 3509 et rejoué ses 840 relevés avec `scripts/rejeu_complet.py` : 839 mesures et 5 événements conformes. L’attente de l’abonnement de Node-RED (`Wait-NodeRed` et `attendre_node_red`) a été testée sous Windows PowerShell et Git Bash, sur `c7659ff` : rejeu lancé sur une pile prête ; arrêt au bout de 60 s quand la seule connexion du journal date d’un démarrage précédent ; arrêt immédiat quand Node-RED est arrêté. La réinitialisation avant une démo, qui appelle la même fonction après le redémarrage, réussit sur une pile saine et s’arrête en erreur, avec un code non nul en bash, quand Mosquitto est arrêté. Dans Git Bash, le bloc de recette complète ne lance ni `--complet` ni `verifier_grafana.py` si l’attente échoue, ni `verifier_grafana.py` si `--complet` échoue. Sous PowerShell, le test rapide et la recette complète ont réussi avec l’attente, chacun sur une pile neuve.

## Détection d’anomalies

Le nœud Node-RED « Valider la mesure » applique trois règles. Les seuils viennent de l’observation des données, détaillée dans le [contrat de données](docs/contrat-donnees.md#paramètres-de-référence-pour-la-graine-3509).

| Situation | Déclenchement | Fin | Justification |
|---|---|---|---|
| Pic (`pic`) | Première mesure valide strictement au-dessus de **6 000 W** | Premier retour à 6 000 W ou moins : `resolu` | Les mesures ordinaires atteignent au plus 5 025,5 W sur 24 générations ; les relevés du pic atteignent au moins 8 841,8 W |
| Silence (`silence`) | Aucun relevé cohérent du compteur depuis au moins **20 minutes** du CSV | Premier relevé cohérent du compteur : `resolu` | Quatre pas de 5 minutes ; le trou de `cpt-b2-01` dure 125 minutes |
| Valeur impossible (`valeur_impossible`) | Puissance négative ou supérieure à `PLAFOND_W` (20 000 W) | Événement unique au statut `invalide` | Le point est écarté de `mesures` et ne déforme pas les moyennes |

```text
Normal ──(pic : mesure > 6 000 W | silence : 20 min sans relevé)──▶ Ouvert
Ouvert ──(pic : mesure ≤ 6 000 W | silence : nouveau relevé)──────▶ Résolu ──▶ Normal
          même incident_id pour l’ouverture et la résolution

Relevé dont la puissance est < 0 ou > PLAFOND_W
  └──▶ événement valeur_impossible (statut invalide), point écarté de mesures
```

**Horloge de référence.** Le rejeu accélère le temps : à la vitesse `6000`, 24 h de relevés passent en une quinzaine de secondes. Le silence se mesure donc sur les horodatages du CSV, pas sur l’horloge de la machine. Node-RED attend le marqueur `fin-instant=1` du dernier relevé de chaque horodatage avant d’évaluer les absences (voir [Rejeu complet sur 24 h](#rejeu-complet-sur-24-h)).

**Une alerte par situation.** Node-RED garde l’état de chaque compteur. L’ouverture crée un `incident_id` que la résolution reprend. Les relevés suivants d’un même pic ou d’un même silence n’ouvrent pas de nouvel incident. Les événements sont écrits dans la série `incidents` et affichés dans le [tableau des incidents](#tableau-des-incidents).

Avec la graine 3509, la recette attend 840 relevés transmis, 839 mesures, un pic ouvert puis résolu sur `cpt-b1-02`, une valeur impossible à −500 W sur `cpt-b1-01` et un silence ouvert puis résolu sur `cpt-b2-01`. Les heures dépendent de la minute de génération du CSV.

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

- Les secrets restent dans `.env`, ignoré par Git. `.env.example` ne contient que des valeurs `a-remplacer-…`.
- Au premier démarrage, Mosquitto génère une autorité de démonstration et un certificat serveur pour `mosquitto`, `localhost` et `127.0.0.1`. Les clés privées restent dans le volume `mosquitto-data`. Seul le certificat public de l’autorité est partagé, en lecture seule.
- À chaque démarrage, Mosquitto crée son fichier de mots de passe hachés à partir des variables d’environnement. Aucun mot de passe n’est inscrit dans l’image.
- InfluxDB crée deux jetons distincts : écriture du bucket pour Node-RED, lecture pour Grafana. Chacun est transmis par un volume monté en lecture seule.
- L’éditeur Node-RED est protégé par un mot de passe stocké sous forme de hash bcrypt. Les identifiants du flux sont chiffrés avec `NODE_RED_CREDENTIAL_SECRET`.

## Approfondissement : sécurité réseau (option D)

| Mesure | Mise en œuvre |
|---|---|
| Chiffrement | MQTT uniquement en TLS sur le port 8883 ; aucun écouteur MQTT en clair |
| Authentification | `allow_anonymous false` ; un compte par compteur et un compte `node-red` |
| Contrôle d’accès | [ACL](infra/mosquitto/acl) : chaque compteur écrit seulement sur son sujet ; `node-red` lit les trois sujets |
| Isolation | Réseaux `mqtt`, `data` (interne) et `web` ; InfluxDB n’est joignable que par Node-RED et Grafana |
| Exposition minimale | Ports publiés sur `127.0.0.1` uniquement ; aucun port pour InfluxDB |

Résultats sur `main` au commit `111f481` ([rapport](docs/preuves/option-d-main-111f481.md)) :

| Essai | Attendu | Observé |
|---|---|---|
| `cpt-b1-01` publie sur son sujet avec l’autorité de la pile | Publication acceptée | PUBACK `0x00` (`Success`), message reçu |
| `cpt-b1-01` publie sur le sujet de `cpt-b1-02` | Publication refusée | PUBACK `0x87` (`Not authorized`), message absent |
| Connexion anonyme | Connexion refusée | CONNACK `0x87` (`Not authorized`) |
| Connexion avec une autre autorité de certification | Connexion TLS refusée | Vérification du certificat en échec |
| Ports publiés | 8883, 1880 et 3000 sur `127.0.0.1`, aucun pour InfluxDB | Conforme |

## Tests

| Test | Commande ou preuve | Ce qu’il vérifie |
|---|---|---|
| Fonctions du flux | `docker compose run --rm --no-deps --entrypoint node node-red /opt/smart-campus/flows/valider.test.js` | Validation des relevés, seuils exacts (6 000 W, 20 min), marqueur `fin-instant`, absence de doublons, relevé tardif |
| Test rapide 3/3 | [Test rapide 3/3](#test-rapide-33) | Transport MQTT/TLS et écriture dans InfluxDB avec l’horodatage d’origine |
| Recette complète 3509 | [Lancer la recette complète](#lancer-la-recette-complète) ; [sortie sur un clone propre de `111f481`](docs/preuves/recette-complet-3509-main-111f481.log) | 840 relevés dans l’ordre, 288 marqueurs, 839 mesures, 5 événements |
| Option D | [Rapport](docs/preuves/option-d-main-111f481.md) | Les quatre essais et les ports publiés |
| Tableaux Grafana | [`tests/verifier_grafana.py`](tests/verifier_grafana.py), après la recette complète | Requêtes des panneaux provisionnés comparées au CSV et aux incidents attendus |
| Tableau « Suivi énergétique » | [Validation](docs/validation-suivi-energetique.md) | Courbes, moyennes par bâtiment, dernier relevé, pic et silence |
| Tableau « Incidents » | Captures ci-dessous | Silence ouvert puis résolu, courbe ouverte depuis le journal |
| Jeux de test | [`tests/fixtures/`](tests/fixtures/) et [fiche de recette énergie](tests/recette_energie.md) | Mesures normales, pic au seuil de 6 000 W, silence et ses cas limites, valeurs impossibles à −500 W et 25 000 W |
| Recette finale | [Checklist](tests/procedure-recette.md) | Recette de bout en bout sur une pile isolée, avec le résultat observé de chaque contrôle |

Le test des fonctions du flux s’exécute dans l’image Node-RED de la pile et ne demande pas Node.js sur le poste.

| Silence ouvert, plage 17:00 → 18:00 UTC | Silence résolu, plage 17:00 → 18:40 UTC |
|---|---|
| ![Compteur à 1 et silence de cpt-b2-01 ouvert à 16:53](docs/captures/incidents-1-silence-ouvert.png) | ![Compteur à 0, silence résolu à 18:38](docs/captures/incidents-2-silence-resolu.png) |

[Courbe de `cpt-b2-01` ouverte depuis le journal](docs/captures/incidents-3-courbe-silence.png) : aucune mesure entre 16:33 et 18:38 UTC. Ces captures viennent d’un rejeu de la graine 3509 dont le premier relevé est daté du `2026-12-10T04:18:00Z`.

## Choix techniques et limites

**Choix**

- Mosquitto, Node-RED, InfluxDB 2 (Flux) et Grafana, l’architecture proposée par l’énoncé, avec des images à version fixée.
- L’horloge du rejeu plutôt que celle de la machine : le silence se mesure sur le temps des relevés malgré l’accélération.
- Un rejeu dédié, `scripts/rejeu_complet.py` : trois identités MQTT comme de vrais compteurs, ordre global du CSV et marqueur MQTT 5 de fin d’horodatage. Le script du cours, `ressources/rejeu.py`, publie avec une seule identité à la fois en MQTT 3.1.1.
- Des événements enregistrés dans InfluxDB (série `incidents`) plutôt que des alertes Grafana : l’historique des ouvertures et des résolutions reste consultable et vérifiable par la recette.

**Limites**

- L’état des alertes est en mémoire dans Node-RED. Un redémarrage le réinitialise. Sans ce redémarrage, un nouveau rejeu d’une plage déjà jouée n’ouvre aucune alerte.
- Le silence est relatif : si tous les compteurs s’arrêtent, l’horloge du rejeu se fige et aucun silence n’est détecté.
- Sans le marqueur MQTT 5 `fin-instant=1` (test rapide, `ressources/rejeu.py`), les silences ne sont pas évalués.
- Les seuils (6 000 W, 20 min, 20 000 W) sont fixés pour la graine 3509 et communs aux trois compteurs.
- L’autorité de certification est générée localement pour la démonstration. Grafana et Node-RED restent en HTTP, accessibles seulement sur `127.0.0.1`.
- La session MQTT de Node-RED n’est pas persistante : les relevés publiés avant son abonnement sont perdus.
- Les alertes sont visibles dans Grafana et enregistrées en base, sans notification externe.

**Pistes d’amélioration**

- Conserver l’état des alertes dans un stockage de contexte persistant de Node-RED, pour qu’un redémarrage ne le perde pas.
- Régler les seuils par compteur plutôt qu’une valeur commune.
- Envoyer une notification externe, par exemple une alerte Grafana par e-mail, à l’ouverture d’un incident.
- Lancer `flows/valider.test.js` dans une intégration continue à chaque pull request.

## Répartition du travail

| Membre | Périmètre |
|---|---|
| Filia Da Silva Grimaud | Plateforme, sécurité MQTT, traitement Node-RED, détection des anomalies, tableau des incidents et intégration |
| Sandrine Angaye | Provisionnement Grafana et tableau « Suivi énergétique » |
| Fatoumata Sow | Contrat de données, jeux de test et procédure de recette |

Le détail des fichiers et des pull requests figure dans [CONTRIBUTIONS.md](CONTRIBUTIONS.md).

## Sources

- Ressources : `ressources/generer_donnees.py`, `ressources/rejeu.py` et `ressources/Specification_des_donnees.md`.
- Mosquitto, configuration et ACL : <https://mosquitto.org/man/mosquitto-conf-5.html>
- Node-RED : <https://nodered.org/docs/>
- InfluxDB 2 et Flux : <https://docs.influxdata.com/influxdb/v2/>
- Grafana, provisionnement des sources et des tableaux : <https://grafana.com/docs/grafana/latest/administration/provisioning/>
- paho-mqtt (client Python) : <https://eclipse.dev/paho/files/paho.mqtt.python/html/>
- MQTT 5, propriétés utilisateur : <https://docs.oasis-open.org/mqtt/mqtt/v5.0/mqtt-v5.0.html>
- Docker Compose, contrôles de santé : <https://docs.docker.com/reference/compose-file/services/#healthcheck>
