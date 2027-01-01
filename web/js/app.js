/** open-codito web viewer - application wiring.
 *
 * Zero-bundler ES module: glues the Pyodide bridge, Block Explorer tree,
 * zoom/pan canvas (preserving the invisible Day-1 simulator seam in
 * ui_canvas.js for CD4) and project-level tabs to the ISA-101 4-bar shell.
 */

import { createBridge } from "./pyodide_bridge.js";
import { createCanvas, wireCanvasToolbar } from "./ui_canvas.js";
import { markSelectedTreeItem, renderTree } from "./ui_tree.js";
import {
    renderDutPanel, renderGlobalsPanel, renderStPanel,
    renderTasksPanel, renderWarningsPanel, renderXrefPanel,
} from "./ui_panels.js";
import { renderRungCards, renderSfcCard } from "./ui_rungs.js";
import { applyI18n } from "./i18n.js";
import { handleExportSelection } from "./export_bundle.js";
import { effectiveSfcView, effectiveStView, hasSfcSt, isIlPou, isSfcPou, isStPou, renderStView, syncNwlViewButtons, syncSfcViewButtons, syncStViewButtons } from "./ui_st_views.js";

const PREFS = "open-codito-";
const DEMOS = { packaging: "packaging_line.export", starter: "motor_starter_ld.export", conveyor: "conveyor_demo.xml", pump: "pump_station.exp" };
const DEFAULT_DEMO = "packaging";
const byId = (id) => document.getElementById(id);

const state = { payload: null, errors: [], counts: null, activeTab: "pous", pouMode: "canvas", activeProjectIndex: 0, activePou: null, bulkView: "auto", pouOverrides: {}, hwLoaded: false, userPicked: false, loadSeq: 0 };

const els = {
    workspace: byId("workspace"), statusBanner: byId("status-banner"),
    dossierHeader: byId("dossier-header"), dossierTitle: byId("dossier-title"),
    dossierSub: byId("dossier-sub"), dossierFilter: byId("dossier-filter"),
    bulkViewSeg: byId("bulk-view-seg"), pouViewSeg: byId("pou-view-seg"),
    paneHeader: byId("pane-header"), paneTitle: byId("pane-title"),
    paneType: byId("pane-type"), paneLang: byId("pane-lang"), canvasTools: byId("canvas-tools"),
    dropzone: byId("dropzone"), fileInput: byId("file-input"),
    demoSelect: byId("demo-select"), exportSelect: byId("export-select"),
    tree: byId("tree"), rungsView: byId("rungs-view"), canvasHost: byId("canvas-host"),
    stView: byId("st-view"), globalsView: byId("globals-view"), dutView: byId("dut-view"),
    xrefView: byId("xref-view"), hwCanvas: byId("hardware-canvas"),
    tasksView: byId("tasks-view"), warningsView: byId("warnings-view"),
};

const canvas = createCanvas(els.canvasHost);
const hwCanvas = createCanvas(els.hwCanvas);
const bridge = createBridge(setStatus);

/* ---------- Preferences (localStorage, private-mode safe) ---------- */

const loadPref = (k, fb) => { try { return localStorage.getItem(PREFS + k) || fb; } catch (_) { return fb; } };
const savePref = (k, v) => { try { localStorage.setItem(PREFS + k, v); } catch (_) { /* ignore */ } };

/* ---------- Transient status banner (busy / error only) ---------- */

function setStatus(message, kind) {
    const show = Boolean(message) && (kind === "busy" || kind === "fail");
    els.statusBanner.textContent = show ? message : "";
    els.statusBanner.classList.toggle("visible", show);
    els.statusBanner.classList.toggle("error", kind === "fail");
}

function setPill(id, text, count) {
    const node = byId(id);
    if (!node) return;
    node.textContent = text;
    if (count !== undefined) node.classList.toggle("is-zero", count === 0);
}

