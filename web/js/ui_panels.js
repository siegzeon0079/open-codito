/** Inspector tab panels: ST, Decl, Xref and Warnings.
 *
 * Every payload string lands via textContent; tables are built with
 * createElement, so untrusted project data can never inject markup.
 */

import { formatPouIlText, formatPouStText, isIlPou } from "./ui_st_views.js";

function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) {
        node.className = cls;
    }
    if (text !== undefined && text !== null) {
        node.textContent = String(text);
    }
    return node;
}

function dataTable(container, headers) {
    const table = el("table", "data");
    const head = el("thead");
    const headRow = el("tr");
    headers.forEach((h) => headRow.appendChild(el("th", "", h)));
    head.appendChild(headRow);
    table.appendChild(head);
    const body = el("tbody");
    table.appendChild(body);
    container.appendChild(table);
    return body;
}

export function renderEmpty(container, message) {
    container.textContent = "";
    container.appendChild(el("p", "empty-state", message));
}

const DECL_KEYWORDS = [
    "VAR", "VAR_INPUT", "VAR_OUTPUT", "VAR_IN_OUT", "VAR_TEMP",
    "VAR_GLOBAL", "CONSTANT", "END_VAR", "PROGRAM", "FUNCTION_BLOCK",
    "FUNCTION", "END_PROGRAM", "END_FUNCTION_BLOCK", "END_FUNCTION",
    "METHOD", "END_METHOD", "PROPERTY", "END_PROPERTY", "INTERFACE",
    "END_INTERFACE", "ACTION", "END_ACTION", "TRANSITION", "END_TRANSITION",
    "IMPLEMENTS", "EXTENDS", "STRUCT", "END_STRUCT", "TYPE", "END_TYPE",
];

const ST_KEYWORDS = [
    "IF", "THEN", "ELSIF", "ELSE", "END_IF", "CASE", "OF", "END_CASE",
    "FOR", "TO", "BY", "DO", "END_FOR", "WHILE", "END_WHILE", "REPEAT",
    "UNTIL", "END_REPEAT", "RETURN", "EXIT", "AND", "OR", "XOR", "NOT",
    "MOD", ...DECL_KEYWORDS,
];

const IL_KEYWORDS = [
    "LD", "LDN", "ST", "STN", "S", "R", "AND", "ANDN", "OR", "ORN", "XOR",
    "XORN", "NOT", "ADD", "SUB", "MUL", "DIV", "MOD", "EQ", "NE", "GT", "GE",
    "LT", "LE", "CAL", "CALC", "CALCN", "JMP", "JMPC", "JMPCN", "RET", "RETC",
    "RETCN", ...DECL_KEYWORDS,
];

const makeTokenRe = (kws) => new RegExp(
    [
        "(\\(\\*[\\s\\S]*?\\*\\)|\\/\\/[^\\n]*)",
        "('(?:''|[^'])*'|\"(?:\"\"|[^\"])*\")",
        `\\b(${kws.join("|")})\\b`,
        "(\\bTRUE\\b|\\bFALSE\\b|\\bTIME#[^\\s;,)]+|\\bT#[^\\s;,)]+|\\b16#[0-9A-Fa-f_]+|\\b\\d+(?:\\.\\d+)?\\b)",
        "(:=|=>|<=|>=|<>)",
    ].join("|"),
    "gi"
);

const ST_TOKEN_RE = makeTokenRe(ST_KEYWORDS);
const IL_TOKEN_RE = makeTokenRe(IL_KEYWORDS);

function appendHighlightedSt(pre, source, tokenRe = ST_TOKEN_RE) {
    let last = 0;
    tokenRe.lastIndex = 0;
    let m;
    while ((m = tokenRe.exec(source)) !== null) {
        if (m.index > last) pre.appendChild(document.createTextNode(source.slice(last, m.index)));
        const cls = m[1] ? "st-cmt" : m[2] ? "st-str" : m[3] ? "st-kw" : m[4] ? "st-num" : "st-op";
        pre.appendChild(el("span", cls, m[0]));
        last = tokenRe.lastIndex;
    }
    if (last < source.length) pre.appendChild(document.createTextNode(source.slice(last)));
}

