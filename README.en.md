# Electoral Data Portal — Rubí City Council

**Language:** [Català](README.md) · [Castellano](README.es.md) · English

Web portal that queries and presents open electoral data from Rubí City
Council (Ajuntament de Rubí). It is a **client / backend-for-frontend**
application: it never has a database of its own. Every read (and, in the
future, write) of data is done through HTTP calls to external REST APIs;
this application only queries them, transforms/aggregates them for the
view and renders HTML. The only "persistence" is a **short-lived in-memory
cache** (configurable TTL) so as not to overload the external APIs —
nothing is ever persisted to disk or to a local database (no SQLite, no
ORM, no files).

**Try it:** the portal is live at <https://eleccions.rubi.cat/resultats/>.

## Screenshots

| | |
|---|---|
| ![Election results](captures/resultats.png)<br>**Election results.** Pick the election type and date (and, optionally, district, section or polling station) to see the key figures: roll, turnout, abstention, invalid and blank votes. | ![Results by party](captures/resultats-candidatures.png)<br>**Votes by party.** Table and bar chart with each party's votes and %, calculated on valid votes (LOREG). Downloadable as CSV or PDF. |
| ![Electoral roll](captures/cens.png)<br>**Electoral roll.** Current roll by polling station or polling place, with search, sorting, map and download. The «Consulta el cens» button links to the official service. | ![Results by station](captures/mesa.png)<br>**Results by station.** Counting status station by station (open, reported, time) and the official % counted. |
| ![Comparative statistics](captures/estadistiques.png)<br>**Comparative statistics.** Turnout and abstention over time, partial turnout, votes by party and most voted parties across the years. | ![Predictions](captures/prediccions.png)<br>**Predictions.** A statistical game: pick parties and see where their trend points, based on past results. |
| ![Open data](captures/dades.png)<br>**Data.** Catalogue of the open CSVs the portal uses: fields, records and download link. |  |

<p align="center"><img src="captures/mobil-menu.png" alt="Mobile menu" width="260"><br><strong>On mobile</strong>, the menu opens in an accessible side drawer.</p>

## Architecture

Flask with Blueprints (one per section), chosen over FastAPI because this
project is, above all, a server-side Jinja template renderer (HTML for a
browser, not a pure API backend), and Flask + Blueprints fits that pattern
better with fewer moving parts. If this same portal ever had to be exposed
as its own JSON API, migrating to FastAPI would be straightforward because
all business logic already lives outside the views (in `services/` and
`blueprints/*/services.py`).

```
app/
  __init__.py               # create_app() factory, registers the blueprints
  config.py                 # API base URLs, timeouts, cache TTLs
  blueprints/
    resultats/               # ← fully implemented
    cens/                    # ← current electoral roll aggregated by polling station + CSV/PDF export;
                             #   individual lookup by ID number: future placeholder
    mesa/                    # ← implemented: live counting status per polling station
    estadistiques/           # ← Turnout/Abstention comparison implemented;
                             #   other comparisons: future
    prediccions/             # ← game mode: trend per party
    dades/                   # ← catalogue of the open sources (fields described) and calculations
    chat/                    # ← AI assistant (disabled without GROQ_API_KEY)
    admin/                   # ← placeholder, HIDDEN (ADMIN_AREA_ENABLED=0)
  services/
    api_clients/
      base_client.py          # generic HTTP client: GET/POST/PUT/DELETE,
                               # headers, timeouts, retries, errors
      resultats_client.py      # concrete client for the Results source
      cens_client.py           # concrete client for the Electoral roll source (per station)
      mesa_client.py           # concrete client for the counting status per station
  templates/
  static/
main.py
requirements.txt
```

The code, section names and user interface are in Catalan.

### "Election results" data source

Today, the "read-only REST API" for results is the open CSV published on
Rubí City Council's GitHub:

```
https://raw.githubusercontent.com/ajrubi/opendata/refs/heads/main/datasets/csv/public_eleccions_partits.csv
```

`resultats_client.py` treats it exactly like a REST endpoint: it sends a
`GET` through `BaseApiClient`, parses it, aggregates it in memory and
caches it with a short TTL (`RESULTATS_CACHE_TTL_SECONDS`, 300 s by
default). The day this source becomes a real REST API, only
`RESULTATS_API_BASE_URL` / `RESULTATS_CSV_PATH` in `config.py` will need to
change (and, if the response shape changes, `_fetch_dataframe` in that same
file) — no other part of the project needs to change.

