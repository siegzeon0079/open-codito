"""Build the GitHub Pages artifact for the open-codito web viewer.

Produces ``dist_pages/``:

* ``wheels/open_co3-<version>-py3-none-any.whl`` - the inspection
  engine, installed client-side by ``web/js/pyodide_bridge.js`` via
  micropip;
* ``manifest.json`` - ``{"schema", "version", "wheel"}`` pointing at
  the wheel so the viewer never hard-codes a file name;
* the full ``web/`` tree copied on top (``index.html``, ``js/``,
  ``styles/``, ``demos/``).

Requires the ``build`` package and ``setuptools>=68`` in the invoking
environment (the Pages workflow installs both); ``--no-isolation``
keeps the wheel build offline and reproducible.
"""

from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
OUT = ROOT / "dist_pages"
REQUIRED_WEB = ("index.html", "js", "styles", "demos")


def _fail(message: str) -> None:
    raise SystemExit(f"[FAIL] build_pages: {message}")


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

    try:
        from open_co3 import __version__
    except ImportError:  # pragma: no cover - fall back to the wheel name
        __version__ = wheel.name.split("-")[1]

    manifest = {
        "schema": "open-codito-pages-v1",
        "version": __version__,
        "wheel": f"wheels/{wheel.name}",
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    shutil.copytree(WEB, OUT, dirs_exist_ok=True)

    files = sum(1 for p in OUT.rglob("*") if p.is_file())
    print(f"[PAGES] wheel: wheels/{wheel.name}")
    print(f"[PAGES] manifest: open-codito-pages-v1, version {__version__}")
    print(f"[PAGES] web tree copied ({files} files total) -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