function computeCounts(payload, errors) {
    const projects = (payload && payload.projects) || [];
    const xref = payload && payload.xref;
    let pous = 0, gvls = 0, gvlVars = 0, duts = 0, tasks = 0, warnings = 0;
    projects.forEach((p) => {
        pous += (p.pous || []).length;
        const g = Object.values(p.gvls || {});
        gvls += g.length;
        gvlVars += g.reduce((n, list) => n + (list || []).length, 0);
        duts += (p.duts || []).length;
        tasks += (p.tasks || []).length;
        warnings += (p.warnings || []).length;
    });
    const xrefCount = xref ? ((xref.stats && xref.stats.symbols) || Object.keys(xref.symbols || {}).length) : 0;
    const unused = (xref && xref.stats && xref.stats.unused) || 0;
    return { pous, gvls, gvlVars, duts, tasks, xref: xrefCount, warnings, unused, errors: (errors || []).length };
}

function updateTabCounts(c) {
    if (!c) return ["pous", "globals", "dut", "xref", "tasks", "warnings"].forEach((k) => setPill(`tab-count-${k}`, ""));
    setPill("tab-count-pous", `(${c.pous})`);
    setPill("tab-count-globals", `(${c.gvlVars || c.gvls})`);
    setPill("tab-count-dut", `(${c.duts})`);
    setPill("tab-count-xref", `(${c.xref})`);
    setPill("tab-count-tasks", `(${c.tasks})`);
    setPill("tab-count-warnings", `(${c.warnings + c.errors})`);
}

const isNwlPou = (pou) => Boolean(pou && pou.nwl && pou.nwl.network_details && pou.nwl.network_details.length);
const hasFbdTree = (pou) => ((pou && pou.nwl && pou.nwl.network_details) || []).some((n) => Boolean(n && n.fbd_tree && (Array.isArray(n.fbd_tree) ? n.fbd_tree.length : true)));
const isCfcPou = (pou) => Boolean(pou && !isNwlPou(pou) && pou.cfc && ((pou.cfc.blocks || []).length || (pou.cfc.wires || []).length));

function effectiveView(projectIndex, pou) {
    const ov = state.pouOverrides[`${projectIndex}:${pou.name}`];
    if (ov && (ov !== "flow" || hasFbdTree(pou))) return ov;
    if (isCfcPou(pou)) return state.bulkView === "st" ? "st" : "cfc";
    if (state.bulkView !== "auto") return state.bulkView;
    const lang = (pou.language || "").toUpperCase();
    return lang === "IL" ? "il" : lang === "FBD" ? "fbd" : "lad";
}

function syncPaneHeader() {
    els.bulkViewSeg.hidden = state.activeTab !== "pous";
    if (state.activeTab === "hardware") {
        els.paneTitle.textContent = "Device Tree";
        els.paneType.textContent = "Project";
        els.paneType.hidden = false;
        els.paneLang.textContent = "TREE";
        els.paneLang.hidden = false;
        els.pouViewSeg.hidden = true;
        els.canvasTools.hidden = false;
        els.paneHeader.hidden = false;
        return;
    }
    if (state.activeTab !== "pous" || !state.activePou) {
        els.pouViewSeg.hidden = true;
        els.paneHeader.hidden = true;
        return;
    }
    const p = state.activePou;
    const nwl = isNwlPou(p), cfc = isCfcPou(p), st = isStPou(p), sfc = !nwl && !cfc && isSfcPou(p);
    els.paneTitle.textContent = p.name;
    els.paneType.textContent = p.pou_type || "POU";
    els.paneType.hidden = false;
    els.paneLang.textContent = p.language || "";
    els.paneLang.hidden = !p.language;
    els.pouViewSeg.hidden = !(nwl || cfc || st || sfc);
    if (st) syncStViewButtons(els.pouViewSeg, effectiveStView(state.activeProjectIndex, p, state.pouOverrides));
    else if (sfc) syncSfcViewButtons(els.pouViewSeg, effectiveSfcView(state.activeProjectIndex, p, state.pouOverrides, state.bulkView), hasSfcSt(p));
    else if (nwl || cfc) syncNwlViewButtons(els.pouViewSeg, p, effectiveView(state.activeProjectIndex, p), nwl && hasFbdTree(p));
    else els.pouViewSeg.classList.remove("is-st-mode");
    els.canvasTools.hidden = state.pouMode !== "canvas";
    els.paneHeader.hidden = false;
}

