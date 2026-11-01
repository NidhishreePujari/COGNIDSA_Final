"""CogniDSA Phase 8 — FastAPI Local Python Server.

Exposes orchestrator.run_session(), learner profile management, and evidence logging
over a local HTTP server for the Electron desktop shell bridge.
Binds to localhost only on a configurable port and default DB path.
"""

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn

# Ensure src is on sys.path
SRC_PATH = Path(__file__).resolve().parent / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from clm_store import (
    DEFAULT_DB_PATH,
    get_learner_concept,
    list_all_learners,
    list_concepts_for_learner,
    upsert_learner_concept
)
import uuid
from evidence_logger import (
    log_chat_confusion,
    log_test_result,
    log_viz_hesitation,
    resolve_chat_confusions,
    update_clm_from_evidence
)
from misconception_math import clamp_delta, strongest
from orchestrator import run_session
from test_engine import (
    MAX_SCORED_SUBMISSIONS,
    check_submission_safety,
    evaluate_submission,
    fallback_suite,
    load_suite,
    register_submission,
    save_suite,
    scrub_results_for_client,
)
from dsa_visualizer.config import settings
from dsa_visualizer.llm import LLMUnavailableError
from dsa_visualizer.tutor import (
    analyze_test_submission,
    generate_test_suite,
    generate_tutor_answer,
    classify_question_misconception,
    classify_misconception_structured
)

app = FastAPI(title="CogniDSA Local Server", version="2.0.0")

# ---------------------------------------------------------------------------
# Monaco static assets (the test-phase code editor loads its AMD loader and
# workers over this local http mount; file:// would break its XHR loader).
# In development the assets are copied from node_modules/monaco-editor/min.
# Packaging adds server_assets/monaco as --add-data so the same directory is
# present next to the frozen binary.
# ---------------------------------------------------------------------------

MONACO_ROOT = Path(__file__).resolve().parent / "server_assets" / "monaco"


def ensure_monaco_assets() -> bool:
    """Copy Monaco's bundled distribution into server_assets once."""
    vs_dir = MONACO_ROOT / "vs"
    if (vs_dir / "loader.js").exists():
        return True
    source = Path(__file__).resolve().parent / "node_modules" / "monaco-editor" / "min" / "vs"
    if source.exists():
        shutil.copytree(source, vs_dir, dirs_exist_ok=True)
        return (vs_dir / "loader.js").exists()
    return False


if ensure_monaco_assets():
    app.mount("/monaco", StaticFiles(directory=str(MONACO_ROOT)), name="monaco")
else:
    print("[Server /monaco] Monaco assets not found; install monaco-editor via npm.", flush=True)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_active_db_path(override_path: Optional[str] = None) -> str:
    """Get the active SQLite DB path, preferring per-request override or COGNIDSA_DB_PATH env var."""
    if override_path:
        return override_path
    return os.environ.get("COGNIDSA_DB_PATH", DEFAULT_DB_PATH)


class SessionRequest(BaseModel):
    learner_id: Optional[str] = None
    concept: Optional[str] = None
    problem: str
    db_path: Optional[str] = None


class LearnerCreateRequest(BaseModel):
    learner_id: str


class ChatEvidenceRequest(BaseModel):
    learner_id: str
    concept: str
    message_id: Optional[str] = "msg_001"
    user_prompt: str
    confusion_category: Optional[str] = "conceptual_gap"
    misconception_id: Optional[str] = None
    sentiment_score: Optional[float] = -0.5
    is_resolved: Optional[bool] = False
    step_index: Optional[int] = None
    resolve_event_id: Optional[int] = None
    misconception_delta: Optional[int] = None
    db_path: Optional[str] = None


class HesitationEvidenceRequest(BaseModel):
    learner_id: str
    concept: str
    event_type: str
    step_index: int
    dwell_time_ms: int
    misconception_id: Optional[str] = None
    interaction_sequence: Optional[list[str]] = None
    db_path: Optional[str] = None


