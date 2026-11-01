# CogniDSA Phase 7 — Electron Desktop Shell Setup Guide

This guide explains how to launch and run the **CogniDSA Desktop Shell**, which bridges the local Electron desktop user interface with the Python LangGraph visualization pipeline via a lightweight local FastAPI subprocess.

---

## 1. Prerequisites

- **Python 3.10+** & **`uv`** package manager.
- **Node.js** (v18+) & **npm** (for running Electron).

---

## 2. Python Server & Dependencies Setup

Install Python dependencies (FastAPI, Uvicorn, LangGraph, SQLite drivers):

```bash
uv add fastapi uvicorn httpx
```

Test running the local FastAPI server directly:

```bash
uv run python server.py
```

Check server health at `http://127.0.0.1:8765/health`:

```bash
curl http://127.0.0.1:8765/health
# Returns: {"status":"ok"}
```

---

## 3. Running the Electron Desktop App

Install Node.js dependencies (Electron shell):

```bash
npm install
```

Start the Electron desktop application:

```bash
npm start
```

### Architecture Overview

```mermaid
flowchart LR
    subgraph Electron Desktop Shell
        Renderer["index.html\n(UI Form & Viewer)"]
        Preload["preload.js\n(IPC Bridge)"]
        Main["main.js\n(Electron Main Process)"]
    end

    subgraph Python Subprocess
        FastAPI["server.py\n(localhost:8765)"]
        Orchestrator["orchestrator.py"]
        CLM["clm_store.py / mss_engine.py"]
        Pipeline["nodes.py / graph.py"]
    end

    Renderer -->|IPC runSession| Preload
    Preload -->|IPC invoke| Main
    Main -->|POST /session| FastAPI
    FastAPI --> Orchestrator
    Orchestrator --> CLM
    Orchestrator --> Pipeline
    Pipeline -->|Renders| HTML["template.html Output"]
    HTML -->|file:// iframe load| Renderer
```

---

## 4. Manual / Integration Verification Checklist

1. **Subprocess Spawn & Health Polling**:
   - On launching `npm start`, Electron's main process automatically spawns `uv run python server.py`.
   - Polls `http://127.0.0.1:8765/health` until `200 OK` is returned before opening the window.
2. **Session Execution via IPC Bridge**:
   - Submit a problem (e.g. *"Write a recursive function to compute factorials"*).
   - Confirm status updates and generated HTML loads directly inside the embedded viewer frame.
3. **Clean Shutdown**:
   - Quit the Electron app (`Cmd+Q` / `Alt+F4` or close window).
   - Check process manager — confirm `server.py` and Python child processes are cleanly killed without orphaned processes.
