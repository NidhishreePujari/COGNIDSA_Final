"""Build the LangGraph workflow.

Flow:

    START -> guardrail_node
                 |--(rejected)--> END
                 +--(allowed)--> codegen_node -> trace_node
                     -> visualization_node -> render_node -> END
"""

from langgraph.graph import END, START, StateGraph

from dsa_visualizer.nodes import (
    WorkflowState,
    codegen_node,
    guardrail_node,
    render_node,
    trace_node,
    visualization_node,
)


def route_after_guardrail(state: WorkflowState) -> str:
    """Return the graph key for the guardrail's conditional edge.

    `end` short-circuits the pipeline when the request is off-topic; otherwise
    we continue into code generation.
    """
    if state.get("rejected"):
        return "end"
    return "codegen"


def build_graph():
    """Create the compiled LangGraph StateGraph for the 5-node pipeline."""
    builder = StateGraph(WorkflowState)

    builder.add_node("guardrail", guardrail_node)
    builder.add_node("codegen", codegen_node)
    builder.add_node("trace", trace_node)
    builder.add_node("visualization", visualization_node)
    builder.add_node("render", render_node)

    builder.add_edge(START, "guardrail")
    builder.add_conditional_edges(
        "guardrail",
        route_after_guardrail,
        {
            "codegen": "codegen",
            "end": END,
        },
    )
    builder.add_edge("codegen", "trace")
    builder.add_edge("trace", "visualization")
    builder.add_edge("visualization", "render")
    builder.add_edge("render", END)

    return builder.compile()
