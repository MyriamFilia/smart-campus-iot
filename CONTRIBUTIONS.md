# Déclaration des contributions

Groupe G8 : cas A (supervision énergétique), option D (sécurité réseau), graine `3509`.

## Membres et périmètre

| Membre | Nom d’auteur dans l’historique Git | Périmètre |
|---|---|---|
| Filia Da Silva Grimaud | `MyriamFilia`, `Filia` | Plateforme Docker Compose, sécurité MQTT (TLS, comptes, ACL, isolation), flux Node-RED, détection des pics et des silences, rejeu complet, tableau Grafana des incidents, intégration et relecture des PR |
| Sandrine Angaye | `Sandrine ANGAYE`, `Angaye` | Source de données et provisionnement Grafana, tableau « Suivi énergétique », validation de ce tableau sur la graine 3509 |
| Fatoumata Sow | `fatoumata0802` | Contrat de données et procédure de recette, jeux de test, fiche de recette et procédure de démarrage |

## Pull requests

| PR | Autrice | Contenu | État |
|---|---|---|---|
| #1 | Filia Da Silva Grimaud | Contrat de données initial et `.gitignore` | Fusionnée |
| #2 | Sandrine Angaye | Noms partagés par Grafana dans le contrat | Fusionnée |
| #3 | Sandrine Angaye | Contrat précisé d’après le jeu de données fourni | Fusionnée |
| #4 | Filia Da Silva Grimaud | Raccordement de Node-RED à MQTT/TLS et à InfluxDB | Fusionnée |
| #5 | Filia Da Silva Grimaud | Plateforme Docker Compose et recette automatisée du rejeu MQTT | Fusionnée |
| #6 | Fatoumata Sow | Jeux de test et fiche de recette énergie | Remplacée par #20 |
| #7 | Fatoumata Sow | Procédure de démarrage et de rejeu de recette | Remplacée par #21 |
| #8 | Sandrine Angaye | Provisionnement automatique des tableaux Grafana | Fusionnée |
| #9 | Fatoumata Sow | Clarification du contrat et de la recette | Fusionnée |
| #10 | Sandrine Angaye | Tableau « Suivi énergétique » (`grafana/dashboards/mesures.json`) | Fusionnée |
| #11 | Fatoumata Sow | Documentation de la graine du jeu énergie | Fusionnée |
| #12 | Filia Da Silva Grimaud | Documentation finale du contrat et intégration des ressources de rejeu | Fusionnée |
| #13 | Filia Da Silva Grimaud | Textes neutres dans le flux et le contrat | Fusionnée |
| #14 | Filia Da Silva Grimaud | Rejeu complet de la graine 3509 et recette `--complet` | Fusionnée |
| #15 | Sandrine Angaye | Validation du tableau « Suivi énergétique » sur la graine 3509 | Fusionnée |
| #16 | Filia Da Silva Grimaud | Détection des pics et des silences pendant le rejeu | Fusionnée |
| #17 | Filia Da Silva Grimaud | Tableau Grafana des incidents | Fusionnée |
| #18 | Filia Da Silva Grimaud | Délai de démarrage de Grafana sur une pile neuve | Fusionnée |
| #19 | Filia Da Silva Grimaud | Documentation finale : README, contributions, schéma et preuves | Fusionnée |
| #20 | Fatoumata Sow | Jeux de test (`tests/fixtures/`) et fiche de recette énergie | Fusionnée |
| #21 | Fatoumata Sow | Checklist de recette finale (`tests/procedure-recette.md`) | Fusionnée |
| #22 | Filia Da Silva Grimaud | Vérification automatique des tableaux Grafana (`tests/verifier_grafana.py`) | Fusionnée |
| #23 | Filia Da Silva Grimaud | Attente de l’abonnement de Node-RED avant les rejeux de recette | Fusionnée |
| #24 | Filia Da Silva Grimaud | Mise à jour des contributions | Fusionnée |
| #25 | Filia Da Silva Grimaud | Documentation des tests et pistes d’amélioration | Fusionnée |
| #26 | Fatoumata Sow | Recette finale, journaux et captures Grafana (`docs/preuves/recette-finale-279dcd2/`) | Fusionnée |

Les fichiers `ressources/generer_donnees.py`, `ressources/rejeu.py` et `ressources/Specification_des_donnees.md` proviennent des ressources du cours. Ils ont été ajoutés au dépôt pour rendre le rejeu reproductible.