### "Electoral roll" data source (aggregated by polling station)

Likewise, the electoral roll aggregated by polling station is read from
another open CSV, also treated as a read-only REST endpoint:

```
https://raw.githubusercontent.com/ajrubi/opendata/refs/heads/main/datasets/csv/public_eleccions_cens.csv
```

It is **anonymised** microdata (one row = one registered voter, with no ID
number or any other personal identifier: only their polling-station
location and aggregatable demographic variables such as age, sex and
education). `cens_client.py` caches it just like `resultats_client.py`
(short TTL, `CENS_MESA_CACHE_TTL_SECONDS`), but is deliberately kept "thin":
it only serves raw rows; counting per station (grouping by
district/section/station/polling place and counting rows) is done in
`blueprints/cens/services.py`, not in the client.

**No history.** This CSV always contains only the roll for the latest or
upcoming election: when the Council publishes a new one, the file is
replaced entirely. That is why the "Electoral roll" page has no election
selector: it directly shows the title of the current roll (e.g. «Cens
electoral · Eleccions Generals 2026»). Figures change with every load, so
they must not be used as check values.

A new roll (or any change to the CSVs on GitHub) appears on the portal
within minutes, identically on every instance: see "Data updates" below.

**"Consulta el cens" button.** A «Where do I vote?» box with a button that
opens the official roll lookup (`https://cens.rubi.cat/`) in a new tab.
That is where each citizen can find their polling place and station with
their ID number, with that service's security and GDPR safeguards; this
portal processes no personal data. It is shown or hidden **without
touching code**, e.g. when the official lookup is closed, with the
environment variable `CENS_CONSULTA_ENABLED` (`1` = visible, `0` =
hidden; visible by default). The address the button opens is set with
`CENS_CONSULTA_URL`.

An environment variable was chosen (rather than a switch inside the
portal) because the application keeps no state: it has no database and no
active admin area, so a change saved inside the portal would be lost on
restart and would not be the same on every instance.

**Two views.** Tabs «By station» and «By polling place»
(`/cens/?vista=mesa|col_legi`). The polling-place view groups by
(`COL_LEGI`, `COL_LEGI_LLOC`) and shows the address, the «Map» button
(`COL_LEGI_URL` link to Google Maps, in a new tab), the number of stations
and the total roll. This view's CSV also includes the list of
«district-section-station» entries for each polling place. If the same
building has two addresses (two entries with different stations), it
appears in two rows. Both views can be sorted, searched and exported.

**Map.** Third tab, «Map» (`/cens/?vista=mapa`): each polling place is a
**dot of the same size**, clearly visible (maroon with a white border),
pinned to its location. Around each dot there is a **blur** (radial
gradient) whose colour and intensity depend on the roll size (light red to
maroon, with a legend): together they give a heat-map effect without
covering the map. Clicking (or tapping) a dot shows the name, address,
roll size, number of stations and the Google Maps link. Zoom with the
mouse wheel, double click, + / − buttons or pinch on mobile; buttons to
re-centre and for full screen (Esc to exit). From zoom 16 onwards each
polling place's name is shown. Dots are keyboard accessible (Tab + Enter).
This tab has no table (the same data is in «By polling place»); the search
box above the map filters the dots and the download.

- Coordinates are extracted from `COL_LEGI_URL` (the `!3d<lat>!4d<lng>`
  fragment of the Google Maps link; if missing, `@lat,lng`). A polling
  place without coordinates is not shown on the map, but is in the table.
- If two entries for the same building share a location, they are drawn
  as a single dot with the summed roll and the detail of each entry.
- Library: **Leaflet 1.9.4**, served from `app/static/vendor/leaflet/`
  (BSD-2 licence included), no CDN.
- Base layer: OpenStreetMap by default. Each visitor's browser downloads
  the tiles directly from that external service. It can be changed (e.g. to
  the ICGC) with `CENS_MAPA_TILES_URL` and `CENS_MAPA_TILES_ATTRIBUTION`,
  without touching code.
- Export from this tab is the polling-place view export; the CSV adds the
  `Latitud` and `Longitud` columns.

**Export.** **CSV** and **PDF** buttons in the table header
(`/cens/exporta/csv` and `/cens/exporta/pdf`, parameters `convocatoria`,
`vista` and `q`). If the user types in the search box, `cens-table.js` adds
`q` to the links and the server applies the same filter (ignoring accents
and case), so exactly what is on screen is downloaded. The CSV is
semicolon-separated, UTF-8 with BOM (so Excel shows «Col·legi» correctly),
and ends with a total row; the PDF is an A4 page with the table and the
total.

