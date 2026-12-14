# Portal de Dades Electorals — Ajuntament de Rubí

**Idioma:** Català · [Castellano](README.es.md) · [English](README.en.md)

Portal web que consulta i presenta dades electorals obertes de l'Ajuntament
de Rubí. És una aplicació **client / backend-for-frontend**: no té base de
dades pròpia en cap moment. Tota lectura (i, en el futur, escriptura) de
dades es fa mitjançant crides HTTP a APIs REST externes; aquesta aplicació
només les consulta, les transforma/agrega per a la vista, i renderitza
HTML. L'única "persistència" que existeix és una **caché en memòria de
curta durada** (TTL configurable) per no saturar les APIs externes — mai
es persisteix res a disc ni a una base de dades local (ni SQLite, ni ORM,
ni fitxers).

**Prova-ho:** el portal està en funcionament a <https://eleccions.rubi.cat/resultats/>.

## Captures de pantalla

| | |
|---|---|
| ![Resultats electorals](captures/resultats.png)<br>**Resultats electorals.** Tria el tipus d'elecció i la convocatòria (i, si vols, districte, secció o mesa) i veuràs les xifres clau: cens, participació, abstenció, nuls i blancs. | ![Resultats per candidatura](captures/resultats-candidatures.png)<br>**Vots per candidatura.** Taula i gràfic de barres amb els vots i el % de cada partit, calculat sobre els vots vàlids (LOREG). Es pot descarregar en CSV o PDF. |
| ![Cens electoral](captures/cens.png)<br>**Cens electoral.** Cens vigent per mesa o per col·legi electoral, amb cercador, ordenació, mapa i descàrrega. El botó «Consulta el cens» porta al servei oficial. | ![Resultats per mesa](captures/mesa.png)<br>**Resultats per mesa.** Estat de l'escrutini mesa a mesa (oberta, comunicada, hora) i el % d'escrutini oficial. |
| ![Estadístiques comparatives](captures/estadistiques.png)<br>**Estadístiques comparatives.** Evolució de la participació i l'abstenció, avanços, vots per candidatura i partits més votats al llarg dels anys. | ![Prediccions](captures/prediccions.png)<br>**Prediccions.** Joc estadístic: tria partits i mira cap a on apunta la seva tendència a partir dels resultats anteriors. |
| ![Dades obertes](captures/dades.png)<br>**Dades.** Catàleg dels CSV oberts que fa servir el portal: camps, registres i enllaç per descarregar-los. |  |

<p align="center"><img src="captures/mobil-menu.png" alt="Menú en mòbil" width="260"><br><strong>En mòbil</strong>, el menú s'obre en un calaix lateral accessible.</p>

## Arquitectura

