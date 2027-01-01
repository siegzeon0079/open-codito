/** Helpers for the ST POU 3-way visual view toggle (ST | Control Flow | 2D Flow). */

const ST_MODES = new Set(["st", "cfg", "flow"]);

const isNwlPou = (pou) => Boolean(pou && pou.nwl && pou.nwl.network_details && pou.nwl.network_details.length);
const isCfcPou = (pou) => Boolean(pou && !isNwlPou(pou) && pou.cfc && ((pou.cfc.blocks || []).length || (pou.cfc.wires || []).length));

export const isIlPou = (pou) => Boolean(pou && (pou.language || "").toUpperCase() === "IL");
export const isSfcPou = (pou) => Boolean(pou && !isNwlPou(pou) && pou.sfc);
export const hasSfcSt = (pou) => Boolean(isSfcPou(pou) && pou.sfc_st && pou.sfc_st.trim());

export function formatPouIlText(pou) {
    if (!pou) return "";
    const decl = (pou.raw_decl || "").trimEnd();
    const rawBody = (pou.il_code && pou.il_code.trim()) ? pou.il_code : (pou.st_code || "");
    const body = rawBody.split(/\r?\n/).filter((l) => l.trim() !== "_IL_BODY").join("\n").trimEnd();
    if (decl && body) {
        return body.trimStart().startsWith(decl.trim()) ? body : `${decl}\n\n${body}`;
    }
    return body || decl || "";
}

export function formatPouStText(pou) {
    if (!pou) return "";
    const decl = (pou.raw_decl || "").trimEnd();
    const body = (pou.st_code || "").trimEnd();
    if (decl && body) {
        return body.trimStart().startsWith(decl.trim()) ? body : `${decl}\n\n${body}`;
    }
    return body || decl || "";
}

export const formatPouSourceText = (pou) => (isIlPou(pou) ? formatPouIlText(pou) : hasSfcSt(pou) ? pou.sfc_st : formatPouStText(pou));

export function isStPou(pou) {
    if (!pou || isNwlPou(pou) || pou.sfc || isCfcPou(pou)) return false;
    if ((pou.language || "").toUpperCase() !== "ST") return false;
    return Boolean(pou.st_code && pou.st_code.trim());
}

export function effectiveStView(projectIndex, pou, pouOverrides) {
    const ov = pouOverrides && pouOverrides[`${projectIndex}:${pou.name}`];
    return ST_MODES.has(ov) ? ov : "st";
}

export function effectiveSfcView(projectIndex, pou, pouOverrides, bulkView) {
    const ov = pouOverrides && pouOverrides[`${projectIndex}:${pou.name}`];
    if (ov === "sfc" || ov === "sfc_cds") return ov;
    if (ov === "st" && hasSfcSt(pou)) return "st";
    return bulkView === "st" && hasSfcSt(pou) ? "st" : "sfc";
}

export function syncSfcViewButtons(pouViewSeg, mode, showSt = true) {
    pouViewSeg.classList.remove("is-st-mode");
    pouViewSeg.querySelectorAll("[data-pou-view]").forEach((b) => {
        const v = b.dataset.pouView;
        b.hidden = v !== "sfc" && v !== "sfc_cds" && !(showSt && v === "st");
        b.classList.toggle("active", v === mode);
    });
}

export function syncNwlViewButtons(pouViewSeg, pou, mode, supportsFlow) {
    pouViewSeg.classList.remove("is-st-mode");
    const isIl = isIlPou(pou);
    const isCfc = isCfcPou(pou);
    pouViewSeg.querySelectorAll("[data-pou-view]").forEach((b) => {
        const v = b.dataset.pouView;
        b.hidden = isCfc ? (v !== "cfc" && v !== "st") : (v === "cfc" || v === "sfc" || v === "sfc_cds" || v === "cfg" || (v === "flow" && !supportsFlow) || (v === "il" && !isIl));
        b.classList.toggle("active", v === mode);
    });
}

export function syncStViewButtons(pouViewSeg, mode) {
    pouViewSeg.classList.add("is-st-mode");
    pouViewSeg.querySelectorAll("[data-pou-view]").forEach((btn) => {
        const v = btn.dataset.pouView;
        btn.hidden = !ST_MODES.has(v);
        btn.classList.toggle("active", v === mode);
    });
}

export async function renderStView({ projectIndex, pou, mode, bridge, canvas, setPouView, renderStPanel, stView, setStatus }) {
    if (mode === "st") {
        setPouView("st");
        renderStPanel(stView, pou);
        return;
    }
    const label = mode === "cfg" ? "Control Flow" : "2D flow";
    try {
        const svg = await bridge.pouSvg(projectIndex, pou.name, mode);
        setPouView("canvas");
        if (svg) canvas.setSvg(svg);
        else { canvas.clear(); canvas.message(`No ${label} diagram available.`); }
    } catch (err) {
        setStatus(`Rendering failed: ${err.message || err}`, "fail");
        setPouView("canvas");
        canvas.clear();
        canvas.message(`${label} rendering failed.`);
    }
}

export async function getActiveStSvgText({ pou, projectIndex, pouOverrides, bridge, activeCanvas, resolve }) {
    if (!isStPou(pou)) return null;
    const mode = effectiveStView(projectIndex, pou, pouOverrides);
    if (mode !== "cfg" && mode !== "flow") return null;
    const raw = await bridge.pouSvg(projectIndex, pou.name, mode);
    if (raw) return resolve(raw);
    const svgEl = activeCanvas && activeCanvas().svgEl();
    return svgEl ? resolve(new XMLSerializer().serializeToString(svgEl)) : null;
}
