"""Unit tests for the guardrail module.

With the guardrail deliberately disabled (Phase 9 fix), classify_is_dsa()
must return True for *every* input — DSA or not.  These tests document and
lock in that behaviour so any future re-enablement is an intentional,
reviewed change rather than a silent regression.
"""

import pytest
from dsa_visualizer.guardrail import classify_is_dsa

# A representative mix of DSA problems
DSA_INPUTS = [
    "Given nums = [3,1,2], sort in-place. Output: [1,2,3]",
    "Write a recursive function to compute factorial of N.",
    "Input: nums = [2,0,2,1,1,0]\nOutput: [0,0,1,1,2,2]",
    "Given a binary tree, return its inorder traversal.",
    "Implement a stack using two queues.",
    "Find the two numbers in nums that add up to target.",
    "Merge two sorted linked lists.",
    "Sliding window maximum of size k.",
]

# Non-DSA / off-topic inputs
NON_DSA_INPUTS = [
    "What is the weather today?",
    "Build me a React web app.",
    "Write me a poem about the ocean.",
    "What is the capital of France?",
]


@pytest.mark.parametrize("problem", DSA_INPUTS)
def test_dsa_inputs_always_pass(problem):
    """All DSA problems must be approved (guardrail is disabled)."""
    assert classify_is_dsa(problem) is True


@pytest.mark.parametrize("problem", NON_DSA_INPUTS)
def test_non_dsa_inputs_also_pass(problem):
    """With guardrail disabled, even non-DSA inputs return True.

    This test documents the current *intentional* behaviour.  If the guardrail
    is ever re-enabled these should be updated to expect False.
    """
    assert classify_is_dsa(problem) is True


def test_empty_string():
    assert classify_is_dsa("") is True


def test_whitespace_only():
    assert classify_is_dsa("   \n\t  ") is True