@app.get("/health")
def health_check() -> dict[str, Any]:
    """Health check endpoint polled by Electron shell during startup."""
    try:
        from dsa_visualizer.graph import build_graph
        graph_ready = True
    except Exception as e:
        graph_ready = False
    return {
        "status": "ok",
        "db_path": get_active_db_path(),
        "graph_ready": graph_ready,
        "pid": os.getpid()
    }


def _template_session_result(request: "SessionRequest", db_path: str) -> dict[str, Any]:
    """Deterministic visualization session (COGNIDSA_SESSION_TEMPLATE=1).

    Mirrors the LangGraph pipeline end-to-end except for the LLM codegen node:
    the reference solution of the concept's fallback template is traced for
    real, explained, rendered to HTML and saved under output/ exactly like a
    live session. Learner adaptation context is still looked up when a
    learner/concept pair is supplied, so CLM-driven UI behaviour is exercised.
    """
    import uuid as _uuid
    from datetime import datetime as _dt

    from dsa_visualizer.classifier import classify_step_transitions
    from dsa_visualizer.explainer import explain_steps
    from dsa_visualizer.nodes import OUTPUT_DIR, OUTPUT_PREFIX, build_visualization
    from dsa_visualizer.tracer import trace_code
    from mss_engine import get_adaptation_context

    suite = fallback_suite(request.concept)
    code = suite["reference_code"]
    problem_text = request.problem.strip() or suite["problem"]

    # Mirror the pipeline's codegen style: a runnable demo invocation so the
    # trace captures real computation instead of just a function definition.
    entry = suite["entry_function"] or "solve"
    demo_args = (suite["cases"][0]["input"] if suite["cases"] else []) or []
    call_args = ", ".join(json.dumps(a) for a in demo_args)
    code = (
        code.rstrip()
        + f"\n\nprint(\"Input:\", {call_args})\n"
        + f"result = {entry}({call_args})\n"
        + "print(\"Result:\", result)\n"
    )

    trace = trace_code(code)
    trace = classify_step_transitions(trace)
    # use_llm=False: the seam must be fully deterministic and offline — the
    # templated explainer fallbacks stand in for the LLM narration.
    trace = explain_steps(trace, code, problem_text, use_llm=False)

    html = build_visualization({"code": code, "problem": problem_text, "trace": trace})

    adaptation_context: Any = None
    if request.learner_id and request.concept:
        adaptation_context = get_adaptation_context(
            request.learner_id, request.concept, db_path=db_path
        )
        adaptation_context["learner_id"] = request.learner_id
        adaptation_context["concept"] = request.concept

    if adaptation_context and isinstance(adaptation_context, dict):
        from dsa_visualizer.nodes import _js_embed
        html = html.replace("__ADAPTATION_CONTEXT_JSON__", _js_embed(adaptation_context))
    else:
        html = html.replace("__ADAPTATION_CONTEXT_JSON__", "null")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = _dt.now().strftime("%Y%m%d-%H%M%S")
    output_path = OUTPUT_DIR / f"{OUTPUT_PREFIX}{stamp}-{_uuid.uuid4().hex[:8]}.html"
    output_path.write_text(html, encoding="utf-8")
    print(f"[Server /session] Template seam rendered: {output_path.name}", flush=True)

    return {
        "problem": problem_text,
        "rejected": False,
        "rejection_reason": "",
        "output_path": str(output_path),
        "code": code,
        "adaptation_context": adaptation_context or {},
    }


