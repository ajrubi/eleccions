# Portal de Datos Electorales — Ayuntamiento de Rubí

**Idioma:** [Català](README.md) · Castellano · [English](README.en.md)

Portal web que consulta y presenta datos electorales abiertos del
Ayuntamiento de Rubí. Es una aplicación **cliente / backend-for-frontend**:
no tiene base de datos propia en ningún momento. Toda lectura (y, en el
futuro, escritura) de datos se hace mediante llamadas HTTP a APIs REST
externas; esta aplicación solo las consulta, las transforma/agrega para la
vista y renderiza HTML. La única "persistencia" que existe es una **caché
en memoria de corta duración** (TTL configurable) para no saturar las APIs
externas — nunca se persiste nada en disco ni en una base de datos local
(ni SQLite, ni ORM, ni ficheros).

**Pruébalo:** el portal está en funcionamiento en <https://eleccions.rubi.cat/resultats/>.

## Capturas de pantalla

| | |
|---|---|
| ![Resultados electorales](captures/resultats.png)<br>**Resultados electorales.** Elige el tipo de elección y la convocatoria (y, si quieres, distrito, sección o mesa) y verás las cifras clave: censo, participación, abstención, nulos y blancos. | ![Resultados por candidatura](captures/resultats-candidatures.png)<br>**Votos por candidatura.** Tabla y gráfico de barras con los votos y el % de cada partido, calculado sobre los votos válidos (LOREG). Se puede descargar en CSV o PDF. |
| ![Censo electoral](captures/cens.png)<br>**Censo electoral.** Censo vigente por mesa o por colegio electoral, con buscador, ordenación, mapa y descarga. El botón «Consulta el cens» lleva al servicio oficial. | ![Resultados por mesa](captures/mesa.png)<br>**Resultados por mesa.** Estado del escrutinio mesa a mesa (abierta, comunicada, hora) y el % de escrutinio oficial. |
| ![Estadísticas comparativas](captures/estadistiques.png)<br>**Estadísticas comparativas.** Evolución de la participación y la abstención, avances, votos por candidatura y partidos más votados a lo largo de los años. | ![Predicciones](captures/prediccions.png)<br>**Predicciones.** Juego estadístico: elige partidos y mira hacia dónde apunta su tendencia a partir de los resultados anteriores. |
| ![Datos abiertos](captures/dades.png)<br>**Datos.** Catálogo de los CSV abiertos que usa el portal: campos, registros y enlace para descargarlos. |  |

<p align="center"><img src="captures/mobil-menu.png" alt="Menú en móvil" width="260"><br><strong>En móvil</strong>, el menú se abre en un cajón lateral accesible.</p>

## Arquitectura

Flask con Blueprints (uno por apartado), elegido en lugar de FastAPI porque
este proyecto es, sobre todo, un renderizador de plantillas Jinja
server-side (HTML para un navegador, no un backend puramente de API), y
Flask + Blueprints encaja mejor con este patrón con menos piezas móviles.
Si en el futuro hiciera falta exponer este mismo portal como API JSON
propia, migrar a FastAPI sería sencillo porque toda la lógica de negocio ya
vive fuera de las vistas (en `services/` y `blueprints/*/services.py`).

```
app/
  __init__.py               # factory create_app(), registra los blueprints
  config.py                 # URLs base de las APIs, timeouts, TTL de caché
  blueprints/
    resultats/               # ← implementado completamente
    cens/                    # ← censo vigente agregado por mesa + exportación CSV/PDF;
                             #   búsqueda individual por DNI: placeholder futuro
    mesa/                    # ← implementado: estado del escrutinio en vivo por mesa
    estadistiques/           # ← comparativa Participación/Abstención implementada;
                             #   resto de comparativas: futuras
    prediccions/             # ← modo juego: tendencia por candidatura
    dades/                   # ← catálogo de las fuentes abiertas (campos descritos) y cálculos
    chat/                    # ← asistente IA (desactivado sin GROQ_API_KEY)
    admin/                   # ← placeholder, OCULTO (ADMIN_AREA_ENABLED=0)
  services/
    api_clients/
      base_client.py          # cliente HTTP genérico: GET/POST/PUT/DELETE,
                               # headers, timeouts, reintentos, errores
      resultats_client.py      # cliente concreto para la fuente de Resultados
      cens_client.py           # cliente concreto para la fuente de Censo (por mesa)
      mesa_client.py           # cliente concreto para el estado del escrutinio por mesa
  templates/
  static/
main.py
requirements.txt
```

### Fuente de datos de "Resultados electorales"

Hoy, la "API REST de solo lectura" de resultados es el CSV abierto
publicado en el GitHub del Ayuntamiento de Rubí:

