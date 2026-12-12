#!/usr/bin/env python3
"""Vérifie les tableaux Grafana après la recette --complet, avec les requêtes des panneaux provisionnés."""

import argparse
import base64
import json
import math
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from recette_rejeu import FORMAT_UTC, executer, incidents_attendus_3509, lire_jeu_complet

SOURCE = "influxdb-smart-campus"
TABLEAUX = {"smart-campus-mesures": "Suivi énergétique", "smart-campus-incidents": "Incidents"}
TOUS = {"batiment": ["B1", "B2"], "capteur": ["cpt-b1-01", "cpt-b1-02", "cpt-b2-01"], "incident": ""}
QUINZE_MIN = 15 * 60


def utc(texte):
    return datetime.strptime(texte, FORMAT_UTC).replace(tzinfo=timezone.utc)


def texte_utc(instant):
    return instant.strftime(FORMAT_UTC)


class Grafana:
    def __init__(self, compose):
        adresse = executer([*compose, "port", "grafana", "3000"]).splitlines()[0]
        self.base = "http://" + adresse.replace("0.0.0.0", "127.0.0.1")
        lire = lambda variable: executer([*compose, "exec", "-T", "grafana", "printenv", variable])
        jeton = base64.b64encode(f"{lire('GF_SECURITY_ADMIN_USER')}:{lire('GF_SECURITY_ADMIN_PASSWORD')}".encode()).decode()
        self.entetes = {"Authorization": "Basic " + jeton, "Content-Type": "application/json"}

    def api(self, chemin, corps=None):
        requete = urllib.request.Request(self.base + chemin, json.dumps(corps).encode() if corps else None, self.entetes)
        try:
            with urllib.request.urlopen(requete, timeout=30) as reponse:
                return json.load(reponse)
        except urllib.error.HTTPError as erreur:
            raise RuntimeError(f"Grafana {chemin} : HTTP {erreur.code} {erreur.read().decode()[:200]}") from erreur

    def interroger(self, flux, debut, fin, **variables):
        valeurs = {**TOUS, **variables}
        for nom in ("batiment", "capteur"):
            flux = flux.replace(f"${{{nom}:json}}", json.dumps(valeurs[nom]))
        # Même encodage que Grafana pour ${incident:percentencode} (encodeURIComponent).
        flux = flux.replace("${incident:percentencode}", urllib.parse.quote(valeurs["incident"], safe="-_.!~*'()"))
        if "${" in flux:
            raise RuntimeError(f"Variable Grafana non prise en charge par la vérification : {flux[flux.index('${'):][:40]}")
        corps = {"from": str(int(debut.timestamp() * 1000)), "to": str(int(fin.timestamp() * 1000)),
                 "queries": [{"refId": "A", "datasource": {"uid": SOURCE}, "query": flux,
                              "intervalMs": 60000, "maxDataPoints": 5000}]}
        resultat = self.api("/api/ds/query", corps)["results"]["A"]
        if resultat.get("error"):
            raise RuntimeError(f"Requête Flux en erreur : {resultat['error'][:200]}")
        # Séries : champs Time et Value, étiquettes dans labels. Tables : une colonne par champ Flux.
        lignes = []
        for cadre in resultat.get("frames", []):
            champs = cadre["schema"]["fields"]
            etiquettes = {k: v for c in champs for k, v in (c.get("labels") or {}).items()}
            for valeurs_ligne in zip(*cadre["data"]["values"]):
                lignes.append({**etiquettes, **dict(zip([c["name"] for c in champs], valeurs_ligne))})
        return lignes


def verifier(condition, message):
    if not condition:
        raise RuntimeError(f"contrôle non satisfait : {message}")
    print(f"Grafana OK  {message}", flush=True)


def requetes(grafana):
    panneaux = {}
    for uid, titre in TABLEAUX.items():
        tableau = grafana.api(f"/api/dashboards/uid/{uid}")
        meta = tableau["meta"]
        verifier(meta.get("provisioned") and meta.get("folderTitle") == "Smart Campus" and tableau["dashboard"]["title"] == titre,
                 f"tableau « {titre} » provisionné dans le dossier Smart Campus")
        for panneau in tableau["dashboard"]["panels"]:
            panneaux[panneau["title"]] = panneau["targets"][0]["query"]
    return panneaux


def verifier_mesures(grafana, panneaux, lignes, aberrant, debut, fin):
    valides = [l for l in lignes if l is not aberrant]
    attendus = {(l["horodatage"], l["capteur"], float(l["puissance_w"])) for l in valides}
    points = grafana.interroger(panneaux["01 Puissance par compteur"], debut, fin)
    recus = {(texte_utc(datetime.fromtimestamp(p["Time"] / 1000, timezone.utc)), p["capteur"], float(p["Value"])) for p in points}
    verifier(len(points) == len(attendus) and recus == attendus, f"panneau 01 : {len(points)} points identiques au CSV")

    sommes = defaultdict(lambda: [0.0, 0])
    for l in valides:
        t = utc(l["horodatage"]).timestamp()
        fenetre = min((math.floor(t / QUINZE_MIN) + 1) * QUINZE_MIN, fin.timestamp())
        somme = sommes[(l["batiment"], int(fenetre))]
        somme[0] += float(l["puissance_w"]); somme[1] += 1
    moyennes = grafana.interroger(panneaux["02 Puissance moyenne par bâtiment (fenêtres de 15 min)"], debut, fin)
    obtenues = {(m["batiment"], int(m["Time"] / 1000)): m["Value"] for m in moyennes}
    ecarts = [cle for cle, (s, n) in sommes.items() if abs(obtenues.get(cle, math.nan) - s / n) > 1e-6 or math.isnan(obtenues.get(cle, math.nan))]
    verifier(len(obtenues) == len(sommes) and not ecarts,
             f"panneau 02 : {len(obtenues)} moyennes de 15 min égales au calcul sur le CSV, relevé à -500 W exclu")

    derniers = {}
    for l in valides:
        derniers[l["capteur"]] = (l["horodatage"], float(l["puissance_w"]))
    tableau = grafana.interroger(panneaux["03 Dernière mesure par compteur"], debut, fin)
    obtenus = {t["capteur"]: (texte_utc(datetime.fromtimestamp(t["_time"] / 1000, timezone.utc)), float(t["_value"])) for t in tableau}
    verifier(obtenus == derniers, "panneau 03 : dernier relevé valide de chaque compteur identique au CSV")


