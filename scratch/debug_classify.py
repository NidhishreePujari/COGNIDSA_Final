import sys
import re
import json
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dsa_visualizer.tutor import ask_tutor_llm, CLASSIFIER_SYSTEM_PROMPT, match_taxonomy_signatures
from clm_store import get_taxonomy_misconceptions

q = "so the slow pointer moves back to the start every time it finds a duplicate, right?"
print("Testing prompt:", q)

user_msg = f"""Problem: Remove Duplicates from Sorted Array
Target Concept Family: arrays_two_pointer
Executed Line: `nums[i] = nums[j]`
Variables in Scope: {{"i": 0, "j": 1, "nums": [1, 1, 2]}}

Learner Question / Statement:
"{q}"

Output ONLY the taxonomy ID (e.g. ARR-04) or NONE. Do not include any preamble:"""

raw = ask_tutor_llm(
    system_prompt=CLASSIFIER_SYSTEM_PROMPT,
    user_prompt=user_msg,
    temperature=0.0,
    max_tokens=128,
    timeout=8.0
)
print("RAW LLM OUTPUT (max_tokens=128):", repr(raw))

# Robust extraction with regex
match = re.search(r'\b(ARR-\d+|REC-\d+|SORT-\d+|NONE)\b', raw.upper())
extracted = match.group(1) if match else None
print("EXTRACTED ID:", extracted)

if not extracted or extracted == "NONE":
    sig = match_taxonomy_signatures(q)
    print("FALLBACK SIGNATURE:", sig)
    if sig:
        extracted = sig

print("FINAL CLASSIFIED ID:", extracted)