function renderDossierHeader(payload, errors) {
    const project = payload && payload.projects && payload.projects[0];
    if (!project) { els.dossierHeader.hidden = true; state.counts = null; return updateTabCounts(null); }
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
    updateTabCounts(c);
}

/* ---------- Live search filter (Bar 3 right) ---------- */

function applyFilter() {
    const q = (els.dossierFilter.value || "").trim().toLowerCase();
    els.tree.querySelectorAll(".tree-item").forEach((n) => {
        n.hidden = Boolean(q) && !(n.dataset.filterText || n.textContent.toLowerCase()).includes(q);
    });
    els.tree.querySelectorAll(".tree-section").forEach((h) => {
        const list = h.nextElementSibling;
        h.hidden = Boolean(q) && !(list && Array.from(list.children).some((c) => !c.hidden));
    });
    [els.globalsView, els.dutView, els.xrefView, els.tasksView].forEach((v) => {
        v.querySelectorAll("tbody tr").forEach((tr) => {
            tr.hidden = Boolean(q) && !(tr.dataset.filterText || tr.textContent.toLowerCase()).includes(q);
        });
    });
}

/* ---------- Shell controls: theme / layout / language ---------- */

function setTheme(theme) { document.documentElement.setAttribute("data-theme", theme); savePref("theme", theme); }
function setLayout(layout) {
    document.documentElement.setAttribute("data-layout", layout);
    document.querySelectorAll("[data-layout-btn]").forEach((b) => b.classList.toggle("active", b.getAttribute("data-layout-btn") === layout));
    savePref("layout", layout);
}
function setLang(lang) {
    applyI18n(lang);
    document.querySelectorAll("[data-lang-btn]").forEach((b) => b.classList.toggle("active", b.getAttribute("data-lang-btn") === lang));
    savePref("lang", lang);
}

function wireShell() {
    byId("btn-theme").addEventListener("click", () => setTheme(document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark"));
    byId("btn-layout-classic").addEventListener("click", () => setLayout("classic"));
    byId("btn-layout-compact").addEventListener("click", () => setLayout("compact"));
    byId("btn-lang-en").addEventListener("click", () => setLang("en"));
    byId("btn-lang-es").addEventListener("click", () => setLang("es"));
    els.dossierFilter.addEventListener("input", applyFilter);
    els.bulkViewSeg.querySelectorAll("[data-bulk-view]").forEach((b) => b.addEventListener("click", () => {
        state.bulkView = b.dataset.bulkView;
        state.pouOverrides = {};
        els.bulkViewSeg.querySelectorAll("[data-bulk-view]").forEach((x) => x.classList.toggle("active", x === b));
        if (isNwlPou(state.activePou) || isCfcPou(state.activePou) || hasSfcSt(state.activePou)) selectPou(state.activeProjectIndex, state.activePou);
    }));
    els.pouViewSeg.querySelectorAll("[data-pou-view]").forEach((b) => b.addEventListener("click", () => {
        if (!state.activePou) return;
        state.pouOverrides[`${state.activeProjectIndex}:${state.activePou.name}`] = b.dataset.pouView;
        selectPou(state.activeProjectIndex, state.activePou);
    }));
}

/* ---------- Tabs ---------- */

function activateTab(tabName) {
    state.activeTab = tabName;
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === tabName));
    document.querySelectorAll(".panel").forEach((p) => p.classList.toggle("active", p.id === `panel-${tabName}`));
    els.workspace.classList.toggle("full-width", tabName !== "pous");
    syncPaneHeader();
    if (tabName === "hardware" && !state.hwLoaded && state.payload) loadHardware(0);
}

const wireTabs = () => document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => activateTab(t.dataset.tab)));

/* ---------- Dropzone ---------- */