### "Counting status per polling station" data source

The "Results per polling station" section reads a third open CSV,
different from the Results one but with the same `CODI_CONVOCATORIA`:

```
https://raw.githubusercontent.com/ajrubi/opendata/refs/heads/main/datasets/csv/public_eleccions_meses.csv
```

Each row is the status of one station at the time of the query: whether it
has opened (`OBERTA_MESA`), whether it has reported results — i.e. whether
it has been counted (`COMUNICADA_MESA` = `"SI"`) — and at what time
(`HORA_COMUNICADA_MESA`), plus its turnout counts (`AVAN1/2/3_MESA`) and
the total votes received. These values **should change while counting is
under way**, but the screen that would track them live does not exist yet:
until it does, `mesa_client.py` checks whether the CSV has changed every 5
minutes, like the other sources (`MESA_ESTAT_CACHE_TTL_SECONDS`, see "Data
updates"). For live tracking it can be lowered to 60 s. The view already
offers an "Actualitza ara" (refresh now) button (`?refresh=1`) to force an
immediate read.

**Official "% counted"**: Spain's Ministry of the Interior and Central
Electoral Board calculate it as `(reported stations / total stations) ×
100` — votes (for parties, invalid or blank) do not affect it. That is
exactly what `blueprints/mesa/services.py::build_summary()` calculates for
the summary cards; this client/view neither calculates nor shows any other
vote-based "% counted", precisely so as not to confuse it with the
official indicator.

## Data connection

The portal has no database: it reads three open CSV files with HTTP `GET`
requests, always through `services/api_clients/` (`BaseApiClient`). Each
file's address is `<BASE_URL>/<CSV_PATH>` and is set with environment
variables, without touching code:

| Source | Base variable | File variable | Default file | Used by |
|---|---|---|---|---|
| Results | `RESULTATS_API_BASE_URL` | `RESULTATS_CSV_PATH` | `public_eleccions_partits.csv` | Results, Statistics, Predictions |
| Electoral roll | `CENS_MESA_API_BASE_URL` | `CENS_MESA_CSV_PATH` | `public_eleccions_cens.csv` | Electoral roll |
| Station status | `MESA_ESTAT_API_BASE_URL` | `MESA_ESTAT_CSV_PATH` | `public_eleccions_meses.csv` | Results by station |

Default base for the three sources (Rubí City Council open data):

```
https://raw.githubusercontent.com/ajrubi/opendata/refs/heads/main/datasets/csv
```

How the connection works:

- **Timeout and retries:** `HTTP_TIMEOUT_SECONDS` (10 s) and
  `HTTP_MAX_RETRIES` (3 retries on 5xx or 429 errors).
- **In-memory cache:** each file is downloaded once and kept in memory.
  Every `*_CACHE_TTL_SECONDS` (5 minutes) a conditional GET (`ETag`) checks
  whether it has changed; see "Data updates".
- **If a source fails:** the affected section shows an error panel with a
  "Torna-ho a provar" (try again) button; the rest of the portal and
  `/healthz` keep working.
- **Transparency:** every page footer links to the original CSV shown.
- **Proxy and certificates:** if the server reaches the internet through a
  proxy, set `HTTPS_PROXY` (and `NO_PROXY`). If the network inspects HTTPS
  traffic with its own certificate, point to it with `REQUESTS_CA_BUNDLE`.

**Using it with another municipality's data.** Publish the three CSVs with
the same columns (see "Data structure") at any HTTPS address and point the
variables to it:

```bash
docker run -d -p 8080:8000 \
  -e RESULTATS_API_BASE_URL=https://data.example.org/elections \
  -e CENS_MESA_API_BASE_URL=https://data.example.org/elections \
  -e MESA_ESTAT_API_BASE_URL=https://data.example.org/elections \
  eleccions:X.Y.Z
```

Also change the name and coat of arms in the templates
(`app/templates/base.html` and `app/static/img/`): they are not licensed,
and a modified version may not be presented as an official Rubí City
Council version.

## Data structure

Common format of the three files: comma-separated CSV, fields in double
quotes, UTF-8 and a header row. Dates in Results and station status are
`DD/MM/YYYY`; in the electoral roll, `YYYY/MM/DD`. Column names must be kept
exactly as they are, even where they differ between files
(`MESA_COMUNICADA` / `COMUNICADA_MESA`, `TOTAL_VOTS_MESA` /
`TOTALS_VOTS_MESA`, `CODI_DISTRICTE_SECCIO_MEDA`). The portal's «Dades»
section shows each file's columns, types and record count live.

### `public_eleccions_partits.csv` — Results

**One row = the votes of one party at one polling station, for one
election.** Contains every published election since 1976.

| Group | Columns | Notes |
|---|---|---|
| Election | `CODI_CONVOCATORIA`, `NOM_CONVOCATORIA`, `ANY_CONVOCATORIA`, `DATA_CONVOCATORIA`, `CODI_TIPUS_CONVOCATORIA`, `TIPUS_CONVOCATORIA` | `CODI_CONVOCATORIA` (e.g. `AU2024`) links the three sources |
| Station | `DISTRICTE_MESA`, `SECCIO_MESA`, `MESA`, `CODI_DISTRICTE_SECCIO`, `CODI_DISTRICTE_SECCIO_MESA` | Station code, e.g. `1-1-A` |
| Station count | `OBERTA_MESA`, `MESA_COMUNICADA`, `HORA_COMUNICADA_MESA`, `CENS_MESA`, `AVAN1_MESA`, `AVAN2_MESA`, `AVAN3_MESA`, `NULS_VOTS_MESA`, `BLANCS_VOTS_MESA`, `TOTAL_VOTS_MESA` | Repeated on every row of the station |
| Party | `ENTEL_PARTIT`, `CODI_PARTIT`, `SIGLAS_PARTIT`, `NOM_PARTIT`, `COLOR_PARTIT`, `VOTS_PARTIT` | `COLOR_PARTIT` in hexadecimal (e.g. `#ffde00`) |
| Municipal totals | `CENS_TOTAL`, `AVAN1_TOTAL`, `AVAN2_TOTAL`, `AVAN3_TOTAL`, `TOTAL_NULS_VOTS`, `TOTAL_BLANCS_VOTS`, `TOTAL_REGIDORS` | Repeated on every row of the election |
| Metadata | `ID`, `CODI_ENS`, `NOM_ENS` | |

Calculation rules:

- **Votes for a party** in the municipality = sum of `VOTS_PARTIT` grouped
  by (`CODI_CONVOCATORIA`, `CODI_PARTIT`). There are no aggregate rows.
- **Municipal totals** (`CENS_TOTAL`, `AVAN3_TOTAL`, invalid, blank): take a
  single value; **never** sum them.
- **Turnout** = `AVAN3_TOTAL` / `CENS_TOTAL`.
- **Party %** = party votes / valid votes (parties + blank), as per the
  LOREG (Spanish electoral law).

### `public_eleccions_cens.csv` — Electoral roll

**One row = one registered voter, anonymised** (no ID number, name or date
of birth). It only holds the current roll: each publication replaces the
previous one.

| Group | Columns | Notes |
|---|---|---|
| Election | `NOM_CONVOCATORIA`, `ANY_CONVOCATORIA`, `DATA_CONVOCATORIA` | There is no `CODI_CONVOCATORIA` |
| Station and polling place | `DISTRICTE`, `SECCIO`, `MESA`, `COL_LEGI`, `COL_LEGI_LLOC`, `COL_LEGI_URL` | `DISTRICTE` with 2 digits (`01`), `SECCIO` with 3 (`001`) |
| Age (INE) | `EDAT_CENS_INE`, `CODI_INTERN_EDAD_INE`, `INTERVAL_EDAD_INE` | May be empty |
| Metadata | `DADES`, `CODI_ENS`, `NOM_ENS` | `DADES` = file generation date |

Calculation rules:

- **Roll of a station** = number of rows grouped by `DISTRICTE` + `SECCIO`
  + `MESA` + `COL_LEGI`.
- **Map coordinates:** extracted from `COL_LEGI_URL` (Google Maps link,
  fragment `!3d<latitude>!4d<longitude>`; otherwise `@lat,lng`).

### `public_eleccions_meses.csv` — Counting status

**One row = one polling station in one election.**

| Group | Columns | Notes |
|---|---|---|
| Election | `CODI_CONVOCATORIA`, `NOM_CONVOCATORIA`, `CODI_TIPUS_CONVOCATORIA`, `TIPUS_CONVOCATORIA`, `ANY_CONVOCATORIA`, `DATA_CONVOCATORIA` | Same `CODI_CONVOCATORIA` as Results |
| Station | `CODI_MESA`, `DISTRICTE_MESA`, `SECCIO_MESA`, `MESA`, `CODI_DISTRICTE_SECCIO`, `CODI_DISTRICTE_SECCIO_MEDA` | |
| Status and count | `OBERTA_MESA`, `COMUNICADA_MESA`, `HORA_COMUNICADA_MESA`, `CENS_MESA`, `AVAN1_MESA`, `AVAN2_MESA`, `AVAN3_MESA`, `NULS_VOTS_MESA`, `BLANCS_VOTS_MESA`, `TOTALS_VOTS_MESA` | `OBERTA_MESA` and `COMUNICADA_MESA` are `SI` / `NO` |
| Metadata | `ID`, `CODI_ENS`, `NOM_ENS` | |

Calculation rule: **official % counted** = stations with `COMUNICADA_MESA`
= `SI` / total stations × 100. Votes play no part.

## Data updates

The three CSVs are read from GitHub (`ajrubi/opendata`) and kept in
memory. Every `*_CACHE_TTL_SECONDS` (**5 minutes** by default) each portal
process sends a **conditional GET** with the `ETag` of the last download:

- if the file has **not** changed, GitHub answers `304 Not Modified` and
  nothing is downloaded (lightweight request);
- if it **has** changed, it is downloaded and reloaded.

This way every instance of the portal shows the same
data. After a new CSV is pushed to GitHub, the portal shows it within
**about 10 minutes at most**: up to 5 from GitHub's cache
(`raw.githubusercontent.com` answers with `max-age=300`) and up to 5 from
the portal's check.

To force it instantly: restart the application. `?refresh=1` only refreshes the
process that answers that request, not all of them.

## Prerequisites

| For… | You need |
|---|---|
| Running it locally | Python 3.10 or later and `pip` |
| Running it in a container | Docker or any OCI-compatible container engine |
| Both | Outbound HTTPS to `raw.githubusercontent.com`, where the open CSVs are (or to the configured source) |
| Memory | ~160–250 MB per `gunicorn` process with the three CSVs loaded; allow 1 GB for 2 processes |
| Only if the AI assistant is enabled | A `GROQ_API_KEY` and outbound HTTPS to `api.groq.com` |

No database, volume or extra service is needed. The polling-place map tiles
are downloaded by each visitor's browser (by default from
`tile.openstreetmap.org`), not by the server.

