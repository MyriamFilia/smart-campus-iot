# Smart Campus — Contrat de données

**Référence pour l’implémentation et la recette du trinôme.** Cas A, supervision énergétique d’un bâtiment, et option D, sécurité réseau. Ce fichier décrit ce que le rejeu transmet, ce que Node-RED enregistre et ce que Grafana et la recette peuvent attendre.

## 1. Acquisition et stockage

Le rejeu lit le CSV du cas `energie`, puis publie les mesures vers Mosquitto. Node-RED valide et traite les messages, puis écrit dans InfluxDB 2.x. Grafana lit les données dans le bucket `smart_campus` avec Flux. Noms des services Compose `mosquitto`, `node-red`, `influxdb` et `grafana`. Depuis le réseau de données Docker, l’adresse proposée pour la base est `http://influxdb:8086`.

Le jeu du trinôme s’obtient avec le générateur du cas `energie`, la graine `1912061591` tirée au hasard par le groupe, une durée de 24 heures et un relevé attendu toutes les 5 minutes par compteur. Les horodatages absolus dépendent du moment de génération. Conserver le CSV utilisé avec les traces de la recette. La graine `42` et les relevés écrits à la main servent aux essais de développement.

Constats sur le jeu fourni par l’enseignante (`generer_donnees.py --cas energie`) :

- **Dates relatives à la génération.** Le fichier couvre les 24 heures qui précèdent le lancement du générateur. On le génère le jour du test, et la période choisie dans Grafana doit couvrir les dates du fichier, pas seulement « les dernières 24 h » du jour de la démonstration.
- **Dates non arrondies.** Les relevés sont espacés de 5 minutes à partir de la minute de génération, par exemple `22:12:00Z` puis `22:17:00Z`. Ils ne tombent pas forcément sur `:00`, `:05` ou `:15`. Les fenêtres de 15 minutes de la moyenne regroupent donc les relevés compris dans chaque fenêtre, sans supposer d’alignement.
- **Plusieurs messages au même instant.** Les trois compteurs partagent le même horodatage à chaque pas et sont rejoués à la suite.

## 2. Mesure reçue via MQTT

| Compteur | Bâtiment dans le JSON | Sujet MQTT autorisé |
|---|---|---|
| `cpt-b1-01` | `B1` | `campus/b1/energie/cpt-b1-01` |
| `cpt-b1-02` | `B1` | `campus/b1/energie/cpt-b1-02` |
| `cpt-b2-01` | `B2` | `campus/b2/energie/cpt-b2-01` |

Dans le sujet MQTT, le bâtiment est en minuscules. Le corps JSON contient les quatre clés ci-dessous, avec le bâtiment en majuscules. Le sujet et le corps doivent correspondre à la même ligne du tableau.

| Clé | Type | Sens |
|---|---|---|
| `horodatage` | Chaîne ISO 8601 UTC | Heure du relevé. Exemple `2026-12-08T10:00:00Z`. |
| `capteur` | Chaîne | Identifiant du compteur. |
| `batiment` | Chaîne | `B1` ou `B2`. |
| `puissance_w` | Nombre fini | Puissance électrique instantanée, en watts. |

Exemple publié sur `campus/b1/energie/cpt-b1-01` :

```json
{
  "horodatage": "2026-12-08T10:00:00Z",
  "capteur": "cpt-b1-01",
  "batiment": "B1",
  "puissance_w": 800.0
}
```

Destination d’un point valide dans InfluxDB :

| Série | Tags | Champs | Date du point |
|---|---|---|---|
| `mesures` | `capteur`, `batiment` | `puissance_w` en nombre flottant | Valeur de `horodatage` du relevé |

Node-RED écarte les messages dont l’identité ou la date est incohérente et consigne le motif. Une puissance physiquement impossible avec un compteur et une date identifiables produit un événement de validation. Elle est exclue de la série `mesures` et des calculs de moyenne.

## 3. Incidents et événements

| Série | Tags | Champs | Date du point |
|---|---|---|---|
| `incidents` | `capteur`, `batiment`, `type`, `incident_id` | `statut`, `detail`, en chaînes | Heure de l’événement dans la chronologie du rejeu |

`horodatage` dans les exemples représente la date du point InfluxDB. Grafana la lit dans `_time`. Pour un `pic` ou un `silence`, l’ouverture (`ouvert`) et la résolution (`resolu`) partagent le même `incident_id`. Les relevés intermédiaires ne déclenchent pas une nouvelle ouverture. Une `valeur_impossible` produit un événement unique au statut `invalide`.

