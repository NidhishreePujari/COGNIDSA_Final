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
import sys as _sys
try:
    _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    _sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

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
    canonical_concept,
    get_learner_concept,
    get_taxonomy_misconceptions,
    list_all_learners,
    list_concepts_for_learner,
    upsert_learner_concept
)
import uuid
from evidence_logger import (
    get_recent_evidence,
    log_chat_confusion,
    log_quiz_error,
    log_test_result,
    log_viz_hesitation,
    resolve_chat_confusions,
    update_clm_from_evidence
)
from misconception_math import clamp_delta, normalize_scores, strongest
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
    VALID_MISCONCEPTION_IDS,
    analyze_test_submission,
    generate_test_suite,
    generate_theory_quiz,
    generate_tutor_answer,
    judge_interview_answer,
    classify_question_misconception,
    classify_misconception_structured
)
from quiz_engine import (
    MCQ_OPTIONS_REQUIRED,
    MAX_QUIZ_REGENERATION_ATTEMPTS,
    OBJECTIVE_MISCO_SEVERITY,
    OBJECTIVE_MISCO_WEIGHT,
    apply_quiz_deltas,
    falsify_quiz_for_client,
    grade_objective,
    init_quiz_db,
    load_quiz,
    quiz_state_for_learner,
    resolve_target_misconception,
    validate_generated_quiz,
    _set_quiz_status,
    _load_and_persist_quiz,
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


def require_concept(concept: Optional[str], *, required: bool = False) -> Optional[str]:
    """Normalize a concept key and reject anything the system cannot store.

    Every write endpoint goes through this so a typo (or a direct API caller)
    cannot create orphaned CLM/evidence rows under an unknown concept. Returns
    ``None`` when no concept was supplied and ``required`` is false (callers
    decide whether a missing selection is meaningful); raises 400 when the
    concept is missing-but-required or not one of the supported keys.
    """
    if concept is None or not str(concept).strip():
        if required:
            raise HTTPException(status_code=400, detail="A concept is required.")
        return None
    try:
        return canonical_concept(concept)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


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


@app.post("/shutdown")
def shutdown_server() -> dict[str, Any]:
    """Request a graceful shutdown of the backend (used by the Electron shell)."""
    import threading
    threading.Thread(target=lambda: os._exit(0), daemon=True).start()
    return {"status": "shutting_down"}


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

    # The DSA guardrail still applies on the deterministic seam (the real
    # pipeline runs it as node 0). Skipped only when no keys are configured,
    # so the seam stays usable for fully-offline tests.
    if settings.is_groq_configured or settings.is_openrouter_configured:
        from dsa_visualizer.guardrail import (
            DSA_ONLY_REJECTION_REASON,
            classify_request,
            concept_rejection_reason,
        )
        from dsa_visualizer.llm import LLMUnavailableError as _llm_err
        try:
            # One combined call: DSA check + selected-concept match.
            verdict = classify_request(problem_text, request.concept)
            if not verdict.get("is_dsa", True):
                print(f"[Server /session] Guardrail rejected non-DSA input.", flush=True)
                return {
                    "problem": problem_text,
                    "rejected": True,
                    "rejection_reason": DSA_ONLY_REJECTION_REASON,
                    "output_path": "",
                    "code": "",
                    "adaptation_context": {},
                }
            if request.concept and not verdict.get("match", True):
                reason = concept_rejection_reason(request.concept, verdict.get("best_concept"))
                print(f"[Server /session] Concept gate rejected: {reason}", flush=True)
                return {
                    "problem": problem_text,
                    "rejected": True,
                    "rejection_reason": reason,
                    "output_path": "",
                    "code": "",
                    "adaptation_context": {},
                }
        except _llm_err:
            raise  # honest "LLM is off" 503 from /session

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

    # Reject unknown concepts deterministically (400) instead of letting the
    # fallback template silently visualize a different concept.
    request.concept = require_concept(request.concept)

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
    request.concept = require_concept(request.concept, required=True)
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
    request.concept = require_concept(request.concept, required=True)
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

    request.concept = require_concept(request.concept)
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
    request.concept = require_concept(request.concept, required=True)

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

    request.concept = require_concept(request.concept, required=True)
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

        # Ensure a non-null misconception_id on failure so the downstream quiz
        # can target the weakness instead of falling back to generic probing.
        if not misconception_id and not all_passed:
            strongest_id, _ = strongest(
                (get_learner_concept(request.learner_id, request.concept, db_path=target_db) or {}).get("misconception_scores") or {}
            )
            if strongest_id:
                misconception_id = strongest_id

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


# --------------------------------------------------------------------------- #
# Theory quiz (post coding-test phase)                                         #
# --------------------------------------------------------------------------- #

class QuizGenerateRequest(BaseModel):
    learner_id: str
    concept: str
    problem: str = ""
    suite_id: Optional[str] = None
    code: Optional[str] = None
    db_path: Optional[str] = None
    target_misconception_id: Optional[str] = None


class QuizSubmitRequest(BaseModel):
    learner_id: str
    concept: str
    quiz_id: str
    answers: Optional[list[dict[str, Any]]] = None
    skip: bool = False
    db_path: Optional[str] = None


def _last_test_summary(
    learner_id: str, concept: str, suite_id: Optional[str], target_db: str
) -> str:
    """Build the coding-test summary shown to the quiz generator — real data only."""
    for event in get_recent_evidence(learner_id, concept, limit=20, db_path=target_db):
        if event["evidence_type"] != "test_result":
            continue
        if suite_id and event["payload"].get("suite_id") != suite_id:
            continue
        if event["payload"].get("all_passed") is True:
            return "the learner PASSED the coding test (their code applied the concept correctly)"
        return (
            f"the learner FAILED the coding test "
            f"({event['payload'].get('failed_count', '?')} case(s) failed; "
            f"all_passed=False)"
        )
    return "no coding-test outcome recorded yet for this session"


def _tracked_misconceptions_payload(learner: dict) -> list[dict[str, Any]]:
    scores = normalize_scores(learner.get("misconception_scores"))
    severity_map = {"low": "low", "moderate": "medium", "high": "high"}
    return [
        {
            "id": mid,
            "strength": strength,
            "severity": severity_map.get(learner.get("severity", "low"), "low"),
        }
        for mid, strength in sorted(scores.items(), key=lambda kv: -kv[1])
    ]


def _quiz_concept_summary(concept: Optional[str]) -> str:
    summaries = {
        "arrays_two_pointer": (
            "Two-pointer technique: maintain to indices moving according to a "
            "condition; pointers usually start at both ends and move towards each "
            "other; every pointer move must respect array bounds and the loop "
            "invariant; index and stored VALUE are different things."
        ),
        "recursion": (
            "Recursion: function calls itself on a smaller subproblem; a base case "
            "stops the recursion; each call has its OWN stack frame and locals; the "
            "return value of the recursive call must be propagated back."
        ),
        "sorting": (
            "Comparison sorting: indices swap elements rather than overwrite them; "
            "the outer loop must visit every element before the array is sorted; "
            "counting-sort uses a count array; stability matters when duplicate "
            "keys carry extra data."
        ),
        "sorting (advanced)": (
            "Sorting beyond the basics: partition schemes, stability, complexity "
            "boundaries between O(n log n) and O(n^2), and when non-comparison "
            "sorts (counting/radix) apply."
        )
    }
    return summaries.get(concept, "")


@app.post("/quiz/generate")
def generate_quiz(request: QuizGenerateRequest) -> dict[str, Any]:
    """Generate (or resume) the one-attempt theory quiz for (learner, concept)."""
    if not request.learner_id or not request.learner_id.strip():
        raise HTTPException(status_code=400, detail="A learner is required for the quiz.")
    if not request.concept or not request.concept.strip():
        raise HTTPException(status_code=400, detail="A concept is required for the quiz.")
    if not request.problem or not request.problem.strip():
        raise HTTPException(status_code=400, detail="Problem statement cannot be empty.")
    # Validate the concept BEFORE creating anything: a quiz created under an
    # unknown concept cannot update the cognitive model at submit time and
    # would crash /quiz/submit with a raw 500.
    request.concept = require_concept(request.concept, required=True)

    target_db = get_active_db_path(request.db_path)
    init_quiz_db(target_db)
    print(f"[Server /quiz/generate] learner='{request.learner_id}' concept='{request.concept}'", flush=True)

    # Honest LLM preflight: generation is LLM-only, no template/mock questions.
    if not (settings.is_groq_configured or settings.is_openrouter_configured):
        raise HTTPException(status_code=503, detail="LLM is off: cannot generate a theory quiz without an API key.")

    existing = quiz_state_for_learner(request.learner_id, request.concept, db_path=target_db,
                                      suite_id=request.suite_id)
    if existing and existing["status"] in ("open",):
        row = load_quiz(existing["quiz_id"], db_path=target_db)
        payload = falsify_quiz_for_client({"quiz_id": row["quiz_id"], **row})
        payload["status"] = "resumed"
        return payload
    if existing and existing["status"] in ("submitted", "skipped"):
        # This suite's quiz was already taken — no retake of the SAME quiz.
        # A new coding test (new suite_id) unlocks a fresh quiz.
        raise HTTPException(
            status_code=409,
            detail="A theory quiz was already completed for this test; retakes are not allowed.",
        )
    if not request.suite_id:
        # Suite-less client: keep the legacy one-quiz-per-concept rule.
        legacy = quiz_state_for_learner(request.learner_id, request.concept, db_path=target_db)
        if legacy and legacy["status"] in ("submitted", "skipped"):
            raise HTTPException(
                status_code=409,
                detail="A theory quiz was already completed for this learner and concept; retakes are not allowed.",
            )

    learner = get_learner_concept(request.learner_id, request.concept, db_path=target_db) or {}
    tracked = _tracked_misconceptions_payload(learner)
    scores = normalize_scores(learner.get("misconception_scores"))
    taxonomy_ids = {t.upper() for t in get_taxonomy_misconceptions()}

    # Keep generation context to server-owned truth only.
    test_summary = _last_test_summary(request.learner_id, request.concept, request.suite_id, target_db)

    try:
        summary_text = _quiz_concept_summary(request.concept)
        raw = generate_theory_quiz(
            concept=request.concept,
            problem=request.problem,
            learner_code=request.code,
            test_summary=test_summary,
            tracked_misconceptions=tracked,
            concept_summary=summary_text,
            target_misconception_id=request.target_misconception_id,
        )
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=503, detail=f"LLM is off: theory quiz generation failed ({exc})")

    errors = validate_generated_quiz(raw, taxonomy_ids or VALID_MISCONCEPTION_IDS)
    regens = 0
    while errors and regens < MAX_QUIZ_REGENERATION_ATTEMPTS:
        regens += 1
        print(f"[Server /quiz/generate] Attempt {regens} rejected by validation: {errors}", flush=True)
        try:
            raw = generate_theory_quiz(
                concept=request.concept,
                problem=request.problem,
                learner_code=request.code,
                test_summary=test_summary,
                tracked_misconceptions=tracked,
                concept_summary=summary_text,
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"LLM is off: theory quiz regeneration failed ({exc})")
        errors = validate_generated_quiz(raw, taxonomy_ids or VALID_MISCONCEPTION_IDS)
    if errors:
        raise HTTPException(
            status_code=503,
            detail=f"LLM is off: the generated quiz failed validation {MAX_QUIZ_REGENERATION_ATTEMPTS + 1} times ({errors[:3]}).",
        )

    quiz_id = f"quiz_{uuid.uuid4().hex[:10]}"
    questions = raw["questions"]
    keys = {
        str(i): {
            "target": str(q.get("target_misconception", "NONE")).strip().upper(),
            "correct_options": (
                [q["correct_index"]] if q["q_type"] == "mcq"
                else list(q.get("correct_index") or []) if q["q_type"] == "msq"
                else []
            ),
            "why": str(q.get("why", ""))[:400],
            "key_points": q.get("key_points"),
            "model_used": str(raw.get("_model_used", "")),
        }
        for i, q in enumerate(questions)
    }
    context_json = json.dumps({
        "test_summary": test_summary,
        "tracked": tracked,
        "code": (request.code or "")[:4000],
        "model_used": str(raw.get("_model_used", "")),
    })
    _load_and_persist_quiz(
        quiz_id=quiz_id,
        learner_id=request.learner_id,
        concept=request.concept,
        source_problem=request.problem,
        questions_json=json.dumps(questions),
        keys_json=json.dumps(keys),
        context_json=context_json,
        db_path=target_db,
        suite_id=request.suite_id or None,
    )
    row = load_quiz(quiz_id, db_path=target_db)
    payload = falsify_quiz_for_client(row)
    payload["regeneration_attempts"] = regens
    payload["status"] = "ready"
    print(f"[Server /quiz/generate] Quiz {quiz_id} ready (regens={regens}).", flush=True)
    return payload


