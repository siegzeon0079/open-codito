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
            project.pous.forEach((pou) => {
                const item = el("button", "tree-item");
                const nameSpan = el("span", "", pou.name);
                nameSpan.title = pou.name;
                item.appendChild(nameSpan);
                item.appendChild(el("span", "badge", pou.language || "?"));
                item.dataset.project = String(pi);
                item.dataset.pou = pou.name;
                item.dataset.filterText = `${pou.name} ${pou.language || ""} ${pou.pou_type || ""}`.toLowerCase();
                item.addEventListener("click", () => {
                    mark(item);
                    handlers.onPou(pi, pou);
                });
                list.appendChild(item);
            });
        }

        if (!multiProject) {
            const list = sectionTitle(root, "Hardware");
            const item = el("button", "tree-item");
            item.appendChild(el("span", "", "Device Tree"));
            item.appendChild(el("span", "badge", "TREE"));
            item.dataset.project = String(pi);
            item.dataset.kind = "project";
            item.dataset.filterText = "hardware device tree";
            item.addEventListener("click", () => {
                mark(item);
                handlers.onProject(pi);
            });
            list.appendChild(item);
        }

        const gvlEntries = Object.entries(project.gvls || {});
        if (gvlEntries.length) {
            const list = sectionTitle(root, "GVLs");
            gvlEntries.forEach(([name, vars]) => {
                list.appendChild(infoRow(name, `${vars.length} vars`));
            });
        }

        if (project.duts && project.duts.length) {
            const list = sectionTitle(root, "DUTs");
            project.duts.forEach((dut) => {
                list.appendChild(infoRow(dut.name, dut.declaration || "DUT"));
            });
        }

        if (project.tasks && project.tasks.length) {
            const list = sectionTitle(root, "Tasks");
            project.tasks.forEach((task) => {
                const meta = [task.kind, task.interval].filter(Boolean).join(" ");
                list.appendChild(infoRow(task.name, meta || "task"));
            });
        }

        container.appendChild(root);
    });
}

function infoRow(label, meta) {
    const row = document.createElement("div");
    row.className = "tree-info";
    row.dataset.filterText = `${label} ${meta}`.toLowerCase();
    row.appendChild(el("span", "", label));
    row.appendChild(el("span", "", meta));
    return row;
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
