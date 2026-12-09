const { copyFileSync, existsSync, readFileSync, renameSync } = require('node:fs');

process.env.INFLUXDB_TOKEN = readFileSync('/run/influx-write/token', 'utf8').trim();

const versionedFlow = '/opt/smart-campus/flows/flows.json';
const versionedCredentials = '/opt/smart-campus/flows/flows_cred.json';

function copyAtomically(source, destination) {
    const staged = `${destination}.tmp`;
    copyFileSync(source, staged);
    renameSync(staged, destination);
}

let flowFile = 'flows.json';
if (existsSync(versionedFlow)) {
    flowFile = '/data/flows-versioned.json';
    if (existsSync(versionedCredentials)) {
        copyAtomically(versionedCredentials, '/data/flows-versioned_cred.json');
    }
    copyAtomically(versionedFlow, flowFile);
}

module.exports = {
    uiPort: 1880,
    flowFile,
    credentialSecret: process.env.NODE_RED_CREDENTIAL_SECRET,
    adminAuth: {
        type: 'credentials',
        users: [{
            username: process.env.NODE_RED_ADMIN_USER,
            password: process.env.NODE_RED_ADMIN_PASSWORD_HASH,
            permissions: '*',
        }],
    },
};
