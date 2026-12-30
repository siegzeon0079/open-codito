"""open-co3: clean-room, pure-stdlib offline inspector for CODESYS files.

Supports CODESYS V3 PLCopen XML, V3 unencrypted ZIP containers
(``.project`` / ``.compiled-library`` / ``.package``), V2.3 binary ``.pro`` /
``.lib`` / ``.exp`` files, symbol configuration XML, UTF-16 ``.opt`` option
files and archive fallbacks — with zero runtime dependencies on Python 3.11+.
"""

from __future__ import annotations

__version__ = "0.3.2"

__all__ = ["__version__"]
