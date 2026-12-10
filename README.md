# smart-campus-iot
Projet Smart Campus · Supervision énergétique et sécurité MQTT  ·  

## Jeu de données du trinôme

Le projet utilise le cas `energie` et la graine `2867`, proposée par l’enseignante.
Pour générer le CSV de 24 heures, placer les ressources de la prof dans le
dossier voisin `smart-campus-ressources-prof`, puis lancer cette commande
depuis la racine du dépôt.

```powershell
python ..\smart-campus-ressources-prof\generer_donnees.py --cas energie --graine 2867 --sortie ..\smart-campus-ressources-prof\donnees-energie-groupe-2867.csv
```

Les horodatages du CSV sont en UTC et dépendent de la date de génération.
