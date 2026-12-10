# smart-campus-iot
Projet Smart Campus · Supervision énergétique et sécurité MQTT  ·  

## Jeu de données du trinôme

Le projet utilise le cas `energie` et la graine `1912061591`, tirée au hasard par le trinôme selon la consigne de l’enseignante.
Pour générer le CSV de 24 heures, placer les ressources de la prof dans le
dossier voisin `smart-campus-ressources-prof`, puis lancer cette commande
depuis la racine du dépôt.

```powershell
python ..\smart-campus-ressources-prof\generer_donnees.py --cas energie --graine 1912061591 --sortie ..\smart-campus-ressources-prof\donnees-energie-groupe-1912061591.csv
```

Les horodatages du CSV sont en UTC et dépendent de la date de génération.
