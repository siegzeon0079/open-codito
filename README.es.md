# open-codito (`open-co3`)

> **Desarrollo temprano (0.x):** `open-codito` está en desarrollo temprano `0.x` y es más joven que sus proyectos hermanos. Los formatos y el esquema JSON pueden cambiar entre versiones menores.

Inspector limpio (clean-room), 100 % biblioteca estándar y visualizador ISA-101.01 sin conexión para archivos de proyecto, librería y PLCopen XML de CODESYS V2.3 / V3. Analiza archivos localmente sin el IDE del fabricante, sin dependencias en tiempo de ejecución y sin ejecutar código de proyecto. Visor web en vivo (Pyodide, los archivos nunca salen de la RAM del navegador): **<https://siegzeon0079.github.io/open-codito/>**.

[English](README.md) | Español

[![Versión](https://img.shields.io/badge/version-v0.6.0-2563EB)](https://github.com/siegzeon0079/open-codito/releases/tag/v0.6.0)
[![Python](https://img.shields.io/badge/python-%3E%3D3.11-3776AB)](https://www.python.org/)
[![Dependencias](https://img.shields.io/badge/dependencies-zero%20(stdlib)-16A34A)](#formatos-soportados-y-características)
[![Licencia: MIT](https://img.shields.io/badge/license-MIT-0F172A)](LICENSE)
[![Web App en vivo](https://img.shields.io/badge/web%20app-GitHub%20Pages-0EA5E9)](https://siegzeon0079.github.io/open-codito/)

---

## Formatos Soportados y Características

| Formato | Extensiones / Tipo | Qué extrae `open-co3` |
| --- | --- | --- |
| **PLCopen XML de CODESYS V3** | `.xml` (TC6 v2.0/v2.01) | ST, SFC, CFC (colapso de conectores y `executionOrderId`), LD/FBD, GVLs, tareas, librerías, `ProjectStructure` |
| **Contenedores ZIP de CODESYS V3** | `.project`, `.compiled-library`, `.package` | `__shared_data_storage_*`, deserializador `0x28092002`, árbol `.meta`, ST (`TextLines` y `TextBlobForSerialisation` SP19+), NWL, LD2 SP22 (`LadderDataModel`), CFC/`CFC_Page`, SFC, acciones POU, `PersistentVars`/`TaskLocalGVL`, firmas `__lmd__.auxiliary` |
| **Exportación nativa CODESYS V3** | `.export` | POUs XML recursivos, declaraciones, acciones, `TextBlobForSerialisation` SP22 (límite 96 MiB), `CFC_Page`, cuerpos LD/FBD/SFC/ST |
| **CODESYS V2.3** | `.pro`, `.lib`, `.exp` | Cabecera `CoDeSys+`, caché de librerías, tareas, GVLs, `VAR_CONFIG`, DUTs, POUs ST/FBD y `.exp` multiobjeto |
| **File-Based Storage (FBS)** | `.fbsproj`, `.fbslib`, `.fbslibpack` | Árboles de carpetas/zip con ST, GVL/DUT, miembros OOP, dispositivos y tareas (`.fbsws` clasificado con aviso) |
| **Config. de símbolos y alternativas** | `Symbolconfiguration.xsd`, `.projectarchive`, `.compileinfo`, `.opt` | XML de símbolos; punteros Git LFS, avisos 7z/Rar y archivos `.opt` UTF-16 clasificados de forma segura |

- **Referencias cruzadas (`--xref`):** Indexa cada símbolo como lectura / escritura / llamada en GVLs, declaraciones, ST, operandos NWL/CFC/SFC y tareas, marcando declaraciones sin uso.
- **Renderizado SVG ISA-101.01 (`--svg <dir>`):** SVGs deterministas de ladder, FBD IEC 61131-3 (con conversión NWL a ST), CFC normalizado, SFC y árbol de dispositivos con costuras `data-sim-*`.
- **Visor web sin bundler:** 4 demos pregeneradas (`<100 ms`), carga diferida de Pyodide para archivos locales, interfaz ISA-101.01 de 7 pestañas, selectores `LAD | FBD | CFC | ST` y exportación `Fit | 100%` / `PNG` / `SVG`.

---

## Instalación y Uso Rápido (CLI)

```bash
pip install -e . --no-build-isolation

open-co3 --version                       # 0.6.0
open-co3 <archivo_o_dir> [...]           # informe legible
open-co3 --json -o salida.json <ruta>    # carga JSON (esquema v0.1)
open-co3 --nwl [NOMBRE_POU] <ruta>       # topología LD/NWL
open-co3 --xref <archivo_o_dir> [...]    # referencias cruzadas
open-co3 --recover-strings sp13.project  # recuperar cadenas SP13 degradadas
open-co3 --svg salida_svg <ruta>         # exportación SVG ISA-101.01
```

Los directorios se recorren recursivamente y se detienen en raíces `.fbsproj` / `.fbslib`. Ejecute pruebas y linter con `ruff check . && pytest -q`.

---

## Documentación y Herramientas

| Documento | Contenido |
| --- | --- |
| [`docs/architecture.md`](docs/architecture.md) | DAG de paquetes, reglas estrictas, esquema JSON v0.1, visor web y desarrollo |
| [`docs/codesys_format.md`](docs/codesys_format.md) | Formatos de archivo (`0x28092002`, `.export`, PLCopen XML, V2.3, FBS, notas SP13/SP22, límites clean-room) |
| [`docs/CODESYS_LADDER_FBD_SPEC.md`](docs/CODESYS_LADDER_FBD_SPEC.md) | Grafos IR NWL/CFC/SFC, costuras deterministas `node_id`/`wire_id`/`tag`, contrato SVG `data-sim-*` |
| [`docs/CODESYS_ST_AGENT_GUIDE.md`](docs/CODESYS_ST_AGENT_GUIDE.md) | Ámbitos ST/IL, pines FB estándar, diferencias V2.3/V3, errores comunes |
| [`docs/CODESYS_GRAPHICAL_SPEC.md`](docs/CODESYS_GRAPHICAL_SPEC.md) | Autoría LD/FBD/CFC/SFC, reglas de renderizado y coordenadas |
| [`docs/design_guidelines.md`](docs/design_guidelines.md) | Especificación del lenguaje visual ISA-101.01 |
| [`docs/TODO.md`](docs/TODO.md) | Hoja de ruta (CD1–CD4) |
| [`tools/README.md`](tools/README.md) | Exportador por lotes opcional solo para Windows vía Scripting API de CODESYS V3.5 (`tools/codesys_export/`) |

---

## Ecosistema Hermano

| Repositorio | Plataforma | Formatos |
| --- | --- | --- |
| **[open-smc2](https://github.com/siegzeon0079/open-smc2)** | Omron Sysmac Studio | `.smc2` |
| **[open-awl](https://github.com/siegzeon0079/open-awl)** | Siemens STEP 7 (Classic) | `.s7p`, `.zip` |
| **[open-zap](https://github.com/siegzeon0079/open-zap)** | Siemens TIA Portal | `.zap*`, `.ap*` |
| **[open-ab](https://github.com/siegzeon0079/open-ab)** | Rockwell / Allen-Bradley | `.ACD`, `.L5X`, `.L5K`, `.RSS`, `.ccwarc`, `.apa`, `.csf`, `.iuux` |
| **[open-loguito](https://github.com/siegzeon0079/open-loguito)** | Siemens LOGO!Soft Comfort | `.lsc`, `.lld`, `.lma`, `.lnp`, `.mnp`, `.zip` |
| **[open-cimu](https://github.com/siegzeon0079/open-cimu)** | CADe_SIMU | `.cad` |
| **[open-codito](https://github.com/siegzeon0079/open-codito)** | **CODESYS V2.3 / V3** | **`.project`, `.export`, `.xml`, `.pro`, `.lib`, `.exp`, `.compiled-library`, `.fbsproj`, `.fbslib`** |

---

## Licencia

MIT — véase [`LICENSE`](LICENSE).

## Disclaimers & Notices

### 1. Procedencia clean-room
`open-co3` es una implementación **clean-room** escrita desde cero basándose únicamente en la estructura observable de los archivos y en documentación pública. No se descompiló, desensambló, copió ni incrustó código fuente, binarios ni material con licencia del fabricante.

### 2. Marcas registradas y atribución
"CODESYS" es una marca registrada de 3S-Smart Software Solutions GmbH. "WAGO", "e!COCKPIT", "TURCK", "EtherNet/IP" y otros nombres que aparecen en metadatos analizados son marcas de sus respectivos propietarios. Este proyecto **no está afiliado, avalado ni patrocinado** por ninguno de ellos.

### 3. Sin garantía y seguridad industrial
Este software se proporciona **tal cual, sin garantía alguna**. Es una herramienta de inspección de solo lectura con fines de ingeniería, documentación y archivo — **no es una herramienta de programación, puesta en marcha ni certificación de seguridad**. Utilice siempre el IDE del fabricante y procesos cualificados para todo lo que afecte a una planta en funcionamiento.

### 4. Datos de muestra y contenido de terceros
El corpus `Samples/` (ignorado por git) contiene archivos de terceros conservados localmente para pruebas de regresión. **No se distribuye** con este repositorio ni está cubierto por su licencia. La CI y las pruebas unitarias usan solo fixtures sintéticos en inglés.
