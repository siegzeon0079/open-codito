/** open-codito web viewer - client-side export bundle & dossier builder.
 *
 * Zero external dependencies, strict CSP-safe (no eval, no inline scripts,
 * no network fetches). Includes a tiny pure-JS store-mode ZIP writer
 * (CRC32 + local headers + central directory + EOCD), Blob-URL SVG->2x PNG
 * rasterizer, and self-contained offline HTML dossier generator.
 */

import { formatPouSourceText, getActiveStSvgText, hasSfcSt, isIlPou } from "./ui_st_views.js";

const _VAR_RE = /var\(\s*(--[a-zA-Z0-9-]+)\s*(?:,\s*([^)]+))?\)/g;
const _ENC = new TextEncoder();

const _CRC_TABLE = (() => {
    const tbl = new Uint32Array(256);
    for (let i = 0; i < 256; i++) {
        let c = i;
        for (let j = 0; j < 8; j++) c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
        tbl[i] = c >>> 0;
    }
    return tbl;
})();

function crc32(bytes) {
    let c = 0xFFFFFFFF;
    for (let i = 0; i < bytes.length; i++) c = _CRC_TABLE[(c ^ bytes[i]) & 0xFF] ^ (c >>> 8);
    return (c ^ 0xFFFFFFFF) >>> 0;
}

function toBytes(data) {
    if (data instanceof Uint8Array) return data;
    return _ENC.encode(String(data ?? ""));
}

/** Pure-JS store-mode ZIP writer (UTF-8 filenames, CRC32). */
export function buildZip(entries) {
    const locals = [];
    const centrals = [];
    let offset = 0;
    for (const entry of entries) {
        const nameBytes = _ENC.encode(String(entry.name || "file"));
        const data = toBytes(entry.data);
        const crc = crc32(data);
        const size = data.length;

        const lh = new ArrayBuffer(30 + nameBytes.length);
        const lv = new DataView(lh);
        lv.setUint32(0, 0x04034B50, true);
        lv.setUint16(4, 20, true); lv.setUint16(6, 0x0800, true); lv.setUint16(12, 0x5421, true);
        lv.setUint32(14, crc, true); lv.setUint32(18, size, true); lv.setUint32(22, size, true);
        lv.setUint16(26, nameBytes.length, true);
        new Uint8Array(lh, 30).set(nameBytes);
        locals.push(new Uint8Array(lh), data);

        const ch = new ArrayBuffer(46 + nameBytes.length);
        const cv = new DataView(ch);
        cv.setUint32(0, 0x02014B50, true);
        cv.setUint16(4, 20, true); cv.setUint16(6, 20, true);
        cv.setUint16(8, 0x0800, true); cv.setUint16(12, 0x5421, true);
        cv.setUint32(16, crc, true); cv.setUint32(20, size, true); cv.setUint32(24, size, true);
        cv.setUint16(28, nameBytes.length, true); cv.setUint32(42, offset, true);
        new Uint8Array(ch, 46).set(nameBytes);
        centrals.push(new Uint8Array(ch));
        offset += 30 + nameBytes.length + size;
    }

    const cdSize = centrals.reduce((n, b) => n + b.length, 0);
    const eocd = new ArrayBuffer(22);
    const ev = new DataView(eocd);
    ev.setUint32(0, 0x06054B50, true);
    ev.setUint16(8, entries.length, true); ev.setUint16(10, entries.length, true);
    ev.setUint32(12, cdSize, true); ev.setUint32(16, offset, true);

    return new Blob([...locals, ...centrals, new Uint8Array(eocd)], { type: "application/zip" });
}

function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function safeName(raw, fallback = "item") {
    const s = String(raw || "").trim().replace(/[^a-zA-Z0-9._-]+/g, "_");
    return s || fallback;
}

function escHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function resolveCssVars(svgText) {
    const styles = getComputedStyle(document.documentElement);
    return String(svgText || "").replace(_VAR_RE, (_m, name, fallback) => {
        const val = styles.getPropertyValue(name).trim();
        return val || (fallback ? fallback.trim() : "#000000");
    });
}

