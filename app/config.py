# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Central configuration: base URLs, timeouts and cache TTLs for every
external API this portal consumes.

There is no local database configuration here because there is none —
every value below points at an HTTP data source.
"""
from __future__ import annotations

import os
import secrets


class Config:
    # --- Resultats electorals -------------------------------------------
    # Today the "REST API" is a public, read-only CSV published on GitHub.
    # It is still accessed exclusively through services/api_clients, so
    # swapping it for a real REST endpoint later only means changing this
    # base URL (and, if the response shape changes, resultats_client.py).
    RESULTATS_API_BASE_URL = os.environ.get(
        "RESULTATS_API_BASE_URL",
        "https://raw.githubusercontent.com/ajrubi/opendata/refs/heads/main/datasets/csv",
    )
    RESULTATS_CSV_PATH = os.environ.get("RESULTATS_CSV_PATH", "public_eleccions_partits.csv")
    # Cada quants segons es comprova si el CSV publicat ha canviat. La
    # comprovació és un GET condicional (ETag): si el fitxer no ha canviat,
    # el servidor respon 304 i no es descarrega res, així que es pot fer
    # sovint. 300 s = el mateix temps que GitHub guarda els fitxers «raw» a
    # la seva caché (max-age=300). Així totes les instàncies (o rèpliques)
    # del portal mostren les mateixes dades en pocs minuts.
    RESULTATS_CACHE_TTL_SECONDS = int(os.environ.get("RESULTATS_CACHE_TTL_SECONDS", "300"))

    # --- Cens electoral per mesa (agregat, anonimitzat) ------------------
    # Igual que Resultats: avui és un CSV públic de només lectura tractat
    # com si fos un endpoint REST. No conté cap dada personal identificable
    # (no DNI, no nom), només comptatge agregat per mesa.
    CENS_MESA_API_BASE_URL = os.environ.get(
        "CENS_MESA_API_BASE_URL",
        "https://raw.githubusercontent.com/ajrubi/opendata/refs/heads/main/datasets/csv",
    )
    CENS_MESA_CSV_PATH = os.environ.get("CENS_MESA_CSV_PATH", "public_eleccions_cens.csv")
    # Mateix criteri que Resultats: comprovació cada 5 minuts (GET condicional).
    CENS_MESA_CACHE_TTL_SECONDS = int(os.environ.get("CENS_MESA_CACHE_TTL_SECONDS", "300"))

    # --- Estat d'escrutini per mesa (oberta/comunicada/hora) -------------
    # Font diferent de la de Resultats: mateix CODI_CONVOCATORIA, però un
    # CSV propi (public_eleccions_meses.csv) amb l'estat de cada mesa en
    # temps real (OBERTA_MESA/COMUNICADA_MESA/HORA_COMUNICADA_MESA), a més
    # dels seus recomptes d'avanç (AVAN1/2/3).
    #
    # Es comprova cada 5 minuts, com les altres fonts. Per a una futura
    # pantalla d'escrutini en viu es pot baixar (p. ex. 60 s): la
    # comprovació és un GET condicional i no descarrega res si no hi ha canvis.
    MESA_ESTAT_API_BASE_URL = os.environ.get(
        "MESA_ESTAT_API_BASE_URL",
        "https://raw.githubusercontent.com/ajrubi/opendata/refs/heads/main/datasets/csv",
    )
    MESA_ESTAT_CSV_PATH = os.environ.get("MESA_ESTAT_CSV_PATH", "public_eleccions_meses.csv")
    MESA_ESTAT_CACHE_TTL_SECONDS = int(os.environ.get("MESA_ESTAT_CACHE_TTL_SECONDS", "300"))

    # --- Font de dades, mostrada al peu de pàgina ------------------------
    # La mateixa URL que RESULTATS_API_BASE_URL/CENS_MESA_API_BASE_URL ja
    # fan servir per llegir les dades, sencera: és la que es mostra (i
    # enllaça) al peu de cada pàgina perquè qualsevol persona pugui
    # baixar-se el CSV original directament, sense passar per l'API.
    RESULTATS_SOURCE_URL = os.environ.get(
        "RESULTATS_SOURCE_URL", f"{RESULTATS_API_BASE_URL}/{RESULTATS_CSV_PATH}"
    )
    CENS_SOURCE_URL = os.environ.get(
        "CENS_SOURCE_URL", f"{CENS_MESA_API_BASE_URL}/{CENS_MESA_CSV_PATH}"
    )
    MESA_ESTAT_SOURCE_URL = os.environ.get(
        "MESA_ESTAT_SOURCE_URL", f"{MESA_ESTAT_API_BASE_URL}/{MESA_ESTAT_CSV_PATH}"
    )

    # --- Cens electoral: cerca individual per DNI (TODO: no implementat) -
    # TODO: quan existeixi, apuntar aquí a la futura API REST de només
    # lectura del cens per a la cerca d'un elector concret (GET per DNI +
    # data de naixement). A diferència del cens agregat per mesa (a dalt),
    # aquesta sí que tractaria dades personals identificables, així que
    # l'API haurà de portar la seva pròpia autenticació (OAuth2/JWT), RBAC
    # i auditoria, complint el RGPD/LOPDGDD. Aquest projecte NOMÉS hi farà
    # peticions GET amb les credencials adequades — mai reimplementar
    # aquesta seguretat pel seu compte.
    CENS_API_BASE_URL = os.environ.get("CENS_API_BASE_URL", "")

    # --- Botó «Consulta el teu col·legi electoral» (apartat Cens) ---------
    # Obre en una pestanya nova la consulta oficial del cens (cens.rubi.cat),
    # que és on es fa la cerca individual per DNI amb totes les garanties.
    # Es pot activar/desactivar sense tocar codi (p. ex. quan la consulta
    # oficial estigui tancada): variable d'entorn CENS_CONSULTA_ENABLED=0/1.
    CENS_CONSULTA_ENABLED = os.environ.get("CENS_CONSULTA_ENABLED", "1") == "1"
    CENS_CONSULTA_URL = os.environ.get("CENS_CONSULTA_URL", "https://cens.rubi.cat/")

    # --- Mapa de col·legis electorals (apartat Cens, pestanya «Mapa») ------
    # Capa de fons del mapa (teseles XYZ). Per defecte OpenStreetMap; es pot
    # canviar, p. ex., per la de l'Institut Cartogràfic de Catalunya, sense
    # tocar codi. L'atribució és obligatòria segons la llicència de cada capa.
    CENS_MAPA_TILES_URL = os.environ.get(
        "CENS_MAPA_TILES_URL", "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
    )
    CENS_MAPA_TILES_ATTRIBUTION = os.environ.get(
        "CENS_MAPA_TILES_ATTRIBUTION",
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    )

    # --- Àrea privada / Administració (TODO: no implementat encara) ------
    # TODO: quan existeixi, apuntar aquí a la futura API REST d'administració
    # (login, gestió de convocatòries, escrutini). Requerirà OAuth2/JWT,
    # control d'accés per rols i registre d'auditoria (qui ha fet quina
    # operació d'escriptura i quan), per tractar-se d'operacions crítiques
    # sobre recomptes de vots. El token s'enviaria via ADMIN_API_TOKEN /
    # sessió d'usuari, mai emmagatzemat en aquest projecte de forma persistent.
    ADMIN_API_BASE_URL = os.environ.get("ADMIN_API_BASE_URL", "")
    # Mentre l'àrea privada sigui només un placeholder, no es mostra al menú
    # ni es registra la ruta /admin/ (el portal és públic a internet).
    # ADMIN_AREA_ENABLED=1 la torna a activar.
    ADMIN_AREA_ENABLED = os.environ.get("ADMIN_AREA_ENABLED", "0") == "1"
    ADMIN_API_TOKEN = os.environ.get("ADMIN_API_TOKEN", "")

    # --- HTTP client defaults, shared by every api_clients/*.py ----------
    HTTP_TIMEOUT_SECONDS = float(os.environ.get("HTTP_TIMEOUT_SECONDS", "10"))
    HTTP_MAX_RETRIES = int(os.environ.get("HTTP_MAX_RETRIES", "3"))

    # --- Assistent IA (xat) ------------------------------------------------
    # Un model Llama servit per Groq respon només a partir d'un resum
    # ("digest") de les dades ja obertes d'aquest portal
    # (convocatòries/resultats/cens), regenerat com a màxim un cop al mes —
    # vegeu app/services/ai_digest.py. Es parla amb l'API de Groq com amb
    # qualsevol altra font d'aquest projecte: via BaseApiClient (vegeu
    # services/api_clients/groq_client.py), no amb cap SDK propi. Sense clau
    # configurada, el xat es desactiva sol (AiChatClient.enabled == False)
    # en lloc de trencar la resta de l'aplicació.
    GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
    GROQ_TIMEOUT_SECONDS = float(os.environ.get("GROQ_TIMEOUT_SECONDS", "30"))

    # --- Clau secreta de Flask -------------------------------------------
    # El portal no fa servir sessions, cookies signades ni flash, així que
    # la clau no ha de ser la mateixa a totes les instàncies. Si no es
    # defineix SECRET_KEY, se'n genera una d'aleatòria en arrencar (mai un
    # valor fix i públic). Si algun dia es fan servir sessions amb diverses
    # instàncies, caldrà definir SECRET_KEY, igual a totes.
    SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
