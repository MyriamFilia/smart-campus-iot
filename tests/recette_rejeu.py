#!/usr/bin/env python3
"""Vérifie le rejeu MQTT/TLS et les données InfluxDB, sur 3 relevés ou sur le jeu 3509 complet."""

import argparse
import csv
import json
import math
import os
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
REJEU_COMPLET = RACINE / "scripts" / "rejeu_complet.py"
COMPTEURS = {
    "cpt-b1-01": ("B1", "MQTT_CPT_B1_01_PASSWORD"),
    "cpt-b1-02": ("B1", "MQTT_CPT_B1_02_PASSWORD"),
    "cpt-b2-01": ("B2", "MQTT_CPT_B2_01_PASSWORD"),
}
COLONNES = ("horodatage", "capteur", "batiment", "puissance_w")


def executer(commande, entree=None, *, environnement=None, delai=30):
    resultat = subprocess.run(
        commande,
        cwd=RACINE,
        input=entree,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=environnement,
        timeout=delai,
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


def lire_jeu_complet(chemin):
    with chemin.open(newline="", encoding="utf-8-sig") as fichier:
        lecteur = csv.DictReader(fichier)
        if set(lecteur.fieldnames or []) != set(COLONNES):
            raise ValueError(f"{chemin} doit être un CSV du cas énergie.")
        lignes = list(lecteur)
    aberrants = [ligne for ligne in lignes if float(ligne["puissance_w"]) == -500]
    if len(lignes) != 840 or len(aberrants) != 1:
        raise ValueError("Le jeu 3509 doit contenir 840 relevés, dont un seul à -500 W.")
    return lignes, aberrants[0]


def verifier_mqtt(compose, rejeu, dossier, lignes, *, csv_complet=None):
    ca = dossier / "ca.crt"
    executer([*compose, "cp", "mosquitto:/mqtt-ca/ca.crt", str(ca)])
    adresse = executer([*compose, "port", "mosquitto", "8883"])
    hote, port = adresse.splitlines()[0].rsplit(":", 1)

    def mot_de_passe(variable):
        return executer([*compose, "exec", "-T", "mosquitto", "printenv", variable])

    attendus = [
        (f"campus/{ligne['batiment'].lower()}/energie/{ligne['capteur']}",
         {**ligne, "puissance_w": float(ligne["puissance_w"])})
        for ligne in lignes
    ]
    sujets = dict.fromkeys(sujet for sujet, _ in attendus)
    abonnement = Queue()
    messages = Queue()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def connexion(client, userdata, flags, raison, proprietes):
        if raison.is_failure:
            abonnement.put(str(raison))
        else:
            client.subscribe([(sujet, 1) for sujet in sujets])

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
        connexion_mqtt = ["--hote", hote, "--port", port, "--cafile", str(ca)]
        if csv_complet is not None:
            environnement = os.environ.copy()
            environnement["PYTHONIOENCODING"] = "utf-8"
            for _, variable in COMPTEURS.values():
                environnement[variable] = mot_de_passe(variable)
            sortie = executer(
                [sys.executable, str(rejeu), *connexion_mqtt,
                 "--fichier", str(csv_complet.resolve()), "--vitesse", "6000"],
                environnement=environnement, delai=60,
            )
            if sortie.splitlines()[-1:] != [f"{len(lignes)} messages publiés"]:
                raise RuntimeError(f"Bilan du rejeu inattendu : {sortie}")
            print(sortie, flush=True)
        else:
            # Transmettre les mots de passe via stdin, hors de la ligne de commande.
            lanceur = "import json, runpy, sys; sys.argv = json.load(sys.stdin); runpy.run_path(sys.argv[0], run_name='__main__')"
            for ligne in lignes:
                capteur = ligne["capteur"]
                sous_csv = dossier / f"{capteur}.csv"
                with sous_csv.open("w", newline="", encoding="utf-8") as fichier:
                    redacteur = csv.DictWriter(fichier, fieldnames=COLONNES)
                    redacteur.writeheader()
                    redacteur.writerow(ligne)
                arguments = [
                    str(rejeu), *connexion_mqtt, "--fichier", str(sous_csv), "--vitesse", "0",
                    "--utilisateur", capteur, "--mot-de-passe", mot_de_passe(COMPTEURS[capteur][1]),
                ]
                executer([sys.executable, "-c", lanceur], json.dumps(arguments))

            attendus_par_sujet = dict(attendus)
            recus = set()
            limite = time.monotonic() + 8
            while recus != sujets.keys():
                sujet, corps = messages.get(timeout=max(0, limite - time.monotonic()))
                if json.loads(corps) == attendus_par_sujet[sujet]:
                    recus.add(sujet)
                    print(f"MQTT/TLS OK  {sujet}  {attendus_par_sujet[sujet]['horodatage']}", flush=True)
            return

        limite = time.monotonic() + 8
        for numero, (sujet_attendu, corps_attendu) in enumerate(attendus, start=1):
            sujet, corps = messages.get(timeout=max(0, limite - time.monotonic()))
            if (sujet, json.loads(corps)) != (sujet_attendu, corps_attendu):
                raise RuntimeError(f"Message MQTT {numero} différent du CSV : {sujet} {corps!r}")
        try:
            messages.get(timeout=0.5)
        except Empty:
            print(f"MQTT/TLS OK  {len(attendus)} relevés reçus dans l’ordre du CSV.", flush=True)
        else:
            raise RuntimeError("Réception MQTT d’un relevé supplémentaire.")
    except Empty as erreur:
        raise RuntimeError("Réception MQTT incomplète dans le délai de la recette.") from erreur
    finally:
        client.disconnect()
        client.loop_stop()


def interroger_influx(compose, requete):
    sortie = executer(
        [*compose, "exec", "-T", "influxdb", "sh", "-ec",
         'influx query --host http://127.0.0.1:8086 --org "$DOCKER_INFLUXDB_INIT_ORG" '
         # --token= : un jeton commençant par « - » ferait écrire un avertissement dans la sortie CSV.
         '--token="$(cat /run/influx-read/token)" --raw "$(cat)"'],
        requete,
    )
    return list(csv.DictReader(ligne for ligne in sortie.splitlines() if ligne and not ligne.startswith("#")))


def lire_influx(compose, instant, fin=None):
    debut = instant.strftime("%Y-%m-%dT%H:%M:%SZ")
    filtre = 'r._measurement == "mesures" and r._field == "puissance_w"'
    if fin is None:
        fin = instant + timedelta(seconds=1)
        capteurs = " or ".join(f'r.capteur == "{capteur}"' for capteur in COMPTEURS)
        filtre += f" and r._time == {debut} and ({capteurs})"
    requete = (
        f'from(bucket: "smart_campus") |> range(start: {debut}, stop: {fin:%Y-%m-%dT%H:%M:%SZ})'
        f' |> filter(fn: (r) => {filtre})'
        ' |> keep(columns: ["_time", "_value", "capteur", "batiment"]) |> group()'
    )
    return interroger_influx(compose, requete)


def lire_incidents(compose, debut, fin):
    requete = (
        f'from(bucket: "smart_campus") |> range(start: {debut:%Y-%m-%dT%H:%M:%SZ}, stop: {fin:%Y-%m-%dT%H:%M:%SZ})'
        ' |> filter(fn: (r) => r._measurement == "incidents" and r.type == "valeur_impossible"'
        ' and (r._field == "statut" or r._field == "detail"))'
        ' |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")'
        ' |> keep(columns: ["_time", "capteur", "batiment", "incident_id", "statut", "detail"]) |> group()'
    )
    return interroger_influx(compose, requete)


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


def verifier_influx_complet(compose, debut, fin, lignes, aberrant):
    attendus = {
        (ligne["horodatage"], ligne["capteur"], ligne["batiment"], float(ligne["puissance_w"]))
        for ligne in lignes if ligne is not aberrant
    }
    identite = (aberrant["horodatage"], aberrant["capteur"])
    limite = time.monotonic() + 30
    while True:
        points = lire_influx(compose, debut, fin)
        incidents = lire_incidents(compose, debut, fin)
        recus = {(p["_time"], p["capteur"], p["batiment"], float(p["_value"])) for p in points}
        if any(point[:2] == identite for point in recus):
            raise RuntimeError(f"Le relevé à -500 W figure dans mesures pour {identite[1]} à {identite[0]}.")
        if len(incidents) == 1:
            evenement = incidents[0]
            if (
                len(points) == 839 and recus == attendus
                and (evenement["_time"], evenement["capteur"]) == identite
                and evenement["batiment"] == aberrant["batiment"]
                and evenement.get("statut") == "invalide"
                and "-500 W" in (evenement.get("detail") or "")
            ):
                print("InfluxDB OK  839 points dans mesures, identiques au CSV.")
                print(f"InfluxDB OK  1 événement valeur_impossible / invalide  {identite[1]}  {identite[0]}")
                print(f"InfluxDB OK  {evenement['detail']}, relevé absent de mesures.")
                return
        if time.monotonic() >= limite:
            raise RuntimeError(
                f"InfluxDB : {len(points)}/839 points, {len(attendus - recus)} attendus manquants, "
                f"{len(recus - attendus)} inattendus, événements valeur_impossible : {incidents!r}."
            )
        time.sleep(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=RESSOURCES / "donnees-energie-exemple-graine-42.csv")
    parser.add_argument("--rejeu", type=Path, help="Remplacer le script de rejeu du mode sélectionné")
    parser.add_argument("--env-file", type=Path, help="Fichier d’environnement utilisé au démarrage de Compose")
    parser.add_argument("--mqtt-seulement", action="store_true", help="Vérifier le transport TLS sans vérifier InfluxDB")
    parser.add_argument("--complet", action="store_true", help="Vérifier les 840 relevés du CSV de la graine 3509")
    args = parser.parse_args()

    compose = ["docker", "compose"]
    if args.env_file:
        compose += ["--env-file", str(args.env_file.resolve())]
    try:
        with tempfile.TemporaryDirectory(prefix="smart-campus-rejeu-") as temporaire:
            if args.complet:
                lignes, aberrant = lire_jeu_complet(args.csv)
                debut = datetime.strptime(lignes[0]["horodatage"], "%Y-%m-%dT%H:%M:%SZ")
                fin = datetime.strptime(lignes[-1]["horodatage"], "%Y-%m-%dT%H:%M:%SZ") + timedelta(seconds=1)
                if not args.mqtt_seulement and (lire_influx(compose, debut, fin) or lire_incidents(compose, debut, fin)):
                    raise RuntimeError("Des données existent déjà sur la plage du CSV. Utiliser une pile de test vierge.")
                rejeu = args.rejeu or REJEU_COMPLET
                verifier_mqtt(compose, rejeu.resolve(), Path(temporaire), lignes, csv_complet=args.csv)
                if not args.mqtt_seulement:
                    verifier_influx_complet(compose, debut, fin, lignes, aberrant)
            else:
                instant, lignes = lire_echantillon(args.csv)
                if not args.mqtt_seulement and lire_influx(compose, instant):
                    raise RuntimeError("Des points existent déjà à cet instant. Utiliser un CSV généré à un nouvel instant ou une pile de test vierge.")
                rejeu = args.rejeu or RESSOURCES / "rejeu.py"
                verifier_mqtt(compose, rejeu.resolve(), Path(temporaire), lignes)
                if not args.mqtt_seulement:
                    verifier_influx(compose, instant, lignes)
    except subprocess.TimeoutExpired:
        parser.exit(1, "Recette interrompue : une commande n’a pas répondu dans le délai imparti.\n")
    except (OSError, ValueError, RuntimeError) as erreur:
        parser.exit(1, f"Recette interrompue : {erreur}\n")


if __name__ == "__main__":
    main()
