# Portal de Dades Electorals — Ajuntament de Rubí
#
# Aplicació sense estat: no hi ha base de dades ni volums necessaris, tota
# la persistència és una caché en memòria (vegeu README.md). La imatge
# només necessita servir Flask darrere de gunicorn.

FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Europe/Madrid \
    GUNICORN_WORKERS=3

# Zona horària: la imatge base va en UTC; TZ=Europe/Madrid perquè les
# hores es mostrin en hora local. tzdata perquè TZ tingui efecte.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && apt-get -y upgrade \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Corre com a usuari no-root (uid 1000): evita problemes de permisos i és
# una bona pràctica de seguretat.
RUN useradd --create-home --uid 1000 appuser \
    && chown -R appuser:appuser /app
USER appuser

# Port intern on escolta gunicorn (darrere d'un proxy invers o balancejador).
EXPOSE 8000

# host 0.0.0.0 explícit: escolta a totes les interfícies del contenidor
# (algunes apps escolten per defecte només a localhost o IPv6).
# GUNICORN_WORKERS es pot ajustar sense reconstruir la imatge (variable
# d'entorn). Cada worker té la seva pròpia caché en memòria
# (~150-250 MB amb els CSV carregats): workers x memòria = memòria del
# contenidor.
# --worker-tmp-dir /dev/shm: recomanat en contenidors (evita bloquejos del
# heartbeat de gunicorn sobre overlayfs). "exec" perquè gunicorn rebi els
# senyals (SIGTERM) directament.
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:8000 --workers ${GUNICORN_WORKERS} --timeout 60 --worker-tmp-dir /dev/shm --access-logfile - main:app"]
