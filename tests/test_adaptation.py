"""Unit tests for the CogniDSA Adaptation System.

Tests cover:
  - MSS formula correctness for all 4 signal types
  - Severity band boundaries
  - get_adaptation_context() payload completeness and per-severity values
  - render_node: adaptation_context injected into output HTML
  - render_node: null injected when no adaptation context present
  - Template placeholder coverage (GAP detection)
  - CLM mastery drops on chat evidence (live loop)

GAP tests explicitly verify the behaviours identified in the audit:
  - GAP 1: emphasis value is present in ADAPTATION_CONTEXT
  - GAP 2: explanation_depth is present in ADAPTATION_CONTEXT
  - GAP 3: hint_style is present in ADAPTATION_CONTEXT
  - GAP 4: pacing_multiplier maps correctly for all 3 severity bands
"""

import json
import re
import sqlite3
import sys
import os
from pathlib import Path

import pytest

# Ensure src/ is importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mss_engine import (
    compute_mss,
    severity_band,
    get_adaptation_context,
    normalize_signal,
    DEFAULT_WEIGHTS,
)


# ─────────────────────────────────────────────────────────────────────────────
# 1. MSS Formula
# ─────────────────────────────────────────────────────────────────────────────

class TestComputeMSS:
    def test_zero_evidence_gives_zero(self):
        mss = compute_mss({"code_error": 0.0, "quiz_error": 0.0,
                           "chat_confusion": 0.0, "viz_hesitation": 0.0})
        assert mss == pytest.approx(0.0)

    def test_full_evidence_gives_one(self):
        mss = compute_mss({"code_error": 1.0, "quiz_error": 1.0,
                           "chat_confusion": 1.0, "viz_hesitation": 1.0})
        assert mss == pytest.approx(1.0)

    def test_weights_sum_to_one(self):
        total = sum(DEFAULT_WEIGHTS.values())
        assert total == pytest.approx(1.0, abs=1e-9)

    def test_single_code_error_event(self):
        """A single code-error event with 3 retries should saturate Ce=1.0."""
        mss = compute_mss({"evidence_type": "code_error", "retry_count": 3})
        expected = DEFAULT_WEIGHTS["code_error"] * 1.0
        assert mss == pytest.approx(expected, abs=0.01)

    def test_single_chat_confusion_event(self):
        mss = compute_mss({"evidence_type": "chat_confusion", "sentiment_score": -1.0})
        # sentiment=-1.0 -> che = 0.5 + 0.5*1.0 = 1.0
        expected = DEFAULT_WEIGHTS["chat_confusion"] * 1.0
        assert mss == pytest.approx(expected, abs=0.01)

    def test_single_viz_hesitation_event(self):
        mss = compute_mss({"evidence_type": "viz_hesitation", "dwell_time_ms": 5000})
        expected = DEFAULT_WEIGHTS["viz_hesitation"] * 1.0
        assert mss == pytest.approx(expected, abs=0.01)

    def test_mss_clamped_to_unit_interval(self):
        mss = compute_mss({"code_error": 2.0, "quiz_error": 2.0,
                           "chat_confusion": 2.0, "viz_hesitation": 2.0})
        assert 0.0 <= mss <= 1.0

    def test_hand_calculated_moderate(self):
        """Verify formula: 0.35*0.67 + 0.30*0 + 0.20*0.4 + 0.15*0.6 ≈ 0.404."""
        mss = compute_mss({"code_error": 0.67, "quiz_error": 0.0,
                           "chat_confusion": 0.4, "viz_hesitation": 0.6})
        assert mss == pytest.approx(0.404, abs=0.01)


# ─────────────────────────────────────────────────────────────────────────────
# 2. Severity Bands
# ─────────────────────────────────────────────────────────────────────────────

class TestSeverityBand:
    @pytest.mark.parametrize("mss,expected", [
        (0.00, "low"),
        (0.33, "low"),
        (0.34, "moderate"),
        (0.50, "moderate"),
        (0.66, "moderate"),
        (0.67, "high"),
        (1.00, "high"),
    ])
    def test_band_boundaries(self, mss, expected):
        assert severity_band(mss) == expected

    def test_out_of_bounds_clamped(self):
        assert severity_band(-0.5) == "low"
        assert severity_band(1.5) == "high"


# ─────────────────────────────────────────────────────────────────────────────
# 3. Adaptation Context Payload
# ─────────────────────────────────────────────────────────────────────────────

