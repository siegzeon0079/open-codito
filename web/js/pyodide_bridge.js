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
    "from open_co3.render import cfc_to_st, nwl_to_st, render_device_tree_svg, render_fbd_flow_svg, render_fbd_svg, render_nwl_networks, render_nwl_svg, render_pou_svg, render_sfc_svg, render_st_cfg_svg",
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
    "def oc3_pou_svg(index, pou_name, view_mode='auto'):",
    "    pou = _pou_by_name(index, pou_name)",
    "    if view_mode == 'fbd':",
    "        return render_fbd_svg(pou)",
    "    if view_mode == 'cfg':",
    "        return render_st_cfg_svg(pou)",
    "    if view_mode == 'flow':",
    "        return render_fbd_flow_svg(pou)",
    "    if view_mode == 'lad':",
    "        return render_nwl_svg(pou)",
    "    if view_mode == 'sfc':",
    "        return render_sfc_svg(pou, style='iec')",
    "    if view_mode == 'sfc_cds':",
    "        return render_sfc_svg(pou, style='codesys')",
    "    return render_pou_svg(pou) or ''",
    "",
    "def oc3_pou_rungs(index, pou_name, view_mode='auto'):",
    "    return _json.dumps(render_nwl_networks(_pou_by_name(index, pou_name), view_mode=view_mode))",
    "",
    "def oc3_pou_st(index, pou_name):",
    "    pou = _pou_by_name(index, pou_name)",
    "    if isinstance(pou.cfc, dict) and (pou.cfc.get('blocks') or pou.cfc.get('wires')):",
    "        return cfc_to_st(pou)",
    "    return nwl_to_st(pou)",
    "",
    "def oc3_device_svg(index):",
    "    try:",
    "        return render_device_tree_svg(_SUMMARIES[index])",
    "    except Exception:",
    "        return ''",
].join("\n");

let pyodide = null;
let bootPromise = null;
let manifestPromise = null;

function loadExternalScript(src) {
    return new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = src;
        script.onload = resolve;
        script.onerror = () => reject(new Error(`failed to load ${src}`));
        document.head.appendChild(script);
    });
}

function readManifest() {
    if (!manifestPromise) {
        manifestPromise = fetch("manifest.json", { cache: "no-store" })
            .then((res) => {
                if (!res.ok) {
                    throw new Error(`manifest.json unavailable (${res.status}) - is this the built Pages tree?`);
                }
                return res.json();
            })
            .catch((err) => {
                manifestPromise = null;
                throw err;
            });
    }
    return manifestPromise;
}

async function readManifestWheel() {
    const manifest = await readManifest();
    if (!manifest || !manifest.wheel) {
        throw new Error("manifest.json has no wheel entry");
    }
    return manifest.wheel;
}

export function createBridge(onStatus) {
    let prebuiltSvgs = null;
    let prebuiltRungs = null;
    let prebuiltSt = null;
    let workSequence = 0;
    const say = (message, kind) => {
        if (onStatus) {
            onStatus(message, kind);
        }
    };

    async function loadPrebuiltDemo(demoFilename) {
        try {
            const manifest = await readManifest();
            const url = manifest && manifest.prebuilt_demos && manifest.prebuilt_demos[demoFilename];
            if (!url) return null;
            const res = await fetch(url);
            if (!res.ok) return null;
            const data = await res.json();
            if (!data || !data.payload) return null;
            prebuiltSvgs = data.svgs || {};
            prebuiltRungs = data.rungs || {};
            prebuiltSt = data.st || {};
            return { payload: data.payload, errors: data.errors || [] };
        } catch (_) {
            return null;
        }
    }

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
                py.runPython(`import sys; sys.path.insert(0, '/tmp/${wheelName}')`);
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

    async function writeFiles(py, files, workDir) {
        const paths = [];
        try {
            py.FS.mkdir("/work");
        } catch (err) {
            /* directory already exists */
        }
        py.FS.mkdir(workDir);
        for (const file of files) {
            const name = String(file.name || "file").replace(/[/\\]/g, "_");
            const bytes = new Uint8Array(await file.arrayBuffer());
            py.FS.writeFile(`${workDir}/${name}`, bytes);
            paths.push(`${workDir}/${name}`);
        }
        return paths;
    }

    function clearWork(py, workDir) {
        let entries;
        try { entries = py.FS.readdir(workDir); } catch (err) { return; }
        for (const entry of entries) {
            if (entry !== "." && entry !== "..") {
                try { py.FS.unlink(`${workDir}/${entry}`); } catch (err) { /* stale entries are harmless */ }
            }
        }
        try { py.FS.rmdir(workDir); } catch (err) { /* an incomplete staging directory may be absent */ }
    }

    async function inspect(files, recoverStrings) {
        prebuiltSvgs = null;
        prebuiltRungs = null;
        prebuiltSt = null;
        let py;
        const workDir = `/work/${++workSequence}`;
        try {
            py = await boot();
            const paths = await writeFiles(py, files, workDir);
            const fn = py.globals.get("oc3_inspect");
            let raw;
            try { raw = fn(JSON.stringify(paths), Boolean(recoverStrings)); } finally { fn.destroy(); }
            return JSON.parse(raw);
        } finally {
            if (py) clearWork(py, workDir);
        }
    }

    async function pouSvg(projectIndex, pouName, viewMode = "auto") {
        if (prebuiltSvgs) {
            return prebuiltSvgs[`${projectIndex}:${pouName}:${viewMode}`]
                || prebuiltSvgs[`${projectIndex}:${pouName}`] || "";
        }
        const py = await boot();
        const fn = py.globals.get("oc3_pou_svg");
        const svg = fn(projectIndex, pouName, viewMode);
        fn.destroy();
        return svg;
    }

    async function pouRungs(projectIndex, pouName, viewMode = "auto") {
        if (prebuiltRungs) {
            return prebuiltRungs[`${projectIndex}:${pouName}:${viewMode}`]
                || prebuiltRungs[`${projectIndex}:${pouName}`] || [];
        }
        const py = await boot();
        const fn = py.globals.get("oc3_pou_rungs");
        const raw = fn(projectIndex, pouName, viewMode);
        fn.destroy();
        return JSON.parse(raw);
    }

    async function pouSt(projectIndex, pouName) {
        if (prebuiltSt) return prebuiltSt[`${projectIndex}:${pouName}`] || "";
        const py = await boot();
        const fn = py.globals.get("oc3_pou_st");
        const st = fn(projectIndex, pouName);
        fn.destroy();
        return st;
    }

    async function deviceSvg(projectIndex) {
        if (prebuiltSvgs) return prebuiltSvgs[`${projectIndex}:__device__`] || "";
        const py = await boot();
        const fn = py.globals.get("oc3_device_svg");
        const svg = fn(projectIndex);
        fn.destroy();
        return svg;
    }

    return { boot, inspect, pouSvg, pouRungs, pouSt, deviceSvg, loadPrebuiltDemo };
}
