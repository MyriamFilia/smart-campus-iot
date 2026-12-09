FROM influxdb:2.8.0-alpine

RUN apk add --no-cache jq
COPY init-tokens.sh /docker-entrypoint-initdb.d/init-tokens.sh
RUN sed -i 's/\r$//' /docker-entrypoint-initdb.d/init-tokens.sh \
    && chmod 0755 /docker-entrypoint-initdb.d/init-tokens.sh
