# Preuves de recette — option D

- Exécution le `2026-12-11T16:49:21Z`.
- Dépôt `Smart-Campus-IOT`, branche `main`, commit `111f4819e1772b4220f4247afcf10b8751c3defb`.
- Projet Compose `smart-campus-grafana` avec le fichier principal `.env`. Les signatures Compose et les environnements effectifs de Mosquitto et d’InfluxDB correspondent à la configuration résolue. Les ACL et la configuration en service de Mosquitto correspondent aux fichiers de `main`.
- Point d’accès MQTT/TLS `127.0.0.1:8883`. Les publications QoS 1, non retenues, utilisent des messages de contrôle hors contrat de mesure. Le témoin est abonné aux deux sujets testés.

| Contrôle | Observation | Verdict |
|---|---|---|
| `cpt-b1-01` publie sur `campus/b1/energie/cpt-b1-01` avec la CA de la pile | PUBACK `0x00` (`Success`). Message reçu par le témoin. | Réussi |
| `cpt-b1-01` publie sur `campus/b1/energie/cpt-b1-02` | PUBACK `0x87` (`Not authorized`). Message absent côté témoin durant les deux secondes d’observation. | Réussi |
| Connexion anonyme avec la CA de la pile | CONNACK `0x87` (`Not authorized`). | Réussi |
| Connexion avec une CA de test indépendante | Vérification du certificat TLS refusée avant MQTT (OpenSSL `19`, `self-signed certificate in certificate chain`). | Réussi |
| Publication de port InfluxDB sur l’hôte | Aucune association de port dans la configuration Compose ni dans l’inspection du conteneur. InfluxDB est raccordé au réseau interne `smart-campus-grafana_data`. | Réussi |

Le contrôle d’accès négatif porte sur `cpt-b1-01` et le sujet de `cpt-b1-02`. Les volumes et les fichiers `.env` ont été conservés.
