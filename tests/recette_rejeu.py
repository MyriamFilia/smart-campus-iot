#!/usr/bin/env python3
"""Rejoue les trois premiers relevés d’un CSV et vérifie leur arrivée dans InfluxDB."""

import argparse
import csv
import json
import math
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from queue import Empty, Queue

import paho.mqtt.client as mqtt


RACINE = Path(__file__).resolve().parents[1]
RESSOURCES = RACINE / "ressources"
COMPTEURS = {
    "cpt-b1-01": ("B1", "MQTT_CPT_B1_01_PASSWORD"),
    "cpt-b1-02": ("B1", "MQTT_CPT_B1_02_PASSWORD"),
    "cpt-b2-01": ("B2", "MQTT_CPT_B2_01_PASSWORD"),
}
COLONNES = ("horodatage", "capteur", "batiment", "puissance_w")


def executer(commande, entree=None):
    resultat = subprocess.run(
        commande,
        cwd=RACINE,
        input=entree,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    if resultat.returncode:
        raise RuntimeError(resultat.stderr.strip() or f"Code de sortie {resultat.returncode}")
    return resultat.stdout.rstrip("\r\n")


def lire_echantillon(chemin):
    with chemin.open(newline="", encoding="utf-8-sig") as fichier:
        lecteur = csv.DictReader(fichier)
        if set(lecteur.fieldnames or []) != set(COLONNES):
            raise ValueError(f"{chemin} doit être un CSV du cas énergie.")
        premiere = next(lecteur, None)
        if premiere is None:
            raise ValueError(f"CSV vide : {chemin}")
        horodatage = premiere["horodatage"]
        lignes = [premiere]
        for ligne in lecteur:
            if ligne["horodatage"] != horodatage:
                break
            lignes.append(ligne)
    instant = datetime.strptime(horodatage, "%Y-%m-%dT%H:%M:%SZ")
    if len(lignes) != len(COMPTEURS) or {ligne["capteur"] for ligne in lignes} != set(COMPTEURS):
        raise ValueError("Le premier instant doit contenir une mesure par compteur.")
    for ligne in lignes:
        puissance = float(ligne["puissance_w"])
        if ligne["batiment"] != COMPTEURS[ligne["capteur"]][0] or not math.isfinite(puissance) or puissance < 0:
            raise ValueError(f"Relevé de départ invalide pour {ligne['capteur']}.")
    return instant, lignes


def verifier_mqtt(compose, rejeu, dossier, lignes):
    ca = dossier / "ca.crt"
    executer([*compose, "cp", "mosquitto:/mqtt-ca/ca.crt", str(ca)])
    adresse = executer([*compose, "port", "mosquitto", "8883"])
    hote, port = adresse.splitlines()[0].rsplit(":", 1)

    def mot_de_passe(variable):
        return executer([*compose, "exec", "-T", "mosquitto", "printenv", variable])

    attendus = {
        f"campus/{ligne['batiment'].lower()}/energie/{ligne['capteur']}": {
            **ligne, "puissance_w": float(ligne["puissance_w"])
        }
        for ligne in lignes
    }
    abonnement = Queue()
    messages = Queue()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def connexion(client, userdata, flags, raison, proprietes):
        if raison.is_failure:
            abonnement.put(str(raison))
        else:
            client.subscribe([(sujet, 1) for sujet in attendus])

    def souscription(client, userdata, identifiant, raisons, proprietes):
        abonnement.put(", ".join(str(raison) for raison in raisons if raison.is_failure))

    def reception(client, userdata, message):
        if not message.retain:
            messages.put((message.topic, message.payload))

    client.username_pw_set("node-red", mot_de_passe("MQTT_NODE_RED_PASSWORD"))
    client.tls_set(ca_certs=str(ca))
    client.on_connect = connexion
    client.on_subscribe = souscription
    client.on_message = reception
    client.connect(hote, int(port))
    client.loop_start()
    try:
        erreur = abonnement.get(timeout=8)
        if erreur:
            raise RuntimeError(f"Abonnement MQTT refusé : {erreur}")
        # Le script fourni reçoit ses arguments par stdin pour garder les mots de passe hors de la ligne de commande.
        lanceur = "import json, runpy, sys; sys.argv = json.load(sys.stdin); runpy.run_path(sys.argv[0], run_name='__main__')"
        for ligne in lignes:
            capteur = ligne["capteur"]
            sous_csv = dossier / f"{capteur}.csv"
            with sous_csv.open("w", newline="", encoding="utf-8") as fichier:
                redacteur = csv.DictWriter(fichier, fieldnames=COLONNES)
                redacteur.writeheader()
                redacteur.writerow(ligne)
            arguments = [
                str(rejeu), "--fichier", str(sous_csv), "--hote", hote, "--port", port,
                "--cafile", str(ca), "--vitesse", "0", "--utilisateur", capteur,
                "--mot-de-passe", mot_de_passe(COMPTEURS[capteur][1]),
            ]
            executer([sys.executable, "-c", lanceur], json.dumps(arguments))

        recus = set()
        limite = time.monotonic() + 8
        while recus != set(attendus):
            sujet, corps = messages.get(timeout=max(0, limite - time.monotonic()))
            if json.loads(corps) == attendus[sujet]:
                recus.add(sujet)
                print(f"MQTT/TLS OK  {sujet}  {attendus[sujet]['horodatage']}", flush=True)
    except Empty as erreur:
        raise RuntimeError("Réception MQTT incomplète dans le délai de la recette.") from erreur
    finally:
        client.disconnect()
        client.loop_stop()


def lire_influx(compose, instant):
    debut = instant.strftime("%Y-%m-%dT%H:%M:%SZ")
    fin = (instant + timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    capteurs = " or ".join(f'r.capteur == "{capteur}"' for capteur in COMPTEURS)
    requete = (
        f'from(bucket: "smart_campus") |> range(start: {debut}, stop: {fin})'
        f' |> filter(fn: (r) => r._time == {debut} and r._measurement == "mesures"'
        f' and r._field == "puissance_w" and ({capteurs}))'
        ' |> keep(columns: ["_time", "_value", "capteur", "batiment"]) |> group()'
    )
    sortie = executer(
        [*compose, "exec", "-T", "influxdb", "sh", "-ec",
         'influx query --host http://127.0.0.1:8086 --org "$DOCKER_INFLUXDB_INIT_ORG" '
         # --token= : un jeton commençant par « - » ferait écrire un avertissement dans la sortie CSV.
         '--token="$(cat /run/influx-read/token)" --raw "$(cat)"'],
        requete,
    )
    return list(csv.DictReader(ligne for ligne in sortie.splitlines() if ligne and not ligne.startswith("#")))


def verifier_influx(compose, instant, lignes):
    attendus = {(ligne["capteur"], ligne["batiment"], float(ligne["puissance_w"])) for ligne in lignes}
    limite = time.monotonic() + 15
    while True:
        points = lire_influx(compose, instant)
        recus = {(point["capteur"], point["batiment"], float(point["_value"])) for point in points}
        if len(points) == len(attendus) and recus == attendus:
            for point in points:
                print(f"InfluxDB OK  {point['capteur']}  {point['batiment']}  {point['_time']}  {point['_value']} W")
            return
        if time.monotonic() >= limite:
            raise RuntimeError(f"InfluxDB : {len(points)}/{len(attendus)} points à la date UTC du CSV, obtenus {sorted(recus)}.")
        time.sleep(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=RESSOURCES / "donnees-energie-exemple-graine-42.csv")
    parser.add_argument("--rejeu", type=Path, default=RESSOURCES / "rejeu.py")
    parser.add_argument("--env-file", type=Path, help="Fichier d’environnement utilisé au démarrage de Compose")
    parser.add_argument("--mqtt-seulement", action="store_true", help="Vérifier le transport TLS sans vérifier InfluxDB")
    args = parser.parse_args()

    compose = ["docker", "compose"]
    if args.env_file:
        compose += ["--env-file", str(args.env_file.resolve())]
    try:
        instant, lignes = lire_echantillon(args.csv)
        if not args.mqtt_seulement and lire_influx(compose, instant):
            raise RuntimeError("Des points existent déjà à cet instant. Utiliser un CSV généré à un nouvel instant ou une pile de test vierge.")
        with tempfile.TemporaryDirectory(prefix="smart-campus-rejeu-") as temporaire:
            verifier_mqtt(compose, args.rejeu.resolve(), Path(temporaire), lignes)
        if not args.mqtt_seulement:
            verifier_influx(compose, instant, lignes)
    except subprocess.TimeoutExpired:
        parser.exit(1, "Recette interrompue : une commande n’a pas répondu dans le délai imparti.\n")
    except (OSError, ValueError, RuntimeError) as erreur:
        parser.exit(1, f"Recette interrompue : {erreur}\n")


if __name__ == "__main__":
    main()