## Installation and start-up

Requires Python 3.10+.

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux/Mac

# 2. Install dependencies
pip install -r requirements.txt

# 3. Start the development server
python main.py
```

The portal will be available at `http://127.0.0.1:5000/`, which redirects
to `/resultats/`.

### Optional environment variables

| Variable                      | Default                                                     | Description                                   |
|--------------------------------|-------------------------------------------------------------|-----------------------------------------------|
| `RESULTATS_API_BASE_URL`       | (CSV URL on GitHub)                                          | Base of the Results source                    |
| `RESULTATS_CSV_PATH`           | `public_eleccions_partits.csv`                              | Path/file within the base above               |
| `RESULTATS_CACHE_TTL_SECONDS`  | `300`                                                        | How often (seconds) to check whether the CSV has changed (conditional GET) |
| `HTTP_TIMEOUT_SECONDS`         | `10`                                                         | Timeout of HTTP calls                         |
| `HTTP_MAX_RETRIES`             | `3`                                                          | Retries on 5xx/429 errors                     |
| `CENS_MESA_API_BASE_URL`       | (CSV URL on GitHub)                                          | Base of the roll-by-station source            |
| `CENS_MESA_CSV_PATH`           | `public_eleccions_cens.csv`                                  | Path/file within the base above               |
| `CENS_MESA_CACHE_TTL_SECONDS`  | `300`                                                        | Same, for the roll CSV |
| `MESA_ESTAT_API_BASE_URL`      | (CSV URL on GitHub)                                          | Base of the counting-status-per-station source |
| `MESA_ESTAT_CSV_PATH`          | `public_eleccions_meses.csv`                                 | Path/file within the base above               |
| `MESA_ESTAT_CACHE_TTL_SECONDS` | `300`                                                        | Same, for the counting-status CSV (can be lowered to 60 s for live tracking) |
| `CENS_API_BASE_URL`            | (empty)                                                      | Reserved for the future ID-number lookup      |
| `CENS_CONSULTA_ENABLED`        | `1`                                                          | `1` shows the «Consulta el cens» button in the roll section; `0` hides it |
| `CENS_CONSULTA_URL`            | `https://cens.rubi.cat/`                                     | Address the button opens (in a new tab)       |
| `CENS_MAPA_TILES_URL`          | `https://tile.openstreetmap.org/{z}/{x}/{y}.png`             | Base layer (XYZ tiles) of the polling-place map |
| `CENS_MAPA_TILES_ATTRIBUTION`  | `© OpenStreetMap`                                            | Mandatory attribution of the base layer (HTML) |
| `ADMIN_AREA_ENABLED`           | `0`                                                          | `1` shows "Àrea privada" in the menu and enables `/admin/` (hidden while it is a placeholder) |
| `ADMIN_API_BASE_URL`           | (empty)                                                      | Reserved for the future admin API             |
| `ADMIN_API_TOKEN`              | (empty)                                                      | Reserved for the future admin token           |

