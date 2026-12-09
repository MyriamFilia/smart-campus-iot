# Recette du rejeu énergie

Depuis la racine du dépôt, avec la pile Docker démarrée et les ressources de la prof dans le dossier voisin `smart-campus-ressources-prof`. Dans les commandes, utilise le fichier d’environnement de la pile. L’exemple ci-dessous correspond à un démarrage avec `.env.example`.

```powershell
if (-not (Test-Path .venv/Scripts/python.exe)) { python -m venv .venv }
& .venv/Scripts/python.exe -m pip install 'paho-mqtt>=2,<3'
& .venv/Scripts/python.exe tests/recette_rejeu.py --env-file .env.example --mqtt-seulement
& .venv/Scripts/python.exe tests/recette_rejeu.py --env-file .env.example
```

Les relevés de référence proviennent du premier instant du CSV fourni. Le test vérifie les trois identités à cet instant.

| Compte MQTT | Sujet | Heure UTC | Valeur |
|---|---|---|---|
| `cpt-b1-01` | `campus/b1/energie/cpt-b1-01` | `2026-12-07T22:32:00Z` | 859,5 W |
| `cpt-b1-02` | `campus/b1/energie/cpt-b1-02` | `2026-12-07T22:32:00Z` | 485,5 W |
| `cpt-b2-01` | `campus/b2/energie/cpt-b2-01` | `2026-12-07T22:32:00Z` | 978,7 W |

Le test exporte le certificat public de la CA de Mosquitto, puis passe à `rejeu.py` le port publié, `--cafile`, `--utilisateur` et le mot de passe correspondant. Chaque appel rejoue une seule ligne, à la suite des autres. Ce mode convient ici parce que le script de la prof utilise un compte par exécution et un identifiant client fixe, et que les trois lignes retenues partagent le même horodatage. L’abonné de recette vérifie le sujet et le JSON effectivement reçus.

Pour la recette complète, le flux de traitement doit être déployé, abonné en TLS à `mosquitto:8883` avec le compte `node-red` et capable d’écrire dans le bucket `smart_campus`. Le test interroge le bucket avec le jeton de lecture. Il vérifie la série `mesures`, le champ `puissance_w`, les tags `capteur` et `batiment` et l’égalité exacte de `_time` avec l’horodatage UTC du CSV. Le relevé doit être absent avant le rejeu, puis apparaître après celui-ci. Le test ne fait aucune écriture directe dans InfluxDB.

Si l’instant du CSV est déjà stocké, passe un autre fichier avec `--csv chemin/vers/donnees.csv`, généré à un nouvel instant à partir de la graine du groupe, ou utilise une pile de test vierge. Pour un rejeu complet qui teste aussi les silences, une adaptation pourra parcourir le CSV dans son ordre d’origine avec trois clients MQTT aux identifiants distincts et une seule horloge de rejeu.