```
https://raw.githubusercontent.com/ajrubi/opendata/refs/heads/main/datasets/csv/public_eleccions_partits.csv
```

`resultats_client.py` lo trata exactamente como un endpoint REST: hace un
`GET` a través de `BaseApiClient`, lo parsea y lo agrega en memoria, y lo
cachea con un TTL corto (`RESULTATS_CACHE_TTL_SECONDS`, por defecto 300 s).
El día que esta fuente se convierta en una API REST real, solo habrá que
cambiar `RESULTATS_API_BASE_URL` / `RESULTATS_CSV_PATH` en `config.py` (y,
si cambia la forma de la respuesta, ajustar `_fetch_dataframe` en este
mismo fichero) — ninguna otra parte del proyecto necesita cambiar.

### Fuente de datos de "Censo electoral" (agregado por mesa)

Del mismo modo, el censo agregado por mesa se lee de otro CSV abierto,
tratado también como un endpoint REST de solo lectura:

```
https://raw.githubusercontent.com/ajrubi/opendata/refs/heads/main/datasets/csv/public_eleccions_cens.csv
```

Es un microdato **anonimizado** (una fila = un elector censado, sin DNI ni
ningún otro identificador personal: solo su ubicación de mesa y variables
demográficas agregables como edad, sexo y estudios). `cens_client.py` lo
cachea igual que `resultats_client.py` (TTL corto,
`CENS_MESA_CACHE_TTL_SECONDS`), pero se mantiene deliberadamente "delgado":
solo sirve filas en crudo; el recuento por mesa (agrupar por
distrito/sección/mesa/colegio y contar filas) se hace en
`blueprints/cens/services.py`, no en el cliente.

**Sin histórico.** Este CSV contiene siempre y solo el censo de las últimas
elecciones o de las próximas: cuando el Ayuntamiento publica uno nuevo, el
fichero se sustituye entero. Por eso la página «Censo electoral» no tiene
selector de convocatoria: muestra directamente el título del censo vigente
(p. ej. «Cens electoral · Eleccions Generals 2026»). Las cifras cambian en
cada carga, así que no deben fijarse como valores de control.

Un censo nuevo (o cualquier cambio en los CSV de GitHub) aparece en el
portal en unos minutos, igual en todas las instancias: véase
«Actualización de los datos» más abajo.

**Botón «Consulta el cens».** Un recuadro «¿Dónde me toca votar?» con un
botón que abre la consulta oficial del censo (`https://cens.rubi.cat/`) en
una pestaña nueva. Es donde cada ciudadano puede buscar su colegio y mesa
con el DNI, con las garantías de seguridad y RGPD de ese servicio; este
portal no trata ningún dato personal. Se muestra u oculta **sin tocar
código**, p. ej. cuando la consulta oficial está cerrada, con la variable
de entorno `CENS_CONSULTA_ENABLED` (`1` = visible, `0` = oculto; por
defecto, visible). La dirección que abre el botón se cambia con
`CENS_CONSULTA_URL`.

Se eligió una variable de entorno (y no un interruptor dentro del portal)
porque la aplicación no guarda estado: no tiene base de datos ni área de
administración activa, y un cambio guardado dentro del portal se perdería
al reiniciarlo y no sería igual en todas las instancias.

**Dos vistas.** Pestañas «Por mesa» y «Por colegio electoral»
(`/cens/?vista=mesa|col_legi`). La vista por colegio agrupa por
(`COL_LEGI`, `COL_LEGI_LLOC`) y muestra la dirección, el botón «Mapa»
(enlace `COL_LEGI_URL` a Google Maps, en una pestaña nueva), el número de
mesas y el censo total. El CSV de esta vista incluye, además, la lista de
mesas «distrito-sección-mesa» de cada colegio. Si un mismo centro tiene dos
direcciones (dos entradas con mesas diferentes), sale en dos filas. Las dos
vistas se pueden ordenar, buscar y exportar.

**Mapa.** Tercera pestaña, «Mapa» (`/cens/?vista=mapa`): cada colegio
electoral es un **punto del mismo tamaño**, bien visible (granate con borde
blanco), fijado en su ubicación. Alrededor de cada punto hay un
**difuminado** (degradado radial) con el color y la intensidad según el
censo (de rojo claro a granate, con leyenda): juntos hacen el efecto de
mapa de calor sin tapar el mapa. Al hacer clic (o tocar) un punto aparecen
el nombre, la dirección, el censo, el número de mesas y el enlace a Google
Maps. Zoom con la rueda del ratón, doble clic, botones + / − o pellizco en
móvil; botones para volver a centrar y de pantalla completa (Esc para
salir). A partir del zoom 16 se muestra el nombre de cada colegio. Los
puntos son accesibles con el teclado (Tab + Enter). Esta pestaña no tiene
tabla (los mismos datos están en «Por colegio electoral»); el buscador de
encima del mapa filtra los puntos y lo que se descarga.

