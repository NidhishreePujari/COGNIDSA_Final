"""CLI entry point for the DSA Visualizer LangGraph pipeline.

Usage:
    uv run python main.py "Two Sum: given an array and a target, return indices..."
    uv run python main.py            # will prompt you for a problem
"""

import sys

from dsa_visualizer.config import settings
from dsa_visualizer.graph import build_graph


def main() -> None:
    if not settings.is_openrouter_configured:
        print(
            "ERROR: OPENROUTER_API_KEY is missing. "
            "Add it to the .env file and try again."
        )
        sys.exit(1)

    if len(sys.argv) > 1:
        problem = " ".join(sys.argv[1:])
    else:
        print("Paste your DSA problem statement (press Enter on an empty line to finish):")
        lines = []
        while True:
            line = input()
            if line.strip() == "":
                break
            lines.append(line)
        problem = "\n".join(lines).strip()
        if not problem:
            print("No problem given. Exiting.")
            sys.exit(0)

    graph = build_graph()
    result = graph.invoke({"problem": problem})

    if result.get("rejected"):
        print("\n--- Not a DSA problem ---")
        print(result.get("rejection_reason") or "The request was rejected.")
        sys.exit(0)

    print("\n--- Pipeline finished ---")
    print(f"Code length          : {len(result.get('code', ''))} chars")
    print(f"Trace steps captured : {len(result.get('trace', {}).get('steps', []))}")
    print(f"HTML file            : {result.get('output_path', '')}")


if __name__ == "__main__":
    main()
