# open-codito / `open-co3`

**Un inspector limpio (clean-room), 100 % biblioteca estándar, sin conexión al IDE, para archivos de proyecto, librería y PLCopen XML de CODESYS.**

> **Desarrollo temprano (0.x).** `open-codito` sigue en desarrollo
> temprano `0.x` y es considerablemente más joven que sus proyectos
> hermanos (`open-smc2`, `open-ab`, `open-awl`, `open-zap`,
> `open-loguito`, `open-cimu`). Los formatos y el esquema JSON pueden
> cambiar entre versiones menores — confíe en los informes de la CLI
> para lo que necesite hoy, y espere bordes sin pulir.

Pruébelo en el navegador — **visor web en vivo** (sin bundler, Pyodide,
los archivos nunca salen de su navegador):
<https://siegzeon0079.github.io/open-codito/>

`open-co3` lee archivos de automatización industrial generados por
CODESYS V2.3 y CODESYS V3 (y los archivos que los agrupan) sin el IDE del
fabricante, sin dependencias en tiempo de ejecución y sin ejecutar nunca
código de proyecto:

- **PLCopen XML de CODESYS V3** (TC6 v2.0/v2.01): ST, SFC, CFC (con
  colapso de conectores y `executionOrderId`), LD/FBD, GVLs, tareas,
  librerías y estructura de proyecto.
- **Contenedores ZIP sin cifrar de CODESYS V3** (`.project`,
  `.compiled-library`, `.package`): las tablas de cadenas/esquemas
  `__shared_data_storage_*`, el deserializador `0x28092002`, el árbol de
  objetos `.meta`, POUs ST (SP14 `TextLines` y SP19+
  `TextBlobForSerialisation`), POUs NWL (LD/FBD/IL), implementaciones CFC
  y SFC, y stubs de librería compilada con las firmas públicas de
  `__lmd__.auxiliary`.
- **Binario CODESYS V2.3** (`.pro` / `.lib`, magia `CoDeSys+`): cabecera,
  caché de librerías incrustadas, configuración de tareas, GVLs,
  `VAR_CONFIG`, DUTs y POUs ST/FBD; además del formato de texto `.exp`.
- **File-Based Storage de CODESYS** (árboles de carpetas `.fbsproj` /
  `.fbslib`, árboles comprimidos, `.fbslibpack`): objetos ST, archivos
  GVL/DUT, miembros OOP, dispositivos y configuración de tareas. Los
  espacios de trabajo JSON `.fbsws` se clasifican con un aviso; inspeccione
  directamente sus carpetas miembro `.fbsproj` / `.fbslib`.
- **XML de configuración de símbolos** (``Symbolconfiguration.xsd``).
- **Referencias cruzadas** (`--xref`): cada símbolo indexado como lectura
  / escritura / llamada en GVLs, declaraciones, cuerpos ST, operandos
  NWL/CFC/SFC y llamadas de tarea, con banderas de declaraciones sin
  uso.
- **Renderizado SVG ISA-101.01** (`--svg <dir>`): dibujos deterministas
  de ladder, FBD IEC 61131-3 real (con conversión NWL a ST), CFC con
  cuadrícula normalizada, SFC y árboles de dispositivos, listos para el
  simulador gracias a las costuras `data-sim-*`.
- **Rutas alternativas que nunca fallan de forma dura**: paquetes
  `.projectarchive`, punteros Git LFS, avisos 7z/Rar, tablas de cadenas
  `.compileinfo`, ZIPs `.package` y archivos de opciones `.opt` UTF-16
  (clasificados con avisos).

Python **>= 3.11**, **cero dependencias en tiempo de ejecución**.

## Instalación

```bash
pip install -e . --no-build-isolation
```

## Uso

```bash
open-co3 <archivo_o_dir> [...]                  # informe legible
open-co3 --json <archivo_o_dir> [...]           # carga JSON (esquema v0.1)
open-co3 --json -o salida.json Samples/
open-co3 --nwl [NOMBRE_POU] <archivo_o_dir>      # topología LD/NWL
open-co3 --xref <archivo_o_dir> [...]            # referencias cruzadas
open-co3 --recover-strings sp13_downgrade.project
open-co3 --svg salida_svg <archivo_o_dir> [...]  # exportación SVG ISA-101.01
open-co3 --version
```

Los directorios de destino se recorren de forma recursiva y se detienen
en las raíces `.fbsproj` / `.fbslib` (los proyectos FBS se inspeccionan
como una unidad).

