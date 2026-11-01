"""Verify /test/start (offline fallback) + /monaco asset mount serve correctly."""
import os
import tempfile

os.environ["COGNIDSA_DB_PATH"] = os.path.join(tempfile.mkdtemp(), "smoke_server.db")

from fastapi.testclient import TestClient
from server import app

client = TestClient(app)

# Monaco static mount
res = client.get("/monaco/vs/loader.js")
print("loader.js:", res.status_code, res.headers.get("content-type"), len(res.content), "bytes")
res2 = client.get("/monaco/vs/base/worker/workerMain.js")
print("workerMain.js:", res2.status_code, len(res2.content), "bytes")

# /test/start with LLM targets empty -> offline template fallback
res3 = client.post("/test/start", json={
    "learner_id": "smoke", "concept": "sorting", "problem": "Sort with bubble sort"
})
print("test/start:", res3.status_code)
data = res3.json()
print("title:", data.get("title"), "| model:", data.get("model_used"), "| offline:", data.get("offline"))
print("cases visible flag:", [(c["name"], c["visible"]) for c in data["cases"]])
assert res3.status_code == 200
assert data["entry_function"], "entry_function must be present"
assert sum(1 for c in data["cases"] if c["visible"]) == 2
print("entry_function:", data["entry_function"])
print("starter_code preview:", data["starter_code"][:120].replace("\n", " | "))
assert sum(1 for c in data["cases"] if c["visible"]) == 2
print("SERVER SMOKE OK")