- Las coordenadas se extraen de `COL_LEGI_URL` (el fragmento
  `!3d<lat>!4d<lng>` del enlace de Google Maps; si no está, `@lat,lng`).
  Un colegio sin coordenadas no sale en el mapa, pero sí en la tabla.
- Si dos entradas de un mismo centro comparten ubicación, se dibujan como
  un solo punto con el censo sumado y el detalle de cada entrada.
- Biblioteca: **Leaflet 1.9.4**, servida desde `app/static/vendor/leaflet/`
  (licencia BSD-2 incluida), sin CDN.
- Capa de fondo: OpenStreetMap por defecto. El navegador de cada visitante
  descarga las teselas directamente de este servicio externo. Se puede
  cambiar (p. ej. por el ICGC) con `CENS_MAPA_TILES_URL` y
  `CENS_MAPA_TILES_ATTRIBUTION`, sin tocar código.
- La exportación desde esta pestaña es la de la vista por colegio; el CSV
  añade las columnas `Latitud` y `Longitud`.

**Exportación.** Botones **CSV** y **PDF** en la cabecera de la tabla
(`/cens/exporta/csv` y `/cens/exporta/pdf`, parámetros `convocatoria`,
`vista` y `q`). Si el usuario escribe en el buscador, `cens-table.js` añade
`q` a los enlaces y el servidor aplica el mismo filtro (sin acentos ni
mayúsculas), de modo que se descarga exactamente lo que se ve. El CSV va
separado por punto y coma, en UTF-8 con BOM (para que Excel muestre bien
«Col·legi»), y termina con una fila de total; el PDF es un A4 con la tabla
y el total.

### Fuente de datos de "Estado del escrutinio por mesa"

El apartado "Resultados por mesa electoral" lee un tercer CSV abierto,
distinto del de Resultados pero con el mismo `CODI_CONVOCATORIA`:

```
https://raw.githubusercontent.com/ajrubi/opendata/refs/heads/main/datasets/csv/public_eleccions_meses.csv
```

Cada fila es el estado de una mesa en el momento de la consulta: si ya se
ha abierto (`OBERTA_MESA`), si ya ha comunicado resultados — es decir, si
ya está escrutada (`COMUNICADA_MESA` = `"SI"`) — y a qué hora
(`HORA_COMUNICADA_MESA`), además de sus recuentos de avance
(`AVAN1/2/3_MESA`) y el total de votos recibidos. Estos valores **deberían
cambiar mientras dura el escrutinio**, pero la pantalla que haría un
seguimiento en vivo todavía no existe: mientras no esté, `mesa_client.py`
comprueba si el CSV ha cambiado cada 5 minutos, como el resto de fuentes
(`MESA_ESTAT_CACHE_TTL_SECONDS`, véase «Actualización de los datos»). Para
un seguimiento en vivo se puede bajar a 60 s. La vista ya ofrece un botón
"Actualiza ara" (`?refresh=1`) para forzar una lectura inmediata.

**"% de escrutinio" oficial**: el Ministerio del Interior y la Junta
Electoral Central lo calculan como `(mesas comunicadas / total de mesas) ×
100` — los votos (a partidos, nulos o en blanco) no alteran nada. Es
exactamente lo que calcula `blueprints/mesa/services.py::build_summary()`
para las tarjetas de resumen; este cliente/vista no calcula ni muestra
ningún otro "% escrutado" basado en votos, precisamente para no confundirlo
con el indicador oficial.

## Conexión a los datos

El portal no tiene base de datos: lee tres ficheros CSV abiertos con
peticiones HTTP `GET`, siempre a través de `services/api_clients/`
(`BaseApiClient`). La dirección de cada fichero es `<BASE_URL>/<CSV_PATH>`
y se configura con variables de entorno, sin tocar código:

| Fuente | Variable de la base | Variable del fichero | Fichero por defecto | Apartados que la usan |
|---|---|---|---|---|
| Resultados | `RESULTATS_API_BASE_URL` | `RESULTATS_CSV_PATH` | `public_eleccions_partits.csv` | Resultados, Estadísticas, Predicciones |
| Censo | `CENS_MESA_API_BASE_URL` | `CENS_MESA_CSV_PATH` | `public_eleccions_cens.csv` | Censo electoral |
| Estado de las mesas | `MESA_ESTAT_API_BASE_URL` | `MESA_ESTAT_CSV_PATH` | `public_eleccions_meses.csv` | Resultados por mesa |

