"""Build the GitHub Pages artifact for the open-codito web viewer.

Produces ``dist_pages/``:

* ``wheels/open_co3-<version>-py3-none-any.whl`` - the inspection
  engine, mounted directly via stdlib ``zipimport`` in
  ``web/js/pyodide_bridge.js``;
* ``demos/<name>.prebuilt.json`` - pre-rendered JSON payload + SVGs for
  every built-in demo so initial load skips Pyodide boot;
* ``manifest.json`` - ``{"schema", "version", "wheel", "asset_hash",
  "prebuilt_demos"}`` pointing at the wheel and prebuilt demos;
* the full ``web/`` tree copied on top (``index.html``, ``js/``,
  ``styles/``, ``demos/``), with local CSS/JS links, module imports and
  the manifest stamped with ``?v=<asset_hash>``.

Requires the ``build`` package and ``setuptools>=68`` in the invoking
environment (the Pages workflow installs both); ``--no-isolation``
keeps the wheel build offline and reproducible.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
OUT = ROOT / "dist_pages"
REQUIRED_WEB = ("index.html", "js", "styles", "demos")

_INDEX_ASSET_RE = re.compile(
    r'(?P<attr>\b(?:href|src)=)(?P<q>["\'])'
    r"(?P<path>(?:\./)?(?:styles|js)/[^\"'?#]+\.(?:css|js))"
    r"(?P=q)"
)
_ES_IMPORT_RE = re.compile(
    r'(?P<prefix>\b(?:from|import)\s*(?:\(\s*)?)'
    r'(?P<q>["\'])(?P<spec>\.\.?/[^"\'?#]+)(?P=q)'
)


def _fail(message: str) -> None:
    raise SystemExit(f"[FAIL] build_pages: {message}")


def compute_asset_hash(web: pathlib.Path = WEB, wheel: pathlib.Path | None = None) -> str:
    """Return 8 hex chars of SHA-256 over sorted ``styles``/``js`` assets and wheel."""
    paths: list[pathlib.Path] = []
    for folder in ("styles", "js"):
        paths.extend(p for p in (web / folder).rglob("*") if p.is_file())
    digest = hashlib.sha256()
    for path in sorted(paths, key=lambda p: p.relative_to(web).as_posix()):
        digest.update(path.relative_to(web).as_posix().encode("utf-8"))
        digest.update(path.read_bytes())
    if wheel is not None:
        digest.update(wheel.read_bytes())
    return digest.hexdigest()[:8]


def _stamp_index(path: pathlib.Path, asset_hash: str) -> None:
    text = path.read_text(encoding="utf-8")
    stamped = _INDEX_ASSET_RE.sub(
        lambda m: f"{m.group('attr')}{m.group('q')}{m.group('path')}?v={asset_hash}{m.group('q')}",
        text,
    )
    if stamped != text:
        path.write_text(stamped, encoding="utf-8")


def _stamp_js_imports(js_dir: pathlib.Path, asset_hash: str) -> None:
    for path in sorted(js_dir.glob("*.js")):
        text = path.read_text(encoding="utf-8")
        stamped = _ES_IMPORT_RE.sub(
            lambda m: f"{m.group('prefix')}{m.group('q')}{m.group('spec')}?v={asset_hash}{m.group('q')}",
            text,
        )
        if stamped != text:
            path.write_text(stamped, encoding="utf-8")


def _stamp_assets(out: pathlib.Path, asset_hash: str) -> None:
    _stamp_index(out / "index.html", asset_hash)
    _stamp_js_imports(out / "js", asset_hash)


def prebake_demos(out: pathlib.Path, asset_hash: str) -> dict[str, str]:
    """Pre-inspect every built-in demo and write ``*.prebuilt.json``."""
    from open_co3.inspect import inspect_path
    from open_co3.ir.serialize import json_payload
    from open_co3.render import (
        cfc_to_st,
        nwl_to_st,
        render_device_tree_svg,
        render_fbd_flow_svg,
        render_fbd_svg,
        render_nwl_networks,
        render_nwl_svg,
        render_pou_svg,
    render_sfc_svg,
        render_st_cfg_svg,
    )
    from open_co3.xref import build_xref

    demos_out = out / "demos"
    demos_out.mkdir(parents=True, exist_ok=True)
    prebuilt: dict[str, str] = {}
    for path in sorted((WEB / "demos").iterdir()):
        if not path.is_file() or path.name.endswith(".prebuilt.json"):
            continue
        summaries = inspect_path(path, recover_strings=True)
        payload = json_payload(summaries, xref=build_xref(summaries))
        svgs: dict[str, str] = {}
        rungs: dict[str, list[dict[str, object]]] = {}
        st: dict[str, str] = {}
        for pi, summary in enumerate(summaries):
            for pou in summary.pous:
                pou_key = f"{pi}:{pou.name}"
                svgs[pou_key] = render_pou_svg(pou) or ""
                if isinstance(pou.nwl, dict) and pou.nwl.get("network_details"):
                    svgs[f"{pou_key}:lad"] = render_nwl_svg(pou)
                    svgs[f"{pou_key}:fbd"] = render_fbd_svg(pou)
                    svgs[f"{pou_key}:flow"] = render_fbd_flow_svg(pou)
                    rungs[f"{pi}:{pou.name}:lad"] = render_nwl_networks(pou, view_mode="lad")
                    rungs[f"{pi}:{pou.name}:fbd"] = render_nwl_networks(pou, view_mode="fbd")
                    rungs[f"{pi}:{pou.name}"] = render_nwl_networks(pou, view_mode="auto")
                    st[f"{pi}:{pou.name}"] = nwl_to_st(pou)
                elif isinstance(pou.cfc, dict) and (pou.cfc.get("blocks") or pou.cfc.get("wires")):
                    st[f"{pi}:{pou.name}"] = cfc_to_st(pou)
                elif isinstance(pou.sfc, dict) and pou.sfc.get("steps"):
                    svgs[f"{pou_key}:sfc"] = render_sfc_svg(pou, style="iec")
                    svgs[f"{pou_key}:sfc_cds"] = render_sfc_svg(pou, style="codesys")
                elif (pou.st_code or "").strip():
                    svgs[f"{pou_key}:cfg"] = render_st_cfg_svg(pou)
                    svgs[f"{pou_key}:flow"] = render_fbd_flow_svg(pou)
            svgs[f"{pi}:__device__"] = render_device_tree_svg(summary) or ""
        out_name = f"{path.name}.prebuilt.json"
        (demos_out / out_name).write_text(
            json.dumps(
                {"payload": payload, "errors": [], "svgs": svgs, "rungs": rungs, "st": st},
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
        prebuilt[path.name] = f"demos/{out_name}?v={asset_hash}"
    return prebuilt


def build_wheel() -> pathlib.Path:
    """Build the open_co3 wheel into ``dist_pages/wheels/``."""
    wheels = OUT / "wheels"
    wheels.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(wheels)],
        cwd=ROOT,
        check=True,
    )
    found = sorted(wheels.glob("*.whl"))
    if len(found) != 1:
        _fail(f"expected exactly one wheel, found {[w.name for w in found]}")
    return found[0]


def main() -> int:
    for part in REQUIRED_WEB:
        if not (WEB / part).exists():
            _fail(f"missing web/{part}")
    if OUT.exists():
        shutil.rmtree(OUT)

    wheel = build_wheel()
    asset_hash = compute_asset_hash(WEB, wheel)

    try:
        from open_co3 import __version__
    except ImportError:  # pragma: no cover - fall back to the wheel name
        __version__ = wheel.name.split("-")[1]

    shutil.copytree(WEB, OUT, dirs_exist_ok=True)
    _stamp_assets(OUT, asset_hash)
    prebuilt_demos = prebake_demos(OUT, asset_hash)

    manifest = {
        "schema": "open-codito-pages-v1",
        "version": __version__,
        "wheel": f"wheels/{wheel.name}",
        "asset_hash": asset_hash,
        "prebuilt_demos": prebuilt_demos,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    files = sum(1 for p in OUT.rglob("*") if p.is_file())
    display = OUT.relative_to(ROOT) if OUT.is_relative_to(ROOT) else OUT
    print(f"[PAGES] wheel: wheels/{wheel.name}")
    print(f"[PAGES] manifest: open-codito-pages-v1, version {__version__}")
    print(f"[PAGES] asset_hash: {asset_hash}")
    print(f"[PAGES] web tree copied ({files} files total) -> {display}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
