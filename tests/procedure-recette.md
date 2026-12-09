# Procédure de démarrage et de rejeu — Smart Campus

## 1. Démarrer les services sur Windows

Prévoir Docker Desktop en mode conteneurs Linux et Python 3. Ouvrir
PowerShell dans le dossier du projet, là où se trouve `compose.yaml`.

```powershell
docker version
python --version
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 180
```

`docker version` doit afficher les sections `Client` et `Server`.
Si `docker compose config --quiet` ne renvoie aucune erreur, la
configuration peut être utilisée. Le fichier `.env` reste local.

Le démarrage est validé quand Mosquitto, InfluxDB, Node-RED et Grafana
affichent tous l’état `Healthy`. Le premier démarrage peut prendre
quelques minutes pour télécharger et construire les images.

## 2. Préparer le CSV d’essai

Extraire les ressources de la prof dans un dossier `smart-campus-ressources-prof`
situé à côté du dossier du projet. Les fichiers `generer_donnees.py` et `rejeu.py`
doivent se trouver directement dans ce dossier.

Depuis la racine du projet, exécuter les commandes suivantes.

```powershell
if (-not (Test-Path .venv\Scripts\python.exe)) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install 'paho-mqtt>=2,<3'
& .\.venv\Scripts\python.exe ..\smart-campus-ressources-prof\generer_donnees.py --cas energie --graine 42 --sortie ..\smart-campus-ressources-prof\donnees-energie-exemple-graine-42.csv
```

La graine 42 sert à l’essai. Pour la recette finale, utiliser la graine
attribuée au groupe. Les horodatages du CSV dépendent du moment où le fichier
est généré. Conserver le CSV utilisé avec les traces de l’essai.

## 3. Lancer le rejeu et conserver la preuve

Depuis la racine du projet, avec les services démarrés, exécuter :

```powershell
& .\.venv\Scripts\python.exe .\tests\recette_rejeu.py --env-file .env
```

Le test réussit si la sortie affiche trois lignes `MQTT/TLS OK` suivies
de trois lignes `InfluxDB OK`. Vérifier que les compteurs, les valeurs
et l’horodatage UTC correspondent au premier instant du CSV.

Conserver la sortie du terminal avec la révision testée, la graine
utilisée et le nom du CSV. Pour utiliser un autre fichier, ajouter
`--csv chemin\vers\donnees.csv` à la commande. Si les relevés du premier
instant sont déjà dans InfluxDB, générer un nouveau CSV avec un autre
horodatage avant de relancer le test.

Ce rejeu vérifie un relevé par compteur. Les mesures impossibles, les
pics et les silences ont leurs propres scénarios dans la fiche de recette.
