/** Project tree sidebar rendering (Block Explorer).
 *
 * All payload strings go through textContent, never innerHTML.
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

const KIND_BADGES = {
    Interface: "ITF",
    Method: "METH",
    InterfaceMethod: "METH",
    Action: "ACT",
    Transition: "TRN",
    Property: "PROP",
    InterfaceProperty: "PROP",
    PropertyGet: "GET",
    PropertySet: "SET",
};

function isDeclOnly(pou) {
    const hasNwl = Boolean(pou.nwl && pou.nwl.network_details && pou.nwl.network_details.length);
    const hasCfc = Boolean(pou.cfc && ((pou.cfc.blocks || []).length || (pou.cfc.wires || []).length));
    const hasSt = Boolean(pou.st_code && pou.st_code.trim());
    const hasDecl = Boolean(pou.raw_decl && pou.raw_decl.trim());
    return !hasNwl && !hasCfc && !pou.sfc && !hasSt && hasDecl;
}

function shortPouName(pou) {
    if (!pou.parent_pou) return pou.name;
    const prefix = `${pou.parent_pou}.`;
    return pou.name.startsWith(prefix) ? pou.name.slice(prefix.length) : pou.name;
}

function orderPous(pous) {
    const byName = new Set(pous.map((p) => p.name));
    const childrenByParent = new Map();
    const roots = [];
    pous.forEach((pou) => {
        if (pou.parent_pou && byName.has(pou.parent_pou)) {
            const list = childrenByParent.get(pou.parent_pou) || [];
            list.push(pou);
            childrenByParent.set(pou.parent_pou, list);
        } else {
            roots.push(pou);
        }
    });
    const ordered = [];
    roots.forEach((rootPou) => {
        ordered.push(rootPou);
        (childrenByParent.get(rootPou.name) || []).forEach((child) => ordered.push(child));
    });
    return ordered;
}

function sectionTitle(root, title) {
    const head = el("li", "tree-section", title);
    const list = el("ul", "tree-list");
    root.appendChild(head);
    root.appendChild(list);
    return list;
}

export function renderTree(container, payload, handlers) {
    container.textContent = "";
    if (!payload || !payload.projects || !payload.projects.length) {
        container.appendChild(
            el("p", "empty-state", "No project loaded. Drop a file or load a demo.")
        );
        return;
    }

    let selectedEl = null;
    const multiProject = payload.projects.length > 1;

    function mark(item) {
        if (selectedEl) {
            selectedEl.classList.remove("selected");
        }
        selectedEl = item;
        if (item) {
            item.classList.add("selected");
        }
    }

    payload.projects.forEach((project, pi) => {
        const root = el("div", "tree-project");

        if (multiProject) {
            const labelText = project.source || `project ${pi + 1}`;
            const head = el("button", "tree-head");
            const labelSpan = el("span", "tree-head-label", labelText);
            labelSpan.title = labelText;
            head.appendChild(labelSpan);
            const badges = el("span", "badge-group");
            if (project.format_kind) {
                badges.appendChild(el("span", "badge", project.format_kind));
            }
            if (project.warnings && project.warnings.length) {
                badges.appendChild(el("span", "badge badge-fault", `${project.warnings.length} warn`));
            }
            head.appendChild(badges);
            head.dataset.project = String(pi);
            head.dataset.kind = "project";
            head.addEventListener("click", () => {
                mark(head);
                handlers.onProject(pi);
            });
            root.appendChild(head);
        }

        if (project.pous && project.pous.length) {
            const list = multiProject ? sectionTitle(root, "POUs") : root.appendChild(el("ul", "tree-list"));
            orderPous(project.pous).forEach((pou) => {
                const isChild = Boolean(pou.parent_pou);
                const displayName = shortPouName(pou);
                const item = el("button", isChild ? "tree-item tree-child" : "tree-item");
                const nameSpan = el("span", "", displayName);
                nameSpan.title = pou.name;
                item.appendChild(nameSpan);
                const badges = el("span", "badge-group");
                const kindLabel = KIND_BADGES[pou.member_kind] || (pou.pou_type === "interface" ? "ITF" : "");
                if (kindLabel) badges.appendChild(el("span", "badge badge-kind", kindLabel));
                const langLabel = isDeclOnly(pou) ? "DECL" : (pou.language || "?");
                badges.appendChild(el("span", "badge", langLabel));
                item.appendChild(badges);
                item.dataset.project = String(pi);
                item.dataset.pou = pou.name;
                item.dataset.filterText = `${pou.name} ${displayName} ${langLabel} ${pou.pou_type || ""} ${kindLabel}`.toLowerCase();
                item.addEventListener("click", () => {
                    mark(item);
                    handlers.onPou(pi, pou);
                });
                list.appendChild(item);
            });
        }

        container.appendChild(root);
    });
}

export function markSelectedTreeItem(container, projectIndex, pouName) {
    container.querySelectorAll(".selected").forEach((n) => n.classList.remove("selected"));
    const p = String(projectIndex);
    const match = Array.from(container.querySelectorAll("[data-project]")).find((n) =>
        n.dataset.project === p && (pouName ? n.dataset.pou === pouName : n.dataset.kind === "project")
    );
    if (match) {
        match.classList.add("selected");
    }
}