Base por defecto de las tres fuentes (datos abiertos del Ayuntamiento de
Rubí):

```
https://raw.githubusercontent.com/ajrubi/opendata/refs/heads/main/datasets/csv
```

Cómo se hace la conexión:

- **Tiempo de espera y reintentos:** `HTTP_TIMEOUT_SECONDS` (10 s) y
  `HTTP_MAX_RETRIES` (3 reintentos ante errores 5xx o 429).
- **Caché en memoria:** cada fichero se descarga una vez y se guarda en
  memoria. Cada `*_CACHE_TTL_SECONDS` (5 minutos) se comprueba si ha
  cambiado con un GET condicional (`ETag`); véase «Actualización de los
  datos».
- **Si una fuente falla:** el apartado afectado muestra un panel de error
  con el botón «Torna-ho a provar»; el resto del portal y `/healthz` siguen
  funcionando.
- **Transparencia:** el pie de cada página enlaza el CSV original que se
  muestra.
- **Proxy y certificados:** si el servidor sale a internet por un proxy, hay
  que definir `HTTPS_PROXY` (y `NO_PROXY`). Si la red inspecciona el tráfico
  HTTPS con un certificado propio, hay que indicarlo con
  `REQUESTS_CA_BUNDLE`.

**Usarlo con los datos de otro municipio.** Publicad los tres CSV con las
mismas columnas (véase «Estructura de los datos») en cualquier dirección
HTTPS y apuntad a ella las variables:

```bash
docker run -d -p 8080:8000 \
  -e RESULTATS_API_BASE_URL=https://datos.example.org/elecciones \
  -e CENS_MESA_API_BASE_URL=https://datos.example.org/elecciones \
  -e MESA_ESTAT_API_BASE_URL=https://datos.example.org/elecciones \
  eleccions:X.Y.Z
```

Cambiad también el nombre y el escudo de las plantillas
(`app/templates/base.html` y `app/static/img/`): no se licencian y una
versión modificada no puede presentarse como oficial del Ayuntamiento de
Rubí.

## Estructura de los datos

Formato común de los tres ficheros: CSV separado por comas, campos entre
comillas dobles, UTF-8 y fila de cabecera. Las fechas de Resultados y del
estado de las mesas van en formato `DD/MM/AAAA`; las del censo, en
`AAAA/MM/DD`. Los nombres de columna deben respetarse tal cual, incluso
cuando difieren entre ficheros (`MESA_COMUNICADA` / `COMUNICADA_MESA`,
`TOTAL_VOTS_MESA` / `TOTALS_VOTS_MESA`, `CODI_DISTRICTE_SECCIO_MEDA`). El
apartado «Dades» del portal muestra en vivo las columnas, el tipo y el
número de registros de cada fichero.

### `public_eleccions_partits.csv` — Resultados

**Una fila = los votos de una candidatura en una mesa, para una
convocatoria.** Contiene todas las convocatorias publicadas desde 1976.

| Grupo | Columnas | Notas |
|---|---|---|
| Convocatoria | `CODI_CONVOCATORIA`, `NOM_CONVOCATORIA`, `ANY_CONVOCATORIA`, `DATA_CONVOCATORIA`, `CODI_TIPUS_CONVOCATORIA`, `TIPUS_CONVOCATORIA` | `CODI_CONVOCATORIA` (p. ej. `AU2024`) enlaza las tres fuentes |
| Mesa | `DISTRICTE_MESA`, `SECCIO_MESA`, `MESA`, `CODI_DISTRICTE_SECCIO`, `CODI_DISTRICTE_SECCIO_MESA` | Código de mesa, p. ej. `1-1-A` |
| Recuento de la mesa | `OBERTA_MESA`, `MESA_COMUNICADA`, `HORA_COMUNICADA_MESA`, `CENS_MESA`, `AVAN1_MESA`, `AVAN2_MESA`, `AVAN3_MESA`, `NULS_VOTS_MESA`, `BLANCS_VOTS_MESA`, `TOTAL_VOTS_MESA` | Se repiten en todas las filas de la mesa |
| Candidatura | `ENTEL_PARTIT`, `CODI_PARTIT`, `SIGLAS_PARTIT`, `NOM_PARTIT`, `COLOR_PARTIT`, `VOTS_PARTIT` | `COLOR_PARTIT` en hexadecimal (p. ej. `#ffde00`) |
| Totales municipales | `CENS_TOTAL`, `AVAN1_TOTAL`, `AVAN2_TOTAL`, `AVAN3_TOTAL`, `TOTAL_NULS_VOTS`, `TOTAL_BLANCS_VOTS`, `TOTAL_REGIDORS` | Se repiten en todas las filas de la convocatoria |
| Metadatos | `ID`, `CODI_ENS`, `NOM_ENS` | |

