import os
import pathlib
import sys

sys.path.insert(0, "src")
from dsa_visualizer.tracer import trace_code
from dsa_visualizer.nodes import build_visualization
from dsa_visualizer.explainer import explain_steps

code = """
class ListNode:
    def __init__(self, val=0, next=None):
        self.val = val
        self.next = next

def list_to_linked_list(lst):
    dummy = ListNode(0)
    current = dummy
    for v in lst:
        current.next = ListNode(v)
        current = current.next
    return dummy.next

def linked_list_to_list(node):
    out = []
    while node:
        out.append(node.val)
        node = node.next
    return out

def add_two_numbers(l1, l2):
    dummy = ListNode(0)
    current = dummy
    carry = 0
    while l1 or l2 or carry:
        val1 = l1.val if l1 else 0
        val2 = l2.val if l2 else 0
        total = val1 + val2 + carry
        carry = total // 10
        current.next = ListNode(total % 10)
        current = current.next
        if l1: l1 = l1.next
        if l2: l2 = l2.next
    return dummy.next

l1 = list_to_linked_list([2, 4, 3])
l2 = list_to_linked_list([5, 6, 4])
result = add_two_numbers(l1, l2)
print(linked_list_to_list(result))
"""
trace = trace_code(code)
explained = explain_steps(trace, code, "Add two numbers represented as linked lists", use_llm=False)
state = {
    "problem": "You are given two non-empty linked lists representing two non-negative integers.",
    "code": code,
    "trace": explained,
}
html = build_visualization(state)
html = html.replace("__ADAPTATION_CONTEXT_JSON__", "null")
out = pathlib.Path(os.environ["TEMP"]) / "cognidsa-check-viz.html"
out.write_text(html, encoding="utf-8")
print("wrote", out, "| steps:", len(explained.get("steps", [])))
