// Exécute les fonctions de flows.json hors Node-RED : node flows/valider.test.js
const assert = require("node:assert/strict");
const flow = require("./flows.json");

function fonction(nom) {
    const { func } = flow.find((n) => n.name === nom);
    const contexte = new Map();
    return (msg, envVars = {}) => {
        const journal = { warn: [], error: [], status: [] };
        const node = { warn: (m) => journal.warn.push(m), error: (m) => journal.error.push(m), status: (s) => journal.status.push(s) };
        const out = new Function("msg", "node", "env", "context", func)(msg, node, { get: (k) => envVars[k] }, contexte);
        return { out, ...journal };
    };
}
const ENV = { PLAFOND_W: "20000" };
const valider = (topic, corps, env = ENV) =>
    fonction("Valider la mesure")({ topic, payload: typeof corps === "string" ? corps : JSON.stringify(corps) }, env);

const sujet = "campus/b1/energie/cpt-b1-01";
const exemple = { horodatage: "2026-12-08T10:00:00Z", capteur: "cpt-b1-01", batiment: "B1", puissance_w: 800.0 };
const ts = Date.UTC(2026, 11, 8, 10, 0, 0); // 2026-12-08T10:00:00Z en ms

// Exemple du contrat : 800 W dans mesures, daté de l'horodatage UTC du relevé
let r = valider(sujet, exemple);
assert.equal(r.out[1], null);
assert.equal(r.out[0].payload, `mesures,batiment=B1,capteur=cpt-b1-01 puissance_w=800 ${ts}`);
assert.equal(new Date(ts).toISOString(), "2026-12-08T10:00:00.000Z");
assert.deepEqual(r.warn, []);

// Valeurs impossibles : événement dans incidents, rien dans mesures
r = valider(sujet, { ...exemple, puissance_w: -500 });
assert.equal(r.out[0], null);
assert.equal(r.out[1].payload,
    `incidents,batiment=B1,capteur=cpt-b1-01,incident_id=valeur_impossible-cpt-b1-01-20261208T1000Z,type=valeur_impossible detail="Puissance négative : -500 W",statut="invalide" ${ts}`);
r = valider(sujet, { ...exemple, puissance_w: 99999 });
assert.equal(r.out[0], null);
assert.match(r.out[1].payload, /detail="Puissance supérieure au plafond : 99999 W"/);

// Sans plafond, rien n'est écrit et l'erreur est visible
for (const env of [{}, { PLAFOND_W: "abc" }]) {
    r = valider(sujet, exemple, env);
    assert.equal(r.out, null);
    assert.match(r.error[0], /PLAFOND_W/);
}

// Messages écartés avec motif consigné
const rejets = [
    ["campus/b2/energie/cpt-b1-01", exemple, "sujet non autorisé"],
    ["campus/B1/energie/cpt-b1-01", exemple, "sujet non autorisé"],
    ["campus/b1/energie/toString", exemple, "sujet non autorisé"],
    ["campus/b1/energie/cpt-b1-02", exemple, "capteur ou bâtiment"],
    [sujet, { ...exemple, batiment: "B2" }, "capteur ou bâtiment"],
    [sujet, { ...exemple, horodatage: "2026-12-08T11:00:00+01:00" }, "horodatage"],
    [sujet, { ...exemple, horodatage: "2026-02-30T10:00:00Z" }, "horodatage"],
    [sujet, { ...exemple, horodatage: undefined }, "horodatage"],
    [sujet, { ...exemple, puissance_w: "800" }, "nombre fini"],
    [sujet, { ...exemple, puissance_w: null }, "nombre fini"],
    [sujet, [exemple], "corps JSON"],
    [sujet, "pas du json", "corps JSON"],
];
for (const [topic, corps, motif] of rejets) {
    r = valider(topic, corps);
    assert.equal(r.out, null, `${topic} ${JSON.stringify(corps)}`);
    assert.match(r.warn[0], new RegExp(motif));
}

function rejeu(brut = false) {
    const traiter = fonction("Valider la mesure");
    return (compteur, minutes, puissance, finInstant = true) => {
        const r = traiter({
            topic: "campus/b1/energie/" + compteur,
            payload: JSON.stringify({
                ...exemple, capteur: compteur, puissance_w: puissance,
                horodatage: new Date(ts + minutes * 60_000).toISOString(),
            }),
            userProperties: finInstant ? { "fin-instant": "1" } : {},
        }, ENV);
        return brut ? r : r.out;
    };
}

const a = "cpt-b1-01", b = "cpt-b1-02";
const pic = rejeu();
const idPic = "pic-cpt-b1-01-20261208T1005Z";
assert.equal(pic(a, 0, 6000)[1], null);
assert.match(pic(a, 5, 6001)[1].payload, new RegExp(idPic + ',type=pic .*statut="ouvert" ' + (ts + 5 * 60_000)));
assert.equal(pic(a, 10, 6200)[1], null);
assert.doesNotMatch(pic(a, 15, 99999)[1].payload, /type=pic/);
assert.doesNotMatch(pic(a, 20, -500)[1].payload, /type=pic/);
assert.match(pic(a, 25, 6000)[1].payload, new RegExp(idPic + ',type=pic .*statut="resolu" ' + (ts + 25 * 60_000)));
assert.equal(pic(a, 30, 5900)[1], null);
assert.match(pic(a, 35, 6100)[1].payload, /incident_id=pic-cpt-b1-01-20261208T1035Z,type=pic .*statut="ouvert"/);