Reglas de cálculo:

- **Votos de una candidatura** en el municipio = suma de `VOTS_PARTIT`
  agrupando por (`CODI_CONVOCATORIA`, `CODI_PARTIT`). No hay ninguna fila
  de agregado.
- **Totales municipales** (`CENS_TOTAL`, `AVAN3_TOTAL`, nulos, blancos): se
  toma un solo valor; **nunca** se suman.
- **Participación** = `AVAN3_TOTAL` / `CENS_TOTAL`.
- **% de cada candidatura** = votos de la candidatura / votos válidos
  (candidaturas + blancos), según la LOREG.

### `public_eleccions_cens.csv` — Censo electoral

**Una fila = un elector censado, anonimizado** (sin DNI, nombre ni fecha de
nacimiento). Solo contiene el censo vigente: cada publicación sustituye a la
anterior.

| Grupo | Columnas | Notas |
|---|---|---|
| Convocatoria | `NOM_CONVOCATORIA`, `ANY_CONVOCATORIA`, `DATA_CONVOCATORIA` | No hay `CODI_CONVOCATORIA` |
| Mesa y colegio | `DISTRICTE`, `SECCIO`, `MESA`, `COL_LEGI`, `COL_LEGI_LLOC`, `COL_LEGI_URL` | `DISTRICTE` con 2 cifras (`01`), `SECCIO` con 3 (`001`) |
| Edad (INE) | `EDAT_CENS_INE`, `CODI_INTERN_EDAD_INE`, `INTERVAL_EDAD_INE` | Pueden ir vacíos |
| Metadatos | `DADES`, `CODI_ENS`, `NOM_ENS` | `DADES` = fecha de generación del fichero |

Reglas de cálculo:

- **Censo de una mesa** = número de filas agrupando por `DISTRICTE` +
  `SECCIO` + `MESA` + `COL_LEGI`.
- **Coordenadas del mapa:** se extraen de `COL_LEGI_URL` (enlace de Google
  Maps, fragmento `!3d<latitud>!4d<longitud>`; si no está, `@lat,lng`).

### `public_eleccions_meses.csv` — Estado del escrutinio

**Una fila = una mesa en una convocatoria.**

| Grupo | Columnas | Notas |
|---|---|---|
| Convocatoria | `CODI_CONVOCATORIA`, `NOM_CONVOCATORIA`, `CODI_TIPUS_CONVOCATORIA`, `TIPUS_CONVOCATORIA`, `ANY_CONVOCATORIA`, `DATA_CONVOCATORIA` | Mismo `CODI_CONVOCATORIA` que Resultados |
| Mesa | `CODI_MESA`, `DISTRICTE_MESA`, `SECCIO_MESA`, `MESA`, `CODI_DISTRICTE_SECCIO`, `CODI_DISTRICTE_SECCIO_MEDA` | |
| Estado y recuento | `OBERTA_MESA`, `COMUNICADA_MESA`, `HORA_COMUNICADA_MESA`, `CENS_MESA`, `AVAN1_MESA`, `AVAN2_MESA`, `AVAN3_MESA`, `NULS_VOTS_MESA`, `BLANCS_VOTS_MESA`, `TOTALS_VOTS_MESA` | `OBERTA_MESA` y `COMUNICADA_MESA` valen `SI` / `NO` |
| Metadatos | `ID`, `CODI_ENS`, `NOM_ENS` | |

Regla de cálculo: **% de escrutinio oficial** = mesas con
`COMUNICADA_MESA` = `SI` / total de mesas × 100. Los votos no intervienen.

## Actualización de los datos

Los tres CSV se leen de GitHub (`ajrubi/opendata`) y se guardan en
memoria. Cada `*_CACHE_TTL_SECONDS` (por defecto **5 minutos**) cada
proceso del portal hace un **GET condicional** con el `ETag` de la última
descarga:

- si el fichero **no** ha cambiado, GitHub responde `304 Not Modified` y
  no se descarga nada (petición ligera);
- si **sí** ha cambiado, se descarga y se vuelve a cargar.

Así todas las instancias del portal muestran los
mismos datos. Después de subir un CSV nuevo a GitHub, el portal lo enseña
en **unos 10 minutos como máximo**: hasta 5 de la caché de GitHub
(`raw.githubusercontent.com` responde con `max-age=300`) y hasta 5 de la
comprobación del portal.

Para forzarlo al instante: reiniciar la aplicación. `?refresh=1` solo refresca el
proceso que responde a esa petición, no todos.