## Container deployment

The application is distributed as a **stateless** Docker image (no volume
or database): `gunicorn` listens on port 8000 and `/healthz` serves as the
health probe.

### 1. Build the image

```bash
git clone https://github.com/ajrubi/eleccions.git
cd eleccions
docker build -t eleccions:X.Y.Z .
```

The image is based on `python:3.12-slim`, runs as an unprivileged user
(uid 1000) and only contains `app/`, `main.py`, `requirements.txt`,
`LICENSE` and `NOTICE` (see `.dockerignore`).

### 2. Start the container

```bash
docker run -d --name eleccions -p 8080:8000 \
  -e CENS_CONSULTA_ENABLED=1 \
  eleccions:X.Y.Z
```

Open `http://localhost:8080/` (redirects to `/resultats/`). The first visit
to each section takes a few seconds while the CSVs download; after that
they are served from memory.

### 3. Check that it works

```bash
curl http://localhost:8080/healthz    # {"status":"ok"}
docker logs eleccions                 # "Booting worker" and no "Traceback"
```

### 4. Configuration

All configuration is through environment variables (`-e VARIABLE=value`):
see "Optional environment variables" and "Data connection". Container
specific:

| Variable | Default | Description |
|---|---|---|
| `GUNICORN_WORKERS` | `3` | `gunicorn` processes. Each has its own cache (~160–250 MB) |
| `TZ` | `Europe/Madrid` | Time zone for the times shown |
| `SECRET_KEY` | (random on each start) | Flask key. The portal uses no sessions: only set it, identical on every instance, if sessions are added |
| `HTTPS_PROXY`, `NO_PROXY` | (empty) | Outbound proxy, if the server has no direct internet access |
| `REQUESTS_CA_BUNDLE` | (empty) | Path to a custom root certificate (mounted in the container), if the network inspects HTTPS traffic |

