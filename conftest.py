"""Shared pytest fixtures for the CogniDSA test suite.

Available fixtures
------------------
isolated_db      : str   — path to a fresh, initialised SQLite DB in tmp_path
test_output_dir  : Path  — temporary output directory for HTML artefacts
set_no_browser   : None  — sets COGNIDSA_NO_BROWSER=1 for every test

The COGNIDSA_NO_BROWSER flag is applied *session-wide* via autouse so that
no test accidentally calls webbrowser.open() and raises Errno 22 on Windows.
"""

import os
import pytest
from pathlib import Path

# ── session-wide: suppress webbrowser.open() in every test ──────────────────
@pytest.fixture(autouse=True, scope="session")
def _suppress_browser(tmp_path_factory):
    os.environ.setdefault("COGNIDSA_NO_BROWSER", "1")


# ── per-test isolated database ───────────────────────────────────────────────
@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    """Return the path to a fresh, schema-initialised SQLite database.

    Also sets COGNIDSA_DB_PATH so server.py and clm_store helpers pick it up
    without needing an explicit ``db_path`` argument.
    """
    from clm_store import init_db

    db_file = str(tmp_path / "cognidsa_test.db")
    init_db(db_file)
    monkeypatch.setenv("COGNIDSA_DB_PATH", db_file)
    return db_file


# ── temporary output directory ───────────────────────────────────────────────
@pytest.fixture
def test_output_dir(tmp_path, monkeypatch):
    """Return a temporary ``output/`` directory and patch nodes.OUTPUT_DIR."""
    out = tmp_path / "output"
    out.mkdir()
    # Patch the module-level constant so render_node writes here
    import dsa_visualizer.nodes as nodes_mod
    monkeypatch.setattr(nodes_mod, "OUTPUT_DIR", out)
    return out
