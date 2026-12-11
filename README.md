# Smart Campus — Groupe G8

Supervision énergétique de trois compteurs répartis dans deux bâtiments et sécurisation des échanges MQTT. **Cas A — Supervision énergétique d’un bâtiment. Option D — Sécurité réseau.**

## Architecture

```mermaid
flowchart LR
    Rejeu["CSV et rejeu Python"] -->|"MQTT/TLS"| Mosquitto["Mosquitto"]
    Mosquitto -->|"MQTT/TLS"| NodeRed["Node-RED"]
    NodeRed -->|"Écriture HTTP"| InfluxDB["InfluxDB"]
    InfluxDB -->|"Requêtes Flux"| Grafana["Grafana"]
```

Node-RED valide les messages et écrit les mesures ou les incidents dans le bucket `smart_campus`. La mesure conserve l’horodatage UTC d’origine. Les formats MQTT, les champs InfluxDB et les résultats attendus sont décrits dans le [contrat de données](docs/contrat-donnees.md).

## Démarrer la plateforme

Prérequis : Docker Desktop en mode conteneurs Linux et Python 3. Exécuter les commandes PowerShell depuis la racine du dépôt.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Renseigner les identifiants locaux dans `.env` suivant le [guide d’infrastructure](infra/README.md). Les valeurs d’exemple servent au démarrage local. Les fichiers `.env`, les jetons et les clés privées restent hors du dépôt et de l’archive.

```powershell
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 180
docker compose ps
```

| Service | Accès avec les ports par défaut |
|---|---|
| Mosquitto | `mqtts://localhost:8883` |
| Node-RED | `http://localhost:1880` |
| Grafana | `http://localhost:3000` |
| InfluxDB | `http://influxdb:8086` sur le réseau Docker de données |

## Générer et vérifier les données

La **graine officielle du G8 est `3509`**. Extraire les ressources fournies par l’enseignante dans `smart-campus-ressources-prof`, à côté du dépôt, avec `generer_donnees.py` et `rejeu.py` à la racine de ce dossier.

```powershell
if (-not (Test-Path .venv\Scripts\python.exe)) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install 'paho-mqtt>=2,<3'
$csv = '..\smart-campus-ressources-prof\donnees-energie-groupe-3509.csv'
& .\.venv\Scripts\python.exe ..\smart-campus-ressources-prof\generer_donnees.py --cas energie --graine 3509 --sortie $csv
& .\.venv\Scripts\python.exe tests/recette_rejeu.py --env-file .env --csv $csv
```

Le [test automatisé](tests/README.md) prélève un relevé de chaque compteur au **premier instant du CSV**. Résultat attendu : **3/3 points dans InfluxDB**, avec les bonnes valeurs et l’heure UTC d’origine. Si les points de cet instant existent déjà en base, utiliser un CSV généré à un nouvel instant et conserver celui qui correspond aux preuves de recette.

Le jeu complet comporte **840 relevés**, dont **839 mesures valides** et **une valeur impossible de −500 W**. La procédure de rejeu sur 24 h et les preuves des alertes de pic et de silence seront ajoutées après validation. Les données de la graine `42` restent réservées aux essais de développement.

## Approfondissement — Sécurité réseau

Les échanges MQTT sont chiffrés avec TLS. Chaque compteur publie uniquement sur son sujet et Node-RED s’abonne avec un compte dédié. Les droits d’écriture dans InfluxDB et de lecture depuis Grafana sont distincts. InfluxDB reste accessible sur le réseau Docker de données, sans port publié sur l’hôte.

## Répartition du travail

| Membre | Lot |
|---|---|
| Filia Da Silva Grimaud | Plateforme, sécurité MQTT, traitement Node-RED, tableau des incidents et intégration. |
| Sandrine Angaye | Provisionnement Grafana et tableau de suivi des mesures. |
| Fatoumata Sow | Jeux de test et procédure de recette. |

## Remise et soutenance

Déposer une seule archive `Groupe_G8_SmartCampus.zip` sur Moodle au plus tard le **mercredi 16 décembre 2026**. Inclure le code, la configuration de démarrage, le README, le schéma d’architecture et la répartition du travail. Exclure les mots de passe, les jetons d’accès, les clés secrètes et les fichiers `.env`.

Le groupe G8 passe à **14 h 30** à distance. Connexion à **14 h 25** avec la plateforme prête, puis 15 minutes de présentation et de démonstration et 15 minutes de questions. Les trois membres participent. Prévoir des captures ou une courte vidéo de secours.

Sur le wiki Moodle, renseigner **cas A, supervision énergétique d’un bâtiment**, et **option D, sécurité réseau** si le choix n’a pas déjà été enregistré.
