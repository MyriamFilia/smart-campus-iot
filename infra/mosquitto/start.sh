#!/bin/sh
set -eu

data_dir=/mosquitto/data
tls_dir=$data_dir/tls
chown mosquitto:mosquitto "$data_dir"

if [ ! -d "$tls_dir" ]; then
    staging=$(mktemp -d "$data_dir/.tls.XXXXXX")
    trap 'rm -rf "$staging"' EXIT
    umask 077
    openssl req -x509 -newkey rsa:3072 -noenc -sha256 -days 3650 \
        -subj '/CN=Smart Campus Local CA' \
        -addext 'basicConstraints=critical,CA:TRUE,pathlen:0' \
        -addext 'keyUsage=critical,keyCertSign,cRLSign' \
        -keyout "$staging/ca.key" -out "$staging/ca.crt"
    openssl req -new -newkey rsa:2048 -noenc -sha256 \
        -subj '/CN=mosquitto' -keyout "$staging/server.key" -out "$staging/server.csr"
    cat > "$staging/server.ext" <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:mosquitto,DNS:localhost,IP:127.0.0.1
EOF
    openssl x509 -req -sha256 -days 365 -in "$staging/server.csr" \
        -CA "$staging/ca.crt" -CAkey "$staging/ca.key" -CAcreateserial \
        -extfile "$staging/server.ext" -out "$staging/server.crt"
    chmod 0755 "$staging"
    chown mosquitto:mosquitto "$staging/server.key" "$staging/server.crt"
    mv "$staging" "$tls_dir"
    trap - EXIT
fi

umask 077
cp "$tls_dir/ca.crt" /mqtt-ca/ca.crt.tmp
chmod 0644 /mqtt-ca/ca.crt.tmp
mv /mqtt-ca/ca.crt.tmp /mqtt-ca/ca.crt

mkdir -p /run/mosquitto
chown mosquitto:mosquitto /run/mosquitto
chmod 0700 /run/mosquitto
password_file=/run/mosquitto/passwd
mosquitto_passwd -b -c "$password_file" cpt-b1-01 "$MQTT_CPT_B1_01_PASSWORD"
mosquitto_passwd -b "$password_file" cpt-b1-02 "$MQTT_CPT_B1_02_PASSWORD"
mosquitto_passwd -b "$password_file" cpt-b2-01 "$MQTT_CPT_B2_01_PASSWORD"
mosquitto_passwd -b "$password_file" node-red "$MQTT_NODE_RED_PASSWORD"
chown mosquitto:mosquitto "$password_file"
chmod 0600 "$password_file"

exec "$@"
