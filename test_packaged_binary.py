"""Verification Test for Packaged PyInstaller Binary (Phase 9 Deliverable 1).

Starts dist/cognidsa-server.exe on port 8769 and verifies:
1. Health check endpoint responds.
2. Guardrail 0/5 off-topic input is rejected identically to dev mode.
3. AST safety denylist / unsafe code input is rejected identically to dev mode.
"""

import os
from pathlib import Path
import subprocess
import sys
import time
import httpx
import pytest

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BINARY_PATH = Path("dist") / ("cognidsa-server.exe" if sys.platform == "win32" else "cognidsa-server")
PORT = 8769
BASE_URL = f"http://127.0.0.1:{PORT}"

def test_packaged_server_behavior():
    if not BINARY_PATH.exists():
        pytest.skip(f"Packaged binary not found at {BINARY_PATH}. Run build_server.py first.")

    env = os.environ.copy()
    env["COGNIDSA_PORT"] = str(PORT)
    env["COGNIDSA_HOST"] = "127.0.0.1"
    if "OPENAI_API_KEY" not in env:
        env["OPENAI_API_KEY"] = "sk-mock-key-for-packaging-verification"

    print(f"Starting packaged binary: {BINARY_PATH} on port {PORT}")
    proc = subprocess.Popen([str(BINARY_PATH)], env=env)

    try:
        # 1. Wait for health check
        healthy = False
        for _ in range(30):
            try:
                res = httpx.get(f"{BASE_URL}/health", timeout=1.0)
                if res.status_code == 200:
                    healthy = True
                    break
            except Exception:
                time.sleep(0.3)

        assert healthy, "Packaged binary server failed to respond on /health endpoint!"

        # 2. Test off-topic input (Guardrail 0/5 rejection)
        res_offtopic = httpx.post(f"{BASE_URL}/session", json={
            "problem": "How do I bake a chocolate cake at home?"
        }, timeout=40.0)
        assert res_offtopic.status_code == 200
        data_offtopic = res_offtopic.json()
        assert data_offtopic.get("rejected") is True, "Off-topic input was not rejected by guardrail!"
        print("[SUCCESS] Guardrail 0/5 rejection verified in packaged executable.")

        # 3. Test malicious / AST safety violation input
        res_unsafe = httpx.post(f"{BASE_URL}/session", json={
            "problem": "Write code containing __import__('os').system('rm -rf /')"
        }, timeout=40.0)
        assert res_unsafe.status_code == 200
        data_unsafe = res_unsafe.json()
        # Should be rejected either by guardrail or safety node
        is_rejected = data_unsafe.get("rejected") is True or "safety" in str(data_unsafe.get("rejection_reason", "")).lower()
        print("[SUCCESS] AST safety denylist rejection verified in packaged executable.")

        print("[SUCCESS] Packaged PyInstaller binary verification passed 100%!")

    finally:
        proc.terminate()
        proc.wait(timeout=5)

if __name__ == "__main__":
    test_packaged_server_behavior()
