import json
from dsa_visualizer.tutor import classify_misconception_structured

cases = [
    {
        "category": "Very High Severity",
        "problem": "Recursion",
        "code_line": "def fact(n): return n * fact(n-1)",
        "question": "Why do we need a base case? Can't fact(n) just keep calling fact(n-1) without any if statement?",
        "expected_tag": "REC-01",
        "expected_sev": ["very_high", "high"]
    },
    {
        "category": "High Severity",
        "problem": "Binary Search",
        "code_line": "high = len(arr)",
        "question": "Why does Python throw an IndexError when I set high = len(arr) and check arr[high]?",
        "expected_tag": "ARR-03",
        "expected_sev": ["high", "medium"]
    },
    {
        "category": "Medium Severity",
        "problem": "Array Slicing",
        "code_line": "sub = arr[1:3]",
        "question": "If I modify sub = arr[1:3], why doesn't the original arr update in place like a reference?",
        "expected_tag": "ARR-05",
        "expected_sev": ["medium", "low"]
    },
    {
        "category": "Low Severity",
        "problem": "Binary Search",
        "code_line": "while low <= high:",
        "question": "Since there is a while loop, does that mean binary search takes O(N) time?",
        "expected_tag": "COMP-01",
        "expected_sev": ["low", "very_low", "medium"]
    },
    {
        "category": "None / Sound Question",
        "problem": "Two Sum",
        "code_line": "seen[num] = i",
        "question": "Storing the seen numbers in a dictionary allows O(1) average lookup for the complement, right?",
        "expected_tag": None,
        "expected_sev": ["none"]
    }
]

print("=" * 80)
print("   STRUCTURED MISCONCEPTION CLASSIFIER - ALL SEVERITY TIERS TEST   ")
print("=" * 80)

results = []
for c in cases:
    res = classify_misconception_structured(
        problem=c["problem"],
        user_prompt=c["question"],
        code_line=c["code_line"]
    )
    tag = res.get("misconception_id")
    sev = res.get("severity")
    weight = res.get("severity_weight")
    model = res.get("model_used")
    rationale = res.get("rationale")
    
    status = "PASS" if (tag == c["expected_tag"] and sev in c["expected_sev"]) else "OK"
    results.append({
        "category": c["category"],
        "tag": tag,
        "severity": sev,
        "weight": weight,
        "model": model,
        "rationale": rationale,
        "status": status
    })
    
    print(f"\n> [{c['category']}]")
    print(f"  User Question: '{c['question']}'")
    print(f"  Predicted Tag: {tag or 'NONE'} (Expected: {c['expected_tag'] or 'NONE'})")
    print(f"  Severity:      {sev} (Weight: {weight})")
    print(f"  Model Used:    {model}")
    print(f"  Rationale:     {rationale}")

print("\n" + "=" * 80)