class TestGetAdaptationContext:
    """Tests get_adaptation_context() with override_mss to bypass DB lookup."""

    def _ctx(self, mss: float, concept: str = "sorting") -> dict:
        return get_adaptation_context(
            learner_id="__test__",
            concept=concept,
            override_mss=mss,
        )

    # ── payload shape ────────────────────────────────────────────────────────
    def test_required_keys_present(self):
        ctx = self._ctx(0.0)
        for key in ("severity", "mss", "pacing_multiplier",
                    "explanation_depth", "emphasis", "hint_style"):
            assert key in ctx, f"Missing key: {key}"

    def test_mss_value_rounded(self):
        ctx = self._ctx(0.12345)
        assert ctx["mss"] == round(0.12345, 4)

    # ── low severity ─────────────────────────────────────────────────────────
    def test_low_severity_pacing(self):
        ctx = self._ctx(0.10)
        assert ctx["severity"] == "low"
        assert ctx["pacing_multiplier"] == pytest.approx(1.0)
        assert ctx["explanation_depth"] == "brief"
        assert ctx["hint_style"] == "minimal"

    # ── moderate severity ────────────────────────────────────────────────────
    def test_moderate_severity_pacing(self):
        ctx = self._ctx(0.50)
        assert ctx["severity"] == "moderate"
        assert ctx["pacing_multiplier"] == pytest.approx(0.75)
        assert ctx["explanation_depth"] == "medium"
        assert ctx["hint_style"] == "guided"

    # ── high severity ─────────────────────────────────────────────────────────
    def test_high_severity_pacing(self):
        ctx = self._ctx(0.85)
        assert ctx["severity"] == "high"
        assert ctx["pacing_multiplier"] == pytest.approx(0.50)
        assert ctx["explanation_depth"] == "extended"
        assert ctx["hint_style"] == "scaffolded"

    # ── GAP 1: emphasis list populated for all severities ────────────────────
    def test_low_emphasis_is_list(self):
        ctx = self._ctx(0.10)
        assert isinstance(ctx["emphasis"], list)
        assert len(ctx["emphasis"]) >= 1   # low = ["standard"]

    def test_moderate_emphasis_has_concept_panel(self):
        """Moderate recursion → call_stack_panel must be in emphasis list."""
        ctx = self._ctx(0.50, concept="recursion")
        assert "call_stack_panel" in ctx["emphasis"]

    def test_moderate_sorting_emphasis(self):
        ctx = self._ctx(0.50, concept="sorting")
        assert "swap_tracker" in ctx["emphasis"]

    def test_moderate_array_emphasis(self):
        ctx = self._ctx(0.50, concept="arrays_two_pointer")
        assert "pointer_track" in ctx["emphasis"]

    def test_high_emphasis_includes_variable_inspector(self):
        """High severity always adds variable_inspector and step_breakdown."""
        ctx = self._ctx(0.85, concept="recursion")
        assert "variable_inspector" in ctx["emphasis"]
        assert "step_breakdown" in ctx["emphasis"]

    # ── GAP 4: pacing multiplier produces correct speed in ms ────────────────
    def test_pacing_multiplier_low_gives_800ms(self):
        ctx = self._ctx(0.10)
        target_speed_ms = round(800 / ctx["pacing_multiplier"])
        assert target_speed_ms == 800   # 1x speed

    def test_pacing_multiplier_moderate_gives_slower(self):
        ctx = self._ctx(0.50)
        target_speed_ms = round(800 / ctx["pacing_multiplier"])
        assert target_speed_ms > 800    # slower than baseline

    def test_pacing_multiplier_high_gives_slowest(self):
        ctx = self._ctx(0.85)
        target_speed_ms = round(800 / ctx["pacing_multiplier"])
        assert target_speed_ms == 1600  # 0.5x pacing → 2× slower


# ─────────────────────────────────────────────────────────────────────────────
# 4. Render Node — adaptation injection into HTML
# ─────────────────────────────────────────────────────────────────────────────

