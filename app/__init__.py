# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Application factory.

Wires together the Flask app, its blueprints, and the API clients used to
reach every external REST data source. This factory (and every blueprint
it registers) never opens a local database or writes to disk: all data
comes from HTTP calls made through services/api_clients/.
"""
from __future__ import annotations

import logging

from flask import Flask, redirect, request, url_for

from .config import Config
from .services.ai_chat_client import AiChatClient
from .services.ai_digest import KnowledgeDigestBuilder
from .services.api_clients.cens_client import CensApiClient
from .services.api_clients.mesa_client import MesaEstatApiClient
from .services.api_clients.resultats_client import ResultatsApiClient


def create_app(config_class: type = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    logging.basicConfig(level=logging.INFO)

    # Single shared, in-memory-cached client for the Resultats REST API.
    # Future clients (cens_client.py, admin_client.py) will be created the
    # same way, from their own CENS_API_BASE_URL / ADMIN_API_BASE_URL.
    app.config["RESULTATS_CLIENT"] = ResultatsApiClient(
        base_url=app.config["RESULTATS_API_BASE_URL"],
        csv_path=app.config["RESULTATS_CSV_PATH"],
        ttl_seconds=app.config["RESULTATS_CACHE_TTL_SECONDS"],
        timeout=app.config["HTTP_TIMEOUT_SECONDS"],
        max_retries=app.config["HTTP_MAX_RETRIES"],
    )

    # Cens electoral per mesa (agregat, anonimitzat) — vegeu config.py per
    # la diferència amb la futura cerca individual per DNI (CENS_API_BASE_URL).
    app.config["CENS_CLIENT"] = CensApiClient(
        base_url=app.config["CENS_MESA_API_BASE_URL"],
        csv_path=app.config["CENS_MESA_CSV_PATH"],
        ttl_seconds=app.config["CENS_MESA_CACHE_TTL_SECONDS"],
        timeout=app.config["HTTP_TIMEOUT_SECONDS"],
        max_retries=app.config["HTTP_MAX_RETRIES"],
    )

    # Estat d'escrutini per mesa (oberta/comunicada/hora) — font pròpia,
    # amb un TTL de caché curt perquè aquests valors canvien mentre dura
    # l'escrutini (vegeu config.py i services/api_clients/mesa_client.py).
    app.config["MESA_CLIENT"] = MesaEstatApiClient(
        base_url=app.config["MESA_ESTAT_API_BASE_URL"],
        csv_path=app.config["MESA_ESTAT_CSV_PATH"],
        ttl_seconds=app.config["MESA_ESTAT_CACHE_TTL_SECONDS"],
        timeout=app.config["HTTP_TIMEOUT_SECONDS"],
        max_retries=app.config["HTTP_MAX_RETRIES"],
    )

    # Assistent IA (xat flotant, disponible a totes les pàgines — vegeu
    # templates/base.html). El digest es construeix a partir dels mateixos
    # RESULTATS_CLIENT/CENS_CLIENT ja creats a dalt; sense GROQ_API_KEY
    # configurada, AiChatClient.enabled queda a False i el widget es
    # desactiva sol (vegeu blueprints/chat/routes.py).
    app.config["AI_DIGEST_BUILDER"] = KnowledgeDigestBuilder(
        resultats_client=app.config["RESULTATS_CLIENT"],
        cens_client=app.config["CENS_CLIENT"],
    )
    app.config["AI_CHAT_CLIENT"] = AiChatClient(
        api_key=app.config["GROQ_API_KEY"],
        digest_builder=app.config["AI_DIGEST_BUILDER"],
        timeout=app.config["GROQ_TIMEOUT_SECONDS"],
    )

    from .blueprints.resultats.routes import bp as resultats_bp
    from .blueprints.cens.routes import bp as cens_bp
    from .blueprints.mesa.routes import bp as mesa_bp
    from .blueprints.estadistiques.routes import bp as estadistiques_bp
    from .blueprints.prediccions.routes import bp as prediccions_bp
    from .blueprints.dades.routes import bp as dades_bp
    from .blueprints.chat.routes import bp as chat_bp
    from .blueprints.admin.routes import bp as admin_bp

    app.register_blueprint(resultats_bp)
    app.register_blueprint(cens_bp)
    app.register_blueprint(mesa_bp)
    app.register_blueprint(estadistiques_bp)
    app.register_blueprint(prediccions_bp)
    app.register_blueprint(dades_bp)
    app.register_blueprint(chat_bp)
    if app.config["ADMIN_AREA_ENABLED"]:
        app.register_blueprint(admin_bp)

    @app.route("/")
    def portal_index():
        return redirect(url_for("resultats.index"))

    # Sonda de salut (vida/disponibilitat) per a l'orquestrador de
    # contenidors. Deliberadament NO toca cap font de dades externa: si
    # GitHub trigués o caigués, la instància no s'ha de reiniciar — la pàgina ja mostra el seu propi panell d'error.
    @app.route("/healthz")
    def healthz():
        return {"status": "ok"}

    # Which open-data CSV backs the page currently being rendered, keyed by
    # blueprint name: "resultats", "estadistiques" i "prediccions" totes
    # tres llegeixen de RESULTATS_CLIENT
    # (app/services/api_clients/resultats_client.py), així que comparteixen
    # la mateixa font. "admin" és encara un placeholder sense font de dades
    # pròpia, per això queda deliberadament fora — el peu de pàgina
    # simplement no hi mostra cap línia de "Font de dades".
    font_dades_per_blueprint = {
        "resultats": {"label": "Resultats electorals", "url": app.config["RESULTATS_SOURCE_URL"]},
        "estadistiques": {"label": "Resultats electorals", "url": app.config["RESULTATS_SOURCE_URL"]},
        "prediccions": {"label": "Resultats electorals", "url": app.config["RESULTATS_SOURCE_URL"]},
        "cens": {"label": "Cens electoral", "url": app.config["CENS_SOURCE_URL"]},
        "mesa": {"label": "Estat d'escrutini per mesa", "url": app.config["MESA_ESTAT_SOURCE_URL"]},
    }

    # "icon" = clau d'una icona SVG inline definida a templates/base.html.
    nav_items = [
        {"endpoint": "resultats.index", "label": "Resultats electorals", "icon": "chart"},
        {"endpoint": "cens.index", "label": "Cens electoral", "icon": "people"},
        {"endpoint": "mesa.index", "label": "Resultats per mesa", "icon": "ballot"},
        {"endpoint": "estadistiques.index", "label": "Estadístiques comparatives", "icon": "compare"},
        {"endpoint": "prediccions.index", "label": "Prediccions", "icon": "target"},
        {"endpoint": "dades.index", "label": "Dades", "icon": "database"},
    ]
    if app.config["ADMIN_AREA_ENABLED"]:
        nav_items.append({"endpoint": "admin.index", "label": "Àrea privada", "icon": "lock"})

    @app.context_processor
    def inject_nav():
        return {
            "nav_items": nav_items,
            "font_dades": font_dades_per_blueprint.get(request.blueprint),
            "ai_chat_enabled": app.config["AI_CHAT_CLIENT"].enabled,
        }

    return app
