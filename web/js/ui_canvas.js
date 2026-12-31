/** Zoom/pan SVG canvas plus the Day-1 simulator overlay seam.
 *
 * createCanvas(container) mounts a transform-based viewport inside the
 * container: wheel zooms around the cursor, pointer drag pans, and the
 * returned object drives the toolbar buttons. applySimOverlay(svgEl,
 * stateMap) is the CD4 simulator seam stub: it toggles energization
 * classes on the deterministic data-sim-* attributes emitted by
 * open_co3.render, without ever re-rendering the SVG.
 */

import { copySvgAsPng, downloadSvgFile, saveSvgAsPng } from "./ui_rungs.js";

function attachFlowNetHover(svgEl) {
    const groups = new Map();
    for (const node of svgEl.querySelectorAll("[data-net]")) {
        const net = node.getAttribute("data-net");
        if (!groups.has(net)) groups.set(net, []);
        groups.get(net).push(node);
    }
    if (!groups.size) return;
    let active = null;
    const setActive = (net) => {
        if (net === active) return;
        active = net;
        for (const [key, nodes] of groups) {
            for (const node of nodes) {
                node.classList.toggle("net-active", key === net);
                node.classList.toggle("net-dim", Boolean(net) && key !== net);
            }
        }
    };
    const netOf = (target) => {
        let node = target && target.nodeType === 1 ? target : target && target.parentElement;
        while (node && node !== svgEl) {
            if (node.hasAttribute && node.hasAttribute("data-net")) return node.getAttribute("data-net");
            node = node.parentElement || node.parentNode;
        }
        return null;
    };
    svgEl.addEventListener("mouseover", (ev) => setActive(netOf(ev.target)));
    svgEl.addEventListener("mouseleave", () => setActive(null));
}

export function createCanvas(container) {
    const viewport = document.createElement("div");
    viewport.className = "svg-viewport";
    container.className = "svg-canvas";
    container.textContent = "";
    container.appendChild(viewport);

    const view = { scale: 1, tx: 0, ty: 0, svgEl: null };
    let messageEl = null;

    function apply() {
        viewport.style.transform = `translate(${view.tx}px, ${view.ty}px) scale(${view.scale})`;
    }

    function clampScale(scale) {
        return Math.min(8, Math.max(0.1, scale));
    }

    function zoomAt(clientX, clientY, factor) {
        const rect = container.getBoundingClientRect();
        const px = clientX - rect.left;
        const py = clientY - rect.top;
        const next = clampScale(view.scale * factor);
        const k = next / view.scale;
        view.tx = px - (px - view.tx) * k;
        view.ty = py - (py - view.ty) * k;
        view.scale = next;
        apply();
    }

    container.addEventListener("wheel", (ev) => {
        ev.preventDefault();
        zoomAt(ev.clientX, ev.clientY, ev.deltaY < 0 ? 1.15 : 1 / 1.15);
    });

    let pan = null;
    container.addEventListener("pointerdown", (ev) => {
        pan = { x: ev.clientX - view.tx, y: ev.clientY - view.ty };
        container.classList.add("panning");
        container.setPointerCapture(ev.pointerId);
    });
    container.addEventListener("pointermove", (ev) => {
        if (!pan) {
            return;
        }
        view.tx = ev.clientX - pan.x;
        view.ty = ev.clientY - pan.y;
        apply();
    });
    const endPan = () => {
        pan = null;
        container.classList.remove("panning");
    };
    container.addEventListener("pointerup", endPan);
    container.addEventListener("pointercancel", endPan);

    function clearMessage() {
        if (messageEl && messageEl.parentNode) {
            messageEl.parentNode.removeChild(messageEl);
        }
        messageEl = null;
    }

    function message(text) {
        clearMessage();
        messageEl = document.createElement("div");
        messageEl.className = "canvas-message";
        messageEl.textContent = text;
        container.appendChild(messageEl);
    }

    function setSvg(svgText) {
        clear();
        clearMessage();
        const doc = new DOMParser().parseFromString(svgText, "image/svg+xml");
        if (!doc || doc.querySelector("parsererror")) {
            message("The renderer returned an SVG this browser could not parse.");
            return null;
        }
        view.svgEl = doc.documentElement;
        viewport.appendChild(view.svgEl);
        if (view.svgEl.classList.contains("fbd-flow-svg")) attachFlowNetHover(view.svgEl);
        fit();
        return view.svgEl;
    }

    function clear() {
        viewport.textContent = "";
        view.svgEl = null;
        reset();
    }

    function fit() {
        if (!view.svgEl) return reset();
        const vb = view.svgEl.viewBox && view.svgEl.viewBox.baseVal;
        const w = (vb && vb.width) || Number(view.svgEl.getAttribute("width")) || 0;
        const h = (vb && vb.height) || Number(view.svgEl.getAttribute("height")) || 0;
        const cw = container.clientWidth || 0;
        const ch = container.clientHeight || 0;
        if (!w || !h || !cw || !ch) {
            view.scale = 1;
            view.tx = 20;
            view.ty = 20;
            apply();
            return;
        }
        const pad = 24;
        const scale = Math.min(1, (cw - pad * 2) / w, (ch - pad * 2) / h);
        view.scale = clampScale(scale);
        view.tx = Math.max(0, (cw - w * view.scale) / 2);
        view.ty = Math.max(0, (ch - h * view.scale) / 2);
        apply();
    }

    function zoom100() {
        view.scale = 1;
        view.tx = 20;
        view.ty = 20;
        apply();
    }

    function reset() {
        view.scale = 1;
        view.tx = 0;
        view.ty = 0;
        apply();
    }

    return {
        setSvg,
        clear,
        fit,
        zoom100,
        reset,
        message,
        svgEl: () => view.svgEl,
        zoomIn: () => {
            view.scale = clampScale(view.scale * 1.25);
            apply();
        },
        zoomOut: () => {
            view.scale = clampScale(view.scale / 1.25);
            apply();
        },
    };
}