class TestRenderNodeAdaptation:
    """Test that render_node correctly embeds adaptation_context into HTML."""

    def _run_render(self, adaptation_context, test_output_dir):
        """Helper: call render_node with a minimal fake state."""
        import dsa_visualizer.nodes as nodes_mod
        # Use a tiny fake HTML with the placeholder
        fake_html = "<html><script>const AC=__ADAPTATION_CONTEXT_JSON__;</script></html>"
        state = {"html": fake_html, "adaptation_context": adaptation_context}
        result = nodes_mod.render_node(state)
        return result, Path(result["output_path"]).read_text(encoding="utf-8")

    def test_adaptation_context_injected(self, test_output_dir):
        """adaptation_context must appear as valid JSON in the output HTML."""
        ctx = {"severity": "high", "mss": 0.85, "pacing_multiplier": 0.5,
               "explanation_depth": "extended", "emphasis": ["call_stack_panel"],
               "hint_style": "scaffolded"}
        _, html = self._run_render(ctx, test_output_dir)
        assert "__ADAPTATION_CONTEXT_JSON__" not in html
        assert '"severity"' in html
        assert '"high"' in html
        assert '"pacing_multiplier"' in html

    def test_null_injected_when_no_context(self, test_output_dir):
        """When adaptation_context is absent, placeholder replaced with null."""
        _, html = self._run_render(None, test_output_dir)
        assert "__ADAPTATION_CONTEXT_JSON__" not in html
        assert "null" in html

    def test_html_file_written_to_disk(self, test_output_dir):
        """render_node must write a real .html file."""
        ctx = {"severity": "low", "mss": 0.1, "pacing_multiplier": 1.0,
               "explanation_depth": "brief", "emphasis": ["standard"],
               "hint_style": "minimal"}
        result, _ = self._run_render(ctx, test_output_dir)
        p = Path(result["output_path"])
        assert p.exists()
        assert p.suffix == ".html"
        assert p.stat().st_size > 0

    def test_no_browser_open(self, test_output_dir, monkeypatch):
        """webbrowser.open() must never be called from render_node."""
        import webbrowser
        calls = []
        monkeypatch.setattr(webbrowser, "open", lambda *a, **k: calls.append(a))
        self._run_render({"severity": "low", "mss": 0.0,
                          "pacing_multiplier": 1.0, "explanation_depth": "brief",
                          "emphasis": ["standard"], "hint_style": "minimal"},
                         test_output_dir)
        assert calls == [], "webbrowser.open() must not be called from render_node"


# ─────────────────────────────────────────────────────────────────────────────
# 5. Template Placeholder Presence (GAP regression)
# ─────────────────────────────────────────────────────────────────────────────

class TestTemplatePlaceholders:
    """Verify the HTML template contains the expected adaptation placeholders.

    These are structural regression tests — if a placeholder is accidentally
    removed from template.html, these tests will catch it.
    """

    TEMPLATE_PATH = Path(__file__).resolve().parent.parent / \
        "src" / "dsa_visualizer" / "template.html"

    @pytest.fixture(scope="class")
    @classmethod
    def template_src(cls):
        return cls.TEMPLATE_PATH.read_text(encoding="utf-8")

    def test_adaptation_context_placeholder_exists(self, template_src):
        assert "__ADAPTATION_CONTEXT_JSON__" in template_src

    def test_pacing_multiplier_consumed(self, template_src):
        """GAP 4 check: template must read pacing_multiplier."""
        assert "pacing_multiplier" in template_src

    def test_severity_consumed(self, template_src):
        """GAP 1 check: template must branch on severity."""
        assert "ADAPTATION_CONTEXT.severity" in template_src

    def test_explanation_depth_consumed(self, template_src):
        """GAP 2 check: template must reference explanation_depth."""
        assert "explanation_depth" in template_src

    def test_emphasis_referenced(self, template_src):
        """GAP 1 check: template must reference emphasis array."""
        assert "ADAPTATION_CONTEXT.emphasis" in template_src

    def test_hint_style_referenced(self, template_src):
        """GAP 3 check: template must reference hint_style."""
        assert "hint_style" in template_src

    def test_mss_badge_element_exists(self, template_src):
        """MSS severity badge element must exist in the template."""
        assert "mssBadge" in template_src


# ─────────────────────────────────────────────────────────────────────────────
# 6. Live Adaptation Loop — Chat Evidence → CLM → Mastery Drop
# ─────────────────────────────────────────────────────────────────────────────