function downloadSt(source, filename) {
    const url = URL.createObjectURL(new Blob([source], { type: "text/plain;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 0);
}

export function renderStPanel(container, pou, overrideCode, viewLang) {
    container.textContent = "";
    if (!pou) {
        container.appendChild(el("p", "empty-state", "Select a POU in the project tree."));
        return;
    }
    const isOverride = typeof overrideCode === "string" && overrideCode.trim().length > 0;
    const asIl = viewLang === "il" || (!isOverride && isIlPou(pou));
    const code = isOverride ? overrideCode : (asIl ? formatPouIlText(pou) : formatPouStText(pou));
    const isDeclOnly = !isOverride && !asIl && !(pou.st_code && pou.st_code.trim()) && Boolean(pou.raw_decl && pou.raw_decl.trim());
    if (code && code.trim()) {
        const lineCount = code.split(/\r?\n/).length;
        const card = el("article", "rung-card");
        const head = el("div", "rung-head");
        const title = isOverride
            ? `Structured Text (lowered from ${pou.language || "NWL"}, ${lineCount} lines)`
            : asIl
                ? `Instruction List Source (${lineCount} lines)`
                : isDeclOnly
                    ? `Declaration (${lineCount} lines)`
                    : `Structured Text Source (${lineCount} lines)`;
        head.appendChild(el("strong", "", title));
        const actions = el("div", "st-actions");
        const copyBtn = el("button", "btn", "Copy");
        copyBtn.type = "button";
        copyBtn.addEventListener("click", async () => {
            const prev = copyBtn.textContent;
            copyBtn.disabled = true;
            try {
                await navigator.clipboard.writeText(code);
                copyBtn.textContent = "Copied!";
            } catch (_) {
                copyBtn.textContent = "Error";
            } finally {
                setTimeout(() => { copyBtn.textContent = prev; copyBtn.disabled = false; }, 1500);
            }
        });
        const ext = asIl ? "il" : "st";
        const dlBtn = el("button", "btn btn-primary", `Download .${ext}`);
        dlBtn.type = "button";
        dlBtn.addEventListener("click", () => downloadSt(code, `${pou.name || "pou"}.${ext}`));
        actions.appendChild(copyBtn);
        actions.appendChild(dlBtn);
        head.appendChild(actions);
        const pre = el("pre", "st-code");
        appendHighlightedSt(pre, code, asIl ? IL_TOKEN_RE : ST_TOKEN_RE);
        card.appendChild(head);
        card.appendChild(pre);
        container.appendChild(card);
        const vars = pou.variables || [];
        if (vars.length) {
            const det = el("details", "disclosure");
            det.appendChild(el("summary", "", `Local Variables (${vars.length})`));
            const body = dataTable(det, ["Name", "Type", "Scope", "Initial", "Comment"]);
            vars.forEach((v) => {
                const row = el("tr");
                [v.name, v.data_type, v.scope || "VAR", v.initial || "-", v.comment || "-"].forEach((t) => row.appendChild(el("td", "", t)));
                body.appendChild(row);
            });
            container.appendChild(det);
        }
        return;
    }
    if (pou.language === "ST" || pou.language === "IL") {
        container.appendChild(el("p", "empty-state", "The text body of this POU is empty."));
        return;
    }
    container.appendChild(
        el(
            "p",
            "empty-state",
            `${pou.name} is a ${pou.language || "unknown"} POU - open the SVG tab for its graphical body.`
        )
    );
}

export function renderDeclPanel(container, pou) {
    container.textContent = "";
    if (!pou) {
        renderEmpty(container, "Select a POU to list its variable declarations.");
        return;
    }
    const vars = pou.variables || [];
    if (!vars.length) {
        renderEmpty(container, `${pou.name} declares no variables.`);
        return;
    }
    const body = dataTable(container, ["Name", "Type", "Scope", "Initial", "Comment"]);
    vars.forEach((v) => {
        const row = el("tr");
        row.appendChild(el("td", "", v.name));
        row.appendChild(el("td", "", v.data_type));
        row.appendChild(el("td", "", v.scope || "VAR"));
        row.appendChild(el("td", "", v.initial || "-"));
        row.appendChild(el("td", "", v.comment || "-"));
        body.appendChild(row);
    });
}

const MAX_XREF_ROWS = 500;

export function renderXrefPanel(container, xref) {
    container.textContent = "";
    if (!xref || !xref.symbols) {
        renderEmpty(container, "No cross-reference available for this load.");
        return;
    }
    const names = Object.keys(xref.symbols);
    if (!names.length) {
        renderEmpty(container, "No symbols indexed.");
        return;
    }
    const stats = xref.stats || {};
    const header = el(
        "p",
        "empty-state",
        `${stats.symbols || names.length} symbols, ${stats.references || 0} references, ` +
            `${stats.unused || 0} unused declarations.`
    );
    container.appendChild(header);
    const body = dataTable(container, ["Symbol", "Kind", "Location", "Count"]);
    let rows = 0;
    for (const name of names) {
        const entry = xref.symbols[name];
        for (const ref of entry.refs || []) {
            if (rows >= MAX_XREF_ROWS) {
                container.appendChild(
                    el("p", "empty-state", `Output capped at ${MAX_XREF_ROWS} rows.`)
                );
                return;
            }
            const row = el("tr");
            row.appendChild(el("td", "", name + (entry.unused ? " (unused)" : "")));
            const kindCell = el("td");
            kindCell.appendChild(el("span", `k-${ref.kind}`, ref.kind));
            row.appendChild(kindCell);
            row.appendChild(el("td", "", ref.location));
            row.appendChild(el("td", "", String(ref.count)));
            body.appendChild(row);
            rows += 1;
        }
        if (!(entry.refs || []).length) {
            const row = el("tr");
            row.appendChild(el("td", "", name + " (unused)"));
            row.appendChild(el("td", "", ""));
            row.appendChild(el("td", "", (entry.declared_in || []).join(", ")));
            row.appendChild(el("td", "", "0"));
            body.appendChild(row);
            rows += 1;
        }
    }
}

export function renderGlobalsPanel(container, payload) {
    container.textContent = "";
    const rows = [];
    ((payload && payload.projects) || []).forEach((p) => {
        Object.entries(p.gvls || {}).forEach(([gvl, vars]) => {
            if (!(vars || []).length) rows.push([gvl, "(empty)", "-", "-", "-"]);
            else vars.forEach((v) => rows.push([gvl, v.name || "", v.data_type || "", v.initial || "-", v.comment || "-"]));
        });
    });
    if (!rows.length) return renderEmpty(container, "No global variable lists in this project.");
    const body = dataTable(container, ["GVL", "Name", "Type", "Initial", "Comment"]);
    rows.forEach((cols) => {
        const tr = el("tr");
        tr.dataset.filterText = cols.join(" ").toLowerCase();
        cols.forEach((c) => tr.appendChild(el("td", "", c)));
        body.appendChild(tr);
    });
}

export function renderDutPanel(container, payload) {
    container.textContent = "";
    const rows = [];
    ((payload && payload.projects) || []).forEach((p) => {
        (p.duts || []).forEach((d) => rows.push([d.name || "", d.declaration || ""]));
    });
    if (!rows.length) return renderEmpty(container, "No data types (DUTs) in this project.");
    const body = dataTable(container, ["Name", "Declaration"]);
    rows.forEach(([name, decl]) => {
        const tr = el("tr");
        tr.dataset.filterText = `${name} ${decl}`.toLowerCase();
        tr.appendChild(el("td", "", name));
        tr.appendChild(el("td", "", decl || "-"));
        body.appendChild(tr);
    });
}

export function renderTasksPanel(container, payload) {
    container.textContent = "";
    const rows = [];
    ((payload && payload.projects) || []).forEach((p) => {
        (p.tasks || []).forEach((t) => {
            const pous = Array.isArray(t.pous) ? t.pous.join(", ") : t.pous || "-";
            rows.push([t.name || "", t.kind || "-", t.interval || "-", t.priority ?? "-", pous]);
        });
    });
    if (!rows.length) return renderEmpty(container, "No tasks configured in this project.");
    const body = dataTable(container, ["Name", "Kind", "Interval", "Priority", "POUs"]);
    rows.forEach((cols) => {
        const tr = el("tr");
        tr.dataset.filterText = cols.join(" ").toLowerCase();
        cols.forEach((c) => tr.appendChild(el("td", "", c)));
        body.appendChild(tr);
    });
}

export function renderWarningsPanel(container, payload, inspectErrors) {
    container.textContent = "";
    const items = [];
    (inspectErrors || []).forEach((err) => {
        items.push(`[ERROR] ${err.path}: ${err.error}`);
    });
    (payload && payload.projects ? payload.projects : []).forEach((project) => {
        (project.warnings || []).forEach((warning) => {
            items.push(`[${project.source}] ${warning}`);
        });
    });
    if (!items.length) {
        const ok = el("p", "warning-item warning-ok", "No warnings - everything parsed cleanly.");
        container.appendChild(ok);
        return;
    }
    items.forEach((item) => container.appendChild(el("div", "warning-item", item)));
}
