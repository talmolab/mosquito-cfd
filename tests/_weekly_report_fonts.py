"""Test fonts for the weekly-report tests (OpenSpec ``add-weekly-report-command``, Figure Lint).

Calibri, the report's text font, is installed on the maintainer's Windows machine and absent in
CI. So the tests control it explicitly and behave the same in both places:

- :func:`hide_calibri` drops every ``calibri*`` entry from matplotlib's font list, so Calibri
  never resolves unless a test opts out (marker ``keep_calibri``);
- :func:`apply_stand_in` points ``REPORT_TEXT_FONT`` / ``REPORT_TEXT_FONT_FILE`` at the bundled
  DejaVu Serif, which is not matplotlib's default font, so a figure that never applies the text
  font still fails. A stale shared font cache may not list the bundled ``DejaVuSerif*.ttf``
  files, so they are registered first.

A subprocess that draws a report figure (the fixture's ``lift.py``, the reproducibility
``SCRIPT``) calls :func:`apply_stand_in` itself, since a monkeypatch does not reach it.
"""

from __future__ import annotations

import os
from pathlib import Path

STAND_IN_FONT = "DejaVu Serif"
STAND_IN_FONT_FILE = "dejavuserif"


def _clear_findfont_cache() -> None:
    from matplotlib import font_manager

    font_manager.fontManager._findfont_cached.cache_clear()


def register_bundled(pattern: str) -> None:
    """Register matplotlib's bundled ``fonts/ttf/<pattern>`` files missing from ``ttflist``."""
    import matplotlib
    from matplotlib import font_manager

    manager = font_manager.fontManager
    known = {os.path.normcase(os.path.abspath(f.fname)) for f in manager.ttflist}
    ttf = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    added = False
    for path in sorted(ttf.glob(pattern)):
        if os.path.normcase(os.path.abspath(path)) not in known:
            manager.addfont(str(path))
            added = True
    if added:
        _clear_findfont_cache()


def apply_stand_in(monkeypatch=None) -> None:
    """Use DejaVu Serif as the report text font (registering it if the cache lacks it)."""
    from mosquito_cfd import weekly_report as wr

    register_bundled("DejaVuSerif*.ttf")
    if monkeypatch is None:
        wr.REPORT_TEXT_FONT = STAND_IN_FONT
        wr.REPORT_TEXT_FONT_FILE = STAND_IN_FONT_FILE
    else:
        monkeypatch.setattr(wr, "REPORT_TEXT_FONT", STAND_IN_FONT)
        monkeypatch.setattr(wr, "REPORT_TEXT_FONT_FILE", STAND_IN_FONT_FILE)
    _clear_findfont_cache()


def hide_calibri(monkeypatch) -> None:
    """Drop every Calibri file from matplotlib's font list for the rest of the test."""
    from matplotlib import font_manager

    manager = font_manager.fontManager
    monkeypatch.setattr(
        manager,
        "ttflist",
        [
            f
            for f in manager.ttflist
            if not Path(f.fname).name.lower().startswith("calibri")
        ],
    )
    _clear_findfont_cache()