Ejecución de ejemplo sobre un corpus real (paralela,
`ProcessPoolExecutor`):

```bash
python3 scripts/test_samples.py Samples/ | tail -n 20
```

## Visor web (sin bundler)

`web/` es un visor de módulos ES puro — sin bundler ni paso de build
para la propia interfaz. Cuatro demos se pregeneran para carga instantánea
(`<100 ms`, sin arrancar Pyodide): `packaging_line.export` (la predeterminada,
con LD/FBD/CFC/SFC/ST), `motor_starter_ld.export` (LD/FBD/IL),
`conveyor_demo.xml` (PLCopen XML) y `pump_station.exp` (EXP V2.3, con
soporte `.exp` multiobjeto). Pyodide se carga de forma diferida mediante
`zipimport` de la stdlib solo al soltar archivos locales (`.project`,
`.export`, `.xml`, `.pro`, `.lib`, `.exp`, `.zip`, `.compiled-library`)
íntegramente en su navegador. La interfaz ISA-101.01 de 4 barras sigue a
`open-smc2` con 7 pestañas (`POUs`, `Globales`, `Tipos de Datos`,
`Referencias`, `Hardware`, `Tareas`, `Avisos`), un Explorador de Bloques
que despacha cada POU automáticamente y selectores `LAD | FBD | CFC | ST`.
La barra del lienzo ofrece `Fit | 100%`, `Copy PNG`, `Save PNG` y
`Download SVG`; las tarjetas LD/FBD incluyen contactos de flanco `P`/`N`.
También hay tarjeta SFC con tablas `Steps & Transitions`, tarjeta ST con
resaltado de sintaxis (`Copy` / `Download .st`), SVGs claro/oscuro con
variables CSS y la costura inicial de simulador
`applySimOverlay(svgEl, stateMap)` prevista para CD4.

`scripts/build_pages.py` construye el wheel + `manifest.json` +
`demos/*.prebuilt.json` + `web/` en `dist_pages/`, añade un sufijo
determinista `?v=<asset_hash>` (incluyendo el hash del wheel) a los
enlaces CSS/JS locales y a las importaciones de módulos ES (registrado
en `manifest.json`), y `.github/workflows/pages.yml` lo publica.

## Esquema JSON (v0.1)

```json
{
  "schema_version": "0.1",
  "count": 1,
  "projects": [
    {
      "source": "PLC_PRG.project",
      "format_kind": "v3_zip_project",
      "ide_version": "CODESYS V3.5 SP14",
      "tasks": [], "gvls": {}, "duts": [], "pous": [ ... ],
      "libraries": [], "warnings": [], "meta": { ... }
    }
  ]
}
```

El esquema está versionado; `open_co3.ir.serialize.PAYLOAD_SCHEMA_V01`
documenta cada clave. Los DUTs se serializan como objetos
`{name, declaration}`. Con `--xref` la carga incluye además el índice
de referencias cruzadas bajo `xref`.

## Documentación

Tres capas orientadas a agentes, basadas en este código:

| Capa | Documento | Contenido |
| --- | --- | --- |
| 1 | [`docs/codesys_format.md`](docs/codesys_format.md) | Formatos de archivo: ZIP V3 `0x28092002`, `.export`, PLCopen XML, `.pro`/`.lib`/`.exp` V2.3, FBS, peculiaridad de degradación SP13, límites clean-room |
| 2 | [`CODESYS_LADDER_FBD_SPEC.md`](CODESYS_LADDER_FBD_SPEC.md) | Grafos IR NWL/CFC/SFC, costuras deterministas `node_id`/`wire_id`/`tag`, contrato SVG `data-sim-*` |
| 3 | [`docs/CODESYS_ST_AGENT_GUIDE.md`](docs/CODESYS_ST_AGENT_GUIDE.md) | Ámbitos ST/IL, pines de FB estándar, diferencias V2.3/V3, errores comunes y verificación para agentes |
| 3 | [`docs/CODESYS_GRAPHICAL_SPEC.md`](docs/CODESYS_GRAPHICAL_SPEC.md) | Autoría LD/FBD/CFC/SFC, reglas de renderizado, coordenadas y conversión determinista |

También: el lenguaje visual en
[`docs/design_guidelines.md`](docs/design_guidelines.md) y la hoja de
ruta en [`docs/TODO.md`](docs/TODO.md) (CD1–CD4).

## Arquitectura

DAG de importación unidireccional (aplicado por
`tests/test_architecture.py`):