## Requisitos previos

| Para… | Hace falta |
|---|---|
| Ejecutarlo en local | Python 3.10 o superior y `pip` |
| Ejecutarlo en un contenedor | Docker o cualquier motor compatible con imágenes OCI |
| Ambos casos | Salida HTTPS hacia `raw.githubusercontent.com`, donde están los CSV abiertos (o hacia la fuente que se configure) |
| Memoria | ~160–250 MB por proceso `gunicorn` con los tres CSV cargados; para 2 procesos, reservad 1 GB |
| Solo si se activa el asistente IA | Clave `GROQ_API_KEY` y salida HTTPS hacia `api.groq.com` |

No hace falta ninguna base de datos, volumen ni servicio adicional. Las
teselas del mapa de colegios las descarga el navegador de cada visitante
(por defecto, de `tile.openstreetmap.org`), no el servidor.

## Instalación y arranque

Requiere Python 3.10+.

```bash
# 1. Crear y activar un entorno virtual
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux/Mac

# 2. Instalar dependencias
pip install -r requirements.txt

# 3. Arrancar el servidor de desarrollo
python main.py
```

El portal quedará disponible en `http://127.0.0.1:5000/`, que redirige a
`/resultats/`.

### Variables de entorno opcionales

| Variable                      | Por defecto                                                 | Descripción                                   |
|--------------------------------|-------------------------------------------------------------|-----------------------------------------------|
| `RESULTATS_API_BASE_URL`       | (URL del CSV en GitHub)                                      | Base de la fuente de Resultados               |
| `RESULTATS_CSV_PATH`           | `public_eleccions_partits.csv`                              | Ruta/fichero dentro de la base anterior       |
| `RESULTATS_CACHE_TTL_SECONDS`  | `300`                                                        | Cada cuántos segundos se comprueba si el CSV ha cambiado (GET condicional) |
| `HTTP_TIMEOUT_SECONDS`         | `10`                                                         | Timeout de las llamadas HTTP                  |
| `HTTP_MAX_RETRIES`             | `3`                                                          | Reintentos ante errores 5xx/429               |
| `CENS_MESA_API_BASE_URL`       | (URL del CSV en GitHub)                                      | Base de la fuente de Censo agregado por mesa  |
| `CENS_MESA_CSV_PATH`           | `public_eleccions_cens.csv`                                  | Ruta/fichero dentro de la base anterior       |
| `CENS_MESA_CACHE_TTL_SECONDS`  | `300`                                                        | Ídem para el CSV del censo |
| `MESA_ESTAT_API_BASE_URL`      | (URL del CSV en GitHub)                                      | Base de la fuente de estado del escrutinio por mesa |
| `MESA_ESTAT_CSV_PATH`          | `public_eleccions_meses.csv`                                 | Ruta/fichero dentro de la base anterior       |
| `MESA_ESTAT_CACHE_TTL_SECONDS` | `300`                                                        | Ídem para el CSV de estado del escrutinio (se puede bajar a 60 s para un seguimiento en vivo) |
| `CENS_API_BASE_URL`            | (vacío)                                                      | Reservada para la futura búsqueda por DNI     |
| `CENS_CONSULTA_ENABLED`        | `1`                                                          | `1` muestra el botón «Consulta el cens» en el apartado Censo; `0` lo oculta |
| `CENS_CONSULTA_URL`            | `https://cens.rubi.cat/`                                     | Dirección que abre este botón (en una pestaña nueva) |
| `CENS_MAPA_TILES_URL`          | `https://tile.openstreetmap.org/{z}/{x}/{y}.png`             | Capa de fondo (teselas XYZ) del mapa de colegios |
| `CENS_MAPA_TILES_ATTRIBUTION`  | `© OpenStreetMap`                                            | Atribución obligatoria de la capa de fondo (HTML) |
| `ADMIN_AREA_ENABLED`           | `0`                                                          | `1` muestra "Àrea privada" en el menú y activa `/admin/` (oculta mientras sea un placeholder) |
| `ADMIN_API_BASE_URL`           | (vacío)                                                      | Reservada para la futura API de administración |
| `ADMIN_API_TOKEN`              | (vacío)                                                      | Reservada para el futuro token de administración |

## Despliegue con contenedor

La aplicación se distribuye como una imagen Docker **sin estado** (ningún
volumen ni base de datos): `gunicorn` escucha en el puerto 8000 y `/healthz`
sirve de sonda de salud.

### 1. Construir la imagen

```bash
git clone https://github.com/ajrubi/eleccions.git
cd eleccions
docker build -t eleccions:X.Y.Z .
```