function wireDropzone() {
    const zone = els.dropzone;
    zone.addEventListener("click", () => els.fileInput.click());
    zone.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); els.fileInput.click(); } });
    ["dragenter", "dragover"].forEach((n) => zone.addEventListener(n, (ev) => { ev.preventDefault(); zone.classList.add("drag-over"); }));
    ["dragleave", "drop"].forEach((n) => zone.addEventListener(n, (ev) => { ev.preventDefault(); zone.classList.remove("drag-over"); }));
    zone.addEventListener("drop", (ev) => { state.userPicked = true; els.demoSelect.value = ""; inspectFiles(Array.from(ev.dataTransfer.files || [])); });
    els.fileInput.addEventListener("change", () => { state.userPicked = true; els.demoSelect.value = ""; inspectFiles(Array.from(els.fileInput.files || [])); els.fileInput.value = ""; });
    ["dragover", "drop"].forEach((n) => document.addEventListener(n, (ev) => ev.preventDefault()));
}

/* ---------- Demo & Export selects ---------- */

const wireDemoSelect = () => els.demoSelect.addEventListener("change", () => { const f = DEMOS[els.demoSelect.value]; if (f) { state.userPicked = true; loadDemo(f); } });
const wireExportSelect = () => els.exportSelect.addEventListener("change", () => {
    const n = els.exportSelect.value;
    els.exportSelect.value = "";
    if (n) handleExportSelection(n, { state, bridge, activeCanvas, rungsView: els.rungsView, setStatus });
});

/* ---------- Canvas zoom/reset ---------- */

const activeCanvas = () => (state.activeTab === "hardware" ? hwCanvas : canvas);

/* ---------- Inspection flow ---------- */

async function applyResult(result) {
    state.payload = result.payload;
    state.errors = result.errors || [];
    state.pouOverrides = {};
    state.hwLoaded = false;
    renderTree(els.tree, state.payload, { onProject: selectProject, onPou: selectPou });
    renderGlobalsPanel(els.globalsView, state.payload);
    renderDutPanel(els.dutView, state.payload);
    renderXrefPanel(els.xrefView, state.payload && state.payload.xref);
    renderTasksPanel(els.tasksView, state.payload);
    renderWarningsPanel(els.warningsView, state.payload, state.errors);
    renderDossierHeader(state.payload, state.errors);
    const project = state.payload.projects[0];
    const target = project && (project.pous.find((p) => p.nwl || p.cfc || p.sfc) || project.pous[0]);
    if (target) await selectPou(0, target);
    else { state.activePou = null; els.rungsView.textContent = els.stView.textContent = ""; canvas.clear(); syncPaneHeader();
        if (state.errors.length || (state.counts && state.counts.warnings)) activateTab("warnings"); }
    if (state.activeTab === "hardware") await loadHardware(0);
    applyFilter();
    els.exportSelect.disabled = false;
    const bad = state.errors.length;
    setStatus(bad ? `${bad} file error(s) - see Warnings tab` : "", bad ? "fail" : "ok");
}

async function loadDemo(name) {
    const seq = ++state.loadSeq;
    setStatus(`Loading demo ${name}...`, "busy");
    try {
        const prebuilt = await bridge.loadPrebuiltDemo(name);
        if (seq !== state.loadSeq) return;
        if (prebuilt) { await applyResult(prebuilt); return; }
        const res = await fetch(`demos/${name}`); if (seq !== state.loadSeq) return;
        if (!res.ok) throw new Error(`demo file not found (${res.status})`);
        const blob = await res.blob();
        if (seq !== state.loadSeq) return;
        const result = await bridge.inspect([new File([blob], name)], true);
        if (seq === state.loadSeq) await applyResult(result);
    } catch (err) { if (seq === state.loadSeq) setStatus(`Demo failed: ${err.message || err}`, "fail"); }
}

async function inspectFiles(files) {
    const seq = ++state.loadSeq;
    if (!files || !files.length) return setStatus("No files received.", "fail");
    setStatus(`Inspecting ${files.length} file(s) in the browser sandbox...`, "busy");
    try { const result = await bridge.inspect(files, true); if (seq === state.loadSeq) await applyResult(result); }
    catch (err) { if (seq === state.loadSeq) setStatus(`Inspection failed: ${err.message || err}`, "fail"); }
}

function setPouView(mode) {
    state.pouMode = mode;
    els.rungsView.hidden = mode !== "rungs";
    els.canvasHost.hidden = mode !== "canvas";
    els.stView.hidden = mode !== "st";
    syncPaneHeader();
}