@app.get("/quiz/state")
def quiz_state(
    learner_id: Optional[str] = None,
    concept: Optional[str] = None,
    suite_id: Optional[str] = None,
    db_path: Optional[str] = None,
) -> dict[str, Any]:
    """Return the latest quiz status for (learner, concept[, suite])."""
    if not learner_id or not concept:
        return {"status": "absent", "quiz_id": None}
    concept = require_concept(concept) or concept
    target_db = get_active_db_path(db_path)
    init_quiz_db(target_db)
    overview = quiz_state_for_learner(learner_id, concept, db_path=target_db, suite_id=suite_id)
    if not overview:
        return {"status": "absent", "quiz_id": None}
    if overview["status"] == "open":
        row = load_quiz(overview["quiz_id"], db_path=target_db)
        if row:
            payload = falsify_quiz_for_client(row)
            payload["status"] = "open"
            return payload
    if overview["status"] in ("submitted", "skipped"):
        # The quiz is finished: its graded outcome is no longer a secret
        # (the learner already saw it at submit time), so the UI can render
        # a completed panel instead of a raw "retakes not allowed" error.
        row = load_quiz(overview["quiz_id"], db_path=target_db)
        payload: dict[str, Any] = {"status": overview["status"], "quiz_id": overview["quiz_id"]}
        if row:
            result = row.get("result") or {}
            if overview["status"] == "submitted" and result.get("results"):
                payload["results"] = result["results"]
                if result.get("clm_state"):
                    payload["clm_state"] = result["clm_state"]
            # Questions + original problem let the completed panel map answer
            # indices back to option text and say WHICH quiz was taken.
            payload["questions"] = falsify_quiz_for_client(row).get("questions", [])
            if row.get("source_problem"):
                payload["problem"] = row["source_problem"]
            if overview["status"] == "skipped":
                payload["skipped"] = True
        return payload
    return {"status": overview["status"], "quiz_id": overview["quiz_id"]}


