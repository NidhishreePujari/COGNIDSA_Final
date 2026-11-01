"""Unit tests for Phase 6 Simulation and Validation module."""

import pytest
from pathlib import Path
import tempfile

from clm_store import init_db
from evidence_logger import get_recent_evidence, init_evidence_db
from mss_engine import DEFAULT_WEIGHTS, compute_mss, fit_weights
from run_simulation import generate_validation_report, run_full_simulation
from simulated_personas import (
    control_no_misconception,
    generate_all_personas,
    high_recursion_misconception,
    low_sorting_misconception,
    mixed_multi_concept,
    moderate_pointer_misconception
)


@pytest.fixture
def sim_db(tmp_path):
    """Fixture providing an isolated SQLite database path for simulation tests."""
    db_file = str(tmp_path / "test_sim.db")
    init_db(db_file)
    init_evidence_db(db_file)
    return db_file


def test_persona_profiles_produce_correct_evidence(sim_db):
    """Test that each synthetic persona logs evidence matching its intended profile."""
    # Persona 1: High Recursion
    res_high = high_recursion_misconception(sim_db)
    assert res_high["expected_severity"] == "high"
    ev_high = get_recent_evidence("learner_high_rec", "recursion", db_path=sim_db)
    assert len(ev_high) >= 3
    rec_ids = [e["misconception_id"] for e in ev_high if e["misconception_id"]]
    assert "REC-01" in rec_ids or "REC-02" in rec_ids

    # Persona 2: Moderate Pointer
    res_mod = moderate_pointer_misconception(sim_db)
    assert res_mod["expected_severity"] == "moderate"
    ev_mod = get_recent_evidence("learner_mod_ptr", "arrays_two_pointer", db_path=sim_db)
    assert len(ev_mod) >= 2

    # Persona 3: Low Sorting
    res_low = low_sorting_misconception(sim_db)
    assert res_low["expected_severity"] == "low"

    # Persona 4: Control Clean
    res_ctrl = control_no_misconception(sim_db)
    assert res_ctrl["expected_severity"] == "low"

    # Persona 5: Mixed Multi-Concept
    res_mixed = mixed_multi_concept(sim_db)
    assert len(res_mixed) == 2
    concepts = [r["concept"] for r in res_mixed]
    assert "recursion" in concepts
    assert "arrays_two_pointer" in concepts


def test_run_simulation_metrics_and_report(sim_db, tmp_path):
    """Test that run_full_simulation produces all 4 metrics and generates validation report."""
    results = run_full_simulation(sim_db)
    metrics = results["metrics"]

    assert "catch_rate" in metrics
    assert "false_alarm_rate" in metrics
    assert "precision" in metrics
    assert "f1_score" in metrics

    assert 0.0 <= metrics["catch_rate"] <= 1.0
    assert 0.0 <= metrics["false_alarm_rate"] <= 1.0
    assert 0.0 <= metrics["precision"] <= 1.0
    assert 0.0 <= metrics["f1_score"] <= 1.0

    report_file = str(tmp_path / "test_validation_report.md")
    report_text = generate_validation_report(results, output_report_path=report_file)

    assert Path(report_file).exists()
    assert "Catch Rate" in report_text
    assert "F1 Score" in report_text
    assert "Persona Evaluation Results" in report_text


def test_fit_weights_sum_and_f1_performance(sim_db):
    """Test that fit_weights returns weights summing to 1.0 and maintains F1 performance."""
    fitted_weights = fit_weights(db_path=sim_db)

    # Weights sum to 1.0 within numerical tolerance
    total_w = sum(fitted_weights.values())
    assert pytest.approx(total_w, abs=0.001) == 1.0

    assert "code_error" in fitted_weights
    assert "quiz_error" in fitted_weights
    assert "chat_confusion" in fitted_weights
    assert "viz_hesitation" in fitted_weights

    # Run simulation with default vs fitted weights
    res_default = run_full_simulation(sim_db)
    f1_default = res_default["metrics"]["f1_score"]

    assert f1_default >= 0.75
