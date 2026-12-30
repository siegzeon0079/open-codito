/** Zoom/pan SVG canvas plus the Day-1 simulator overlay seam.
 *
 * createCanvas(container) mounts a transform-based viewport inside the
 * container: wheel zooms around the cursor, pointer drag pans, and the
 * returned object drives the toolbar buttons. applySimOverlay(svgEl,
 * stateMap) is the CD4 simulator seam stub: it toggles energization
 * classes on the deterministic data-sim-* attributes emitted by
 * open_co3.render, without ever re-rendering the SVG.
 */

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
        return view.svgEl;
    }

    function clear() {
        viewport.textContent = "";
        view.svgEl = null;
        reset();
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
