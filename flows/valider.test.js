// Exécute les fonctions de flows.json hors Node-RED : node flows/valider.test.js
const assert = require("node:assert/strict");
const flow = require("./flows.json");

function fonction(nom) {
    const { func } = flow.find((n) => n.name === nom);
    return (msg, envVars = {}) => {
        const journal = { warn: [], error: [], status: [] };
        const node = { warn: (m) => journal.warn.push(m), error: (m) => journal.error.push(m), status: (s) => journal.status.push(s) };
        const out = new Function("msg", "node", "env", func)(msg, node, { get: (k) => envVars[k] });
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
assert.equal(tls.verifyservercert, true);
assert.equal(tls.ca, "${MQTT_CA_FILE}");
assert.deepEqual(require("./flows_cred.json")[broker.id], { user: "${MQTT_USERNAME}", password: "${MQTT_PASSWORD}" });

console.log("valider.test.js : OK");