function ensureSvgXmlns(svgText) {
    const text = String(svgText || "");
    if (/xmlns\s*=\s*["']http:\/\/www\.w3\.org\/2000\/svg["']/.test(text)) return text;
    return text.replace(/<svg\b/, '<svg xmlns="http://www.w3.org/2000/svg"');
}

function parseSvgDims(svgText) {
    const doc = new DOMParser().parseFromString(svgText, "image/svg+xml");
    const root = doc && doc.documentElement;
    if (!root || doc.querySelector("parsererror")) return { w: 960, h: 480 };
    const vb = (root.getAttribute("viewBox") || "").trim().split(/[\s,]+/).map(Number);
    if (vb.length === 4 && vb[2] > 0 && vb[3] > 0) return { w: vb[2], h: vb[3] };
    const w = parseFloat(root.getAttribute("width")) || 960;
    const h = parseFloat(root.getAttribute("height")) || 480;
    return { w: Math.max(1, w), h: Math.max(1, h) };
}

function ensureSvgRootAttrs(svgText, w, h) {
    return ensureSvgXmlns(svgText).replace(/<svg\b([^>]*)>/, (_match, attrs) => {
        let out = attrs;
        const wm = out.match(/(?:^|\s)(width\s*=\s*["']([^"']*)["'])/i);
        const hm = out.match(/(?:^|\s)(height\s*=\s*["']([^"']*)["'])/i);
        if (!wm || !(Number(wm[2]) > 0)) {
            out = wm ? out.replace(wm[1], `width="${w}"`) : `${out} width="${w}"`;
        }
        if (!hm || !(Number(hm[2]) > 0)) {
            out = hm ? out.replace(hm[1], `height="${h}"`) : `${out} height="${h}"`;
        }
        return `<svg${out}>`;
    });
}

/** Rasterize an SVG string to PNG bytes via Blob URL -> Image -> canvas.toBlob. */
export async function svgToPngBytes(svgText, scale = 2) {
    const normalized = ensureSvgXmlns(resolveCssVars(svgText));
    const { w, h } = parseSvgDims(normalized);
    const prepared = ensureSvgRootAttrs(normalized, w, h);
    const maxDim = 16000;
    const maxArea = 160_000_000;
    const dimScale = maxDim / Math.max(w, h, 1);
    const areaScale = Math.sqrt(maxArea / Math.max(w * h, 1));
    const effScale = Math.min(scale, dimScale, areaScale);
    const cw = Math.max(1, Math.min(maxDim, Math.floor(w * effScale)));
    const ch = Math.max(1, Math.min(maxDim, Math.floor(h * effScale)));
    const url = URL.createObjectURL(new Blob([prepared], { type: "image/svg+xml;charset=utf-8" }));
    try {
        const blob = await new Promise((resolve, reject) => {
            const img = new Image();
            img.onload = () => {
                try {
                    const canvas = document.createElement("canvas");
                    canvas.width = cw;
                    canvas.height = ch;
                    const ctx = canvas.getContext("2d");
                    ctx.fillStyle = "#FFFFFF";
                    ctx.fillRect(0, 0, cw, ch);
                    ctx.drawImage(img, 0, 0, cw, ch);
                    canvas.toBlob(
                        (b) => (b ? resolve(b) : reject(new Error("PNG encode failed"))),
                        "image/png",
                    );
                } catch (err) {
                    reject(err);
                }
            };
            img.onerror = () => reject(new Error("SVG rasterization failed"));
            img.src = url;
        });
        return new Uint8Array(await blob.arrayBuffer());
    } finally {
        URL.revokeObjectURL(url);
    }
}

async function getActiveSvgText(activeCanvas, rungsView, state, bridge) {
    const pou = state.activePou;
    const resolve = (raw) => ensureSvgXmlns(resolveCssVars(raw));
    if (state.activeTab === "pous" && pou) {
        const stSvg = await getActiveStSvgText({ pou, projectIndex: state.activeProjectIndex, pouOverrides: state.pouOverrides, bridge, activeCanvas, resolve });
        if (stSvg) return stSvg;
    }
    if (state.activeTab === "pous" && pou && pou.nwl && (pou.nwl.network_details || []).length) {
        const key = `${state.activeProjectIndex}:${pou.name}`;
        const mode = state.pouOverrides[key]
            || (state.bulkView !== "auto" ? state.bulkView : ((pou.language || "").toUpperCase() === "FBD" ? "fbd" : "lad"));
        if (mode === "flow") {
            const raw = await bridge.pouSvg(state.activeProjectIndex, pou.name, "flow");
            if (raw) return ensureSvgXmlns(resolveCssVars(raw));
            const svgEl = activeCanvas && activeCanvas().svgEl();
            return svgEl ? ensureSvgXmlns(resolveCssVars(new XMLSerializer().serializeToString(svgEl))) : null;
        }
        if (state.pouMode === "rungs" && rungsView) {
            const raw = await bridge.pouSvg(state.activeProjectIndex, pou.name, mode);
            return raw ? ensureSvgXmlns(resolveCssVars(raw)) : null;
        }
    }
    if (state.activeTab === "pous" && state.pouMode === "rungs" && rungsView) {
        const rungSvg = rungsView.querySelector("svg");
        return rungSvg ? ensureSvgXmlns(resolveCssVars(new XMLSerializer().serializeToString(rungSvg))) : null;
    }
    let svgEl = activeCanvas && activeCanvas().svgEl();
    if (!svgEl) return null;
    return ensureSvgXmlns(resolveCssVars(new XMLSerializer().serializeToString(svgEl)));
}

async function collectGraphicalSvgs(state, bridge) {
    const projects = (state.payload && state.payload.projects) || [];
    const items = [];
    const byPou = new Map();
    const deviceSvgs = [];
    for (let pi = 0; pi < projects.length; pi++) {
        const proj = projects[pi];
        const prefix = projects.length > 1 ? `${safeName(proj.source, `project_${pi}`)}/` : "";
        for (const pou of (proj.pous || [])) {
            try {
                const raw = await bridge.pouSvg(pi, pou.name);
                if (raw && raw.includes("<svg")) {
                    const svg = ensureSvgXmlns(resolveCssVars(raw));
                    const filename = `${prefix}${safeName(pou.name, "pou")}.svg`;
                    items.push({ filename, pngName: filename.replace(/\.svg$/, ".png"), svg, title: pou.name });
                    byPou.set(`${pi}:${pou.name}`, svg);
                }
            } catch (_) { /* skip unrenderable POU */ }
        }
        try {
            const devRaw = await bridge.deviceSvg(pi);
            if (devRaw && devRaw.includes("<svg")) {
                const svg = ensureSvgXmlns(resolveCssVars(devRaw));
                const filename = `${prefix}device_tree.svg`;
                items.push({ filename, pngName: filename.replace(/\.svg$/, ".png"), svg, title: "Device Tree" });
                deviceSvgs.push({ title: proj.source || `Project ${pi + 1}`, svg });
            }
        } catch (_) { /* no device tree */ }
    }
    return { items, byPou, deviceSvgs };
}

async function collectStSources(state, bridge) {
    const projects = (state.payload && state.payload.projects) || [];
    const out = [];
    for (let pi = 0; pi < projects.length; pi++) {
        const proj = projects[pi];
        const prefix = projects.length > 1 ? `${safeName(proj.source, `project_${pi}`)}/` : "";
        for (const pou of (proj.pous || [])) {
            let code = (isIlPou(pou) || hasSfcSt(pou)) ? formatPouSourceText(pou) : ((pou.nwl || pou.cfc) ? "" : formatPouSourceText(pou));
            if (!code && (pou.nwl || pou.cfc)) {
                try { code = (await bridge.pouSt(pi, pou.name)) || ""; } catch (_) { code = ""; }
            }
            if (code && code.trim()) {
                const ext = isIlPou(pou) ? "il" : "st";
                out.push({ name: `${ext}/${prefix}${safeName(pou.name, "pou")}.${ext}`, data: code });
            }
        }
    }
    return out;
}

/** Build a self-contained offline HTML dossier (all dynamic text escaped). */
export function buildDossierHtml(state, byPou = new Map(), deviceSvgs = []) {
    const payload = state.payload || { projects: [] };
    const projects = payload.projects || [];
    const title = (projects[0] && projects[0].source) || "open-codito Dossier";
    const css = [
        "body{font-family:system-ui,-apple-system,sans-serif;margin:0;padding:24px;background:#f8fafc;color:#0f172a;line-height:1.45}",
        "h1{font-size:20px;margin:0 0 6px}h2{font-size:15px;margin:24px 0 8px;border-bottom:1px solid #cbd5e1;padding-bottom:4px}",
        "h3{font-size:13px;margin:14px 0 6px}.meta{color:#475569;font-size:12px;margin-bottom:16px}",
        ".card{background:#fff;border:1px solid #cbd5e1;padding:12px 14px;margin:10px 0}",
        "table{border-collapse:collapse;width:100%;font-size:12px;margin:6px 0}th,td{border:1px solid #cbd5e1;padding:4px 8px;text-align:left}",
        "th{background:#f1f5f9}pre{background:#f1f5f9;border:1px solid #e2e8f0;padding:10px;overflow:auto;font-size:11px}",
        ".svg-box{overflow:auto;border:1px solid #e2e8f0;background:#fff;padding:8px;margin-top:8px}.svg-box svg{max-width:100%;height:auto}",
    ].join("");
    const parts = [
        `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"/>`,
        `<title>${escHtml(title)} — open-codito Dossier</title><style>${css}</style></head><body>`,
        `<h1>${escHtml(title)}</h1>`,
        `<p class="meta">Generated offline by open-codito (read-only ISA-101 dossier) · Projects: ${projects.length}</p>`,
    ];
    projects.forEach((p, pi) => {
        const gvlEntries = Object.entries(p.gvls || {});
        const duts = p.duts || [];
        const tasks = p.tasks || [];
        const pous = p.pous || [];
        const warns = p.warnings || [];
        parts.push(`<h2>Project: ${escHtml(p.source || `Project ${pi + 1}`)}</h2>`);
        parts.push(`<div class="card"><p class="meta">Format: ${escHtml(p.format_kind || "-")} · IDE: ${escHtml(p.ide_version || "-")} · POUs: ${pous.length} · GVLs: ${gvlEntries.length} · DUTs: ${duts.length} · Tasks: ${tasks.length} · Warnings: ${warns.length}</p></div>`);
        if (pous.length) {
            parts.push(`<h2>POUs (${pous.length})</h2>`);
            pous.forEach((pou) => {
                const svg = byPou.get(`${pi}:${pou.name}`);
                parts.push(`<div class="card"><h3>${escHtml(pou.name)} <span class="meta">(${escHtml(pou.pou_type || "POU")} · ${escHtml(pou.language || "-")})</span></h3>`);
                if (svg) parts.push(`<div class="svg-box">${svg}</div>`);
                const stText = formatPouSourceText(pou);
                if (stText) parts.push(`<pre>${escHtml(stText)}</pre>`);
                parts.push(`</div>`);
            });
        }
        if (gvlEntries.length) {
            parts.push(`<h2>Global Variable Lists (${gvlEntries.length})</h2>`);
            gvlEntries.forEach(([gName, vars]) => {
                parts.push(`<div class="card"><h3>${escHtml(gName)}</h3>`);
                if (vars && vars.length) {
                    parts.push(`<table><thead><tr><th>Name</th><th>Type</th><th>Address</th><th>Initial</th></tr></thead><tbody>`);
                    vars.forEach((v) => parts.push(`<tr><td>${escHtml(v.name)}</td><td>${escHtml(v.data_type)}</td><td>${escHtml(v.address || "-")}</td><td>${escHtml(v.initial || "-")}</td></tr>`));
                    parts.push(`</tbody></table>`);
                }
                parts.push(`</div>`);
            });
        }
        if (duts.length) {
            parts.push(`<h2>Data Types (${duts.length})</h2><div class="card">`);
            duts.forEach((d) => parts.push(`<h3>${escHtml(d.name)}</h3><pre>${escHtml(d.declaration || "")}</pre>`));
            parts.push(`</div>`);
        }
        if (tasks.length) {
            parts.push(`<h2>Tasks (${tasks.length})</h2><table><thead><tr><th>Name</th><th>Interval</th><th>Priority</th><th>POUs</th></tr></thead><tbody>`);
            tasks.forEach((t) => parts.push(`<tr><td>${escHtml(t.name)}</td><td>${escHtml(t.interval || "-")}</td><td>${escHtml(t.priority ?? "-")}</td><td>${escHtml((t.pous || []).join(", "))}</td></tr>`));
            parts.push(`</tbody></table>`);
        }
    });
    if (deviceSvgs.length) {
        parts.push(`<h2>Devices</h2>`);
        deviceSvgs.forEach((d) => parts.push(`<div class="card"><h3>${escHtml(d.title)}</h3><div class="svg-box">${d.svg}</div></div>`));
    }
    parts.push(`</body></html>`);
    return parts.join("\n");
}

/** Dispatch any option from #export-select. */
export async function handleExportSelection(kind, { state, bridge, activeCanvas, rungsView, setStatus }) {
    try {
        if (!state.payload) throw new Error("no project loaded");
        if (kind === "project.json") {
            downloadBlob(new Blob([JSON.stringify(state.payload, null, 2)], { type: "application/json" }), kind);
        } else if (kind === "xref.json") {
            if (!state.payload.xref) throw new Error("no cross-reference in the current load");
            downloadBlob(new Blob([JSON.stringify(state.payload.xref, null, 2)], { type: "application/json" }), kind);
        } else if (kind === "current.svg") {
            const svg = await getActiveSvgText(activeCanvas, rungsView, state, bridge);
            if (!svg) throw new Error("no SVG currently displayed");
            downloadBlob(new Blob([svg], { type: "image/svg+xml;charset=utf-8" }), kind);
        } else if (kind === "current.png") {
            const svg = await getActiveSvgText(activeCanvas, rungsView, state, bridge);
            if (!svg) throw new Error("no SVG currently displayed");
            setStatus("Rasterizing current.png...", "busy");
            const png = await svgToPngBytes(svg, 2);
            downloadBlob(new Blob([png], { type: "image/png" }), kind);
            setStatus("", "ok");
        } else if (kind === "dossier.html") {
            setStatus("Building dossier.html...", "busy");
            const { byPou, deviceSvgs } = await collectGraphicalSvgs(state, bridge);
            const html = buildDossierHtml(state, byPou, deviceSvgs);
            downloadBlob(new Blob([html], { type: "text/html;charset=utf-8" }), kind);
            setStatus("", "ok");
        } else if (kind === "all_svgs.zip") {
            setStatus("Packing all_svgs.zip...", "busy");
            const { items } = await collectGraphicalSvgs(state, bridge);
            if (!items.length) throw new Error("no graphical SVGs available");
            downloadBlob(buildZip(items.map((it) => ({ name: it.filename, data: it.svg }))), kind);
            setStatus("", "ok");
        } else if (kind === "all_pngs.zip") {
            setStatus("Rasterizing all_pngs.zip...", "busy");
            const { items } = await collectGraphicalSvgs(state, bridge);
            if (!items.length) throw new Error("no graphical SVGs available");
            const entries = [];
            for (const it of items) entries.push({ name: it.pngName, data: await svgToPngBytes(it.svg, 2) });
            downloadBlob(buildZip(entries), kind);
            setStatus("", "ok");
        } else if (kind === "export.zip") {
            setStatus("Building export.zip...", "busy");
            const { items, byPou, deviceSvgs } = await collectGraphicalSvgs(state, bridge);
            const stEntries = await collectStSources(state, bridge);
            const entries = [
                { name: "dossier.html", data: buildDossierHtml(state, byPou, deviceSvgs) },
                { name: "project.json", data: JSON.stringify(state.payload, null, 2) },
            ];
            if (state.payload.xref) entries.push({ name: "xref.json", data: JSON.stringify(state.payload.xref, null, 2) });
            stEntries.forEach((e) => entries.push(e));
            items.forEach((it) => entries.push({ name: `svg/${it.filename}`, data: it.svg }));
            downloadBlob(buildZip(entries), kind);
            setStatus("", "ok");
        }
    } catch (err) {
        setStatus(`Export failed: ${err.message || err}`, "fail");
    }
}
