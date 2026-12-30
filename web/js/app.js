/** open-codito web viewer - application wiring.
 *
 * Zero-bundler ES module: imports the Pyodide bridge, the project tree,
 * the zoom/pan canvas (with the Day-1 simulator seam stub) and the
 * inspector panels, then glues them to the standardized Pages shell
 * declared in index.html. Shell preferences (theme, layout, language)
 * persist in localStorage; all inspection stays in the browser sandbox.
 */

import { createBridge } from "./pyodide_bridge.js";
import { applySimOverlay, createCanvas } from "./ui_canvas.js";
import { renderTree } from "./ui_tree.js";
import {
    renderDeclPanel,
    renderStPanel,
    renderWarningsPanel,
    renderXrefPanel,
} from "./ui_panels.js";
import { applyI18n } from "./i18n.js";

const PREFS = "open-codito-";
const DEMOS = { conveyor: "conveyor_demo.xml", pump: "pump_station.exp" };
const DEFAULT_DEMO = "conveyor";

const state = { payload: null, errors: [], counts: null, userPicked: false };

const els = {
    statusBanner: document.getElementById("status-banner"),
    dossierHeader: document.getElementById("dossier-header"),
    dossierTitle: document.getElementById("dossier-title"),
    dossierSub: document.getElementById("dossier-sub"),
    dropzone: document.getElementById("dropzone"),
    fileInput: document.getElementById("file-input"),
    demoSelect: document.getElementById("demo-select"),
    exportSelect: document.getElementById("export-select"),
    tree: document.getElementById("tree"),
    stView: document.getElementById("st-view"),
    declView: document.getElementById("decl-view"),
    xrefView: document.getElementById("xref-view"),
    warningsView: document.getElementById("warnings-view"),
    canvasHost: document.getElementById("canvas-host"),
};

const canvas = createCanvas(els.canvasHost);
const bridge = createBridge(setStatus);

/* ---------- Preferences (localStorage, private-mode safe) ---------- */

function loadPref(key, fallback) {
    try { return localStorage.getItem(PREFS + key) || fallback; } catch (_) { return fallback; }
}

function savePref(key, value) {
    try { localStorage.setItem(PREFS + key, value); } catch (_) { /* storage unavailable */ }
}

/* ---------- Status banner ---------- */

function setStatus(message, kind) {
    els.statusBanner.textContent = message;
    els.statusBanner.classList.toggle("visible", Boolean(message));
    els.statusBanner.classList.toggle("error", kind === "fail");
}

function setPill(id, text, count) {
    const node = document.getElementById(id);
    if (!node) return;
    node.textContent = text;
    if (count !== undefined) node.classList.toggle("is-zero", count === 0);
}

function computeCounts(payload, errors) {
    const projects = (payload && payload.projects) || [];
    const xref = payload && payload.xref;
    let pous = 0, gvls = 0, tasks = 0, diagrams = 0, decls = 0, warnings = 0;
    projects.forEach((p) => {
        const list = p.pous || [];
        pous += list.length;
        diagrams += list.filter((u) => u.nwl || u.cfc || u.sfc).length;
        decls += list.reduce((n, u) => n + (u.variables || []).length, 0);
        gvls += Object.keys(p.gvls || {}).length;
        tasks += (p.tasks || []).length;
        warnings += (p.warnings || []).length;
    });
    const xrefCount = xref ? ((xref.stats && xref.stats.symbols) || Object.keys(xref.symbols || {}).length) : 0;
    const unused = (xref && xref.stats && xref.stats.unused) || 0;
    return { pous, gvls, tasks, diagrams, decls, xref: xrefCount, warnings, unused, errors: (errors || []).length };
}

function updateTabCounts(counts, activePou) {
    if (!counts) {
        ["svg", "decl", "xref", "warnings"].forEach((k) => setPill(`tab-count-${k}`, ""));
        return;
    }
    setPill("tab-count-svg", `(${counts.diagrams})`);
    setPill("tab-count-decl", `(${activePou ? (activePou.variables || []).length : counts.decls})`);
    setPill("tab-count-xref", `(${counts.xref})`);
    setPill("tab-count-warnings", `(${counts.warnings + counts.errors})`);
}

function renderDossierHeader(payload, errors) {
    const project = payload && payload.projects && payload.projects[0];
    if (!project) {
        els.dossierHeader.hidden = true;
        state.counts = null;
        return updateTabCounts(null, null);
    }
    const c = (state.counts = computeCounts(payload, errors));
    els.dossierTitle.textContent = project.source || "Project";
    els.dossierSub.textContent = ["open-co3 ISA-101 Dossier", project.format_kind, project.ide_version].filter(Boolean).join(" · ");
    setPill("kpi-pous", `${c.pous} POUs`);
    setPill("kpi-gvls", `${c.gvls} GVLs`);
    setPill("kpi-tasks", `${c.tasks} Tasks`);
    setPill("sev-errors", `! ${c.errors} Errors`, c.errors);
    setPill("sev-warnings", `▲ ${c.warnings} Warnings`, c.warnings);
    setPill("sev-unused", `◆ ${c.unused} Unused`, c.unused);
    els.dossierHeader.hidden = false;
    updateTabCounts(c, null);
}