@app.post("/quiz/submit")
def submit_quiz(request: QuizSubmitRequest) -> dict[str, Any]:
    """Grade a quiz submission once, apply deltas exactly once, update the CLM."""
    request.concept = require_concept(request.concept, required=True)
    target_db = get_active_db_path(request.db_path)
    init_quiz_db(target_db)
    row = load_quiz(request.quiz_id, db_path=target_db)
    if not row:
        raise HTTPException(status_code=404, detail="Quiz not found (unknown or expired quiz_id).")
    if row["learner_id"] != request.learner_id or row["concept"] != request.concept:
        raise HTTPException(status_code=403, detail="This quiz belongs to a different learner/concept.")

    if row["status"] == "submitted":
        raise HTTPException(status_code=409, detail="This quiz has already been submitted.")
    if row["status"] == "skipped":
        raise HTTPException(status_code=409, detail="This quiz was skipped and cannot be graded.")

    print(f"[Server /quiz/submit] learner='{request.learner_id}' quiz='{request.quiz_id}' skip={request.skip}", flush=True)

    if request.skip:
        _set_quiz_status(request.quiz_id, "skipped", {"skipped": True}, db_path=target_db)
        return {"status": "skipped", "score_updated": False, "clm_state": get_learner_concept(request.learner_id, request.concept, db_path=target_db)}

    if not request.answers or not isinstance(request.answers, list):
        raise HTTPException(status_code=400, detail="Answers must be a list of one entry per question.")

    # Index answers by q_index for simple lookup
    by_index: dict[int, Any] = {}
    for entry in request.answers:
        if not isinstance(entry, dict) or "q_index" not in entry:
            raise HTTPException(status_code=400, detail="Every answer entry needs a q_index.")
        try:
            idx = int(entry["q_index"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="q_index must be an integer.")
        if idx in by_index:
            raise HTTPException(status_code=409, detail="Duplicate q_index in answers.")
        by_index[idx] = {k: v for k, v in entry.items() if k != "q_index"}
    if set(by_index) != set(range(3)):
        raise HTTPException(status_code=400, detail="Answers must cover exactly q_index 0, 1 and 2.")

    questions = row["questions"]
    keys = row["keys"]
    learner = get_learner_concept(request.learner_id, request.concept, db_path=target_db) or {}
    scores = normalize_scores(learner.get("misconception_scores"))
    taxonomy_ids = {t.upper() for t in get_taxonomy_misconceptions()} or set(VALID_MISCONCEPTION_IDS)

    results: list[dict[str, Any]] = []
    gradings: list[dict[str, Any]] = []

    # Grade MCQ / MSQ deterministically first, fail-fast on any malformed answer.
    for idx in (0, 1):
        q = questions[idx]
        selected = by_index[idx].get("selected")
        try:
            grading = grade_objective(q, selected)
        except ValueError as terr:
            raise HTTPException(status_code=400, detail=f"Question {idx + 1} ({q['q_type']}): {terr}")
        correct_opts = keys[str(idx)]["correct_options"]
        target_raw = keys[str(idx)]["target"]
        if target_raw != "NONE" and target_raw not in taxonomy_ids:
            target_raw = "NONE"
        gradings.append({
            "idx": idx,
            "type": q["q_type"],
            "passed": grading["passed"],
            "selected": grading["selected"],
            "correct": correct_opts,
            "target": target_raw,
            "why": keys[str(idx)].get("why", ""),
            "response_time_ms": int(by_index[idx].get("response_time_ms") or 0),
            "model_used": "",
            "offline": False,
        })

    # Interview: graded by the LLM judge (per-provider retries inside).
    interview_answer = by_index[2].get("answer")
    if not isinstance(interview_answer, str) or not interview_answer.strip():
        raise HTTPException(status_code=400, detail="Question 3 (interview): a written answer is required.")
    q2 = questions[2]
    judge = judge_interview_answer(
        concept=row["concept"],
        problem=row["source_problem"],
        question=q2.get("text", ""),
        key_points=keys["2"].get("key_points") or [],
        learner_answer=interview_answer,
    )
    judge_mid = judge.get("misconception_id")
    judge_target = keys["2"].get("target", "NONE")
    judge_target = (judge_mid or judge_target)
    if judge_target not in taxonomy_ids:
        judge_target = "NONE"
    judge_delta = int(judge.get("delta") or 0)
    gradings.append({
        "idx": 2,
        "type": "interview",
        "passed": judge_delta < 0,
        "selected": interview_answer[:2000],
        "correct": keys["2"].get("key_points") or [],
        "target": judge_target,
        "severity": judge.get("severity") or OBJECTIVE_MISCO_SEVERITY,
        "severity_weight": judge.get("severity_weight") or OBJECTIVE_MISCO_WEIGHT,
        "judge_delta": judge_delta,
        "why": judge.get("rationale", ""),
        "response_time_ms": int(by_index[2].get("response_time_ms") or 0),
        "model_used": judge.get("model_used", ""),
        "offline": bool(judge.get("offline")),
    })

    # Sort gradings: decreases (passed) logged first so a removed misconception is
    # not resurrected by a later increase on the same id in the same submit.
    order = sorted(range(3), key=lambda i: 0 if gradings[i]["passed"] else 1)
    deltas_applied: dict[str, int] = {}
    for pos in order:
        g = gradings[pos]
        idx = g["idx"]
        direction = -1 if g["passed"] else +1
        target = resolve_target_misconception(g["target"], scores)
        if g["type"] == "interview" and g["offline"]:
            delta = g["judge_delta"] or None  # already clamped signed by the grader
            if target is None:
                delta = None
        elif target:
            delta = clamp_delta(
                None,
                severity=g.get("severity") or OBJECTIVE_MISCO_SEVERITY,
                severity_weight=g.get("severity_weight") or OBJECTIVE_MISCO_WEIGHT,
                direction=direction,
            )
        else:
            delta = None
        if target and delta:
            deltas_applied[target] = deltas_applied.get(target, 0) + delta

        log_quiz_error(
            learner_id=request.learner_id,
            concept=request.concept,
            misconception_id=target,
            quiz_id=request.quiz_id,
            question_id=f"{request.quiz_id}_q{idx}",
            selected_option=(json.dumps(g["selected"]) if not isinstance(g["selected"], str) else g["selected"])[:200],
            correct_option=(json.dumps(g["correct"]) if not isinstance(g["correct"], str) else g["correct"])[:200],
            response_time_ms=g["response_time_ms"],
            severity=(g.get("severity") or OBJECTIVE_MISCO_SEVERITY) if target else "none",
            severity_weight=(g.get("severity_weight") or OBJECTIVE_MISCO_WEIGHT) if target else 0.0,
            misconception_delta=delta,
            q_type=g["type"],
            passed=g["passed"],
            score_applied=(target is None or delta is None),
            db_path=target_db,
        )
        g["applied_delta"] = delta
        g["target_moved"] = target

    clm_state = apply_quiz_deltas(learner_id=request.learner_id, concept=request.concept, db_path=target_db)

    results = [
        {
            "q_index": g["idx"],
            "q_type": g["type"],
            "passed": g["passed"],
            "selected": g["selected"],
            "correct": g["correct"],
            "applied_delta": g["applied_delta"],
            "target_misconception": g.get("target_moved") or g["target"],
            "why": g["why"],
            "model_used": g["model_used"],
            "offline": g["offline"],
        }
        for g in gradings
    ]

    _set_quiz_status(
        request.quiz_id,
        "submitted",
        {"results": results, "clm_state": clm_state},
        db_path=target_db,
    )
    return {
        "status": "scored",
        "results": results,
        "deltas_applied": deltas_applied,
        "score_updated": bool(deltas_applied),
        "clm_state": clm_state,
    }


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