La imagen parte de `python:3.12-slim`, se ejecuta con un usuario sin
privilegios (uid 1000) y solo contiene `app/`, `main.py`,
`requirements.txt`, `LICENSE` y `NOTICE` (véase `.dockerignore`).

### 2. Arrancar el contenedor

```bash
docker run -d --name eleccions -p 8080:8000 \
  -e CENS_CONSULTA_ENABLED=1 \
  eleccions:X.Y.Z
```

Abrid `http://localhost:8080/` (redirige a `/resultats/`). La primera visita
a cada apartado tarda unos segundos porque descarga los CSV; después se
sirven desde la memoria.

### 3. Comprobar que funciona

```bash
curl http://localhost:8080/healthz    # {"status":"ok"}
docker logs eleccions                 # "Booting worker" y ningún "Traceback"
```

### 4. Configuración

Toda la configuración es por variables de entorno (`-e VARIABLE=valor`):
véanse «Variables de entorno opcionales» y «Conexión a los datos». Propias
del contenedor:

| Variable | Por defecto | Descripción |
|---|---|---|
| `GUNICORN_WORKERS` | `3` | Procesos `gunicorn`. Cada uno tiene su caché (~160–250 MB) |
| `TZ` | `Europe/Madrid` | Zona horaria de las horas que se muestran |
| `SECRET_KEY` | (aleatoria en cada arranque) | Clave de Flask. El portal no usa sesiones: solo hay que fijarla, igual en todas las instancias, si se añaden |
| `HTTPS_PROXY`, `NO_PROXY` | (vacío) | Proxy de salida, si el servidor no sale directamente a internet |
| `REQUESTS_CA_BUNDLE` | (vacío) | Ruta de un certificado raíz propio (montado en el contenedor), si la red inspecciona el tráfico HTTPS |

### 5. En producción

- Ponedlo detrás de un proxy inverso o balanceador que haga el TLS (HTTPS):
  el contenedor escucha en HTTP en el puerto 8000.
- Usad `/healthz` como sonda de vida y de disponibilidad. No consulta ninguna
  fuente externa: si GitHub falla, la instancia no se reinicia y la página
  muestra su panel de error.
- Se pueden ejecutar varias instancias en paralelo. No comparten nada y
  todas muestran los mismos datos en pocos minutos.
- Límite de memoria orientativo: `GUNICORN_WORKERS` × 250 MB más un margen
  (p. ej. 2 procesos → 1 GB).

### 6. Actualizar a una versión nueva

```bash
git pull
docker build -t eleccions:X.Y.Z .
docker stop eleccions && docker rm eleccions
docker run -d --name eleccions -p 8080:8000 eleccions:X.Y.Z
```

No hay datos que migrar. Con varias instancias, sustituidlas de una en una
para no cortar el servicio. Para volver atrás, arrancad la imagen de la
versión anterior.

## Hoja de ruta / próximos apartados

### Censo electoral — búsqueda individual por DNI (pendiente)
> Mientras tanto, la consulta individual se hace en el servicio oficial
> https://cens.rubi.cat/, enlazado con el botón «Consulta el cens».

El censo **agregado por mesa** ya está implementado (véase más arriba):
datos anonimizados, sin ningún identificador personal, contados por
distrito/sección/mesa/colegio. Lo que queda pendiente, como placeholder
separado de cara al futuro, es la **búsqueda de un elector individual** por
DNI + fecha de nacimiento.
- **API que necesitará**: una API REST externa de solo lectura, distinta de
  la del censo por mesa (`GET` por DNI + fecha de nacimiento). Se
  implementaría un nuevo `services/api_clients/cens_dni_client.py` (o
  equivalente), siguiendo el mismo patrón de `BaseApiClient`, apuntando a
  `CENS_API_BASE_URL`.
- **Seguridad/RGPD**: a diferencia del censo por mesa, aquí sí se tratan
  datos personales identificables. La futura API deberá tener autenticación
  robusta (OAuth2/JWT), control de acceso por roles y registro de auditoría
  (quién ha consultado qué elector y cuándo), cumpliendo el RGPD/LOPDGDD.
  Esta aplicación **no** debe reimplementar esta seguridad: solo debe
  consumir el endpoint con las credenciales adecuadas.

### Estadísticas comparativas
El subapartado "Participación y abstención por convocatoria" ya está
implementado (gráfico de barras apiladas interactivo + tabla, filtrable por
tipo de elección). Quedan pendientes otras comparativas (p. ej. evolución
de votos por candidatura entre convocatorias), que se pueden añadir como
nuevos subapartados siguiendo el mismo patrón `routes.py` + `services.py`,
reutilizando `get_convocatories()` / `get_results(codi)` sin cambios.
- **Seguridad**: datos públicos agregados, sin datos personales.