Flask amb Blueprints (un per apartat), triat en lloc de FastAPI perquè
aquest projecte és, sobretot, un renderitzador de plantilles Jinja
server-side (HTML per a un navegador, no un backend purament d'API), i
Flask + Blueprints encaixa millor amb aquest patró amb menys peces mòbils.
Si en el futur calgués exposar aquest mateix portal com a API JSON pròpia,
migrar a FastAPI seria senzill perquè tota la lògica de negoci ja viu fora
de les vistes (a `services/` i `blueprints/*/services.py`).

```
app/
  __init__.py               # factory create_app(), registra els blueprints
  config.py                 # URLs base de les APIs, timeouts, TTL de caché
  blueprints/
    resultats/               # ← implementat completament
    cens/                    # ← cens vigent agregat per mesa + exportació CSV/PDF;
                             #   cerca individual per DNI: placeholder futur
    mesa/                    # ← implementat: estat d'escrutini en viu per mesa
    estadistiques/           # ← comparativa Participació/Abstenció implementada;
                             #   resta de comparatives: futures
    prediccions/             # ← mode joc: tendència per candidatura
    dades/                   # ← catàleg de les fonts obertes (camps descrits) i càlculs
    chat/                    # ← assistent IA (desactivat sense GROQ_API_KEY)
    admin/                   # ← placeholder, OCULT (ADMIN_AREA_ENABLED=0)
  services/
    api_clients/
      base_client.py          # client HTTP genèric: GET/POST/PUT/DELETE,
                               # headers, timeouts, reintents, errors
      resultats_client.py      # client concret per a la font de Resultats
      cens_client.py           # client concret per a la font de Cens (per mesa)
      mesa_client.py           # client concret per a l'estat d'escrutini per mesa
  templates/
  static/
main.py
requirements.txt
```

### Font de dades de "Resultats electorals"

Avui, la "API REST de només lectura" de resultats és el CSV obert publicat
al GitHub de l'Ajuntament de Rubí:

```
https://raw.githubusercontent.com/ajrubi/opendata/refs/heads/main/datasets/csv/public_eleccions_partits.csv
```

`resultats_client.py` el tracta exactament com un endpoint REST: hi fa un
`GET` a través de `BaseApiClient`, el parseja i l'agrega en memòria, i el
cacheja amb un TTL curt (`RESULTATS_CACHE_TTL_SECONDS`, per defecte 300s).
El dia que aquesta font es converteixi en una API REST real, només caldrà
canviar `RESULTATS_API_BASE_URL` / `RESULTATS_CSV_PATH` a `config.py` (i,
si canvia la forma de la resposta, ajustar `_fetch_dataframe` en aquest
mateix fitxer) — cap altra part del projecte necessita canviar.

### Font de dades de "Cens electoral" (agregat per mesa)

De la mateixa manera, el cens agregat per mesa es llegeix d'un altre CSV
obert, tractat també com un endpoint REST de només lectura:

```
https://raw.githubusercontent.com/ajrubi/opendata/refs/heads/main/datasets/csv/public_eleccions_cens.csv
```

És un microdau **anonimitzat** (una fila = un elector censat, sense DNI ni
cap altre identificador personal: només la seva ubicació de mesa i
variables demogràfiques agregables com edat, sexe, estudis). `cens_client.py`
el cacheja igual que `resultats_client.py` (TTL curt, `CENS_MESA_CACHE_TTL_SECONDS`),
però es manté deliberadament "prim": només serveix files crues; el
comptatge per mesa (agrupar per districte/secció/mesa/col·legi i comptar
files) es fa a `blueprints/cens/services.py`, no al client.

**Sense històric.** Aquest CSV conté sempre i només el cens de les últimes
eleccions o de les properes: quan l'Ajuntament en publica un de nou, el
fitxer se substitueix sencer. Per això la pàgina «Cens electoral» no té
selector de convocatòria: mostra directament el títol del cens vigent
(p. ex. «Cens electoral · Eleccions Generals 2026»). Les xifres canvien a
cada càrrega, així que no s'han de fixar com a valors de control.

Un cens nou (o qualsevol canvi als CSV de GitHub) surt al portal en uns
minuts, igual a totes les instàncies: vegeu «Actualització de les dades» més
avall.

**Botó «Consulta el cens».** Un requadre «On em toca votar?» amb un botó
que obre la consulta oficial del cens (`https://cens.rubi.cat/`) en una
pestanya nova. És on cada ciutadà pot buscar el seu col·legi i mesa amb el
DNI, amb les garanties de seguretat i RGPD d'aquell servei; aquest portal
no tracta cap dada personal. Es mostra o s'amaga **sense tocar codi**,
p. ex. quan la consulta oficial està tancada, amb la variable d'entorn
`CENS_CONSULTA_ENABLED` (`1` = visible, `0` = ocult; per defecte, visible).
L'adreça que obre el botó es canvia amb `CENS_CONSULTA_URL`.

Es va triar una variable d'entorn (i no un interruptor dins el portal)
perquè l'aplicació no guarda estat: no té base de dades ni àrea
d'administració activa, i un canvi desat dins el portal es perdria en
reiniciar-lo i no seria igual a totes les instàncies.

**Dues vistes.** Pestanyes «Per mesa» i «Per col·legi electoral»
(`/cens/?vista=mesa|col_legi`). La vista per col·legi agrupa per
(`COL_LEGI`, `COL_LEGI_LLOC`) i mostra l'adreça, el botó «Mapa» (enllaç
`COL_LEGI_URL` a Google Maps, en una pestanya nova), el nombre de meses i
el cens total. El CSV d'aquesta vista inclou, a més, la llista de meses
«districte-secció-mesa» de cada col·legi. Si un
mateix centre té dues adreces (dues entrades amb meses diferents), surt en
dues files. Les dues vistes es poden ordenar, cercar i exportar.

**Mapa.** Tercera pestanya, «Mapa» (`/cens/?vista=mapa`): cada col·legi
electoral és un **punt del mateix tamany**, ben visible (granat amb vora
blanca), clavat a la seva ubicació. Al voltant de cada punt hi ha un
**difuminat** (degradat radial) amb el color i la intensitat segons el cens
(de vermell clar a granat, amb llegenda): junts fan l'efecte de mapa de
calor sense tapar el mapa. En fer clic (o tocar) un punt surten el nom,
l'adreça, el cens, el nombre de meses i l'enllaç a Google Maps. Zoom amb
la roda del ratolí, doble clic, botons + / − o pessic en mòbil; botons per
tornar a centrar i de pantalla completa (Esc per sortir). A partir del zoom
16 es mostra el nom de cada col·legi. Els punts són accessibles amb el
teclat (Tab + Enter). Aquesta pestanya no té taula (les mateixes dades
són a «Per col·legi electoral»); el cercador de sobre el mapa filtra els
punts i el que es descarrega.

