"""The version number: shown on the bottom line of the title screen, so bug reports can say which version they are
about; also written into the error log.

Change VERSION by hand for a new version. The build date is written by the packaging into a small module used only by
the packaged build, rogue_build_info (not in the repository); running from source it does not exist, and only the
version number and "dev" are shown.
"""

from __future__ import annotations

VERSION = "0.2.1"

try:
    from rogue_build_info import BUILD_DATE  # type: ignore  # only exists in the packaged build
except ImportError:
    BUILD_DATE = ""


def version_text() -> str:
    """The version shown on the title screen, e.g. "v0.1.0 (2026-11-17)"; from source "v0.1.0 (dev)"."""
    return "v%s (%s)" % (VERSION, BUILD_DATE or "dev")