Exemples pour un silence ouvert puis résolu sur le même compteur :

```json
[
  {"horodatage":"2026-12-08T10:20:00Z","capteur":"cpt-b1-01","batiment":"B1","type":"silence","incident_id":"silence-cpt-b1-01-20261208T1020Z","statut":"ouvert","detail":"Aucune mesure reçue depuis 20 minutes de rejeu"},
  {"horodatage":"2026-12-08T10:30:00Z","capteur":"cpt-b1-01","batiment":"B1","type":"silence","incident_id":"silence-cpt-b1-01-20261208T1020Z","statut":"resolu","detail":"Une nouvelle mesure du compteur a été reçue"}
]
```

| Cas | Déclenchement et résolution | Exemple de recette |
|---|---|---|
| `pic` | Ouvrir à la première mesure valide qui dépasse le seuil du compteur. Résoudre au premier retour au seuil ou en dessous. | Deux relevés valides au-dessus du seuil puis un relevé normal donnent une ouverture et une résolution. |
| `silence` | Après initialisation, suivre la dernière télémétrie cohérente de chaque compteur. Avancer le temps de référence avec les horodatages du rejeu. Un relevé de reprise cohérent résout l’incident. En cas de mesures au même instant, vérifier le silence après la prise en compte de ces mesures. | Dernier relevé à 10 h, autres compteurs actifs à 10 h 20, reprise à 10 h 30. Avec un délai de test de 20 min, attendre les deux événements illustrés ci-dessus. |
| `valeur_impossible` | Une puissance est impossible si elle est négative **ou** supérieure au plafond de validité. Enregistrer un événement avec le motif et la valeur observée. Ne pas écrire le point dans `mesures`. | Un relevé à `-500 W` produit `type=valeur_impossible`, `statut=invalide` et, par exemple, `detail="Puissance négative : -500 W"`. Un relevé très au-dessus du plafond produit le même type avec `detail="Puissance supérieure au plafond : <valeur> W"`. Dans les deux cas, la moyenne et l’échelle des courbes restent inchangées par ce point. |

### Paramètres de référence pour la graine `1912061591`

| Règle | Paramètre de recette | Justification |
|---|---|---|
| Pic | **6 000 W**, valeur initiale commune aux trois compteurs. Ouvrir strictement au-dessus, résoudre au seuil ou en dessous. | Sur 24 générations avec des heures de départ différentes, les mesures ordinaires atteignent au plus **5 648,8 W**. Les trois relevés du pic sont tous à **6 599,5 W** ou plus. |
| Silence | **20 minutes** sans relevé cohérent, selon l’horloge du rejeu. | Quatre pas de 5 minutes. Le trou observé entre deux relevés de `cpt-b2-01` est de **120 minutes**, soit 23 relevés manquants. |
| Valeur impossible | Puissance **strictement négative** ou **strictement supérieure à 20 000 W**. Appliquer ce contrôle avant celui du pic. | Ce plafond conserve les pics attendus et écarte aussi le cas contrôlé de dépassement du plafond. Le jeu du trinôme contient une valeur de **99 999 W** sur `cpt-b1-01`. |

Ces paramètres sont des valeurs de référence pour le rejeu de la graine 1912061591. Les scénarios unitaires peuvent charger un seuil de test différent s’il est indiqué dans leurs résultats. Le contrôle visuel d’un trou dans Grafana et l’ouverture d’un incident de silence sont deux vérifications distinctes.

Pour le silence, démarrer le suivi après le premier message cohérent de chaque compteur. Avancer sur le temps du CSV, après avoir pris en compte tous les messages d’un même horodatage. À chaque nouvelle reprise d’un compteur, clôturer l’incident ouvert avec son identifiant d’origine. Un arrêt complet fige l’horloge du rejeu. Le contrôle couvre donc le cas où les autres compteurs continuent d’émettre.

Sur un premier rejeu complet de la graine 1912061591, avec un jeu ou une plage de vérification isolés, attendre **841 relevés transmis**, **840 points dans `mesures`**, **un événement `valeur_impossible`**, **une ouverture et une résolution de pic** et **une ouverture et une résolution de silence**. Ces derniers résultats seront vérifiés après implémentation. Le test automatisé actuel vérifie uniquement le premier instant du CSV.

## 4. Ce que Grafana et la recette vérifient