async function selectPou(projectIndex, pou) {
    state.activeProjectIndex = projectIndex;
    state.activePou = pou;
    markSelectedTreeItem(els.tree, projectIndex, pou.name);
    const isNwl = isNwlPou(pou);
    const isSfc = !isNwl && Boolean(pou.sfc);
    const isSt = !isNwl && !isSfc && !pou.cfc && !isIlPou(pou) && Boolean(pou.st_code && pou.st_code.trim());
    if (isNwl) {
        const mode = effectiveView(projectIndex, pou);
        try {
            if (mode === "il") {
                setPouView("st");
                renderStPanel(els.stView, pou, null, "il");
            } else if (mode === "st") {
                const stCode = await bridge.pouSt(projectIndex, pou.name);
                setPouView("st");
                renderStPanel(els.stView, pou, stCode);
            } else if (mode === "flow") {
                const svg = await bridge.pouSvg(projectIndex, pou.name, "flow");
                setPouView("canvas");
                if (svg) canvas.setSvg(svg);
                else { canvas.clear(); canvas.message("No 2D flow diagram available."); }
            } else {
                const rungs = await bridge.pouRungs(projectIndex, pou.name, mode);
                setPouView("rungs");
                renderRungCards(els.rungsView, rungs, pou);
            }
        } catch (err) {
            setStatus(`Rendering failed: ${err.message || err}`, "fail");
            if (mode === "flow") { setPouView("canvas"); canvas.clear(); canvas.message("2D flow rendering failed."); }
            else { setPouView("rungs"); renderRungCards(els.rungsView, [], pou); }
        }
        return;
    }
    if (isSfc) {
        const mode = effectiveSfcView(projectIndex, pou, state.pouOverrides, state.bulkView);
        if (hasSfcSt(pou) && mode === "st") {
            setPouView("st"); renderStPanel(els.stView, pou, pou.sfc_st); return;
        }
        setPouView("rungs");
        try { renderSfcCard(els.rungsView, await bridge.pouSvg(projectIndex, pou.name, mode), pou); }
        catch (err) { setStatus(`Rendering failed: ${err.message || err}`, "fail"); }
        return;
    }
    if (isCfcPou(pou) && effectiveView(projectIndex, pou) === "st") {
        try { const stCode = await bridge.pouSt(projectIndex, pou.name); setPouView("st"); renderStPanel(els.stView, pou, stCode); }
        catch (err) { setStatus(`Rendering failed: ${err.message || err}`, "fail"); }
        return;
    }
    if (isSt) {
        const mode = effectiveStView(projectIndex, pou, state.pouOverrides);
        await renderStView({ projectIndex, pou, mode, bridge, canvas, setPouView, renderStPanel, stView: els.stView, setStatus });
        return;
    }
    setPouView("canvas");
    try {
        const svg = await bridge.pouSvg(projectIndex, pou.name);
        if (svg) canvas.setSvg(svg);
        else { setPouView("st"); renderStPanel(els.stView, pou); }
    } catch (err) { canvas.clear(); canvas.message(`Rendering failed: ${err.message || err}`); }
}

async function loadHardware(projectIndex) {
    state.hwLoaded = true;
    try {
        const svg = await bridge.deviceSvg(projectIndex);
        if (svg) hwCanvas.setSvg(svg);
        else { hwCanvas.clear(); hwCanvas.message("No device tree information in this project."); }
    } catch (err) { hwCanvas.clear(); hwCanvas.message(`Rendering failed: ${err.message || err}`); }
}

async function selectProject(projectIndex) { activateTab("hardware"); await loadHardware(projectIndex); }

/* ---------- Boot ---------- */

async function boot() {
    if (!state.userPicked) { els.demoSelect.value = DEFAULT_DEMO; await loadDemo(DEMOS[DEFAULT_DEMO]); }
}

setTheme(loadPref("theme", "light"));
setLayout(loadPref("layout", "classic"));
setLang(loadPref("lang", "en"));
wireShell(); wireDropzone(); wireDemoSelect(); wireExportSelect(); wireTabs();
wireCanvasToolbar(activeCanvas, () => (state.activeTab === "hardware" ? "device_tree" : (state.activePou && state.activePou.name) || "diagram"));
boot();
