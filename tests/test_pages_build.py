"""Tests for the deterministic GitHub Pages build and cache busting."""

from __future__ import annotations

import importlib.util
import json
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_pages.py"


def _load_build_pages():
    spec = importlib.util.spec_from_file_location("build_pages", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_build_pages_stamps_assets_and_manifest(tmp_path, monkeypatch) -> None:
    module = _load_build_pages()
    out = tmp_path / "dist_pages"
    monkeypatch.setattr(module, "OUT", out)

    version = "0.3.5"
    wheel_name = f"open_co3-{version}-py3-none-any.whl"

    def fake_wheel() -> pathlib.Path:
        wheels = out / "wheels"
        wheels.mkdir(parents=True, exist_ok=True)
        wheel = wheels / wheel_name
        wheel.write_bytes(b"")
        return wheel

    monkeypatch.setattr(module, "build_wheel", fake_wheel)
    monkeypatch.setattr(module, "WEB", ROOT / "web")
    source_index = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    source_app = (ROOT / "web" / "js" / "app.js").read_text(encoding="utf-8")

    assert module.main() == 0

    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    asset_hash = manifest["asset_hash"]
    assert re.fullmatch(r"[0-9a-f]{8}", asset_hash)
    assert manifest["wheel"] == f"wheels/{wheel_name}"
    assert re.fullmatch(
        r"wheels/[A-Za-z0-9_.]+-[A-Za-z0-9_.]+-[A-Za-z0-9_]+-[A-Za-z0-9_]+-[A-Za-z0-9_]+\.whl",
        manifest["wheel"],
    )
    assert (out / "wheels" / wheel_name).is_file()

    prebuilt = manifest["prebuilt_demos"]
    demo_files = sorted(p.name for p in (ROOT / "web" / "demos").iterdir() if p.is_file())
    assert sorted(prebuilt.keys()) == demo_files
    for name in demo_files:
        assert prebuilt[name] == f"demos/{name}.prebuilt.json?v={asset_hash}"
        data = json.loads((out / "demos" / f"{name}.prebuilt.json").read_text(encoding="utf-8"))
        assert data["errors"] == []
        assert isinstance(data["payload"], dict) and data["payload"]["projects"]
        assert isinstance(data["svgs"], dict) and data["svgs"]

    index = (out / "index.html").read_text(encoding="utf-8")
    assert f'href="styles/tokens.css?v={asset_hash}"' in index
    assert f'href="styles/compact.css?v={asset_hash}"' in index
    assert index.count(f".css?v={asset_hash}") == 4
    assert f'src="js/app.js?v={asset_hash}"' in index

    app = (out / "js" / "app.js").read_text(encoding="utf-8")
    relative_imports = re.findall(r'from\s+"(\./[^"]+)"', app)
    assert relative_imports
    for spec in relative_imports:
        assert spec.endswith(f".js?v={asset_hash}"), spec

    # Cache busting belongs to dist_pages only; source web/ must stay untouched.
    assert (ROOT / "web" / "index.html").read_text(encoding="utf-8") == source_index
    assert (ROOT / "web" / "js" / "app.js").read_text(encoding="utf-8") == source_app
    assert "?v=" not in source_index


def test_prebake_demos_propagates_device_tree_render_errors(tmp_path, monkeypatch) -> None:
    module = _load_build_pages()
    web = tmp_path / "web"
    demos = web / "demos"
    demos.mkdir(parents=True)
    (demos / "minimal.exp").write_text(
        "PROGRAM Demo\n(* @END_DECLARATION := '0' *)\nEND_PROGRAM",
        encoding="utf-8",
    )
    monkeypatch.setattr(module, "WEB", web)

    import open_co3.render as render

    def fail_render(summary):
        raise RuntimeError("device renderer failed")

    monkeypatch.setattr(render, "render_device_tree_svg", fail_render)

    with pytest.raises(RuntimeError, match="device renderer failed"):
        module.prebake_demos(tmp_path / "out", "deadbeef")


def test_compute_asset_hash_is_deterministic_and_content_sensitive(tmp_path) -> None:
    module = _load_build_pages()
    web = tmp_path / "web"
    (web / "styles").mkdir(parents=True)
    (web / "js").mkdir()
    (web / "styles" / "a.css").write_text("a{}", encoding="utf-8")
    (web / "js" / "b.js").write_text("export const b = 1;\n", encoding="utf-8")

    first = module.compute_asset_hash(web)
    second = module.compute_asset_hash(web)
    assert first == second
    assert re.fullmatch(r"[0-9a-f]{8}", first)

    (web / "js" / "b.js").write_text("export const b = 2;\n", encoding="utf-8")
    assert module.compute_asset_hash(web) != first
