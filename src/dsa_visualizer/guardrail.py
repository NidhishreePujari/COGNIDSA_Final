"""Guardrail gate — guardrail disabled, all problems are passed through."""


def classify_is_dsa(problem: str) -> bool:
    """Always returns True — guardrail removed so all problems pass through."""
    return True
