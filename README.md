# smart-campus-iot
Projet Smart Campus · Supervision énergétique et sécurité MQTT  ·  

## Jeu de données du trinôme

Le projet utilise le cas `energie` et la graine officielle `3509`, attribuée par l’enseignante au groupe G8.
Pour générer le CSV de 24 heures, placer les ressources de la prof dans le
dossier voisin `smart-campus-ressources-prof`, puis lancer cette commande
depuis la racine du dépôt.

```powershell
python ..\smart-campus-ressources-prof\generer_donnees.py --cas energie --graine 3509 --sortie ..\smart-campus-ressources-prof\donnees-energie-groupe-3509.csv
```

Les horodatages du CSV sont en UTC et dépendent de la date de génération.

## Remise et soutenance

Le groupe G8 dépose une seule archive `Groupe_G8_SmartCampus.zip` sur Moodle au plus tard le **mercredi 16 décembre 2026**. L’archive contient le code, la configuration de démarrage, le README avec la procédure de rejeu, le schéma d’architecture et la répartition du travail. Exclure les mots de passe, les jetons d’accès, les clés secrètes et les fichiers `.env`.

La soutenance a lieu à **14 h 30** à distance. Connexion à **14 h 25** avec la plateforme prête, puis 15 minutes de présentation et de démonstration et 15 minutes de questions. Les trois membres participent. Prévoir des captures ou une courte vidéo en secours.

Sur le wiki Moodle, renseigner **cas A, supervision énergétique d’un bâtiment**, et **option D, sécurité réseau** si le choix n’a pas déjà été enregistré.