@app.post("/session")
def create_session(request: SessionRequest) -> dict[str, Any]:
    """Execute a DSA visualization session via orchestrator.run_session()."""
    if not request.problem or not request.problem.strip():
        raise HTTPException(status_code=400, detail="Problem statement cannot be empty.")

    db_path = get_active_db_path(request.db_path)

    if os.environ.get("COGNIDSA_SESSION_TEMPLATE") != "1" and not (
        settings.is_openrouter_configured or settings.is_groq_configured
    ):
        # Honest "LLM is off" state: refuse to render a visualization at all.
        raise HTTPException(
            status_code=503,
            detail="LLM is off: no API key is configured. Set OPENROUTER_API_KEY "
                   "or GROQ_API_KEY in the project .env file and restart the app, "
                   "then generate a visualization."
        )

    try:
        if os.environ.get("COGNIDSA_SESSION_TEMPLATE") == "1":
            # Deterministic seam for e2e/UI tests: skip only the LLM codegen
            # node; safety gate, tracer, explainer and renderer all run for
            # real on the hand-verified reference solution for the concept.
            result = _template_session_result(request, db_path)
        else:
            result = run_session(
                learner_id=request.learner_id,
                concept=request.concept,
                problem=request.problem,
                db_path=db_path
            )
        return {
            "problem": str(result.get("problem", "")),
            "rejected": bool(result.get("rejected", False)),
            "rejection_reason": str(result.get("rejection_reason", "")),
            "output_path": str(result.get("output_path", "")),
            "code": str(result.get("code", "")),
            "adaptation_context": result.get("adaptation_context", {})
        }
    except LLMUnavailableError as exc:
        # Surface the honest failure to the Electron UI instead of a mock viz.
        print(f"[Server /session] LLM is off — session aborted: {exc}", flush=True)
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Session execution error: {str(exc)}")


@app.get("/learners")
def get_all_learners(db_path: Optional[str] = None) -> dict[str, Any]:
    """List all distinct learner IDs present in the database."""
    target_db = get_active_db_path(db_path)
    learners = list_all_learners(target_db)
    return {"learners": learners}


@app.post("/learners")
def create_learner(request: LearnerCreateRequest, db_path: Optional[str] = None) -> dict[str, Any]:
    """Create / register a new learner ID in the database."""
    learner_id = request.learner_id.strip()
    if not learner_id:
        raise HTTPException(status_code=400, detail="Learner ID cannot be empty.")

    target_db = get_active_db_path(db_path)
    existing_learners = list_all_learners(target_db)
    
    # Deduplicate: if learner already exists, do not overwrite or reset their records
    if learner_id in existing_learners:
        print(f"[Server /learners] Learner '{learner_id}' already exists. Preserving existing records.", flush=True)
        return {"status": "exists", "learner_id": learner_id, "message": f"Learner '{learner_id}' already exists."}

    # Initialize learner default recursion concept entry if learner is brand new
    try:
        upsert_learner_concept(
            learner_id=learner_id,
            concept="recursion",
            mastery=0.50,
            misconceptions=[],
            severity="low",
            confidence=0.50,
            db_path=target_db
        )
        return {"status": "created", "learner_id": learner_id}
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Failed to create learner profile: {str(exc)}")


@app.get("/learners/{learner_id}/concepts")
def get_learner_concepts(learner_id: str, db_path: Optional[str] = None) -> dict[str, Any]:
    """Get all stored concept mastery records for a specific learner."""
    target_db = get_active_db_path(db_path)
    concepts = list_concepts_for_learner(learner_id, target_db)
    return {"learner_id": learner_id, "concepts": concepts}


