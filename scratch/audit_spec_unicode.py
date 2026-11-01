"""Audit non-ASCII characters in the e2e spec (console-safe: writes to file)."""
raw = open(r"tests\e2e\coding_test_phase.spec.js", "rb").read()
text = raw.decode("utf-8")
out = []
for i, line in enumerate(text.splitlines(), 1):
    bad = [(j, hex(ord(c)), c) for j, c in enumerate(line) if ord(c) > 126]
    if bad:
        out.append(f"{i} | {line.strip()[:100]}")
        out.append(f"     {[(h, c) for _, h, c in bad][:8]}")
open(r"scratch\spec_unicode_audit.txt", "w", encoding="utf-8").write("\n".join(out))
print(len(out) // 2, "lines with non-ascii")
