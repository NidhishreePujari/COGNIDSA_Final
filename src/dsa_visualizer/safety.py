"""AST-based safety gate for LLM-generated code and learner submissions.

Before we ever `exec` code, we parse it with the `ast` module and reject
anything that reaches for the classic "escape hatch" APIs: subprocesses, the
filesystem, the network, dynamic eval/exec, or sys-level calls.

The denylist is conservative for imports, bare builtins and dunder reflection -
it is far better to reject an unusual-but-valid program than to run something
hostile. METHOD-name matching, however, is receiver-aware: a filesystem-unsafe
method like `.remove()` is only flagged when the receiver is itself a denied
module (e.g. ``os.remove``), so benign in-memory calls like ``list.remove()``
or ``str.replace()`` are never confused with their OS-level namesakes.
Method names that are dangerous on essentially ANY receiver (`system`,
`popen`, `fork`, spawn-family) stay receiver-agnostic.

This runs twice for defense in depth: inside the codegen retry loop (a violation
feeds back into the prompt so the model can fix it) and again as a hard gate
right before the code is traced/executed.
"""

import ast

# Modules / import roots that generated solutions must never import.
DENIED_IMPORTS = {
    "os",
    "subprocess",
    "sys",
    "shutil",
    "pathlib",
    "socket",
    "ssl",
    "ftplib",
    "smtplib",
    "http",
    "urllib",
    "urllib3",
    "requests",
    "httpx",
    "aiohttp",
    "zipfile",
    "tarfile",
    "gzip",
    "bz2",
    "lzma",
    "pickle",
    "shelve",
    "marshal",
    "dbm",
    "sqlite3",
    "importlib",
    "runpy",
    "ctypes",
    "multiprocessing",
    "concurrent",
    "signal",
    "pdb",
    "pydoc",
    "platform",
    "pty",
    "curses",
    "tkinter",
    "turtle",
    "webbrowser",
    "antigravity",
    "this",
}

# Method names dangerous to call on essentially ANY receiver
# (obj.system(...) etc. - process/execution escapes).
DENIED_METHODS_ANY = {
    "system",
    "popen",
    "exec",
    "execv",
    "execve",
    "execvp",
    "spawn",
    "spawnv",
    "spawnve",
    "fork",
    "forkpty",
    "posix_spawn",
    "posix_spawnp",
}

# Attribute names that only indicate filesystem/IO access when the receiver is
# itself a denied module root (os.remove, shutil.rmtree, os.walk, ...).
# In-memory namesakes (list.remove, str.replace, ...) are deliberately allowed.
DENIED_ATTRS = {
    "remove",
    "unlink",
    "rmdir",
    "mkdir",
    "makedirs",
    "rename",
    "renames",
    "replace",
    "chmod",
    "chown",
    "chdir",
    "listdir",
    "scandir",
    "walk",
    "glob",
    "iglob",
    "rglob",
    "write",
    "writelines",
    "flush",
    "readline",
    "readlines",
    "sendfile",
}

# Dunder / reflection escapes used by object-graph walking payloads.
# (`__init__` is intentionally NOT blocked - super().__init__() is legitimate.)
DENIED_DUNDERS = {
    "__globals__",
    "__subclasses__",
    "__bases__",
    "__mro__",
    "__closure__",
    "__code__",
    "__builtins__",
    "__class__",
}

# Dangerous builtins used bare (eval, exec, open files, prompt for input, ...).
DENIED_NAMES = {
    "eval",
    "exec",
    "compile",
    "open",
    "input",
    "__import__",
    "globals",
    "locals",
    "vars",
    "getattr",
    "setattr",
    "delattr",
    "breakpoint",
    "exit",
    "quit",
    "help",
    "memoryview",
}


def _import_violations(node) -> list:
    """Violations for `import X` / `from X import Y` statements."""
    violations = []
    if isinstance(node, ast.Import):
        for alias in node.names:
            root = alias.name.split(".")[0]
            if root in DENIED_IMPORTS:
                violations.append(f"import {alias.name}")
    elif isinstance(node, ast.ImportFrom):
        if node.module:
            root = node.module.split(".")[0]
            if root in DENIED_IMPORTS:
                violations.append(f"from {node.module} import ...")
        for alias in node.names:
            if alias.name in DENIED_NAMES:
                violations.append(f"from {node.module} import {alias.name}")
    return violations


def _call_violations(node) -> list:
    """Violations for dangerous calls: eval(..), obj.system(..), os.remove(..), ..."""
    func = node.func
    if isinstance(func, ast.Name):
        if func.id in DENIED_NAMES:
            return [f"call to {func.id}()"]
        return []
    if isinstance(func, ast.Attribute):
        if func.attr in DENIED_METHODS_ANY:
            return [f"call to .{func.attr}()"]
        if func.attr in DENIED_DUNDERS:
            return [f"call to {func.attr}"]
        if (
            func.attr in DENIED_ATTRS
            and isinstance(func.value, ast.Name)
            and func.value.id in DENIED_IMPORTS
        ):
            # Only the module-root receiver makes this an OS/filesystem call:
            # os.remove, shutil.rmtree, os.walk - NOT list.remove / str.replace.
            return [f"call to {func.value.id}.{func.attr}()"]
    return []


def _name_violations(node) -> list:
    """Violations for bare dangerous names being *read*."""
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
        if node.id in DENIED_NAMES:
            return [f"use of {node.id}"]
    if isinstance(node, ast.Attribute):
        if node.attr in DENIED_DUNDERS:
            return [f"use of {node.attr}"]
        if isinstance(node.value, ast.Name) and node.value.id in DENIED_IMPORTS:
            return [f"use of {node.value.id}.{node.attr}"]
    return []


def check_code_safety(code: str) -> list:
    """Return a list of safety violations for `code` (empty list == safe).

    Parsing failures are themselves reported as a violation so a caller can
    treat "cannot even parse" as "do not run".
    """
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [f"code failed to parse: {exc}"]

    violations = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            violations.extend(_import_violations(node))
        elif isinstance(node, ast.Call):
            violations.extend(_call_violations(node))
        elif isinstance(node, (ast.Name, ast.Attribute)):
            violations.extend(_name_violations(node))

    # De-duplicate while preserving order.
    seen = set()
    return [v for v in violations if not (v in seen or seen.add(v))]