const silence = rejeu();
const idSilence = "silence-cpt-b1-01-20261208T1040Z";
assert.equal(silence(a, 0, 800, false)[1], null);
assert.equal(silence(b, 0, 800)[1], null);
// Le compteur A arrive en dernier à la limite du délai. Sa puissance est impossible, mais il est présent.
assert.equal(silence(b, 20, 800, false)[1], null);
assert.doesNotMatch(silence(a, 20, -500)[1].payload, /type=silence/);
assert.equal(silence(b, 39, 800)[1], null);
assert.equal(silence(b, 40, 800, false)[1], null);
assert.match(silence(b, 40, 800)[1].payload, new RegExp(idSilence + ',type=silence .*statut="ouvert" ' + (ts + 40 * 60_000)));
assert.equal(silence(b, 40, 800)[1], null);
assert.equal(silence(b, 45, 800)[1], null);
const reprise = silence(a, 50, -500);
assert.equal(reprise[0], null);
assert.match(reprise[1].payload, /type=valeur_impossible .*statut="invalide"/);
assert.match(reprise[1].payload, new RegExp(idSilence + ',type=silence .*statut="resolu" ' + (ts + 50 * 60_000)));
assert.equal(silence(a, 50, -500)[1].payload.split("\n").length, 1);

// Sans marqueur fin-instant (rejeu.py, test rapide), le silence n'est jamais évalué.
const sansMarqueur = rejeu();
assert.equal(sansMarqueur(a, 0, 800, false)[1], null);
for (let m = 0; m <= 60; m += 5) assert.equal(sansMarqueur(b, m, 800, false)[1], null);

// Le compteur revient à exactement 20 min, publie en premier ; le marqueur est porté par l'autre.
const retour = rejeu();
retour(a, 0, 800, false);
retour(b, 0, 800);
for (const m of [5, 10, 15]) assert.equal(retour(b, m, 800)[1], null);
assert.equal(retour(a, 20, 800, false)[1], null);
assert.equal(retour(b, 20, 800)[1], null);

// Relevé tardif pour un horodatage clôturé : statut jaune, mesure écrite, aucun incident.
const clos = rejeu(true);
assert.deepEqual(clos(a, 0, 800).status, []);
const tardif = clos(b, 0, 7000);
assert.deepEqual(tardif.status, [{ fill: "yellow", shape: "ring", text: "Horodatage déjà clôturé pour les alertes" }]);
assert.notEqual(tardif.out[0], null);
assert.equal(tardif.out[1], null);
assert.deepEqual(tardif.warn, []);

// Requête InfluxDB : org, bucket smart_campus, précision ms, jeton lu à l'exécution
const requete = fonction("Requête InfluxDB");
const ENV_INFLUX = { INFLUXDB_URL: "http://influxdb:8086", INFLUXDB_ORG: "smart_campus", INFLUXDB_TOKEN: "jeton-test" };
r = requete({ payload: "ligne" }, ENV_INFLUX);
assert.equal(r.out.method, "POST");
assert.equal(r.out.url, "http://influxdb:8086/api/v2/write?org=smart_campus&bucket=smart_campus&precision=ms");
assert.equal(r.out.headers.Authorization, "Token jeton-test");
assert.equal(r.out.ligne, "ligne");
r = requete({ payload: "ligne" }, { ...ENV_INFLUX, INFLUXDB_TOKEN: undefined });
assert.equal(r.out, null);
assert.match(r.error[0], /point non écrit : ligne/);

// Vérification : 204 silencieux ; refus HTTP ou erreur réseau visibles avec la ligne perdue
const verifier = fonction("Vérifier l'écriture");
r = verifier({ statusCode: 204, horodatage: "2026-12-08T10:00:00Z" });
assert.deepEqual(r.error, []);
assert.equal(r.status[0].fill, "green");
for (const statusCode of [401, 404, "ECONNREFUSED"]) {
    r = verifier({ statusCode, payload: "refus", ligne: "mesures,x" });
    assert.match(r.error[0], new RegExp(`\\(${statusCode}\\).*point perdu : mesures,x`));
    assert.equal(r.status[0].fill, "red");
}

// Raccordement MQTT : trois sujets exacts, TLS vérifié, compte fourni à l'exécution
const sujets = flow.filter((n) => n.type === "mqtt in").map((n) => n.topic).sort();
assert.deepEqual(sujets, ["campus/b1/energie/cpt-b1-01", "campus/b1/energie/cpt-b1-02", "campus/b2/energie/cpt-b2-01"]);
const broker = flow.find((n) => n.type === "mqtt-broker");
const tls = flow.find((n) => n.id === broker.tls);
assert.equal(broker.usetls, true);
assert.equal(broker.protocolVersion, "5");
assert.equal(tls.verifyservercert, true);
assert.equal(tls.ca, "${MQTT_CA_FILE}");
assert.deepEqual(require("./flows_cred.json")[broker.id], { user: "${MQTT_USERNAME}", password: "${MQTT_PASSWORD}" });

console.log("valider.test.js : OK");