@app.post("/evidence/chat")
def log_chat_evidence(request: ChatEvidenceRequest) -> dict[str, Any]:
    """Log state-wise chat confusion evidence and immediately update CLM."""
    target_db = get_active_db_path(request.db_path)
    print(f"[Server /evidence/chat] Logging chat evidence for learner='{request.learner_id}', concept='{request.concept}', step={request.step_index}, misconception='{request.misconception_id}'", flush=True)
    try:
        applied_delta = 0
        if request.is_resolved:
            applied_delta = clamp_delta(
                -35 if request.misconception_delta is None else request.misconception_delta,
                direction=-1,
            )
            resolve_chat_confusions(
                learner_id=request.learner_id,
                concept=request.concept,
                event_id=request.resolve_event_id,
                delta=applied_delta,
                misconception_id=request.misconception_id,
                db_path=target_db
            )
        elif request.misconception_id:
            applied_delta = clamp_delta(request.misconception_delta)
        row_id = log_chat_confusion(
            learner_id=request.learner_id,
            concept=request.concept,
            message_id=request.message_id or f"msg_{request.step_index}_{uuid.uuid4().hex[:6]}",
            user_prompt=request.user_prompt,
            confusion_category=request.confusion_category or "conceptual_gap",
            misconception_id=request.misconception_id,
            sentiment_score=request.sentiment_score or -0.5,
            is_resolved=request.is_resolved or False,
            step_index=request.step_index,
            misconception_delta=request.misconception_delta,
            db_path=target_db
        )
        clm_state = update_clm_from_evidence(request.learner_id, request.concept, db_path=target_db)
        print(f"[Server /evidence/chat] Successfully logged event #{row_id} and updated CLM: {clm_state}", flush=True)
        return {
            "status": "logged",
            "event_id": row_id,
            "misconception_delta": applied_delta,
            "clm_state": clm_state,
        }
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Failed to log chat evidence: {str(exc)}")


@app.post("/evidence/hesitation")
def log_hesitation_evidence(request: HesitationEvidenceRequest) -> dict[str, Any]:
    """Log visualization hesitation evidence and immediately update CLM."""
    target_db = get_active_db_path(request.db_path)
    print(f"[Server /evidence/hesitation] Logging hesitation for learner='{request.learner_id}', concept='{request.concept}', event='{request.event_type}', dwell={request.dwell_time_ms}ms", flush=True)
    try:
        row_id = log_viz_hesitation(
            learner_id=request.learner_id,
            concept=request.concept,
            event_type=request.event_type,
            step_index=request.step_index,
            dwell_time_ms=request.dwell_time_ms,
            misconception_id=request.misconception_id,
            interaction_sequence=request.interaction_sequence,
            db_path=target_db
        )
        clm_state = update_clm_from_evidence(request.learner_id, request.concept, db_path=target_db)
        print(f"[Server /evidence/hesitation] Successfully logged event #{row_id} and updated CLM: {clm_state}", flush=True)
        return {"status": "logged", "event_id": row_id, "clm_state": clm_state}
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Failed to log hesitation evidence: {str(exc)}")


class TutorAskRequest(BaseModel):
    problem: str
    user_prompt: str
    step_index: int
    code_line: Optional[str] = None
    variables: Optional[dict[str, Any]] = None
    explanation: Optional[str] = None
    full_code: Optional[str] = None
    animation_type: Optional[str] = None
    surrounding_steps: Optional[dict[str, Any]] = None
    learner_id: Optional[str] = None
    concept: Optional[str] = None
    is_resolved: Optional[bool] = False
    resolve_event_id: Optional[int] = None
    db_path: Optional[str] = None


