"""Orchestrator module for CogniDSA pipeline.

Acts as the single entrypoint for executing visualization sessions, integrating
the Cognitive Learner Model (CLM) and Misconception Severity Score (MSS) engine
with the LangGraph visualization pipeline.
"""

import sys
from pathlib import Path
from typing import Any, Optional

# Ensure src directory is on sys.path for clean imports
SRC_PATH = Path(__file__).resolve().parent / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from dsa_visualizer.graph import build_graph
from mss_engine import get_adaptation_context


def run_session(
    learner_id: Optional[str] = None,
    concept: Optional[str] = None,
    problem: str = "",
    db_path: Optional[str] = None
) -> dict[str, Any]:
    """Execute a DSA visualization session.

    1. If learner_id and concept are provided, retrieve adaptation_context via mss_engine.
    2. Invoke the compiled LangGraph pipeline passing adaptation_context in state dict.
    3. Return the pipeline's execution result dictionary.

    If learner_id or concept is None/empty, skips CLM/MSS lookup entirely for
    100% backward-compatible execution.
    """
    input_state: dict[str, Any] = {"problem": problem}
    if concept:
        # Concept travels with the state so the guardrail node can verify the
        # problem actually matches the selected concept (gate 2).
        input_state["concept"] = concept

    if learner_id and concept:
        kwargs = {}
        if db_path:
            kwargs["db_path"] = db_path
        adaptation_ctx = get_adaptation_context(learner_id, concept, **kwargs)
        adaptation_ctx["learner_id"] = learner_id
        adaptation_ctx["concept"] = concept
        input_state["adaptation_context"] = adaptation_ctx

    graph = build_graph()
    result = graph.invoke(input_state)
    return result
