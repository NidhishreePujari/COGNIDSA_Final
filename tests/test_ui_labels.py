"""P6 — the UI must not present two different things as "severity".

The concept card badge is the aggregate MSS band; a misconception tag is an
individual misconception with its own strength percentage. The badge is
labelled explicitly so the two cannot be confused.
"""

import sys
from pathlib import Path

INDEX = Path(__file__).resolve().parent.parent / "index.html"


def _source() -> str:
    return INDEX.read_text(encoding="utf-8")


def test_badge_is_labelled_as_the_mss_band():
    source = _source()
    assert "MSS band: ${sev}" in source


def test_badge_is_not_labelled_as_plain_severity():
    source = _source()
    assert "${sev} mss" not in source


def test_badge_explains_the_difference_in_its_tooltip():
    source = _source()
    assert "A misconception's own severity is separate" in source


def test_misconception_tags_still_show_their_own_percentage():
    source = _source()
    # renderMiscTags keeps "<code> <pct>%" as the per-misconception display.
    assert "misc-tag" in source
    assert "Math.round(pct)}%" in source