| Livrable | Contrôle d’équipe |
|---|---|
| Tableau des mesures | Courbe en watts par compteur, moyenne des mesures valides par bâtiment sur des fenêtres de 15 minutes, dernier relevé par compteur. Pour le jeu d’exemple, retrouver `800 W` à la date UTC indiquée. |
| Tableau des incidents | Journal par date, compteur, bâtiment, type et statut. Pour le nombre d’incidents ouverts, prendre le dernier statut de chaque `incident_id`. L’exemple de silence passe d’un incident ouvert à zéro après la reprise. |
| Jeu de tests | Préparer dans `tests/fixtures/` des relevés normaux et des scénarios pour le pic, le silence et les valeurs impossibles. Tester séparément une puissance négative et une puissance supérieure au plafond de validité. Pour chaque valeur impossible, vérifier dans InfluxDB un événement `valeur_impossible` au statut `invalide` et l’absence de point dans `mesures` pour le même compteur au même horodatage UTC. Comparer les résultats attendus aux points enregistrés et aux tableaux. Noter le commit, les horaires et les preuves dans la recette. |
| Option D | Vérifier sur la pile du groupe qu’une publication autorisée passe en TLS avec le bon certificat et qu’une publication sur le sujet d’un autre compteur est refusée. Vérifier aussi les refus de connexion anonyme et de connexion avec une autorité de test incorrecte. Contrôler l’isolation et les ports exposés. |
| Reprise sur un environnement propre | Suivre le README pour recréer la configuration locale, lancer la pile et retrouver une mesure et les tableaux Grafana. Garder la preuve du résultat avec le commit testé. |

Pour la version finale, le compte de chaque compteur publie uniquement sur son sujet. Node-RED dispose d’un compte d’abonnement. Les mots de passe, les jetons et les clés privées restent locaux.

## 5. Noms partagés par Grafana, Compose et Node-RED

Ces noms sont écrits à l’identique dans `compose.yaml`, `.env.example`, le flux Node-RED et les fichiers de `grafana/`. Une différence d’une seule lettre suffit à laisser un panneau vide.

### Valeurs des tags dans InfluxDB

| Tag | Valeurs autorisées | Remarque |
|---|---|---|
| `batiment` | `B1`, `B2` | En majuscules, comme dans le JSON. Les minuscules sont réservées au sujet MQTT. |
| `capteur` | `cpt-b1-01`, `cpt-b1-02`, `cpt-b2-01` | Identique au JSON et au sujet MQTT. |

Les séries `mesures` et `incidents` utilisent les mêmes valeurs, pour que les filtres Grafana fonctionnent sur les deux tableaux.

### InfluxDB et accès de Grafana

| Élément | Valeur | Utilisé par |
|---|---|---|
| Organisation | `smart_campus` | Compose, Node-RED, source Grafana |
| Bucket | `smart_campus` | Compose, Node-RED, source Grafana |
| URL vue depuis Grafana | `http://influxdb:8086` | Source Grafana |
| Langage de requête | Flux | Source Grafana |
| Jeton de lecture | Fichier `/run/influx-read/token`, exposé à Grafana par la variable `INFLUXDB_READ_TOKEN` | `infra/influxdb/init-tokens.sh`, Compose, `infra/grafana/influxdb.yaml` |

Le jeton de Grafana donne uniquement la lecture du bucket `smart_campus`. InfluxDB le crée à sa première initialisation et l’écrit dans un volume partagé avec Grafana. Il n’apparaît ni dans le dépôt ni dans `.env`.

### Objets Grafana

| Objet | Nom affiché | UID |
|---|---|---|
| Source de données | `InfluxDB Smart Campus` | `influxdb-smart-campus` |
| Tableau des mesures (`grafana/dashboards/mesures.json`) | `Suivi énergétique` | `smart-campus-mesures` |
| Tableau des incidents (`grafana/dashboards/incidents.json`) | `Incidents` | `smart-campus-incidents` |

Les deux tableaux font référence à la source par son UID `influxdb-smart-campus`. Leurs filtres portent les noms de variables `batiment` et `capteur`.

Les tableaux s’affichent en UTC (fuseau `utc` dans le JSON), comme les horodatages du rejeu. La moyenne par bâtiment est calculée sur des fenêtres de 15 minutes et porte le libellé « moyenne des mesures » : ce n’est pas la puissance totale du bâtiment.

## 6. Relecture de la pull request

- **Filia** vérifie que les trois sujets MQTT, le stockage et la vue des incidents concordent avec ce contrat.
- **Sandrine** vérifie qu’elle dispose des noms des séries et champs nécessaires à ses graphiques et filtres.
- **Fatoumata** vérifie qu’elle peut fabriquer un scénario par anomalie et écrire le résultat attendu avant de lancer les tests.

Références : spécification des données fournie par l’enseignante, sections 3, 5 et 7.
