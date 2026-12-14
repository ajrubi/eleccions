# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Agregacions de l'apartat «Cens electoral».

Converteix les files anonimitzades (una per elector, només amb la seva
ubicació de vot) que ja ha descarregat cens_client.py en les dues vistes de
la pàgina:

* **Per mesa** (`build_cens_per_mesa`): una fila per mesa electoral
  (districte + secció + mesa) amb el seu col·legi i el nombre d'electors.
* **Per col·legi electoral** (`build_cens_per_col_legi`): una fila per
  col·legi (nom + adreça), amb l'enllaç a Google Maps, la llista de meses
  que hi voten i el cens total.

Aquí no es fa cap crida HTTP: només es compten files ja descarregades.
També hi ha la cerca (mateix criteri que cens-table.js al navegador) i la
generació dels CSV/PDF exportables de les dues vistes.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from collections import Counter, defaultdict
from typing import Any

VISTES = ("mesa", "col_legi", "mapa")
# Vistes que treballen amb les files agregades per col·legi (la del mapa
# mostra les mateixes dades que la de col·legi, sobre un mapa).
VISTES_COL_LEGI = ("col_legi", "mapa")

# Coordenades dins un enllaç de Google Maps: el punt exacte del lloc va a
# «!3d<lat>!4d<lng>» (l'«@lat,lng» és només el centre de la vista).
_COORDS_PLACE = re.compile(r"!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)")
_COORDS_VIEW = re.compile(r"@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)")


def parse_coords(url: str) -> tuple[float, float] | None:
    """(latitud, longitud) d'un enllaç de Google Maps, o None si no se'n troben."""
    if not url:
        return None
    found = _COORDS_PLACE.findall(url)
    if found:
        lat, lng = found[-1]
    else:
        m = _COORDS_VIEW.search(url)
        if not m:
            return None
        lat, lng = m.groups()
    try:
        return float(lat), float(lng)
    except ValueError:
        return None


def _safe_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _fmt(n: int) -> str:
    return "{:,}".format(n).replace(",", ".")


def _mesa_sort_key(r: dict[str, Any]) -> tuple:
    return (_safe_int(r["districte"]), _safe_int(r["seccio"]), r["mesa"])


def codi_mesa(r: dict[str, Any]) -> str:
    """Codi llegible d'una mesa: «districte-secció-mesa» (p. ex. 01-001-A)."""
    return f'{r["districte"]}-{r["seccio"]}-{r["mesa"]}'


# --- Vista per mesa -------------------------------------------------------