- Les coordenades s'extreuen de `COL_LEGI_URL` (el fragment
  `!3d<lat>!4d<lng>` de l'enllaç de Google Maps; si no hi és, `@lat,lng`).
  Un col·legi sense coordenades no surt al mapa, però sí a la taula.
- Si dues entrades d'un mateix centre comparteixen ubicació, es dibuixen
  com un sol punt amb el cens sumat i el detall de cada entrada.
- Biblioteca: **Leaflet 1.9.4**, servida des de `app/static/vendor/leaflet/`
  (llicència BSD-2 inclosa), sense CDN.
- Capa de fons: OpenStreetMap per defecte. El navegador de cada visitant
  descarrega les teseles directament d'aquest servei extern. Es pot canviar
  (p. ex. per l'ICGC) amb `CENS_MAPA_TILES_URL` i
  `CENS_MAPA_TILES_ATTRIBUTION`, sense tocar codi.
- L'exportació des d'aquesta pestanya és la de la vista per col·legi; el
  CSV hi afegeix les columnes `Latitud` i `Longitud`.

**Exportació.** Botons **CSV** i **PDF** a la capçalera de la taula
(`/cens/exporta/csv` i `/cens/exporta/pdf`, paràmetres `convocatoria`,
`vista` i `q`). Si l'usuari escriu al cercador, `cens-table.js` afegeix `q` als
enllaços i el servidor aplica el mateix filtre (sense accents ni
majúscules), de manera que es descarrega exactament el que es veu. El CSV
va separat per punt i coma, en UTF-8 amb BOM (perquè Excel mostri bé
«Col·legi»), i acaba amb una fila de total; el PDF és un A4 amb la taula i
el total.

### Font de dades de "Estat d'escrutini per mesa"

L'apartat "Resultats per mesa electoral" llegeix un tercer CSV obert,
diferent del de Resultats però amb el mateix `CODI_CONVOCATORIA`:

```
https://raw.githubusercontent.com/ajrubi/opendata/refs/heads/main/datasets/csv/public_eleccions_meses.csv
```

Cada fila és l'estat d'una mesa en el moment de la consulta: si ja s'ha
obert (`OBERTA_MESA`), si ja ha comunicat resultats — és a dir, si ja està
escrutinada (`COMUNICADA_MESA` = `"SI"`) — i a quina hora (`HORA_COMUNICADA_MESA`),
a més dels seus recomptes d'avanç (`AVAN1/2/3_MESA`) i el total de vots
rebuts. Aquests valors **haurien de canviar mentre dura l'escrutini**, però
la pantalla que en faria un seguiment en viu encara no existeix: mentre no
hi sigui, `mesa_client.py` comprova si el CSV ha canviat cada 5 minuts, com
la resta de fonts (`MESA_ESTAT_CACHE_TTL_SECONDS`, vegeu «Actualització de
les dades»). Per a un seguiment en viu es pot baixar a 60 s. La vista ja
ofereix un botó "Actualitza ara" (`?refresh=1`) per forçar una lectura
immediata.

**"% d'escrutini" oficial**: el Ministeri de l'Interior i la Junta
Electoral Central el calculen com `(mesas comunicades / total de mesas) ×
100` — els vots (a partits, nuls o blancs) no hi alteren res. És
exactament el que calcula `blueprints/mesa/services.py::build_summary()`
per a les targetes de resum; aquest client/vista no calcula ni mostra cap
altre "% escrutat" basat en vots, precisament per no confondre'l amb
l'indicador oficial.

## Connexió a les dades

El portal no té base de dades: llegeix tres fitxers CSV oberts amb peticions
HTTP `GET`, sempre a través de `services/api_clients/` (`BaseApiClient`).
L'adreça de cada fitxer és `<BASE_URL>/<CSV_PATH>` i es configura amb
variables d'entorn, sense tocar codi:

| Font | Variable de la base | Variable del fitxer | Fitxer per defecte | Apartats que l'utilitzen |
|---|---|---|---|---|
| Resultats | `RESULTATS_API_BASE_URL` | `RESULTATS_CSV_PATH` | `public_eleccions_partits.csv` | Resultats, Estadístiques, Prediccions |
| Cens | `CENS_MESA_API_BASE_URL` | `CENS_MESA_CSV_PATH` | `public_eleccions_cens.csv` | Cens electoral |
| Estat de les meses | `MESA_ESTAT_API_BASE_URL` | `MESA_ESTAT_CSV_PATH` | `public_eleccions_meses.csv` | Resultats per mesa |

Base per defecte de les tres fonts (dades obertes de l'Ajuntament de Rubí):

```
https://raw.githubusercontent.com/ajrubi/opendata/refs/heads/main/datasets/csv
```

Com es fa la connexió:

- **Temps d'espera i reintents:** `HTTP_TIMEOUT_SECONDS` (10 s) i
  `HTTP_MAX_RETRIES` (3 reintents davant errors 5xx o 429).
- **Caché en memòria:** cada fitxer es descarrega un cop i es guarda en
  memòria. Cada `*_CACHE_TTL_SECONDS` (5 minuts) es comprova si ha canviat
  amb un GET condicional (`ETag`); vegeu «Actualització de les dades».
- **Si una font falla:** l'apartat afectat mostra un panell d'error amb el
  botó «Torna-ho a provar»; la resta del portal i `/healthz` continuen
  funcionant.
- **Transparència:** el peu de cada pàgina enllaça el CSV original que
  s'hi mostra.
- **Proxy i certificats:** si el servidor surt a internet per un proxy, cal
  definir `HTTPS_PROXY` (i `NO_PROXY`). Si la xarxa inspecciona el trànsit
  HTTPS amb un certificat propi, cal indicar-lo amb `REQUESTS_CA_BUNDLE`.

**Fer-lo servir amb les dades d'un altre municipi.** Publiqueu els tres
CSV amb les mateixes columnes (vegeu «Estructura de les dades») a qualsevol
adreça HTTPS i apunteu-hi les variables:

```bash
docker run -d -p 8080:8000 \
  -e RESULTATS_API_BASE_URL=https://dades.example.org/eleccions \
  -e CENS_MESA_API_BASE_URL=https://dades.example.org/eleccions \
  -e MESA_ESTAT_API_BASE_URL=https://dades.example.org/eleccions \
  eleccions:X.Y.Z
```

Canvieu també el nom i l'escut de les plantilles (`app/templates/base.html`
i `app/static/img/`): no es llicencien i una versió modificada no es pot
presentar com a oficial de l'Ajuntament de Rubí.

## Estructura de les dades

Format comú dels tres fitxers: CSV separat per comes, camps entre cometes
dobles, UTF-8 i fila de capçalera. Les dates de Resultats i de l'estat de
les meses van en format `DD/MM/AAAA`; les del cens, en `AAAA/MM/DD`. Els
noms de columna s'han de respectar tal com són, fins i tot quan difereixen
entre fitxers (`MESA_COMUNICADA` / `COMUNICADA_MESA`, `TOTAL_VOTS_MESA` /
`TOTALS_VOTS_MESA`, `CODI_DISTRICTE_SECCIO_MEDA`). L'apartat «Dades» del
portal mostra en viu les columnes, el tipus i el nombre de registres de cada
fitxer.

### `public_eleccions_partits.csv` — Resultats

**Una fila = els vots d'una candidatura en una mesa, per a una convocatòria.**
Conté totes les convocatòries publicades des de 1976.

| Grup | Columnes | Notes |
|---|---|---|
| Convocatòria | `CODI_CONVOCATORIA`, `NOM_CONVOCATORIA`, `ANY_CONVOCATORIA`, `DATA_CONVOCATORIA`, `CODI_TIPUS_CONVOCATORIA`, `TIPUS_CONVOCATORIA` | `CODI_CONVOCATORIA` (p. ex. `AU2024`) enllaça les tres fonts |
| Mesa | `DISTRICTE_MESA`, `SECCIO_MESA`, `MESA`, `CODI_DISTRICTE_SECCIO`, `CODI_DISTRICTE_SECCIO_MESA` | Codi de mesa, p. ex. `1-1-A` |
| Recompte de la mesa | `OBERTA_MESA`, `MESA_COMUNICADA`, `HORA_COMUNICADA_MESA`, `CENS_MESA`, `AVAN1_MESA`, `AVAN2_MESA`, `AVAN3_MESA`, `NULS_VOTS_MESA`, `BLANCS_VOTS_MESA`, `TOTAL_VOTS_MESA` | Es repeteixen a totes les files de la mesa |
| Candidatura | `ENTEL_PARTIT`, `CODI_PARTIT`, `SIGLAS_PARTIT`, `NOM_PARTIT`, `COLOR_PARTIT`, `VOTS_PARTIT` | `COLOR_PARTIT` en hexadecimal (p. ex. `#ffde00`) |
| Totals municipals | `CENS_TOTAL`, `AVAN1_TOTAL`, `AVAN2_TOTAL`, `AVAN3_TOTAL`, `TOTAL_NULS_VOTS`, `TOTAL_BLANCS_VOTS`, `TOTAL_REGIDORS` | Es repeteixen a totes les files de la convocatòria |
| Metadades | `ID`, `CODI_ENS`, `NOM_ENS` | |

Regles de càlcul:

- **Vots d'una candidatura** al municipi = suma de `VOTS_PARTIT` agrupant per
  (`CODI_CONVOCATORIA`, `CODI_PARTIT`). No hi ha cap fila d'agregat.
- **Totals municipals** (`CENS_TOTAL`, `AVAN3_TOTAL`, nuls, blancs): s'agafa
  un sol valor; **mai** no se sumen.
- **Participació** = `AVAN3_TOTAL` / `CENS_TOTAL`.
- **% de cada candidatura** = vots de la candidatura / vots vàlids
  (candidatures + blancs), segons la LOREG.

### `public_eleccions_cens.csv` — Cens electoral

**Una fila = un elector censat, anonimitzat** (sense DNI, nom ni data de
naixement). Només conté el cens vigent: cada publicació substitueix
l'anterior.

| Grup | Columnes | Notes |
|---|---|---|
| Convocatòria | `NOM_CONVOCATORIA`, `ANY_CONVOCATORIA`, `DATA_CONVOCATORIA` | No hi ha `CODI_CONVOCATORIA` |
| Mesa i col·legi | `DISTRICTE`, `SECCIO`, `MESA`, `COL_LEGI`, `COL_LEGI_LLOC`, `COL_LEGI_URL` | `DISTRICTE` amb 2 xifres (`01`), `SECCIO` amb 3 (`001`) |
| Edat (INE) | `EDAT_CENS_INE`, `CODI_INTERN_EDAD_INE`, `INTERVAL_EDAD_INE` | Poden anar buits |
| Metadades | `DADES`, `CODI_ENS`, `NOM_ENS` | `DADES` = data de generació del fitxer |

Regles de càlcul:

- **Cens d'una mesa** = nombre de files agrupant per `DISTRICTE` + `SECCIO`
  + `MESA` + `COL_LEGI`.
- **Coordenades del mapa:** s'extreuen de `COL_LEGI_URL` (enllaç de Google
  Maps, fragment `!3d<latitud>!4d<longitud>`; si no hi és, `@lat,lng`).

