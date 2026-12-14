# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Cens electoral per mesa — l'únic sub-apartat implementat d'aquest blueprint.

Mostra el cens agregat (comptat) per mesa electoral, a partir de dades
anonimitzades (sense DNI ni cap identificador personal). Igual que a
resultats/routes.py, aquesta vista només demana dades ja processades a
current_app.config["CENS_CLIENT"] i a services.py; no fa cap càlcul propi
ni toca cap fitxer o base de dades local.

TODO: la cerca individual d'un elector per DNI + data de naixement segueix
sent un placeholder de cara al futur (no es toca en aquesta implementació):
necessitarà una API externa molt més sensible (dades personals), amb
autenticació OAuth2/JWT, control d'accés per rols i registre d'auditoria —
vegeu el README. Aquesta vista de cens agregat no té aquests requisits
perquè no exposa cap dada personal identificable.
"""
from __future__ import annotations

import re

from flask import Blueprint, Response, current_app, render_template, request

from app.services.api_clients.base_client import ApiClientError

from . import services

bp = Blueprint("cens", __name__, url_prefix="/cens")


def _client():
    return current_app.config["CENS_CLIENT"]


def _vista() -> str:
    """Vista: «mesa» (per defecte), «col_legi» (per col·legi electoral) o «mapa»."""
    vista = request.args.get("vista", "mesa")
    return vista if vista in services.VISTES else "mesa"


def _ctx(**kwargs):
    base = dict(
        error=None, empty=False, convocatories=[], selected_nom=None, vista=_vista(),
        mesa_rows=[], col_legi_rows=[], map_points=[], total=0,
        map_tiles_url=current_app.config["CENS_MAPA_TILES_URL"],
        map_tiles_attribution=current_app.config["CENS_MAPA_TILES_ATTRIBUTION"],
    )
    base.update(kwargs)
    return base


@bp.route("/")
def index():
    force_refresh = request.args.get("refresh") == "1"

    try:
        convocatories = _client().get_convocatories(force_refresh=force_refresh)
    except ApiClientError as exc:
        return render_template("cens/index.html", **_ctx(error=str(exc)))

    if not convocatories:
        return render_template("cens/index.html", **_ctx(empty=True))

    noms_disponibles = {c["nom"] for c in convocatories}
    selected_nom = request.args.get("convocatoria")
    if selected_nom not in noms_disponibles:
        selected_nom = convocatories[0]["nom"]

    try:
        location_rows = _client().get_elector_location_rows(selected_nom, force_refresh=force_refresh)
    except (ApiClientError, ValueError) as exc:
        return render_template("cens/index.html", **_ctx(
            error=str(exc), convocatories=convocatories, selected_nom=selected_nom))

    mesa_rows = services.build_cens_per_mesa(location_rows)
    col_legi_rows = services.build_cens_per_col_legi(mesa_rows)
    # Punts del mapa: només els col·legis amb coordenades (tretes de l'enllaç de Google Maps).
    map_points = [
        {k: c[k] for k in ("col_legi", "lloc", "url", "lat", "lng", "n_meses", "cens")}
        for c in col_legi_rows if c["lat"] is not None
    ]
    return render_template("cens/index.html", **_ctx(
        convocatories=convocatories, selected_nom=selected_nom,
        mesa_rows=mesa_rows,
        col_legi_rows=col_legi_rows,
        map_points=map_points,
        total=services.total_cens(mesa_rows),
    ))


# --- Exportació (CSV / PDF) ---------------------------------------------
# Mateixa convocatòria, mateixa vista (?vista=mesa|col_legi) i mateix filtre
# de cerca (?q=) que la taula de la pàgina: cens-table.js manté actualitzat
# el paràmetre q dels botons de descàrrega.

def _export_rows():
    convocatoria = request.args.get("convocatoria", "")
    term = (request.args.get("q") or "").strip()[:100]
    vista = _vista()
    convocatories = _client().get_convocatories()
    if convocatoria not in {c["nom"] for c in convocatories}:
        raise LookupError("Convocatòria desconeguda")
    mesa_rows = services.build_cens_per_mesa(_client().get_elector_location_rows(convocatoria))
    rows = services.build_cens_per_col_legi(mesa_rows) if vista in services.VISTES_COL_LEGI else mesa_rows
    return convocatoria, term, vista, services.filter_rows(rows, term, vista)


def _filename(convocatoria: str, vista: str, ext: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", convocatoria).strip("_") or "convocatoria"
    prefix = {"col_legi": "cens_col_legis", "mapa": "cens_mapa_col_legis"}.get(vista, "cens_meses")
    return f"{prefix}_{slug}.{ext}"


@bp.route("/exporta/csv")
def exporta_csv():
    try:
        convocatoria, term, vista, rows = _export_rows()
    except LookupError as exc:
        return Response(str(exc), status=400)
    except (ApiClientError, ValueError) as exc:
        return Response(str(exc), status=502)
    return Response(
        services.rows_to_csv(rows, convocatoria, term, vista),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={_filename(convocatoria, vista, 'csv')}"},
    )


@bp.route("/exporta/pdf")
def exporta_pdf():
    try:
        convocatoria, term, vista, rows = _export_rows()
    except LookupError as exc:
        return Response(str(exc), status=400)
    except (ApiClientError, ValueError) as exc:
        return Response(str(exc), status=502)
    return Response(
        services.rows_to_pdf(rows, convocatoria, term, vista),
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={_filename(convocatoria, vista, 'pdf')}"},
    )