@app.post("/chat/ask")
def ask_tutor_endpoint(request: TutorAskRequest) -> dict[str, Any]:
    """Generate reasoned AI tutor response, classify misconception, log evidence, and update CLM."""
    if not request.user_prompt or not request.user_prompt.strip():
        raise HTTPException(status_code=400, detail="User prompt cannot be empty.")

    target_db = get_active_db_path(request.db_path)
    print(f"[Server /chat/ask] Received tutor query from learner='{request.learner_id}', concept='{request.concept}', step={request.step_index}: '{request.user_prompt}'", flush=True)

    try:
        # 1. Generate pedagogical tutor answer
        reply = generate_tutor_answer(
            problem=request.problem,
            user_prompt=request.user_prompt,
            step_index=request.step_index,
            code_line=request.code_line,
            variables=request.variables,
            explanation=request.explanation,
            full_code=request.full_code,
            animation_type=request.animation_type,
            surrounding_steps=request.surrounding_steps,
        )

        # 2. Classify question using dedicated structured diagnostic node (Option A)
        diagnostic = classify_misconception_structured(
            problem=request.problem,
            user_prompt=request.user_prompt,
            code_line=request.code_line,
            concept=request.concept,
            variables=request.variables,
            full_code=request.full_code,
        )
        misconception_id = diagnostic.get("misconception_id")
        severity = diagnostic.get("severity", "none")
        severity_weight = diagnostic.get("severity_weight", 0.0)
        misconception_delta = diagnostic.get("misconception_delta")
        rationale = diagnostic.get("rationale")
        print(f"[Server /chat/ask] Structured diagnostic result: misconception='{misconception_id or 'NONE'}', severity='{severity}' ({severity_weight}), delta={misconception_delta}, rationale='{rationale}'", flush=True)

        # 3. Wire into evidence capture & immediate CLM update (Deliverable 2)
        clm_state = None
        applied_delta = 0
        if request.learner_id and request.concept:
            if request.is_resolved:
                # Resolution always weakens the active misconception. The LLM's
                # magnitude is honoured, but the sign is forced negative.
                resolution_delta = clamp_delta(
                    -abs(int(misconception_delta or 35)),
                    direction=-1,
                )
                resolve_chat_confusions(
                    learner_id=request.learner_id,
                    concept=request.concept,
                    event_id=request.resolve_event_id,
                    delta=resolution_delta,
                    misconception_id=misconception_id,
                    db_path=target_db
                )
                applied_delta = resolution_delta
            elif misconception_id:
                applied_delta = clamp_delta(
                    misconception_delta,
                    severity=severity,
                    severity_weight=severity_weight,
                )
            else:
                applied_delta = 0
            msg_id = f"msg_{request.step_index}_{uuid.uuid4().hex[:6]}"
            row_id = log_chat_confusion(
                learner_id=request.learner_id,
                concept=request.concept,
                message_id=msg_id,
                user_prompt=request.user_prompt,
                confusion_category="conceptual_gap",
                misconception_id=misconception_id,
                severity=severity,
                severity_weight=severity_weight,
                sentiment_score=-0.5,
                is_resolved=request.is_resolved or False,
                step_index=request.step_index,
                misconception_delta=0 if request.is_resolved else misconception_delta,
                db_path=target_db,
            )
            print(f"[Server /chat/ask] Logged evidence event #{row_id} for learner='{request.learner_id}'", flush=True)

            clm_state = update_clm_from_evidence(
                learner_id=request.learner_id,
                concept=request.concept,
                db_path=target_db
            )
            print(f"[Server /chat/ask] CLM immediately updated for learner='{request.learner_id}', concept='{request.concept}': {clm_state}", flush=True)

        return {
            "reply": reply,
            "misconception_id": misconception_id,
            "severity": severity,
            "severity_weight": severity_weight,
            "misconception_delta": applied_delta,
            "rationale": rationale,
            "clm_state": clm_state
        }
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Tutor LLM error: {str(exc)}")


class TestStartRequest(BaseModel):
    learner_id: Optional[str] = None
    concept: Optional[str] = None
    problem: str
    db_path: Optional[str] = None


class TestEvaluateRequest(BaseModel):
    learner_id: str
    concept: str
    suite_id: str
    code: str
    db_path: Optional[str] = None


def _suite_public_payload(row: dict[str, Any]) -> dict[str, Any]:
    """Build the client-facing suite payload (hidden cases are never exposed)."""
    suite = row["suite"]
    cases = []
    for index, case in enumerate(suite.get("cases", [])):
        if case.get("hidden"):
            cases.append({"index": index, "name": case.get("name"), "visible": False, "passed": None})
        else:
            cases.append({
                "index": index,
                "name": case.get("name"),
                "visible": True,
                "input": case.get("input", []),
                "expected": case.get("expected"),
                "explanation": case.get("explanation") or "",
            })
    return {
        "suite_id": row["suite_id"],
        "title": suite.get("title") or "Coding test",
        "problem": suite.get("problem") or row["source_problem"],
        "entry_function": suite.get("entry_function") or "",
        "starter_code": suite.get("starter_code") or "",
        "cases": cases,
        "public_count": suite.get("public_count", 2),
        "total_count": suite.get("total_count", 5),
        "model_used": suite.get("model_used", ""),
        "offline": bool(suite.get("offline", False)),
        "attempts_used": int(row.get("submissions", 0)),
        "max_attempts": MAX_SCORED_SUBMISSIONS,
    }