### `public_eleccions_meses.csv` — Estat de l'escrutini

**Una fila = una mesa en una convocatòria.**

| Grup | Columnes | Notes |
|---|---|---|
| Convocatòria | `CODI_CONVOCATORIA`, `NOM_CONVOCATORIA`, `CODI_TIPUS_CONVOCATORIA`, `TIPUS_CONVOCATORIA`, `ANY_CONVOCATORIA`, `DATA_CONVOCATORIA` | Mateix `CODI_CONVOCATORIA` que Resultats |
| Mesa | `CODI_MESA`, `DISTRICTE_MESA`, `SECCIO_MESA`, `MESA`, `CODI_DISTRICTE_SECCIO`, `CODI_DISTRICTE_SECCIO_MEDA` | |
| Estat i recompte | `OBERTA_MESA`, `COMUNICADA_MESA`, `HORA_COMUNICADA_MESA`, `CENS_MESA`, `AVAN1_MESA`, `AVAN2_MESA`, `AVAN3_MESA`, `NULS_VOTS_MESA`, `BLANCS_VOTS_MESA`, `TOTALS_VOTS_MESA` | `OBERTA_MESA` i `COMUNICADA_MESA` valen `SI` / `NO` |
| Metadades | `ID`, `CODI_ENS`, `NOM_ENS` | |

