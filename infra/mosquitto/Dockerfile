FROM eclipse-mosquitto:2.0.23-openssl

RUN apk add --no-cache openssl
COPY mosquitto.conf acl /mosquitto/config/
COPY start.sh /usr/local/bin/start-mosquitto
RUN sed -i 's/\r$//' /usr/local/bin/start-mosquitto && chmod 0755 /usr/local/bin/start-mosquitto

ENTRYPOINT ["/usr/local/bin/start-mosquitto"]
CMD ["mosquitto", "-c", "/mosquitto/config/mosquitto.conf"]