def build_cens_per_mesa(location_rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    counts: Counter = Counter()
    info_by_mesa: dict[tuple, dict[str, str]] = {}

    for row in location_rows:
        key = (row["DISTRICTE"], row["SECCIO"], row["MESA"])
        counts[key] += 1
        info_by_mesa[key] = row

    mesa_rows = [
        {
            "districte": districte,
            "seccio": seccio,
            "mesa": mesa,
            "col_legi": info_by_mesa[(districte, seccio, mesa)]["COL_LEGI"],
            "lloc": info_by_mesa[(districte, seccio, mesa)].get("COL_LEGI_LLOC") or "",
            "url": info_by_mesa[(districte, seccio, mesa)].get("COL_LEGI_URL") or "",
            "cens": total,
        }
        for (districte, seccio, mesa), total in counts.items()
    ]
    mesa_rows.sort(key=_mesa_sort_key)
    return mesa_rows


def total_cens(rows: list[dict[str, Any]]) -> int:
    return sum(r["cens"] for r in rows)


# --- Vista per col·legi electoral ----------------------------------------
# S'agrupa per (nom del col·legi, adreça): si un mateix centre té dues
# entrades amb meses diferents (p. ex. «PTGE MARCONI 2» i «PTGE MARCONI 8»),
# surten com dues files perquè cada elector sàpiga per quina porta entrar.

def build_cens_per_col_legi(mesa_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    for m in mesa_rows:
        groups[(m["col_legi"], m["lloc"])].append(m)

    result = []
    for (nom, lloc), meses in groups.items():
        meses = sorted(meses, key=_mesa_sort_key)
        url = next((m["url"] for m in meses if m["url"]), "")
        coords = parse_coords(url)
        result.append({
            "col_legi": nom,
            "lloc": lloc,
            "url": url,
            "lat": coords[0] if coords else None,
            "lng": coords[1] if coords else None,
            "meses": [{"codi": codi_mesa(m), "cens": m["cens"]} for m in meses],
            "n_meses": len(meses),
            "cens": total_cens(meses),
        })
    result.sort(key=lambda c: (_normalize(c["col_legi"]), c["lloc"]))
    return result


# --- Cerca ----------------------------------------------------------------
# Reprodueix al servidor la cerca de cens-table.js (subcadena, sense accents
# ni majúscules, sobre el text que es veu a la fila), perquè el CSV/PDF
# descarregat contingui exactament les files que l'usuari està veient.

def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _haystack(row: dict[str, Any], vista: str) -> str:
    if vista in VISTES_COL_LEGI:
        parts = [row["col_legi"], row["lloc"], str(row["n_meses"]), _fmt(row["cens"])]
    else:
        parts = [str(row["districte"]), str(row["seccio"]), str(row["mesa"]), row["col_legi"], _fmt(row["cens"])]
    return _normalize(" ".join(parts))


def filter_rows(rows: list[dict[str, Any]], term: str, vista: str = "mesa") -> list[dict[str, Any]]:
    needle = _normalize((term or "").strip())
    if not needle:
        return rows
    return [r for r in rows if needle in _haystack(r, vista)]


# --- Exportació CSV -------------------------------------------------------

def rows_to_csv(rows: list[dict[str, Any]], convocatoria: str, term: str = "", vista: str = "mesa") -> str:
    buffer = io.StringIO()
    # BOM: perquè Excel obri el fitxer en UTF-8 i mostri bé «Col·legi», «Secció»…
    buffer.write("﻿")
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(["Convocatòria", convocatoria])
    writer.writerow(["Vista", {"col_legi": "Per col·legi electoral", "mapa": "Mapa per col·legi electoral"}.get(vista, "Per mesa")])
    if term:
        writer.writerow(["Filtre", term])
    writer.writerow([])
    if vista in VISTES_COL_LEGI:
        amb_coords = vista == "mapa"
        writer.writerow(["Col·legi", "Adreça", "Google Maps", *(["Latitud", "Longitud"] if amb_coords else []),
                         "Meses (districte-secció-mesa)", "Nombre de meses", "Cens"])
        for c in rows:
            coords = [c["lat"] if c["lat"] is not None else "", c["lng"] if c["lng"] is not None else ""] if amb_coords else []
            writer.writerow([
                c["col_legi"], c["lloc"], c["url"], *coords,
                ", ".join(f'{m["codi"]} ({m["cens"]})' for m in c["meses"]),
                c["n_meses"], c["cens"],
            ])
        writer.writerow(["Total", "", "", *(["", ""] if amb_coords else []), "", sum(c["n_meses"] for c in rows), total_cens(rows)])
    else:
        writer.writerow(["Districte", "Secció", "Mesa", "Col·legi", "Adreça", "Cens"])
        for r in rows:
            writer.writerow([r["districte"], r["seccio"], r["mesa"], r["col_legi"], r["lloc"], r["cens"]])
        writer.writerow(["Total", "", "", "", "", total_cens(rows)])
    return buffer.getvalue()


# --- Exportació PDF -------------------------------------------------------

def rows_to_pdf(rows: list[dict[str, Any]], convocatoria: str, term: str = "", vista: str = "mesa") -> bytes:
    from xml.sax.saxutils import escape as xml_escape

    from reportlab.lib import colors as rl_colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    titol_vista = {"col_legi": "per col·legi electoral", "mapa": "per col·legi electoral (mapa)"}.get(vista, "per mesa")
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, title=f"Cens electoral {titol_vista} — {convocatoria}",
        leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.5 * cm, bottomMargin=1.5 * cm,
    )
    styles = getSampleStyleSheet()
    header_style = ParagraphStyle(
        "censHeader", parent=styles["Normal"], fontSize=9, leading=11,
        textColor=rl_colors.white, fontName="Helvetica-Bold", alignment=TA_CENTER,
    )
    cell = ParagraphStyle("censCell", parent=styles["Normal"], fontSize=8.5, leading=10.5, alignment=TA_CENTER)
    cell_left = ParagraphStyle("censCellLeft", parent=cell, alignment=TA_LEFT)
    bold = ParagraphStyle("censBold", parent=cell, fontName="Helvetica-Bold")

    total = total_cens(rows)
    story = [
        Paragraph(xml_escape(f"Cens electoral {titol_vista} — {convocatoria}"), styles["Title"]),
        Paragraph("Ajuntament de Rubí — Dades Obertes", styles["Normal"]),
    ]
    if term:
        story.append(Paragraph(xml_escape(f"Filtre aplicat: «{term}»"), styles["Normal"]))

    if vista in VISTES_COL_LEGI:
        n_meses = sum(c["n_meses"] for c in rows)
        story.append(Paragraph(
            f"Total cens: <b>{_fmt(total)}</b> · {len(rows)} col·legis · {n_meses} meses", styles["Normal"]))
        story.append(Spacer(1, 0.4 * cm))
        data = [[Paragraph(h, header_style) for h in ("Col·legi", "Adreça", "Meses", "Cens")]]
        for c in rows:
            adreca = xml_escape(c["lloc"])
            if c["url"]:
                adreca += f'<br/><a href="{xml_escape(c["url"])}" color="#901b13"><u>Veure al mapa</u></a>'
            data.append([
                Paragraph(xml_escape(c["col_legi"]), cell_left),
                Paragraph(adreca, cell_left),
                Paragraph(str(c["n_meses"]), cell),
                Paragraph(_fmt(c["cens"]), cell),
            ])
        data.append([Paragraph("Total", bold), "", Paragraph(str(n_meses), bold), Paragraph(_fmt(total), bold)])
        col_widths = [7.6 * cm, 6.0 * cm, 1.8 * cm, 2.4 * cm]
        span = ("SPAN", (0, -1), (1, -1))
    else:
        story.append(Paragraph(f"Total cens: <b>{_fmt(total)}</b> · {len(rows)} meses", styles["Normal"]))
        story.append(Spacer(1, 0.4 * cm))
        data = [[Paragraph(h, header_style) for h in ("Districte", "Secció", "Mesa", "Col·legi", "Cens")]]
        for r in rows:
            data.append([
                Paragraph(xml_escape(str(r["districte"])), cell),
                Paragraph(xml_escape(str(r["seccio"])), cell),
                Paragraph(xml_escape(str(r["mesa"])), cell),
                Paragraph(xml_escape(str(r["col_legi"])), cell_left),
                Paragraph(_fmt(r["cens"]), cell),
            ])
        data.append([Paragraph("Total", bold), "", "", "", Paragraph(_fmt(total), bold)])
        col_widths = [2.2 * cm, 2.2 * cm, 1.8 * cm, 9.0 * cm, 2.6 * cm]
        span = ("SPAN", (0, -1), (3, -1))

    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), rl_colors.HexColor("#da291c")),
        ("GRID", (0, 0), (-1, -1), 0.4, rl_colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [rl_colors.white, rl_colors.HexColor("#fbe4e1")]),
        span,
        ("BACKGROUND", (0, -1), (-1, -1), rl_colors.HexColor("#f3e6e8")),
    ]))
    story.append(table)
    doc.build(story)
    return buffer.getvalue()