Regla de càlcul: **% d'escrutini oficial** = meses amb `COMUNICADA_MESA` =
`SI` / total de meses × 100. Els vots no hi intervenen.

## Actualització de les dades

Els tres CSV es llegeixen de GitHub (`ajrubi/opendata`) i es guarden en
memòria. Cada `*_CACHE_TTL_SECONDS` (per defecte **5 minuts**) cada procés
del portal fa un **GET condicional** amb l'`ETag` de l'última descàrrega:

- si el fitxer **no** ha canviat, GitHub respon `304 Not Modified` i no es
  descarrega res (petició lleugera);
- si **ha** canviat, es descarrega i es torna a carregar.

Així totes les instàncies del portal mostren les
mateixes dades. Després de pujar un CSV nou a GitHub, el portal l'ensenya en
**uns 10 minuts com a màxim**: fins a 5 de la caché de GitHub
(`raw.githubusercontent.com` respon amb `max-age=300`) i fins a 5 de la
comprovació del portal.

Per forçar-ho a l'instant: reiniciar l'aplicació. `?refresh=1` només refresca el
procés que respon aquella petició, no tots.

## Requisits previs

| Per a… | Cal |
|---|---|
| Executar-lo en local | Python 3.10 o superior i `pip` |
| Executar-lo en un contenidor | Docker o qualsevol motor compatible amb imatges OCI |
| Tots dos casos | Sortida HTTPS cap a `raw.githubusercontent.com`, on són els CSV oberts (o cap a la font que es configuri) |
| Memòria | ~160–250 MB per procés `gunicorn` amb els tres CSV carregats; per a 2 processos, reserveu 1 GB |
| Només si s'activa l'assistent IA | Clau `GROQ_API_KEY` i sortida HTTPS cap a `api.groq.com` |

