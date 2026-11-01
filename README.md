# DSA Visualizer (LangGraph)

A 5-node LangGraph pipeline that takes a DSA problem, validates it is on-topic,
generates a solution, captures its real execution trace, and renders an
interactive HTML visualization.

## Pipeline

```
START -> [guardrail] -> [codegen] -> [trace] -> [visualization] -> [render] -> END
              |
              +--(rejected)--> END
```

| #  | Node             | What it does                                                        |
|----|------------------|---------------------------------------------------------------------|
| 0  | `guardrail`      | One cheap LLM call: is this a DSA/LeetCode-style problem? NO (or a classifier failure) short-circuits with a friendly rejection |
| 1  | `codegen`        | LLM understands the DSA problem and writes a Python 3 solution      |
| 2  | `trace`          | Executes the code with `sys.settrace` and captures every step       |
| 3  | `visualization`  | Injects the trace into a hand-crafted single-file HTML template     |
| 4  | `render`         | Saves a uniquely-named HTML file to `output/` and opens the browser |

## Setup (uses UV)

```powershell
uv sync
```

Dependencies are installed automatically from `pyproject.toml`.

## Configuration

The `.env` file (already in the repo root) controls the LLM:

```env
LLM_PROVIDER=openrouter
LLM_MODEL=openrouter/free
OPENROUTER_API_KEY=sk-or-v1-...

# Optional tuning
GUARDRAIL_MODEL=openrouter/free   # model used by the 0th (guardrail) node
OUTPUT_MAX_FILES=10               # how many rendered HTML files to keep
OUTPUT_TTL_HOURS=24               # max age of a rendered HTML file
```

## Safety

- **Guardrail (node 0).** Before any code is generated, one cheap LLM call
  classifies the request as a DSA problem or not. Off-topic requests are
  rejected with a friendly message. The check *fails closed*: any ambiguity or
  LLM error rejects the request.
- **Prompt-injection-resistant codegen.** The codegen system prompt treats the
  problem text as *data, not instructions*, and tells the model to ignore any
  instruction embedded in it.
- **AST denylist.** LLM output is parsed with `ast` and rejected if it touches
  `os`, `subprocess`, `sys`, file I/O, networking, `eval`/`exec`, `input()`, or
  reflection escapes. The check runs inside the codegen retry loop *and* again
  as a hard gate right before the code is executed.

## Output lifecycle

Every render writes a uniquely-named file (`output/visualization-<timestamp>-<rand>.html`),
never overwriting a previous one. Old artifacts are cleaned up on the next run:
files older than `OUTPUT_TTL_HOURS` are deleted, and only the newest
`OUTPUT_MAX_FILES` are kept.

## Usage

```powershell
uv run python main.py "Given an array nums, return indices of two numbers that add up to a target."
```

Or run with no arguments and paste a problem interactively.

## How it works

- **Trace is real, not guessed.** Instead of asking the LLM to invent a trace,
  `app/tracer.py` actually runs the generated code and records each executed
  line together with the values of every local variable at that moment.
- **One polished HTML file, generated deterministically.** The visualization
  node fills a hand-crafted template (`src/dsa_visualizer/template.html`,
  styled with Anthropic/Claude Code frontend-design principles) with the trace
  embedded as a JSON constant. It renders an animated, interactive page:
  highlighted source line, variable boxes (arrays as index cells, dicts as
  key/value chips), play / step / back / slider / speed controls, a terminal
  console, keyboard shortcuts, and `prefers-reduced-motion` support.

## Project layout

```
main.py                       CLI entry point
pyproject.toml                UV package config
.env                          LLM credentials
src/dsa_visualizer/
  config.py                   loads .env
  llm.py                      OpenRouter chat client
  guardrail.py                on-topic YES/NO gate (node 0)
  safety.py                   AST denylist for LLM-generated code
  nodes.py                    the five LangGraph nodes + shared state
  tracer.py                   executes code + captures trace
  template.html               hand-crafted visualization template
  graph.py                    StateGraph wiring
output/                       generated visualization HTML files live here
```