/* ---------- Shell controls: theme / layout / language ---------- */

function setTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    savePref("theme", theme);
}

function setLayout(layout) {
    document.documentElement.setAttribute("data-layout", layout);
    document.querySelectorAll("[data-layout-btn]").forEach((btn) => {
        btn.classList.toggle("active", btn.getAttribute("data-layout-btn") === layout);
    });
    savePref("layout", layout);
}

function setLang(lang) {
    applyI18n(lang);
    document.querySelectorAll("[data-lang-btn]").forEach((btn) => {
        btn.classList.toggle("active", btn.getAttribute("data-lang-btn") === lang);
    });
    savePref("lang", lang);
}

function wireShell() {
    document.getElementById("btn-theme").addEventListener("click", () => {
        const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
        setTheme(next);
    });
    document.getElementById("btn-layout-classic").addEventListener("click", () => setLayout("classic"));
    document.getElementById("btn-layout-compact").addEventListener("click", () => setLayout("compact"));
    document.getElementById("btn-lang-en").addEventListener("click", () => setLang("en"));
    document.getElementById("btn-lang-es").addEventListener("click", () => setLang("es"));
}

/* ---------- Tabs ---------- */

function wireTabs() {
    const tabs = Array.from(document.querySelectorAll(".tab"));
    tabs.forEach((tab) => {
        tab.addEventListener("click", () => {
            tabs.forEach((other) => other.classList.toggle("active", other === tab));
            document.querySelectorAll(".panel").forEach((panel) => {
                panel.classList.toggle("active", panel.id === `panel-${tab.dataset.tab}`);
            });
        });
    });
}

/* ---------- Dropzone ---------- */

function wireDropzone() {
    const zone = els.dropzone;
    zone.addEventListener("click", () => els.fileInput.click());
    zone.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); els.fileInput.click(); }
    });
    ["dragenter", "dragover"].forEach((n) => zone.addEventListener(n, (ev) => { ev.preventDefault(); zone.classList.add("drag-over"); }));
    ["dragleave", "drop"].forEach((n) => zone.addEventListener(n, (ev) => { ev.preventDefault(); zone.classList.remove("drag-over"); }));
    zone.addEventListener("drop", (ev) => { state.userPicked = true; inspectFiles(Array.from(ev.dataTransfer.files || [])); });
    els.fileInput.addEventListener("change", () => {
        state.userPicked = true;
        inspectFiles(Array.from(els.fileInput.files || []));
        els.fileInput.value = "";
    });
    ["dragover", "drop"].forEach((n) => document.addEventListener(n, (ev) => ev.preventDefault()));
}

/* ---------- Demo select ---------- */

function wireDemoSelect() {
    els.demoSelect.addEventListener("change", () => {
        const file = DEMOS[els.demoSelect.value];
        if (file) {
            state.userPicked = true;
            loadDemo(file);
        }
    });
}

/* ---------- Export select (client-side Blob downloads) ---------- */

function wireExportSelect() {
    els.exportSelect.addEventListener("change", () => {
        const name = els.exportSelect.value;
        els.exportSelect.value = "";
        if (name) {
            exportCurrent(name);
        }
    });
}

function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 0);
}

function exportCurrent(name) {
    try {
        if (name === "project.json") {
            if (!state.payload) {
                throw new Error("no project loaded");
            }
            downloadBlob(new Blob([JSON.stringify(state.payload, null, 2)], { type: "application/json" }), name);
        } else if (name === "xref.json") {
            if (!state.payload || !state.payload.xref) {
                throw new Error("no cross-reference in the current load");
            }
            downloadBlob(new Blob([JSON.stringify(state.payload.xref, null, 2)], { type: "application/json" }), name);
        } else if (name === "current.svg") {
            const svg = canvas.svgEl();
            if (!svg) {
                throw new Error("no SVG currently displayed");
            }
            downloadBlob(new Blob([new XMLSerializer().serializeToString(svg)], { type: "image/svg+xml" }), name);
        } else {
            return;
        }
        setStatus(`Exported ${name} (downloaded from the browser sandbox).`, "ok");
    } catch (err) {
        setStatus(`Export failed: ${err.message || err}`, "fail");
    }
}

/* ---------- Canvas tools (zoom / pan / Day-1 simulator seam) ---------- */

