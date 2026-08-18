# ledsec container image - for local testing without physical LED panels.
#
# The hardware backend (ledsec/display.py:MatrixDisplay) imports the
# `rgbmatrix` C-extension lazily, inside its own constructor, so this image
# deliberately never builds it: there is no GPIO in a container to drive
# anyway. Instead the app renders to the bundled "web" backend, an MJPEG
# stream you open in a browser - see docker-entrypoint.sh.
FROM python:3.12-slim AS base

RUN groupadd --system ledsec && useradd --system --gid ledsec --create-home --home-dir /home/ledsec ledsec

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY ledsec/ ./ledsec/
COPY fonts/ ./fonts/
COPY tools/ ./tools/
COPY deploy/config.yaml /etc/ledsec/config.yaml
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod +x /usr/local/bin/docker-entrypoint.sh

RUN mkdir -p /data/cache && chown -R ledsec:ledsec /data /app /etc/ledsec
VOLUME ["/data/cache"]

USER ledsec
ENV PYTHONUNBUFFERED=1 \
    LEDSEC_CONFIG=/etc/ledsec/config.yaml \
    LEDSEC_DEMO=false \
    LEDSEC_OFFLINE=false \
    LEDSEC_PORT=8080 \
    LEDSEC_SCALE=6 \
    LEDSEC_FPS=30 \
    LEDSEC_SCENE=

EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request as u,sys; sys.exit(0 if u.urlopen('http://127.0.0.1:'+__import__('os').environ.get('LEDSEC_PORT','8080')+'/healthz', timeout=2).status==200 else 1)"

ENTRYPOINT ["docker-entrypoint.sh"]