### 5. In production

- Put it behind a reverse proxy or load balancer that terminates TLS
  (HTTPS): the container listens on plain HTTP on port 8000.
- Use `/healthz` as the liveness and readiness probe. It never calls an
  external source: if GitHub fails, the instance is not restarted and the
  page shows its own error panel.
- Several instances can run in parallel. They share nothing and all show
  the same data within minutes.
- Indicative memory limit: `GUNICORN_WORKERS` × 250 MB plus headroom (e.g.
  2 processes → 1 GB).

### 6. Upgrade to a new version

```bash
git pull
docker build -t eleccions:X.Y.Z .
docker stop eleccions && docker rm eleccions
docker run -d --name eleccions -p 8080:8000 eleccions:X.Y.Z
```

There is no data to migrate. With several instances, replace them one at a
time to avoid downtime. To roll back, start the previous version's image.

## Roadmap / upcoming sections

### Electoral roll — individual lookup by ID number (pending)
> Meanwhile, individual lookups are done on the official service
> https://cens.rubi.cat/, linked from the «Consulta el cens» button.

The roll **aggregated by station** is already implemented (see above):
anonymised data, with no personal identifier, counted by
district/section/station/polling place. What remains pending, as a
separate placeholder for the future, is **looking up an individual voter**
by ID number + date of birth.
- **API it will need**: an external read-only REST API, different from the
  roll-by-station one (`GET` by ID number + date of birth). A new
  `services/api_clients/cens_dni_client.py` (or equivalent) would be
  implemented, following the same `BaseApiClient` pattern, pointing to
  `CENS_API_BASE_URL`.
