"""Architecture guard: <= 400 LOC per source file + one-way import DAG."""

from __future__ import annotations

import ast
import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src" / "open_co3"

# One-way import DAG (lower layers must never import higher layers):
#   0: ir                (models, graphs, serialize)
#   1: safe_io, iec_decl, detect
#   2: v3, v23, xml, fbs, render (same-layer imports allowed, must stay
#      acyclic; render additionally depends ONLY on ir — pinned by test)
#   3: xref, inspect, cli
LAYERS: dict[str, int] = {
    "ir": 0,
    "safe_io": 1,
    "iec_decl": 1,
    "detect": 1,
    "v3": 2,
    "v23": 2,
    "xml": 2,
    "fbs": 2,
    "render": 2,
    "xref": 3,
    "inspect": 3,
    "cli": 3,
}

MAX_LOC = 400


def _module_name(py: pathlib.Path) -> str:
    rel = py.relative_to(SRC.parent).with_suffix("")
    parts = [p for p in rel.parts if p != "__init__"]
    return ".".join(parts)


def _layer_of(module: str) -> int:
    parts = module.split(".")
    if parts == ["open_co3"]:
        return 0
    base = parts[1]
    if base == "ir":
        return 0
    return LAYERS[base]


def _module_parts(py: pathlib.Path) -> list[str]:
    """Module path parts, e.g. ``cli/main.py`` -> ``["open_co3", "cli", "main"]``."""
    parts = ["open_co3", *py.relative_to(SRC).with_suffix("").parts]
    if py.name == "__init__.py":
        parts = parts[:-1]
    return parts


def _open_co3_imports(py: pathlib.Path) -> list[str]:
    """All internal imports (absolute and relative) as resolved module paths."""
    tree = ast.parse(py.read_text(encoding="utf-8"))
    parts = _module_parts(py)
    is_pkg_init = py.name == "__init__.py"
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("open_co3"):
                    found.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                if node.module and node.module.startswith("open_co3"):
                    found.append(node.module)
                continue
            base = parts if is_pkg_init else parts[:-1]
            base = base[: len(base) - (node.level - 1)]
            found.append(".".join([*base, *(node.module.split(".") if node.module else [])]))
    return found


def _sloc(py: pathlib.Path) -> int:
    """Count non-blank, non-comment lines (docstring content counts)."""
    count = 0
    for line in py.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            count += 1
    return count


def test_all_source_files_within_loc_ceiling() -> None:
    files = sorted(SRC.rglob("*.py"))
    assert files, "no source files found"
    for py in files:
        loc = _sloc(py)
        assert loc <= MAX_LOC, f"{py.relative_to(SRC.parent.parent)} has {loc} LOC (ceiling {MAX_LOC})"


def test_import_dag_is_one_way() -> None:
    for py in sorted(SRC.rglob("*.py")):
        module = _module_name(py)
        my_layer = _layer_of(module)
        for dep in _open_co3_imports(py):
            dep_layer = _layer_of(dep)
            assert dep_layer <= my_layer, (
                f"{module} (layer {my_layer}) imports {dep} (layer {dep_layer}) — upward import"
            )


def test_render_depends_only_on_ir() -> None:
    """The render package must import ONLY ir (plus intra-package siblings)."""
    for py in sorted((SRC / "render").rglob("*.py")):
        for dep in _open_co3_imports(py):
            parts = dep.split(".")
            ok = parts == ["open_co3"] or parts[1] in ("ir", "render")
            assert ok, f"{py.name} imports {dep} — render must depend only on ir"


def test_stdlib_only_dependencies() -> None:
    for py in sorted(SRC.rglob("*.py")):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            for name in names:
                root = name.split(".")[0]
                assert root == "open_co3" or root in sys.stdlib_module_names, (
                    f"{py.name}: non-stdlib import '{name}' (zero runtime dependencies required)"
                )


def test_cli_entry_point_present() -> None:
    main_py = SRC / "cli" / "main.py"
    assert "def main(" in main_py.read_text(encoding="utf-8")
    pyproject = pathlib.Path(__file__).resolve().parents[1] / "pyproject.toml"
    assert 'open-co3 = "open_co3.cli.main:main"' in pyproject.read_text(encoding="utf-8")