@app.post("/test/start")
def start_test(request: TestStartRequest) -> dict[str, Any]:
    """Generate (or regenerate) a sibling-problem coding test for the learner."""
    if not request.problem or not request.problem.strip():
        raise HTTPException(status_code=400, detail="Problem statement cannot be empty.")
    if not request.learner_id or not request.learner_id.strip():
        raise HTTPException(status_code=400, detail="A learner must be selected before the test.")
    if not request.concept or not request.concept.strip():
        raise HTTPException(status_code=400, detail="A concept must be selected before the test.")

    target_db = get_active_db_path(request.db_path)
    print(f"[Server /test/start] Generating test for learner='{request.learner_id}', concept='{request.concept}'", flush=True)
    try:
        if os.environ.get("COGNIDSA_TEST_TEMPLATE") == "1":
            # Deterministic seam for e2e/UI tests: serve the hand-verified
            # concept template instead of calling the LLM.
            suite = fallback_suite(request.concept)
        else:
            suite = generate_test_suite(request.concept, request.problem)
        suite_id = save_suite(
            suite=suite,
            learner_id=request.learner_id,
            concept=request.concept,
            source_problem=request.problem,
            db_path=target_db,
        )
        row = load_suite(suite_id, target_db)
        payload = _suite_public_payload(row)
        payload["status"] = "ready"
        return payload
    except HTTPException:
        raise
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Failed to generate test: {str(exc)}")


