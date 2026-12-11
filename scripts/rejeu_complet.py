#!/usr/bin/env python3
"""Rejoue un CSV énergie en MQTT/TLS avec un client par compteur."""

import argparse
import csv
import json
import math
import os
import time
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from queue import Empty, Queue

import paho.mqtt.client as mqtt
from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.properties import Properties


COMPTEURS = {
    "cpt-b1-01": ("B1", "MQTT_CPT_B1_01_PASSWORD"),
    "cpt-b1-02": ("B1", "MQTT_CPT_B1_02_PASSWORD"),
    "cpt-b2-01": ("B2", "MQTT_CPT_B2_01_PASSWORD"),
}
COLONNES = {"horodatage", "capteur", "batiment", "puissance_w"}
FORMAT_UTC = "%Y-%m-%dT%H:%M:%SZ"
DELAI_MQTT = 10


def lire_messages(chemin):
    messages = []
    with chemin.open(newline="", encoding="utf-8-sig") as fichier:
        lecteur = csv.DictReader(fichier)
        if set(lecteur.fieldnames or []) != COLONNES:
            raise ValueError(f"{chemin} doit être un CSV du cas énergie.")
        for numero, ligne in enumerate(lecteur, start=2):
            capteur = ligne["capteur"]
            batiment = ligne["batiment"]
            if capteur not in COMPTEURS or batiment != COMPTEURS[capteur][0]:
                raise ValueError(f"Ligne {numero} : compteur ou bâtiment inconnu.")
            horodatage = ligne["horodatage"]
            instant = datetime.strptime(horodatage, FORMAT_UTC).replace(tzinfo=timezone.utc)
            if instant.strftime(FORMAT_UTC) != horodatage:
                raise ValueError(f"Ligne {numero} : horodatage UTC non canonique.")
            if messages and instant < messages[-1][0]:
                raise ValueError(f"Ligne {numero} : horodatage antérieur au relevé précédent.")
            puissance = float(ligne["puissance_w"])
            if not math.isfinite(puissance):
                raise ValueError(f"Ligne {numero} : puissance non finie.")
            sujet = f"campus/{batiment.lower()}/energie/{capteur}"
            corps = json.dumps({
                "horodatage": horodatage, "capteur": capteur,
                "batiment": batiment, "puissance_w": puissance,
            })
            messages.append((instant, capteur, sujet, corps))
    if not messages:
        raise ValueError("Le CSV ne contient aucun relevé.")
    return messages


@contextmanager
def connecter(capteur, mot_de_passe, hote, port, cafile):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"rejeu-{capteur}", protocol=mqtt.MQTTv5)
    client.username_pw_set(capteur, mot_de_passe)
    client.tls_set(ca_certs=str(cafile))
    reponse = Queue()

    def connexion(client, userdata, flags, raison, proprietes):
        reponse.put(raison)

    client.on_connect = connexion
    client.connect(hote, port)
    client.loop_start()
    try:
        try:
            raison = reponse.get(timeout=DELAI_MQTT)
        except Empty as erreur:
            raise RuntimeError(f"Pas de réponse MQTT pour {capteur}.") from erreur
        if raison.is_failure:
            raise RuntimeError(f"Connexion MQTT refusée pour {capteur} : {raison}")
        yield client
    finally:
        client.disconnect()
        client.loop_stop()


def publier(messages, clients, vitesse):
    premier_instant = messages[0][0]
    fin_instant = Properties(PacketTypes.PUBLISH)
    fin_instant.UserProperty = ("fin-instant", "1")
    depart = time.monotonic()
    for suivant, (instant, capteur, sujet, corps) in enumerate(messages, start=1):
        if vitesse > 0:
            echeance = depart + (instant - premier_instant).total_seconds() / vitesse
            attente = echeance - time.monotonic()
            if attente > 0:
                time.sleep(attente)
        # Attendre le PUBACK avant de passer au relevé suivant, même si le client change.
        dernier_du_groupe = suivant == len(messages) or messages[suivant][0] != instant
        proprietes = fin_instant if dernier_du_groupe else None
        publication = clients[capteur].publish(sujet, corps, qos=1, properties=proprietes)
        publication.wait_for_publish(timeout=DELAI_MQTT)
        if not publication.is_published():
            raise RuntimeError(f"Publication MQTT non confirmée pour {sujet} à {instant:%Y-%m-%dT%H:%M:%SZ}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fichier", type=Path, required=True)
    parser.add_argument("--cafile", type=Path, required=True, help="certificat de l’autorité Mosquitto")
    parser.add_argument("--hote", default="localhost")
    parser.add_argument("--port", type=int, default=8883)
    parser.add_argument("--vitesse", type=float, default=600, help="facteur d’accélération, 0 sans attente")
    args = parser.parse_args()
    if not math.isfinite(args.vitesse) or args.vitesse < 0:
        parser.error("--vitesse doit être un nombre fini positif ou nul.")
    mots_de_passe = {}
    for capteur, (_, variable) in COMPTEURS.items():
        mot_de_passe = os.environ.get(variable)
        if not mot_de_passe:
            parser.error(f"Variable d’environnement manquante : {variable}")
        mots_de_passe[capteur] = mot_de_passe

    try:
        messages = lire_messages(args.fichier)
        with ExitStack() as connexions:
            clients = {
                capteur: connexions.enter_context(connecter(capteur, secret, args.hote, args.port, args.cafile))
                for capteur, secret in mots_de_passe.items()
            }
            publier(messages, clients, args.vitesse)
    except (OSError, TypeError, ValueError, RuntimeError) as erreur:
        parser.exit(1, f"Rejeu interrompu : {erreur}\n")
    print(f"{len(messages)} messages publiés")


if __name__ == "__main__":
    main()