No cal cap base de dades, volum ni servei addicional. Les teseles del mapa
de col·legis les descarrega el navegador de cada visitant (per defecte, de
`tile.openstreetmap.org`), no el servidor.

## Instal·lació i arrencada

Requereix Python 3.10+.

```bash
# 1. Crear i activar un entorn virtual
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux/Mac

# 2. Instal·lar dependències
pip install -r requirements.txt

# 3. Arrencar el servidor de desenvolupament
python main.py
```

El portal quedarà disponible a `http://127.0.0.1:5000/`, que redirigeix a
`/resultats/`.

### Variables d'entorn opcionals

| Variable                      | Per defecte                                                | Descripció                                   |
|--------------------------------|-------------------------------------------------------------|-----------------------------------------------|
| `RESULTATS_API_BASE_URL`       | (URL del CSV a GitHub)                                       | Base de la font de Resultats                  |
| `RESULTATS_CSV_PATH`           | `public_eleccions_partits.csv`                              | Path/fitxer dins la base anterior             |
| `RESULTATS_CACHE_TTL_SECONDS`  | `300`                                                        | Cada quants segons es comprova si el CSV ha canviat (GET condicional) |
| `HTTP_TIMEOUT_SECONDS`         | `10`                                                         | Timeout de les crides HTTP                    |
| `HTTP_MAX_RETRIES`             | `3`                                                          | Reintents davant errors 5xx/429               |
| `CENS_MESA_API_BASE_URL`       | (URL del CSV a GitHub)                                       | Base de la font de Cens agregat per mesa      |
| `CENS_MESA_CSV_PATH`           | `public_eleccions_cens.csv`                                  | Path/fitxer dins la base anterior             |
| `CENS_MESA_CACHE_TTL_SECONDS`  | `300`                                                        | Ídem per al CSV del cens |
| `MESA_ESTAT_API_BASE_URL`      | (URL del CSV a GitHub)                                       | Base de la font d'estat d'escrutini per mesa  |
| `MESA_ESTAT_CSV_PATH`          | `public_eleccions_meses.csv`                                 | Path/fitxer dins la base anterior             |
| `MESA_ESTAT_CACHE_TTL_SECONDS` | `300`                                                        | Ídem per al CSV d'estat d'escrutini (es pot baixar a 60 s per a un seguiment en viu) |
| `CENS_API_BASE_URL`            | (buit)                                                       | Reservada per a la futura cerca per DNI       |
| `CENS_CONSULTA_ENABLED`        | `1`                                                          | `1` mostra el botó «Consulta el cens» a l'apartat Cens; `0` l'amaga |
| `CENS_CONSULTA_URL`            | `https://cens.rubi.cat/`                                     | Adreça que obre aquest botó (en una pestanya nova) |
| `CENS_MAPA_TILES_URL`          | `https://tile.openstreetmap.org/{z}/{x}/{y}.png`             | Capa de fons (teseles XYZ) del mapa de col·legis |
| `CENS_MAPA_TILES_ATTRIBUTION`  | `© OpenStreetMap`                                            | Atribució obligatòria de la capa de fons (HTML) |
| `ADMIN_AREA_ENABLED`           | `0`                                                          | `1` mostra "Àrea privada" al menú i activa `/admin/` (oculta mentre sigui un placeholder) |
| `ADMIN_API_BASE_URL`           | (buit)                                                       | Reservada per a la futura API d'administració |
| `ADMIN_API_TOKEN`              | (buit)                                                       | Reservada per al futur token d'administració  |

## Desplegament amb contenidor

L'aplicació es distribueix com una imatge Docker **sense estat** (cap volum
ni base de dades): `gunicorn` escolta al port 8000 i `/healthz` serveix de
sonda de salut.

### 1. Construir la imatge

```bash
git clone https://github.com/ajrubi/eleccions.git
cd eleccions
docker build -t eleccions:X.Y.Z .
```