@app.post("/test/evaluate")
def evaluate_test_submission(request: TestEvaluateRequest) -> dict[str, Any]:
    """Run the learner's code against the suite, classify the outcome and update the CLM.

    Rules fixed with the product design:
    * max 3 scored submissions per suite — further runs return feedback only;
    * pass → capped decrease (≤35), fail → capped increase (≤35), forced through
      ``misconception_math.clamp_delta`` so scores never leave 1..100 and a
      misconception reaching ≤0 is removed;
    * hidden cases follow the LeetCode reveal pattern: the first failing hidden
      case is shown in full, all hidden cases become click-to-reveal on a full
      pass, and every other hidden case stays sealed.
    """
    if request.code is None or not request.code.strip():
        raise HTTPException(status_code=400, detail="Submitted code cannot be empty.")

    target_db = get_active_db_path(request.db_path)
    row = load_suite(request.suite_id, target_db)
    if not row:
        raise HTTPException(status_code=404, detail="Test suite not found (expired or unknown suite_id).")

    suite = row["suite"]
    attempts_used = int(row.get("submissions", 0))
    scored = attempts_used < MAX_SCORED_SUBMISSIONS

    print(f"[Server /test/evaluate] Learner='{request.learner_id}', concept='{request.concept}', suite='{request.suite_id}', scored={scored}", flush=True)

    try:
        safety_violations = check_submission_safety(request.code)
        if safety_violations:
            # Safety/parse problems are feedback-only: they do not consume a
            # scored submission because nothing diagnosable was executed.
            return {
                "status": "rejected",
                "safety_violations": safety_violations,
                "results": [],
                "all_passed": False,
                "attempts_used": attempts_used,
                "max_attempts": MAX_SCORED_SUBMISSIONS,
                "score_updated": False,
                "clm_state": get_learner_concept(request.learner_id, request.concept, db_path=target_db),
            }

        raw_results = evaluate_submission(request.code, suite)
        client_results = scrub_results_for_client(raw_results, suite)
        all_passed = all(result["passed"] for result in raw_results)
        failed_count = sum(1 for result in raw_results if not result["passed"])

        diagnosis = analyze_test_submission(
            problem=suite.get("problem") or row["source_problem"],
            concept=request.concept,
            code=request.code,
            summary={
                "all_passed": all_passed,
                "failed_results": [r for r in client_results if not r["passed"]],
                "passed_count": len(raw_results) - failed_count,
                "failed_count": failed_count,
                "error_summary": "; ".join(
                    str(r.get("error", "")) for r in client_results if r.get("error")
                )[:600],
            },
        )

        misconception_id = diagnosis.get("misconception_id")
        severity = diagnosis.get("severity") or ("low" if all_passed else "medium")
        severity_weight = diagnosis.get("severity_weight")

        applied_delta = 0
        clm_state = None
        if scored:
            new_attempts = attempts_used + 1
            if new_attempts <= MAX_SCORED_SUBMISSIONS:
                register_submission(request.suite_id, target_db)
            attempts_used = new_attempts

            direction = -1 if all_passed else 1
            if not misconception_id:
                # Offline fallback without a regex match: nudge the strongest
                # active misconception; when nothing is tracked there is
                # nothing to move (feedback-only row).
                strongest_id, _ = strongest(
                    (get_learner_concept(request.learner_id, request.concept, db_path=target_db) or {}).get("misconception_scores") or {}
                )
                misconception_id = strongest_id

            if misconception_id:
                applied_delta = clamp_delta(
                    None,
                    severity=severity,
                    severity_weight=severity_weight,
                    direction=direction,
                )
                log_test_result(
                    learner_id=request.learner_id,
                    concept=request.concept,
                    suite_id=request.suite_id,
                    submission_number=attempts_used,
                    all_passed=all_passed,
                    failed_count=failed_count,
                    misconception_id=misconception_id,
                    severity=severity if severity not in (None, "none", "") else "medium",
                    severity_weight=severity_weight,
                    misconception_delta=applied_delta,
                    rationale=diagnosis.get("rationale", ""),
                    score_applied=False,
                    problem_title=suite.get("title"),
                    db_path=target_db,
                )
                clm_state = update_clm_from_evidence(
                    request.learner_id, request.concept, db_path=target_db
                )
            else:
                log_test_result(
                    learner_id=request.learner_id,
                    concept=request.concept,
                    suite_id=request.suite_id,
                    submission_number=attempts_used,
                    all_passed=all_passed,
                    failed_count=failed_count,
                    misconception_id=None,
                    severity="none",
                    rationale=diagnosis.get("rationale", ""),
                    score_applied=True,  # nothing to apply: keep it out of the pending queue
                    problem_title=suite.get("title"),
                    db_path=target_db,
                )
        else:
            # Feedback-only: logged but flagged as already applied so the
            # unapplied-delta queue can never double count it.
            log_test_result(
                learner_id=request.learner_id,
                concept=request.concept,
                suite_id=request.suite_id,
                submission_number=attempts_used,
                all_passed=all_passed,
                failed_count=failed_count,
                misconception_id=misconception_id,
                severity=severity,
                misconception_delta=None,
                rationale=diagnosis.get("rationale", ""),
                score_applied=True,
                problem_title=suite.get("title"),
                db_path=target_db,
            )

        return {
            "status": "scored" if scored else "attempt_limit",
            "all_passed": all_passed,
            "results": client_results,
            "attempts_used": attempts_used,
            "max_attempts": MAX_SCORED_SUBMISSIONS,
            "score_updated": bool(applied_delta),
            "misconception_id": misconception_id,
            "severity": severity,
            "misconception_delta": applied_delta,
            "rationale": diagnosis.get("rationale", ""),
            "model_used": diagnosis.get("model_used", ""),
            "clm_state": clm_state,
        }
    except HTTPException:
        raise
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Failed to evaluate submission: {str(exc)}")


def main():
    host = os.environ.get("COGNIDSA_HOST", "127.0.0.1")
    port = int(os.environ.get("COGNIDSA_PORT", "8765"))
    if len(sys.argv) > 1:
        try:
            port = int(sys.argv[1])
        except ValueError:
            pass

    print(f"Starting CogniDSA Local Server on http://{host}:{port} with DB={get_active_db_path()}", flush=True)
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
