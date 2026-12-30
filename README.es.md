# open-codito / `open-co3`

**Un inspector limpio (clean-room), 100 % biblioteca estándar, sin conexión al IDE, para archivos de proyecto, librería y PLCopen XML de CODESYS.**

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
- **XML de configuración de símbolos** (``Symbolconfiguration.xsd``).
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
open-co3 <archivo_o_dir> [...]              # informe legible
open-co3 --json <archivo_o_dir> [...]       # carga JSON (esquema v0.1)
open-co3 --json -o salida.json Samples/
open-co3 --nwl [NOMBRE_POU] <archivo_o_dir> # topología LD/NWL
open-co3 --version
```

Ejecución de ejemplo sobre un corpus real (paralela,
`ProcessPoolExecutor`):

```bash
python3 scripts/test_samples.py Samples/ | tail -n 20
```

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
`{name, declaration}`.

## Arquitectura

DAG de importación unidireccional (aplicado por
`tests/test_architecture.py`):

```
cli ──▶ inspect ──▶ xml / v3 / v23 ──▶ iec_decl / detect ──▶ ir
```

| Paquete | Contenido |
| --- | --- |
| `open_co3.ir` | `models` (VarDecl/TaskInfo/PouInfo/ProjectSummary), `graphs` (costuras deterministas `node_id`/`wire_id`/`tag`), `serialize` (JSON v0.1) |
| `open_co3.iec_decl` | análisis compartido de declaraciones IEC 61131-3 |
| `open_co3.detect` | detección de formato y lenguaje por firmas binarias |
| `open_co3.v3` | `guids`, `wire` (0x28092002), `nwl`, `cfc`, `sfc`, `zip_project`, `compiled_lib`, `fallback` |
| `open_co3.v23` | `pro_header`, `pro_fbd`, `pro_parser`, `exp_parser` |
| `open_co3.xml` | `helpers`, `plcopen`, `native_export`, `symbol_config` |
| `open_co3.cli` | `main`, `formatters` |

Reglas estrictas: cada archivo bajo `src/open_co3/` se mantiene en
**<= 400 líneas de código**, el grafo de importación es un DAG
unidireccional estricto, y todos los identificadores producidos por
`ir.graphs` son deterministas entre ejecuciones.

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

MIT — véase la declaración de licencia en `pyproject.toml`
(`license = "MIT"`).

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