export function wireCanvasToolbar(getCanvas, getBaseName) {
    const byId = (id) => document.getElementById(id);
    const btnFit = byId("btn-zoom-fit");
    const btn100 = byId("btn-zoom-100");
    const btnCopy = byId("btn-canvas-copy-png");
    const btnSave = byId("btn-canvas-save-png");
    const btnSvg = byId("btn-canvas-dl-svg");
    const setActive = (fitActive) => {
        if (btnFit) btnFit.classList.toggle("active", fitActive);
        if (btn100) btn100.classList.toggle("active", !fitActive);
    };
    if (btnFit) btnFit.addEventListener("click", () => { getCanvas().fit(); setActive(true); });
    if (btn100) btn100.addEventListener("click", () => { getCanvas().zoom100(); setActive(false); });
    if (btnCopy) btnCopy.addEventListener("click", () => {
        const svg = getCanvas().svgEl();
        if (svg) copySvgAsPng(btnCopy, svg, `${getBaseName()}.png`);
    });
    if (btnSave) btnSave.addEventListener("click", () => {
        const svg = getCanvas().svgEl();
        if (svg) saveSvgAsPng(svg, `${getBaseName()}.png`);
    });
    if (btnSvg) btnSvg.addEventListener("click", () => {
        const svg = getCanvas().svgEl();
        if (svg) downloadSvgFile(svg, `${getBaseName()}.svg`);
    });
}

export function applySimOverlay(svgEl, stateMap) {
    /** Day-1 simulator seam (CD4, currently HELD): energize in place.
     *
     * stateMap maps a data-sim identity (node_id "n:...", wire_id
     * "w:...", or tag text) to a state: the string "fault" paints the
     * fault color, any other truthy value paints energized, and a
     * falsy value clears the element. When the CD4 simulator lands it
     * will call this each cycle with a fresh state map; the SVG never
     * re-renders.
     */
    if (!svgEl || !stateMap) {
        return;
    }
    const attrs = ["data-sim-node-id", "data-sim-wire-id", "data-sim-tag"];
    for (const [key, value] of Object.entries(stateMap)) {
        const cls = value === "fault" ? "sim-fault" : value ? "sim-on" : "";
        for (const attr of attrs) {
            const selector = `[${attr}=${JSON.stringify(String(key))}]`;
            for (const node of svgEl.querySelectorAll(selector)) {
                node.classList.remove("sim-on", "sim-fault");
                if (cls) {
                    node.classList.add(cls);
                }
            }
        }
    }
}