```
cli ──▶ inspect ──▶ xml / v3 / v23 / fbs ──▶ iec_decl / detect ──▶ ir
                          render ────────────────────▶ ir
```

| Paquete | Contenido |
| --- | --- |
| `open_co3.ir` | `models` (VarDecl/TaskInfo/PouInfo/ProjectSummary), `graphs` (costuras deterministas `node_id`/`wire_id`/`tag`), `serialize` (JSON v0.1) |
| `open_co3.iec_decl` | análisis compartido de declaraciones IEC 61131-3 |
| `open_co3.detect` | detección de formato y lenguaje por firmas binarias |
| `open_co3.safe_io` | guardas de seguridad compartidas para archivos/XML (bombas zip, traversal, XXE) |
| `open_co3.v3` | `guids`, `wire` (0x28092002), `nwl`, `cfc`, `sfc`, `zip_project`, `compiled_lib`, `fallback`, `recover` |
| `open_co3.v23` | `pro_header`, `pro_fbd`, `pro_parser`, `exp_parser` |
| `open_co3.xml` | `helpers`, `plcopen`, `native_export`, `export_bodies`, `symbol_config` |
| `open_co3.fbs` | árboles y paquetes File-Based Storage `.fbsproj` / `.fbslib` |
| `open_co3.render` | renderizadores SVG ISA-101.01 con costuras `data-sim-*` (`svg_common`, `svg_nwl`, `svg_cfc`, `svg_sfc`, `svg_device_tree`) |
| `open_co3.xref` | motor de referencias cruzadas (lectura/escritura/llamada, banderas de sin uso) |
| `open_co3.cli` | `main`, `formatters` |
| `web/` | visor de módulos ES sin bundler (puente Pyodide, árbol, lienzo, paneles) |

Reglas estrictas: cada archivo bajo `src/open_co3/` se mantiene en
**<= 400 líneas de código**, `web/index.html` en **<= 200 líneas sin
script/estilo en línea**, cada `.js`/`.css` bajo `web/` en **<= 400
líneas**, el grafo de importación es un DAG unidireccional estricto
(`render` depende solo de `ir`), y todos los identificadores producidos
por `ir.graphs` son deterministas entre ejecuciones.

## Desarrollo

```bash
pip install -e . --no-build-isolation --quiet
ruff check
pytest -q
python3 scripts/test_samples.py Samples/ | tail -n 20
```

Las pruebas unitarias usan solo fixtures sintéticos en inglés; el corpus
`Samples/` (ignorado por git) alimenta el runner de integración paralelo.
Hoja de ruta: `docs/TODO.md` (CD1–CD4). Convenciones para agentes:
`AGENTS.md`.

## Licencia

MIT — véase [`LICENSE`](LICENSE).

## Disclaimers & Notices

### 1. Procedencia clean-room

`open-co3` es una implementación **clean-room**: se escribió desde cero
basándose únicamente en la estructura observable de los archivos y en
documentación pública. No se descompiló, desensambló, copió ni incrustó
código fuente, binarios ni material con licencia del fabricante. El
conocimiento de formatos que sustenta este proyecto se desarrolló sobre
archivos de muestra aportados por usuarios.

### 2. Marcas registradas y atribución

"CODESYS" es una marca registrada de 3S-Smart Software Solutions GmbH.
"WAGO", "e!COCKPIT", "TURCK", "EtherNet/IP" y otros nombres que aparecen
en metadatos analizados o en nombres de muestras son marcas de sus
respectivos propietarios. Este proyecto **no está afiliado, avalado ni
patrocinado** por ninguno de ellos.

### 3. Sin garantía y seguridad industrial

Este software se proporciona **tal cual, sin garantía alguna**. Es una
herramienta de inspección de solo lectura con fines de ingeniería,
documentación y archivo. **No es una herramienta de programación,
puesta en marcha ni verificación** y nunca debe usarse como base para
operar, modificar o certificar la seguridad de sistemas de control
industrial. Utilice siempre el IDE del fabricante y su proceso de
ingeniería cualificado para todo lo que afecte a una planta en
funcionamiento.

### 4. Datos de muestra y contenido de terceros

El corpus `Samples/` (ignorado por git) contiene archivos de terceros
conservados localmente para pruebas de regresión. **No se distribuye con
este repositorio**, no está cubierto por la licencia del proyecto y
sigue siendo propiedad de sus respectivos autores. La CI y las pruebas
unitarias usan solo fixtures sintéticos en inglés generados en código,
por lo que el repositorio público no incluye contenido de fabricantes ni
de terceros.