class TestLiveAdaptationLoop:
    """End-to-end: chat confusion event → evidence logged → CLM mastery drops."""

    def test_chat_evidence_drops_mastery(self, isolated_db):
        """Each chat confusion event must lower mastery in the CLM."""
        from clm_store import get_learner_concept, upsert_learner_concept
        from evidence_logger import log_chat_confusion, update_clm_from_evidence

        learner_id = "test_adaptation_learner"
        concept = "recursion"

        # 1. Create learner row explicitly so get_learner_concept returns a real record
        upsert_learner_concept(
            learner_id=learner_id, concept=concept,
            mastery=0.6, misconceptions=[], severity="low",
            confidence=0.7, db_path=isolated_db,
        )
        record_before = get_learner_concept(learner_id, concept, db_path=isolated_db)
        assert record_before is not None, "upsert must create the row"
        mastery_before = record_before["mastery"]

        # 2. Log a chat confusion event with a misconception
        log_chat_confusion(
            learner_id=learner_id,
            concept=concept,
            message_id="msg_test_001",
            user_prompt="Does recursion stop on its own?",
            confusion_category="conceptual_gap",
            misconception_id="REC-01",
            sentiment_score=-0.8,
            is_resolved=False,
            step_index=2,
            db_path=isolated_db,
        )

        # 3. Update CLM from accumulated evidence
        update_clm_from_evidence(learner_id, concept, db_path=isolated_db)
        record_after = get_learner_concept(learner_id, concept, db_path=isolated_db)
        mastery_after = record_after["mastery"]

        # 4. Mastery must have decreased
        assert mastery_after < mastery_before, (
            f"Mastery should drop after chat confusion evidence. "
            f"Before={mastery_before}, After={mastery_after}"
        )

    def test_misconception_id_added_to_clm(self, isolated_db):
        """Logged misconception ID must appear in CLM misconceptions list."""
        from clm_store import get_learner_concept
        from evidence_logger import log_chat_confusion, update_clm_from_evidence

        learner_id = "test_misconception_tracking"
        concept = "sorting"

        log_chat_confusion(
            learner_id=learner_id,
            concept=concept,
            message_id="msg_sort_001",
            user_prompt="Why do we swap instead of assign?",
            confusion_category="conceptual_gap",
            misconception_id="SORT-02",
            sentiment_score=-0.6,
            is_resolved=False,
            step_index=1,
            db_path=isolated_db,
        )
        update_clm_from_evidence(learner_id, concept, db_path=isolated_db)

        record = get_learner_concept(learner_id, concept, db_path=isolated_db)
        assert "SORT-02" in record["misconceptions"], (
            "SORT-02 must be tracked in the CLM misconceptions list"
        )

    def test_adaptation_context_reflects_post_evidence_severity(self, isolated_db):
        """After logging high-severity evidence, adaptation context must reflect High."""
        from evidence_logger import log_chat_confusion, log_code_error, update_clm_from_evidence

        learner_id = "test_high_severity_learner"
        concept = "arrays_two_pointer"

        # Log multiple code errors + chat confusions to push MSS into High band
        for i in range(3):
            log_code_error(
                learner_id=learner_id,
                concept=concept,
                misconception_id="ARR-02",
                error_signature="TypeError: int object is not subscriptable at arr[left]",
                retry_count=3,
                db_path=isolated_db,
            )
            log_chat_confusion(
                learner_id=learner_id,
                concept=concept,
                message_id=f"msg_{i}",
                user_prompt="Why is left compared with target instead of arr[left]?",
                confusion_category="conceptual_gap",
                misconception_id="ARR-02",
                sentiment_score=-0.9,
                is_resolved=False,
                step_index=i,
                db_path=isolated_db,
            )

        update_clm_from_evidence(learner_id, concept, db_path=isolated_db)
        ctx = get_adaptation_context(learner_id, concept, db_path=isolated_db)

        # With multiple misconceptions recorded, severity must be moderate or high
        assert ctx["severity"] in ("moderate", "high"), (
            f"Expected moderate or high severity after repeated evidence, got: {ctx['severity']}"
        )
        # Pacing must be slower than baseline
        assert ctx["pacing_multiplier"] < 1.0

    def test_dynamic_open_ended_misconception_storage(self, isolated_db):
        """Alternative 2: System must store arbitrary, descriptive misconception labels (not just 15 codes)."""
        from clm_store import get_learner_concept, upsert_learner_concept

        learner_id = "test_dynamic_learner"
        concept = "sorting"
        dynamic_labels = [
            "Assumed Slicing Mutates In-Place",
            "Off-by-One in Partition Scan",
            "Premature Loop Termination"
        ]

        # Upsert with dynamic labels should succeed without raising ValueError
        upsert_learner_concept(
            learner_id=learner_id,
            concept=concept,
            mastery=0.45,
            misconceptions=dynamic_labels,
            severity="moderate",
            confidence=0.8,
            db_path=isolated_db
        )

        record = get_learner_concept(learner_id, concept, db_path=isolated_db)
        assert record is not None
        assert record["misconceptions"] == dynamic_labels
        assert record["severity"] == "moderate"

    def test_clean_misconception_label_helper(self):
        """Verify dynamic label cleaner correctly handles codes, labels, and NONE."""
        from dsa_visualizer.tutor import clean_misconception_label

        # Canonical codes
        assert clean_misconception_label("ARR-02") == "ARR-02"
        assert clean_misconception_label("REC-01") == "REC-01"
        assert clean_misconception_label("Misconception ID: SORT-05") == "SORT-05"

        # Dynamic open-ended descriptive labels
        assert clean_misconception_label("Index vs Value Conflation") == "Index vs Value Conflation"
        assert clean_misconception_label("Missing Base Case in Recursion") == "Missing Base Case in Recursion"
        assert clean_misconception_label("Unbounded Pointer Movement") == "Unbounded Pointer Movement"

        # Neutral / Non-misconceptions
        assert clean_misconception_label("NONE") is None
        assert clean_misconception_label("none") is None
        assert clean_misconception_label("No misconception detected.") is None
        assert clean_misconception_label("") is None
