#!/bin/sh
set -eu

create_token() {
    description=$1
    permission=$2
    directory=$3

    response=$(influx auth create --json --org-id "$DOCKER_INFLUXDB_INIT_ORG_ID" \
        --description "$description" "$permission" "$DOCKER_INFLUXDB_INIT_BUCKET_ID")
    token=$(printf '%s\n' "$response" | jq -er '.token | strings | select(length > 0)')
    umask 077
    printf '%s\n' "$token" > "$directory/token.tmp"
    chmod 0644 "$directory/token.tmp"
    mv "$directory/token.tmp" "$directory/token"
}

create_token 'Node-RED Smart Campus (ecriture)' --write-bucket /run/influx-write
create_token 'Grafana Smart Campus (lecture)' --read-bucket /run/influx-read