- **Security/GDPR**: unlike the roll by station, identifiable personal data
  is processed here. The future API must have strong authentication
  (OAuth2/JWT), role-based access control and an audit log (who looked up
  which voter and when), complying with the GDPR and Spain's LOPDGDD. This
  application must **not** reimplement that security: it should only call
  the endpoint with the right credentials.

### Comparative statistics
The "Turnout and abstention by election" sub-section is already
implemented (interactive stacked bar chart + table, filterable by election
type). Other comparisons are pending (e.g. evolution of votes per party
across elections), which can be added as new sub-sections following the
same `routes.py` + `services.py` pattern, reusing `get_convocatories()` /
`get_results(codi)` unchanged.
- **Security**: aggregated public data, no personal data.

### Private area / Administration
- **Current status**: hidden. While it is a placeholder it is not in the
  menu and `/admin/` returns 404 (the portal is public on the internet). It
  is re-enabled with `ADMIN_AREA_ENABLED=1`.
- **API it will need**: a future admin REST API with write operations
  (`POST`/`PUT`/`DELETE`) to manage elections and count votes per
  party/station. An `services/api_clients/admin_client.py` would be
  implemented on top of `BaseApiClient`, sending the authenticated user's
  session token in the `Authorization` header (`BaseApiClient` already
  supports it).
- **Critical security**: this is the section that actually writes data
  (vote counts, elections). The future external API must have:
  - strong OAuth2/JWT authentication for admin users;
  - role-based access control (who can count, who can create/modify
    elections);
  - a complete audit log (who did which write operation, on which
    election/station/party, and when);
  - GDPR/LOPDGDD compliance.
  This web application will only call that API with the right credentials
  — it will never reimplement that security on its own, nor write anything
  to disk or to a local database.

## Design and accessibility notes

- Corporate colours: reds and whites, with contrast designed to meet WCAG
  AA (dark red/white text on white/red background).
- "Skip to main content" link, `aria-current="page"` on the active menu
  item, tables with `<caption>`/`<th scope>`, bar chart built with
  accessible markup (`role="img"` + text label, not colour alone) instead
  of a canvas chart library.
- Responsive design: the 4 cards and the two columns (table + chart) stack
  vertically on mobile.
- Main menu (`templates/base.html`, `static/js/app.js`):
  - **Desktop (> 960px)**: bar that stays fixed on scroll, with an icon per
    section and the active section in red (`aria-current="page"`).
  - **Mobile and tablet (≤ 960px)**: compact fixed header with a «Menu»
    button (`aria-expanded`/`aria-controls`) that opens a side drawer with
    48px-high buttons. It closes with the X, by tapping outside or with
    Esc; while open, keyboard focus is trapped inside and returns to the
    button on close.
  - **Without JavaScript**: the menu is still shown as a list.
  - Respects `prefers-reduced-motion`.
- Explicit states for when there is no data («Pròximament» on the
  placeholders, empty panel when an election has no parties) and for when
  the API is slow or fails (error panel with a "Torna-ho a provar" (try
  again) button + loading overlay with `aria-live` while the page
  refreshes).

## Licence

Copyright © 2026 Ajuntament de Rubí. This project is **free software**
released under the **European Union Public Licence (EUPL) v. 1.2**: see
[`LICENSE`](LICENSE) and the ownership notice [`NOTICE`](NOTICE). The EUPL
is the licence the European Commission created so that public
administrations can share their software, and it has official versions in
every EU language, all with the same legal value.

In short:

- **You may** use, study, copy, modify and redistribute it, for example
  other councils and public administrations.
- **It will always be free.** Whoever distributes this software or a
  modified version, or offers it as an online service, must do so under the
  same EUPL and with the source code. Nobody can make a closed or
  proprietary version.
- **Authorship must be credited** to Ajuntament de Rubí: the copyright, the
  `NOTICE` and the licence must be kept, and modified versions must state
  that they have been modified and when.
- **The Council's name and coat of arms** are not licensed: a modified
  version cannot be presented as an official one.
- **Tell us about your changes.** We ask you to let us know by opening an
  *issue* or a *pull request* in this repository, so we can share the
  improvements with every council. This is a request to collaborate, not a
  condition of the licence.

The software is provided without any warranty (Articles 7 and 8 of the
EUPL).