def verifier_incidents(grafana, panneaux, attendus, debut, fin):
    seconde = timedelta(seconds=1)
    par_cle = {(e[0], e[3]): utc(e[4]) for e in attendus}
    pic_ouvert, pic_resolu = par_cle[("pic", "ouvert")], par_cle[("pic", "resolu")]
    silence_ouvert, silence_resolu = par_cle[("silence", "ouvert")], par_cle[("silence", "resolu")]
    invalide = par_cle[("valeur_impossible", "invalide")]
    ouverts = lambda d, f, **v: grafana.interroger(panneaux["Incidents ouverts"], d, f, **v)[0]["_value"]

    cas = [
        ("avant le premier événement", debut, pic_ouvert, 0),
        ("à l’ouverture du pic", debut, pic_ouvert + seconde, 1),
        ("après la résolution du pic", debut, pic_resolu + seconde, 0),
        ("après la valeur impossible", debut, invalide + seconde, 0),
        ("à l’ouverture du silence", debut, silence_ouvert + seconde, 1),
        ("silence ouvert avant le début de la plage", silence_ouvert + timedelta(minutes=10), silence_resolu, 1),
        ("après la résolution du silence", debut, silence_resolu + seconde, 0),
    ]
    for libelle, d, f, attendu in cas:
        obtenu = ouverts(d, f)
        verifier(obtenu == attendu, f"incidents ouverts {libelle} ({texte_utc(f)}) : {obtenu}")
    verifier(ouverts(debut, silence_ouvert + seconde, batiment=["B1"]) == 0, "incidents ouverts filtrés sur B1 pendant le silence de B2 : 0")

    en_cours = grafana.interroger(panneaux["Incidents en cours"], silence_ouvert + timedelta(minutes=10), silence_resolu)
    id_silence = next(e["incident_id"] for e in en_cours) if en_cours else None
    verifier(len(en_cours) == 1 and en_cours[0]["type"] == "silence" and en_cours[0]["_time"] == silence_ouvert.timestamp() * 1000,
             f"incidents en cours pendant le silence : {id_silence}")

    journal = lambda d, f, **v: grafana.interroger(panneaux["Journal des incidents"], d, f, **v)
    evenements = journal(debut, fin)
    obtenus = {(e["type"], e["capteur"], e["batiment"], e["statut"], texte_utc(datetime.fromtimestamp(e["_time"] / 1000, timezone.utc))) for e in evenements}
    verifier(len(evenements) == len(attendus) and obtenus == attendus, f"journal sur la plage du CSV : {len(evenements)} événements attendus")
    debut_plage = silence_ouvert + timedelta(minutes=10)
    historique = journal(debut_plage, silence_resolu, incident=id_silence)
    verifier([e["statut"] for e in historique] == ["ouvert"], "journal filtré sur le silence, plage terminée avant la résolution : ouverture seule")
    historique = journal(debut_plage, silence_resolu + seconde, incident=id_silence)
    verifier(sorted(e["statut"] for e in historique) == ["ouvert", "resolu"], "journal filtré sur le silence, plage étendue : ouverture et résolution")
    verifier(journal(debut, fin, incident='x" or true or "${batiment} \\') == [], "journal avec une saisie piégée : aucun événement, aucune erreur")
    verifier(len(journal(debut, fin, batiment=["B1"])) == 3, "journal filtré sur B1 : 3 événements")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True, help="CSV de la graine 3509 rejoué par la recette --complet")
    parser.add_argument("--env-file", type=Path, help="Fichier d’environnement utilisé au démarrage de Compose")
    args = parser.parse_args()
    compose = ["docker", "compose"] + (["--env-file", str(args.env_file.resolve())] if args.env_file else [])
    try:
        lignes, aberrant = lire_jeu_complet(args.csv)
        debut = utc(lignes[0]["horodatage"])
        fin = utc(lignes[-1]["horodatage"]) + timedelta(seconds=1)
        grafana = Grafana(compose)
        sante = grafana.api(f"/api/datasources/uid/{SOURCE}/health")
        verifier(sante.get("status") == "OK", f"source InfluxDB : {sante.get('message', sante.get('status'))}")
        panneaux = requetes(grafana)
        verifier_mesures(grafana, panneaux, lignes, aberrant, debut, fin)
        verifier_incidents(grafana, panneaux, incidents_attendus_3509(lignes, aberrant), debut, fin)
    except subprocess.TimeoutExpired:
        parser.exit(1, "Vérification interrompue : une commande n’a pas répondu dans le délai imparti.\n")
    except (OSError, ValueError, RuntimeError, KeyError, StopIteration) as erreur:
        parser.exit(1, f"Vérification Grafana en échec : {erreur}\n")


if __name__ == "__main__":
    main()
