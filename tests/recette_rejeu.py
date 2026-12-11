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
FORMAT_UTC = "%Y-%m-%dT%H:%M:%SZ"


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
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5)

    def connexion(client, userdata, flags, raison, proprietes):
        if raison.is_failure:
            abonnement.put(str(raison))
        else:
            client.subscribe([(sujet, 1) for sujet in sujets])

    def souscription(client, userdata, identifiant, raisons, proprietes):
        abonnement.put(", ".join(str(raison) for raison in raisons if raison.is_failure))

    def reception(client, userdata, message):
        if not message.retain:
            proprietes = getattr(message.properties, "UserProperty", [])
            messages.put((message.topic, message.payload, proprietes))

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
                sujet, corps, _ = messages.get(timeout=max(0, limite - time.monotonic()))
                if json.loads(corps) == attendus_par_sujet[sujet]:
                    recus.add(sujet)
                    print(f"MQTT/TLS OK  {sujet}  {attendus_par_sujet[sujet]['horodatage']}", flush=True)
            return

        limite = time.monotonic() + 8
        marqueurs_recus = 0
        for numero, (sujet_attendu, corps_attendu) in enumerate(attendus, start=1):
            sujet, corps, proprietes = messages.get(timeout=max(0, limite - time.monotonic()))
            if (sujet, json.loads(corps)) != (sujet_attendu, corps_attendu):
                raise RuntimeError(f"Message MQTT {numero} différent du CSV : {sujet} {corps!r}")
            fin_instant = numero == len(lignes) or lignes[numero]["horodatage"] != corps_attendu["horodatage"]
            marqueurs = [valeur for cle, valeur in proprietes if cle == "fin-instant"]
            if marqueurs != (["1"] if fin_instant else []):
                raise RuntimeError(f"Marqueur MQTT de fin d’horodatage inattendu au relevé {numero} : {marqueurs}")
            marqueurs_recus += len(marqueurs)
        horodatages = len({ligne["horodatage"] for ligne in lignes})
        if marqueurs_recus != horodatages:
            raise RuntimeError(f"{marqueurs_recus} marqueurs fin-instant reçus pour {horodatages} horodatages distincts.")
        try:
            messages.get(timeout=0.5)
        except Empty:
            print(f"MQTT/TLS OK  {len(attendus)} relevés reçus dans l’ordre du CSV.", flush=True)
            print(f"MQTT/TLS OK  {marqueurs_recus} marqueurs fin-instant pour {horodatages} horodatages distincts.", flush=True)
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
        ' |> filter(fn: (r) => r._measurement == "incidents"'
        ' and (r._field == "statut" or r._field == "detail"))'
        ' |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")'
        ' |> keep(columns: ["_time", "capteur", "batiment", "type", "incident_id", "statut", "detail"]) |> group()'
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


def incidents_attendus_3509(lignes, aberrant):
    pics = [(ligne["horodatage"], float(ligne["puissance_w"])) for ligne in lignes if ligne["capteur"] == "cpt-b1-02"]
    depassements = [instant for instant, puissance in pics if 6000 < puissance <= 20000]
    if len(depassements) != 3:
        raise ValueError("Le jeu 3509 doit contenir trois mesures valides au-dessus de 6000 W sur cpt-b1-02.")
    retour_pic = next((instant for instant, puissance in pics if instant > depassements[-1] and 0 <= puissance <= 6000), None)
    if retour_pic is None:
        raise ValueError("Le jeu 3509 doit contenir un retour de cpt-b1-02 au seuil du pic.")

    instants = [
        datetime.strptime(ligne["horodatage"], FORMAT_UTC)
        for ligne in lignes if ligne["capteur"] == "cpt-b2-01"
    ]
    avant, reprise = max(zip(instants, instants[1:]), key=lambda paire: paire[1] - paire[0])
    if reprise - avant != timedelta(minutes=125):
        raise ValueError("Le jeu 3509 doit contenir un intervalle de 125 min sans relevé de cpt-b2-01.")
    ouverture_silence = (avant + timedelta(minutes=20)).strftime(FORMAT_UTC)
    return {
        ("pic", "cpt-b1-02", "B1", "ouvert", depassements[0]),
        ("pic", "cpt-b1-02", "B1", "resolu", retour_pic),
        ("silence", "cpt-b2-01", "B2", "ouvert", ouverture_silence),
        ("silence", "cpt-b2-01", "B2", "resolu", reprise.strftime(FORMAT_UTC)),
        ("valeur_impossible", aberrant["capteur"], aberrant["batiment"], "invalide", aberrant["horodatage"]),
    }


def incidents_conformes(incidents, attendus):
    colonnes = ("type", "capteur", "batiment", "statut", "_time")
    if len(incidents) != len(attendus) or {tuple(e.get(c) for c in colonnes) for e in incidents} != attendus:
        return False
    identifiants = {}
    for evenement in incidents:
        type_incident = evenement["type"]
        identifiant = evenement.get("incident_id")
        if not identifiant or identifiant != identifiants.setdefault(type_incident, identifiant):
            return False
        if type_incident == "valeur_impossible" and "-500 W" not in (evenement.get("detail") or ""):
            return False
    return len(set(identifiants.values())) == len(identifiants)


def verifier_influx_complet(compose, debut, fin, lignes, aberrant, attendus_incidents):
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
        if len(points) == 839 and recus == attendus and incidents_conformes(incidents, attendus_incidents):
            print("InfluxDB OK  839 points dans mesures, identiques au CSV.")
            for evenement in sorted(incidents, key=lambda e: e["_time"]):
                print(f"InfluxDB OK  {evenement['_time']}  {evenement['type']} / {evenement['statut']}"
                      f"  {evenement['incident_id']}")
                if evenement["type"] == "valeur_impossible":
                    print(f"InfluxDB OK  {evenement['detail']}, relevé absent de mesures.")
            return
        if time.monotonic() >= limite:
            raise RuntimeError(
                f"InfluxDB : {len(points)}/839 points, {len(attendus - recus)} attendus manquants, "
                f"{len(recus - attendus)} inattendus, événements lus : {incidents!r}."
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
                debut = datetime.strptime(lignes[0]["horodatage"], FORMAT_UTC)
                fin = datetime.strptime(lignes[-1]["horodatage"], FORMAT_UTC) + timedelta(seconds=1)
                if not args.mqtt_seulement and (lire_influx(compose, debut, fin) or lire_incidents(compose, debut, fin)):
                    raise RuntimeError("Des données existent déjà sur la plage du CSV. Utiliser une pile de test vierge.")
                rejeu = args.rejeu or REJEU_COMPLET
                attendus_incidents = incidents_attendus_3509(lignes, aberrant) if not args.mqtt_seulement else None
                verifier_mqtt(compose, rejeu.resolve(), Path(temporaire), lignes, csv_complet=args.csv)
                if attendus_incidents is not None:
                    verifier_influx_complet(compose, debut, fin, lignes, aberrant, attendus_incidents)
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
