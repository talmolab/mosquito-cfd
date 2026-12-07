"""Regenerate ``stix_two_text_charmap.json`` (add-weekly-report-command, Deck Font and Checks).

The deck names the font STIX Two Text, and CI has no copy of it, so the deck tests check slide
glyphs against this committed list of the font's code points. It is the intersection of the
charmaps of the four styles the deck uses, from the stipub/stixfonts release below.

Download the four files into an empty folder (they are data, not code), then run from the
repository root, isolated so nothing in the download folder is imported::

    curl -L -o <dir>/STIXTwoText-Regular.ttf \
      https://raw.githubusercontent.com/stipub/stixfonts/v2.13b171/fonts/static_ttf/STIXTwoText-Regular.ttf
    (and likewise -Bold, -Italic and -BoldItalic)
    uv run python -I tests/fixtures/weekly_report/regenerate_charmap.py <dir>

Each file's sha256 is checked against ``FILES`` before FreeType reads it. CI never runs this.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

RELEASE = "v2.13b171"
SOURCE_URL = "https://github.com/stipub/stixfonts/tree/v2.13b171/fonts/static_ttf"
FILES = {
    "STIXTwoText-Regular.ttf": "0566a1be411c0b2463fad8563b33f1c299442b8882c7fce9ef95e079f43233da",
    "STIXTwoText-Bold.ttf": "89adbb9907c40465e061f084598dbebd5a802e30c6e2d38612205b9c87281cae",
    "STIXTwoText-Italic.ttf": "5a0ed1c0c1d3d4f83f2d00bcd4a0a991a7b0755beacee0a57b26762327a84c22",
    "STIXTwoText-BoldItalic.ttf": "f11eced04bcd8919ad92ccc0251878be9a46fa45fa76c514e3abfbf605a3160f",
}
OUT = Path(__file__).resolve().with_name("stix_two_text_charmap.json")


def main(folder: Path, *, record: bool = False) -> None:
    """Check the downloaded files, intersect their charmaps and write the fixture.

    Args:
        folder: The folder holding the four downloaded files.
        record: Accept the files' current sha256 (only when pinning a new release).
    """
    from matplotlib import ft2font

    files = []
    charmaps = []
    for name, expected in FILES.items():
        data = (folder / name).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if not record and digest != expected:
            raise SystemExit(f"{name}: sha256 {digest} does not match {expected}")
        files.append({"name": name, "sha256": digest})
        charmaps.append(set(ft2font.FT2Font(str(folder / name)).get_charmap()))
    codepoints = sorted(set.intersection(*charmaps))
    payload = {
        "release": RELEASE,
        "source_url": SOURCE_URL,
        "files": files,
        "freetype": ft2font.__freetype_version__,
        "codepoints": codepoints,
    }
    OUT.write_text(
        json.dumps(payload, sort_keys=True, indent=1) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"wrote {OUT} ({len(codepoints)} code points)")


if __name__ == "__main__":
    main(Path(sys.argv[1]), record="--record" in sys.argv[2:])
