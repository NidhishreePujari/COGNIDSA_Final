"""PyInstaller build script for CogniDSA local FastAPI server (Phase 9).

Bundles server.py into a standalone executable with taxonomy, evidence schema,
and template.html assets packaged.
"""

from pathlib import Path
import shutil
import sys
import PyInstaller.__main__


def ensure_monaco_assets(root: Path) -> bool:
    """Copy Monaco's distribution into server_assets before packaging.

    server.py serves http://127.0.0.1:<port>/monaco/vs/... from the
    server_assets directory, which the packaged build must include as data.
    """
    dest = root / "server_assets" / "monaco" / "vs"
    if (dest / "loader.js").exists():
        return True
    source = root / "node_modules" / "monaco-editor" / "min" / "vs"
    if source.exists():
        shutil.copytree(source, dest, dirs_exist_ok=True)
        return (dest / "loader.js").exists()
    print("Warning: monaco-editor not found (npm install monaco-editor). "
          "The packaged build will serve no Monaco assets.", flush=True)
    return False


def build_executable():
    root_dir = Path(__file__).resolve().parent
    src_dir = root_dir / "src"

    sep = ";" if sys.platform == "win32" else ":"

    add_data_args = [
        f"--add-data=taxonomy.md{sep}.",
        f"--add-data=evidence_schema.json{sep}.",
        f"--add-data=src/dsa_visualizer/template.html{sep}src/dsa_visualizer",
    ]

    if ensure_monaco_assets(root_dir):
        add_data_args.append(f"--add-data=server_assets/monaco{sep}server_assets/monaco")

    cmd_args = [
        "server.py",
        "--name=cognidsa-server",
        "--onefile",
        "--clean",
        f"--paths={src_dir}",
        *add_data_args
    ]

    print("Building standalone CogniDSA PyInstaller server executable...")
    PyInstaller.__main__.run(cmd_args)
    print("Build completed successfully. Output at dist/cognidsa-server.exe")

if __name__ == "__main__":
    build_executable()