La imatge parteix de `python:3.12-slim`, s'executa amb un usuari sense
privilegis (uid 1000) i només conté `app/`, `main.py`, `requirements.txt`,
`LICENSE` i `NOTICE` (vegeu `.dockerignore`).

### 2. Arrencar el contenidor

```bash
docker run -d --name eleccions -p 8080:8000 \
  -e CENS_CONSULTA_ENABLED=1 \
  eleccions:X.Y.Z
```

Obriu `http://localhost:8080/` (redirigeix a `/resultats/`). La primera
visita a cada apartat triga uns segons perquè descarrega els CSV; després es
serveixen des de la memòria.

### 3. Comprovar que funciona

```bash
curl http://localhost:8080/healthz    # {"status":"ok"}
docker logs eleccions                 # "Booting worker" i cap "Traceback"
```

### 4. Configuració

Tota la configuració és per variables d'entorn (`-e VARIABLE=valor`): vegeu
«Variables d'entorn opcionals» i «Connexió a les dades». Pròpies del
contenidor:

| Variable | Per defecte | Descripció |
|---|---|---|
| `GUNICORN_WORKERS` | `3` | Processos `gunicorn`. Cada un té la seva caché (~160–250 MB) |
| `TZ` | `Europe/Madrid` | Zona horària de les hores que es mostren |
| `SECRET_KEY` | (aleatòria en cada arrencada) | Clau de Flask. El portal no fa servir sessions: només cal fixar-la, igual a totes les instàncies, si se n'afegeixen |
| `HTTPS_PROXY`, `NO_PROXY` | (buit) | Proxy de sortida, si el servidor no surt directament a internet |
| `REQUESTS_CA_BUNDLE` | (buit) | Ruta d'un certificat arrel propi (muntat al contenidor), si la xarxa inspecciona el trànsit HTTPS |

### 5. En producció

- Poseu-lo darrere d'un proxy invers o balancejador que faci el TLS
  (HTTPS): el contenidor escolta en HTTP al port 8000.
- Feu servir `/healthz` com a sonda de vida i de disponibilitat. No consulta
  cap font externa: si GitHub falla, la instància no es reinicia i la pàgina
  mostra el seu panell d'error.
- Es poden executar diverses instàncies en paral·lel. No comparteixen res i
  totes mostren les mateixes dades en pocs minuts.
- Límit de memòria orientatiu: `GUNICORN_WORKERS` × 250 MB més un marge
  (p. ex. 2 processos → 1 GB).

### 6. Actualitzar a una versió nova

```bash
git pull
docker build -t eleccions:X.Y.Z .
docker stop eleccions && docker rm eleccions
docker run -d --name eleccions -p 8080:8000 eleccions:X.Y.Z
```

No hi ha dades a migrar. Amb diverses instàncies, substituïu-les d'una en
una per no tallar el servei. Per tornar enrere, arrenqueu la imatge de la
versió anterior.

## Roadmap / pròxims apartats

### Cens electoral — cerca individual per DNI (pendent)
> Mentrestant, la consulta individual es fa al servei oficial
> https://cens.rubi.cat/, enllaçat amb el botó «Consulta el cens».

El cens **agregat per mesa** ja està implementat (vegeu més amunt): dades
anonimitzades, sense cap identificador personal, comptades per
districte/secció/mesa/col·legi. El que queda pendent, com a placeholder
separat de cara al futur, és la **cerca d'un elector individual** per DNI +
data de naixement.
- **API que necessitarà**: una API REST externa de només lectura, diferent
  de la del cens per mesa (`GET` per DNI + data de naixement). S'implementaria
  un nou `services/api_clients/cens_dni_client.py` (o equivalent), seguint
  el mateix patró de `BaseApiClient`, apuntant a `CENS_API_BASE_URL`.
- **Seguretat/RGPD**: a diferència del cens per mesa, aquí sí es tracten
  dades personals identificables. La futura API haurà de tenir autenticació
  robusta (OAuth2/JWT), control d'accés per rols i registre d'auditoria (qui
  ha consultat quin elector i quan), complint el RGPD/LOPDGDD. Aquesta
  aplicació **no** ha de reimplementar aquesta seguretat: només ha de
  consumir l'endpoint amb les credencials adequades.

### Estadístiques comparatives
El sub-apartat "Participació i abstenció per convocatòria" ja està
implementat (gràfic de barres apilades interactiu + taula, filtrable per
tipus d'elecció). Queden pendents altres comparatives (p. ex. evolució de
vots per candidatura entre convocatòries), que es poden afegir com a nous
sub-apartats seguint el mateix patró `routes.py` + `services.py`,
reutilitzant `get_convocatories()` / `get_results(codi)` sense canvis.
- **Seguretat**: dades públiques agregades, sense dades personals.

