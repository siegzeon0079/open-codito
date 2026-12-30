/** open-codito web viewer - application wiring.
 *
 * Zero-bundler ES module: imports the Pyodide bridge, the project tree,
 * the zoom/pan canvas (with the Day-1 simulator seam stub) and the
 * inspector panels, then glues them to the DOM declared in index.html.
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

const state = { payload: null, errors: [] };

const els = {
    status: document.getElementById("status"),
    dropzone: document.getElementById("dropzone"),
    fileInput: document.getElementById("file-input"),
    tree: document.getElementById("tree"),
    stView: document.getElementById("st-view"),
    declView: document.getElementById("decl-view"),
    xrefView: document.getElementById("xref-view"),
    warningsView: document.getElementById("warnings-view"),
    canvasHost: document.getElementById("canvas-host"),
};

const canvas = createCanvas(els.canvasHost);
const bridge = createBridge(setStatus);

function setStatus(message, kind) {
    els.status.textContent = message;
    els.status.className = ("status " + (kind ? `status-${kind}` : "")).trim();
}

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

function wireDropzone() {
    const zone = els.dropzone;
    zone.addEventListener("click", () => els.fileInput.click());
    zone.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            els.fileInput.click();
        }
    });
    ["dragenter", "dragover"].forEach((name) =>
        zone.addEventListener(name, (ev) => {
            ev.preventDefault();
            zone.classList.add("drag-over");
        })
    );
    ["dragleave", "drop"].forEach((name) =>
        zone.addEventListener(name, (ev) => {
            ev.preventDefault();
            zone.classList.remove("drag-over");
        })
    );
    zone.addEventListener("drop", (ev) => inspectFiles(Array.from(ev.dataTransfer.files || [])));
    els.fileInput.addEventListener("change", () => {
        inspectFiles(Array.from(els.fileInput.files || []));
        els.fileInput.value = "";
    });
    ["dragover", "drop"].forEach((name) =>
        document.addEventListener(name, (ev) => ev.preventDefault())
    );
}

function wireDemos() {
    document.getElementById("demo-conveyor").addEventListener("click", () => loadDemo("conveyor_demo.xml"));
    document.getElementById("demo-pump").addEventListener("click", () => loadDemo("pump_station.exp"));
}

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
        const project = state.payload.projects[0];
        const target =
            project &&
            (project.pous.find((p) => p.nwl || p.cfc || p.sfc) || project.pous[0]);
        if (target) {
            await selectPou(0, target);
        } else {
            canvas.clear();
        }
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

setStatus("Booting engine (downloads Pyodide + wheel)...", "busy");
wireDropzone();
wireDemos();
wireTabs();
wireCanvasTools();
bridge.boot().catch((err) => setStatus(`Engine failed: ${err.message || err}`, "fail"));
