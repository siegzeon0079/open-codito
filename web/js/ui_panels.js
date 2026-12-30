/** Inspector tab panels: ST, Decl, Xref and Warnings.
 *
 * Every payload string lands via textContent; tables are built with
 * createElement, so untrusted project data can never inject markup.
 */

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

export function renderStPanel(container, pou) {
    container.textContent = "";
    if (!pou) {
        container.appendChild(el("p", "empty-state", "Select a POU in the project tree."));
        return;
    }
    if (pou.st_code && pou.st_code.trim()) {
        container.textContent = pou.st_code;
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