function wireCanvasTools() {
    document.getElementById("btn-zoom-in").addEventListener("click", () => canvas.zoomIn());
    document.getElementById("btn-zoom-out").addEventListener("click", () => canvas.zoomOut());
    document.getElementById("btn-zoom-reset").addEventListener("click", () => canvas.reset());
    document.getElementById("btn-sim").addEventListener("click", () => {
        const svg = canvas.svgEl();
        if (!svg) {
            return;
        }
        /* Day-1 seam preview: energize every node/wire id present in
         * the SVG. The CD4 simulator will drive the same seam with a
         * real per-cycle state map. */
        const stateMap = {};
        svg.querySelectorAll("[data-sim-node-id],[data-sim-wire-id]").forEach((node) => {
            const id = node.getAttribute("data-sim-node-id") || node.getAttribute("data-sim-wire-id");
            stateMap[id] = "on";
        });
        applySimOverlay(svg, stateMap);
        setStatus("Simulator overlay preview applied (Day-1 seam).", "ok");
    });
}

/* ---------- Inspection flow ---------- */

async function loadDemo(name) {
    setStatus(`Loading demo ${name}...`, "busy");
    try {
        const res = await fetch(`demos/${name}`);
        if (!res.ok) {
            throw new Error(`demo file not found (${res.status})`);
        }
        const blob = await res.blob();
        await inspectFiles([new File([blob], name)]);
    } catch (err) {
        setStatus(`Demo failed: ${err.message || err}`, "fail");
    }
}

async function inspectFiles(files) {
    if (!files || !files.length) {
        setStatus("No files received.", "fail");
        return;
    }
    setStatus(`Inspecting ${files.length} file(s) in the browser sandbox...`, "busy");
    try {
        const result = await bridge.inspect(files, true);
        state.payload = result.payload;
        state.errors = result.errors || [];
        renderTree(els.tree, state.payload, { onProject: selectProject, onPou: selectPou });
        renderWarningsPanel(els.warningsView, state.payload, state.errors);
        renderXrefPanel(els.xrefView, state.payload && state.payload.xref);
        renderStPanel(els.stView, null);
        renderDeclPanel(els.declView, null);
        renderDossierHeader(state.payload, state.errors);
        const project = state.payload.projects[0];
        const target =
            project &&
            (project.pous.find((p) => p.nwl || p.cfc || p.sfc) || project.pous[0]);
        if (target) {
            await selectPou(0, target);
        } else {
            canvas.clear();
        }
        els.exportSelect.disabled = false;
        const bad = state.errors.length;
        setStatus(
            `Loaded ${state.payload.count} project(s)` +
                (bad ? `, ${bad} file error(s) - see Warnings tab` : ""),
            bad ? "fail" : "ok"
        );
    } catch (err) {
        setStatus(`Inspection failed: ${err.message || err}`, "fail");
    }
}

async function selectPou(projectIndex, pou) {
    renderStPanel(els.stView, pou);
    renderDeclPanel(els.declView, pou);
    updateTabCounts(state.counts, pou);
    try {
        const svg = await bridge.pouSvg(projectIndex, pou.name);
        if (svg) {
            canvas.setSvg(svg);
        } else {
            canvas.clear();
            canvas.message(`${pou.name} has no graphical body (language: ${pou.language || "unknown"}).`);
        }
    } catch (err) {
        canvas.clear();
        canvas.message(`Rendering failed: ${err.message || err}`);
    }
}

async function selectProject(projectIndex) {
    renderStPanel(els.stView, null);
    renderDeclPanel(els.declView, null);
    updateTabCounts(state.counts, null);
    try {
        const svg = await bridge.deviceSvg(projectIndex);
        if (svg) {
            canvas.setSvg(svg);
        } else {
            canvas.clear();
            canvas.message("No device tree information in this project.");
        }
    } catch (err) {
        canvas.clear();
        canvas.message(`Rendering failed: ${err.message || err}`);
    }
}

/* ---------- Boot ---------- */

async function boot() {
    setStatus("Booting engine (downloads Pyodide + wheel)...", "busy");
    try {
        await bridge.boot();
        /* Auto-load the default demo once the engine is ready, unless
         * the user already picked a file or demo during the download. */
        if (!state.userPicked) {
            els.demoSelect.value = DEFAULT_DEMO;
            await loadDemo(DEMOS[DEFAULT_DEMO]);
        }
    } catch (err) {
        setStatus(`Engine failed: ${err.message || err}`, "fail");
    }
}

/* Restore persisted shell state, then wire everything up. */
setTheme(loadPref("theme", "light"));
setLayout(loadPref("layout", "classic"));
setLang(loadPref("lang", "en"));
wireShell();
wireDropzone();
wireDemoSelect();
wireExportSelect();
wireTabs();
wireCanvasTools();
boot();
