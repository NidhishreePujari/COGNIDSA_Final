"""Regression tests for tolerant parsing of LLM explanation replies."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from dsa_visualizer.explainer import _parse_explanations


def test_bare_array():
    assert _parse_explanations('["one", "two"]', 2) == ["one", "two"]


def test_fenced_array():
    reply = '```json\n["one", "two"]\n```'
    assert _parse_explanations(reply, 2) == ["one", "two"]


def test_prose_around_array():
    reply = 'Sure, here you go:\n["one", "two"]\nHope that helps!'
    assert _parse_explanations(reply, 2) == ["one", "two"]


def test_object_wrapper():
    reply = '{"explanations": ["one", "two"]}'
    assert _parse_explanations(reply, 2) == ["one", "two"]


def test_dict_items():
    reply = '[{"explanation": "one"}, {"text": "two"}]'
    assert _parse_explanations(reply, 2) == ["one", "two"]


def test_invalid_reply_raises():
    import pytest

    with pytest.raises(ValueError):
        _parse_explanations("I cannot do that.", 2)
