/** Pyodide bridge: runs the open-co3 wheel inside the browser.
 *
 * Everything is inspected locally - files never leave the browser.
 * The only network traffic is the Pyodide runtime itself, the wheel
 * referenced by manifest.json (built by scripts/build_pages.py) and the
 * two built-in demo files, all served next to this page.
 */

const PYODIDE_VERSION = "0.26.4";
const PYODIDE_BASE = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;

/* Python-side helpers: inspect files, build the JSON payload (always
 * with the xref index) and render POUs / device trees to SVG strings.
 * _SUMMARIES keeps the parsed model alive so the render calls reuse it. */
const HELPERS = [
    "import json as _json",
    "from pathlib import Path",
    "from open_co3.inspect import inspect_path",
    "from open_co3.ir.serialize import json_payload",
    "from open_co3.xref import build_xref",
    "from open_co3.render import render_device_tree_svg, render_pou_svg",
    "",
    "_SUMMARIES = []",
    "",
    "def _pou_by_name(index, pou_name):",
    "    for pou in _SUMMARIES[index].pous:",
    "        if pou.name == pou_name:",
    "            return pou",
    "    raise KeyError(pou_name)",
    "",
    "def oc3_inspect(paths_json, recover_strings):",
    "    global _SUMMARIES",
    "    summaries, errors = [], []",
    "    for p in _json.loads(paths_json):",
    "        try:",
    "            summaries.extend(inspect_path(Path(p), recover_strings=bool(recover_strings)))",
    "        except Exception as exc:",
    "            errors.append({'path': p, 'error': str(exc)})",
    "    _SUMMARIES = summaries",
    "    payload = json_payload(summaries, xref=build_xref(summaries))",
    "    return _json.dumps({'payload': payload, 'errors': errors})",
    "",
    "def oc3_pou_svg(index, pou_name):",
    "    return render_pou_svg(_pou_by_name(index, pou_name)) or ''",
    "",
    "def oc3_device_svg(index):",
    "    try:",
    "        return render_device_tree_svg(_SUMMARIES[index])",
    "    except Exception:",
    "        return ''",
].join("\n");

let pyodide = null;
let bootPromise = null;

function loadExternalScript(src) {
    return new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = src;
        script.onload = resolve;
        script.onerror = () => reject(new Error(`failed to load ${src}`));
        document.head.appendChild(script);
    });
}

async function readManifestWheel() {
    const res = await fetch("manifest.json", { cache: "no-store" });
    if (!res.ok) {
        throw new Error(`manifest.json unavailable (${res.status}) - is this the built Pages tree?`);
    }
    const manifest = await res.json();
    if (!manifest || !manifest.wheel) {
        throw new Error("manifest.json has no wheel entry");
    }
    return manifest.wheel;
}

export function createBridge(onStatus) {
    const say = (message, kind) => {
        if (onStatus) {
            onStatus(message, kind);
        }
    };

    async function boot() {
        if (pyodide) {
            return pyodide;
        }
        if (!bootPromise) {
            bootPromise = (async () => {
                say("Downloading Pyodide runtime...", "busy");
                await loadExternalScript(`${PYODIDE_BASE}pyodide.js`);
                const py = await globalThis.loadPyodide({ indexURL: PYODIDE_BASE });
                say("Installing open-co3 wheel...", "busy");
                const wheelUrl = await readManifestWheel();
                const wheelRes = await fetch(wheelUrl);
                if (!wheelRes.ok) {
                    throw new Error(`failed to fetch wheel ${wheelUrl} (${wheelRes.status})`);
                }
                const wheelName = wheelUrl.split("/").pop().split("?")[0];
                const bytes = new Uint8Array(await wheelRes.arrayBuffer());
                py.FS.writeFile(`/tmp/${wheelName}`, bytes);
                await py.loadPackage("micropip");
                const micropip = py.pyimport("micropip");
                await micropip.install(`emfs:/tmp/${wheelName}`);
                micropip.destroy();
                py.runPython(HELPERS);
                pyodide = py;
                say("Engine ready.", "ok");
                return py;
            })().catch((err) => {
                bootPromise = null;
                throw err;
            });
        }
        return bootPromise;
    }

    async function writeFiles(py, files) {
        const paths = [];
        try {
            py.FS.mkdir("/work");
        } catch (err) {
            /* directory already exists */
        }
        for (const file of files) {
            const name = String(file.name || "file").replace(/[/\\]/g, "_");
            const bytes = new Uint8Array(await file.arrayBuffer());
            py.FS.writeFile(`/work/${name}`, bytes);
            paths.push(`/work/${name}`);
        }
        return paths;
    }

    async function inspect(files, recoverStrings) {
        const py = await boot();
        const paths = await writeFiles(py, files);
        const fn = py.globals.get("oc3_inspect");
        const raw = fn(JSON.stringify(paths), Boolean(recoverStrings));
        fn.destroy();
        return JSON.parse(raw);
    }

    async function pouSvg(projectIndex, pouName) {
        const py = await boot();
        const fn = py.globals.get("oc3_pou_svg");
        const svg = fn(projectIndex, pouName);
        fn.destroy();
        return svg;
    }

    async function deviceSvg(projectIndex) {
        const py = await boot();
        const fn = py.globals.get("oc3_device_svg");
        const svg = fn(projectIndex);
        fn.destroy();
        return svg;
    }

    return { boot, inspect, pouSvg, deviceSvg };
}
