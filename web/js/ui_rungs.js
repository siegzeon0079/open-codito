/** Full-width IEC 61131-3 Rung Card renderer for NWL (LD/FBD) POUs.
 *
 * All untrusted text lands via textContent and SVGs are parsed through
 * DOMParser (never innerHTML). Copy PNG resolves CSS custom properties
 * from the active theme before rasterizing to a 2x HiDPI canvas.
 */

const _VAR_RE = /var\(\s*(--[a-zA-Z0-9-]+)\s*(?:,\s*([^)]+))?\)/g;

function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
}

function resolveCssVars(svgText) {
    const styles = getComputedStyle(document.documentElement);
    return svgText.replace(_VAR_RE, (_m, name, fallback) => {
        const val = styles.getPropertyValue(name).trim();
        return val || (fallback ? fallback.trim() : "#000000");
    });
}

function downloadPng(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 0);
}

function svgToPngBlob(svgEl) {
    const vb = svgEl.viewBox && svgEl.viewBox.baseVal;
    const w = (vb && vb.width) || Number(svgEl.getAttribute("width")) || 920;
    const h = (vb && vb.height) || Number(svgEl.getAttribute("height")) || 160;
    const raw = new XMLSerializer().serializeToString(svgEl);
    const resolved = resolveCssVars(raw);
    const svgBlob = new Blob([resolved], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(svgBlob);
    return new Promise((resolve, reject) => {
        const img = new Image();
        img.onload = () => {
            const scale = 2;
            const canvas = document.createElement("canvas");
            canvas.width = Math.round(w * scale);
            canvas.height = Math.round(h * scale);
            const ctx = canvas.getContext("2d");
            ctx.scale(scale, scale);
            ctx.drawImage(img, 0, 0, w, h);
            URL.revokeObjectURL(url);
            canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("PNG encode failed"))), "image/png");
        };
        img.onerror = (err) => { URL.revokeObjectURL(url); reject(err); };
        img.src = url;
    });
}

async function copyRungPng(btn, svgEl, filename) {
    const prev = btn.textContent;
    btn.disabled = true;
    try {
        const blob = await svgToPngBlob(svgEl);
        if (navigator.clipboard && typeof ClipboardItem !== "undefined") {
            await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
        } else {
            downloadPng(blob, filename);
        }
        btn.textContent = "Copied!";
    } catch (_) {
        btn.textContent = "Error";
    } finally {
        setTimeout(() => { btn.textContent = prev; btn.disabled = false; }, 1500);
    }
}

function buildLocalVarsDisclosure(vars) {
    const det = el("details", "disclosure");
    det.appendChild(el("summary", "", `Local Variables (${vars.length})`));
    const table = el("table", "data");
    const thead = el("thead");
    const hrow = el("tr");
    ["Name", "Type", "Scope", "Initial"].forEach((h) => hrow.appendChild(el("th", "", h)));
    thead.appendChild(hrow);
    table.appendChild(thead);
    const tbody = el("tbody");
    vars.forEach((v) => {
        const tr = el("tr");
        tr.appendChild(el("td", "", v.name || ""));
        tr.appendChild(el("td", "", v.data_type || ""));
        tr.appendChild(el("td", "", v.scope || "VAR"));
        tr.appendChild(el("td", "", v.initial || "-"));
        tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    det.appendChild(table);
    return det;
}

export function renderRungCards(container, rungs, pou) {
    container.textContent = "";
    if (!rungs || !rungs.length) {
        container.appendChild(el("p", "empty-state", "No networks found in this POU."));
        return;
    }
    const parser = new DOMParser();
    rungs.forEach((rung) => {
        const card = el("article", "rung-card");
        const head = el("div", "rung-head");
        const left = el("div", "rung-head-title");
        left.appendChild(el("strong", "", `Rung ${rung.index}`));
        if (rung.title) left.appendChild(el("span", "rung-comment", ` \u2014 ${rung.title}`));
        head.appendChild(left);
        const body = el("div", "rung-body");
        if (rung.commented) {
            body.appendChild(el("p", "empty-state", "Network commented out"));
        } else if (rung.svg) {
            const doc = parser.parseFromString(rung.svg, "image/svg+xml");
            const svgEl = doc.documentElement;
            if (svgEl && svgEl.nodeName.toLowerCase() === "svg") {
                const w = Number(svgEl.getAttribute("width")) || 0;
                svgEl.classList.remove("lad-svg", "wide-svg");
                svgEl.classList.add(w > 1600 ? "wide-svg" : "lad-svg");
                const copyBtn = el("button", "btn", "Copy PNG");
                copyBtn.type = "button";
                copyBtn.addEventListener("click", () => copyRungPng(copyBtn, svgEl, `rung-${rung.index}.png`));
                head.appendChild(copyBtn);
                body.appendChild(svgEl);
            }
        }
        card.appendChild(head);
        card.appendChild(body);
        container.appendChild(card);
    });
    if (pou && pou.variables && pou.variables.length) {
        container.appendChild(buildLocalVarsDisclosure(pou.variables));
    }
}