### Àrea privada / Administració
- **Estat actual**: oculta. Mentre sigui un placeholder no surt al menú i
  `/admin/` retorna 404 (el portal és públic a internet). Es torna a
  activar amb `ADMIN_AREA_ENABLED=1`.
- **API que necessitarà**: una futura API REST d'administració amb
  operacions d'escriptura (`POST`/`PUT`/`DELETE`) per gestionar
  convocatòries i escrutinar vots per partit/mesa. Es implementaria un
  `services/api_clients/admin_client.py` sobre `BaseApiClient`, enviant el
  token de sessió de l'usuari autenticat a la capçalera `Authorization`
  (`BaseApiClient` ja ho suporta).
- **Seguretat crítica**: aquest és l'apartat que realment escriu dades
  (recomptes de vots, convocatòries). La futura API externa haurà de tenir:
  - autenticació robusta OAuth2/JWT per als usuaris administradors;
  - control d'accés per rols (qui pot escrutar, qui pot crear/modificar
    convocatòries);
  - registre d'auditoria complet (qui ha fet quina operació d'escriptura,
    sobre quina convocatòria/mesa/partit, i quan);
  - compliment RGPD/LOPDGDD.
  Aquesta aplicació web només consumirà aquesta API amb les credencials
  adequades — mai reimplementarà aquesta seguretat pel seu compte, ni
  escriurà res a disc o a una base de dades local.

## Notes de disseny i accessibilitat

- Colors corporatius: vermells i blancs, amb contrast pensat per complir
  WCAG AA (text vermell fosc/blanc sobre fons blanc/vermell).
- Enllaç "Salta al contingut principal", `aria-current="page"` a l'element
  de menú actiu, taules amb `<caption>`/`<th scope>`, gràfic de barres
  implementat amb marcatge accessible (`role="img"` + etiqueta de text, no
  només color) en lloc d'una llibreria de gràfics amb canvas.
- Disseny responsive: les 4 targetes i les dues columnes (taula + gràfic)
  s'apilen en vertical en mòbil.
- Menú principal (`templates/base.html`, `static/js/app.js`):
  - **Escriptori (> 960px)**: barra fixa en fer scroll, amb icona per
    apartat i l'apartat actiu en vermell (`aria-current="page"`).
  - **Mòbil i tauleta (≤ 960px)**: capçalera compacta i fixa amb botó
    «Menú» (`aria-expanded`/`aria-controls`) que obre un calaix lateral
    amb botons de 48px d'alçada. Es tanca amb la X, tocant fora o amb
    Esc; mentre és obert, el focus del teclat hi queda atrapat i en
    tancar torna al botó.
  - **Sense JavaScript**: el menú es mostra igualment com a llista.
  - Respecta `prefers-reduced-motion`.
- Estats explícits per quan no hi ha dades («Pròximament» als placeholders,
  panell buit quan una convocatòria no té candidatures) i per quan l'API
  triga o falla (panell d'error amb botó "Torna-ho a provar" + overlay de
  càrrega amb `aria-live` mentre es refresca la pàgina).

## Llicència

Copyright © 2026 Ajuntament de Rubí. Aquest projecte és **programari
lliure** publicat sota la **Llicència Pública de la Unió Europea (EUPL)
v. 1.2**: vegeu [`LICENSE`](LICENSE) i l'avís de titularitat
[`NOTICE`](NOTICE). La EUPL és la llicència que la Comissió Europea va crear
perquè les administracions públiques comparteixin el seu programari, i té
versions oficials en totes les llengües de la UE, amb el mateix valor
jurídic.

En resum:

- **Es pot** fer servir, estudiar, copiar, modificar i redistribuir, per
  exemple per part d'altres ajuntaments i administracions públiques.
- **Sempre serà lliure.** Qui distribueixi aquest programari o una versió
  modificada, o l'ofereixi com a servei en línia, ho ha de fer sota la
  mateixa EUPL i amb el codi font. Ningú no en pot fer una versió tancada
  o privativa.
- **Cal reconèixer l'autoria** de l'Ajuntament de Rubí: s'han de conservar
  el copyright, l'avís `NOTICE` i la llicència, i les versions modificades
  han d'indicar que s'han modificat i quan.
- **El nom i l'escut** de l'Ajuntament no es llicencien: una versió
  modificada no es pot presentar com a oficial.
- **Comuniqueu-nos les modificacions.** Us demanem que ens aviseu obrint una
  *issue* o un *pull request* en aquest repositori, per poder compartir les
  millores amb tots els ajuntaments. És una petició de col·laboració, no
  una condició de la llicència.

El programari es lliura sense cap garantia (articles 7 i 8 de la EUPL).