### Área privada / Administración
- **Estado actual**: oculta. Mientras sea un placeholder no sale en el menú
  y `/admin/` devuelve 404 (el portal es público en internet). Se vuelve a
  activar con `ADMIN_AREA_ENABLED=1`.
- **API que necesitará**: una futura API REST de administración con
  operaciones de escritura (`POST`/`PUT`/`DELETE`) para gestionar
  convocatorias y escrutar votos por partido/mesa. Se implementaría un
  `services/api_clients/admin_client.py` sobre `BaseApiClient`, enviando el
  token de sesión del usuario autenticado en la cabecera `Authorization`
  (`BaseApiClient` ya lo soporta).
- **Seguridad crítica**: este es el apartado que realmente escribe datos
  (recuentos de votos, convocatorias). La futura API externa deberá tener:
  - autenticación robusta OAuth2/JWT para los usuarios administradores;
  - control de acceso por roles (quién puede escrutar, quién puede
    crear/modificar convocatorias);
  - registro de auditoría completo (quién ha hecho qué operación de
    escritura, sobre qué convocatoria/mesa/partido, y cuándo);
  - cumplimiento del RGPD/LOPDGDD.
  Esta aplicación web solo consumirá esta API con las credenciales
  adecuadas — nunca reimplementará esta seguridad por su cuenta, ni
  escribirá nada en disco o en una base de datos local.

## Notas de diseño y accesibilidad

- Colores corporativos: rojos y blancos, con contraste pensado para cumplir
  WCAG AA (texto rojo oscuro/blanco sobre fondo blanco/rojo).
- Enlace "Salta al contingut principal", `aria-current="page"` en el
  elemento de menú activo, tablas con `<caption>`/`<th scope>`, gráfico de
  barras implementado con marcado accesible (`role="img"` + etiqueta de
  texto, no solo color) en lugar de una librería de gráficos con canvas.
- Diseño responsive: las 4 tarjetas y las dos columnas (tabla + gráfico) se
  apilan en vertical en móvil.
- Menú principal (`templates/base.html`, `static/js/app.js`):
  - **Escritorio (> 960px)**: barra fija al hacer scroll, con icono por
    apartado y el apartado activo en rojo (`aria-current="page"`).
  - **Móvil y tableta (≤ 960px)**: cabecera compacta y fija con botón
    «Menú» (`aria-expanded`/`aria-controls`) que abre un cajón lateral con
    botones de 48px de alto. Se cierra con la X, tocando fuera o con Esc;
    mientras está abierto, el foco del teclado queda atrapado en él y al
    cerrarlo vuelve al botón.
  - **Sin JavaScript**: el menú se muestra igualmente como lista.
  - Respeta `prefers-reduced-motion`.
- Estados explícitos para cuando no hay datos («Pròximament» en los
  placeholders, panel vacío cuando una convocatoria no tiene candidaturas)
  y para cuando la API tarda o falla (panel de error con botón "Torna-ho a
  provar" + overlay de carga con `aria-live` mientras se refresca la
  página).

## Licencia

Copyright © 2026 Ayuntamiento de Rubí. Este proyecto es **software libre**
publicado bajo la **Licencia Pública de la Unión Europea (EUPL) v. 1.2**:
véase [`LICENSE`](LICENSE) y el aviso de titularidad [`NOTICE`](NOTICE).
La EUPL es la licencia que la Comisión Europea creó para que las
administraciones públicas compartan su software, y tiene versiones
oficiales en todas las lenguas de la UE, incluido el castellano, con el
mismo valor jurídico.

En resumen:

- **Se puede** usar, estudiar, copiar, modificar y redistribuir, por
  ejemplo por parte de otros ayuntamientos y administraciones públicas.
- **Siempre será libre.** Quien distribuya este software o una versión
  modificada, o lo ofrezca como servicio en línea, debe hacerlo bajo la
  misma EUPL y con el código fuente. Nadie puede hacer una versión cerrada
  o privativa.
- **Hay que reconocer la autoría** del Ayuntamiento de Rubí: deben
  conservarse el copyright, el aviso `NOTICE` y la licencia, y las
  versiones modificadas deben indicar que se han modificado y cuándo.
- **El nombre y el escudo** del Ayuntamiento no se licencian: una versión
  modificada no puede presentarse como oficial.
- **Comunicadnos las modificaciones.** Os pedimos que nos aviséis abriendo
  una *issue* o un *pull request* en este repositorio, para poder compartir
  las mejoras con todos los ayuntamientos. Es una petición de colaboración,
  no una condición de la licencia.

El software se entrega sin ninguna garantía (artículos 7 y 8 de la EUPL).
