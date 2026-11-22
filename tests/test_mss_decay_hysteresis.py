"""P7 — recency decay and band hysteresis for the MSS.

Contract:
- ``decay_weight`` halves every ``DECAY_HALF_LIFE_DAYS`` and never exceeds 1;
- old evidence produces a lower MSS than fresh evidence with the same shape;
- a band move needs to clear a higher bar than the plain band boundary, and a
  band drop needs to clear a lower one, so one extra event cannot flicker it.
"""

from datetime import datetime, timedelta, timezone
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from clm_store import get_learner_concept, upsert_learner_concept
from evidence_logger import (
    DECAY_HALF_LIFE_DAYS,
    decay_weight,
    log_chat_confusion,
    log_code_error,
    log_viz_hesitation,
    update_clm_from_evidence,
)
from mss_engine import severity_band, severity_band_hysteresis


def _iso(days_ago: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat()


class TestDecayWeight:
    def test_missing_or_malformed_timestamp_is_treated_as_fresh(self):
        assert decay_weight(None) == 1.0
        assert decay_weight("") == 1.0
        assert decay_weight("not-a-timestamp") == 1.0

    def test_fresh_timestamp_is_one(self):
        assert decay_weight(datetime.now(timezone.utc).isoformat()) == pytest.approx(1.0, abs=1e-4)

    def test_half_life_halves_the_weight(self):
        now = datetime.now(timezone.utc)
        half = decay_weight(
            (now - timedelta(days=DECAY_HALF_LIFE_DAYS)).isoformat(), now=now
        )
        full = decay_weight(
            (now - timedelta(days=2 * DECAY_HALF_LIFE_DAYS)).isoformat(), now=now
        )
        assert half == pytest.approx(0.5, abs=1e-4)
        assert full == pytest.approx(0.25, abs=1e-4)

    def test_future_timestamp_never_exceeds_one(self):
        now = datetime.now(timezone.utc)
        future = (now + timedelta(days=3)).isoformat()
        assert decay_weight(future, now=now) == 1.0

    def test_naive_timestamp_is_read_as_utc(self):
        now = datetime.now(timezone.utc)
        naive = (now - timedelta(days=DECAY_HALF_LIFE_DAYS)).replace(tzinfo=None).isoformat()
        assert decay_weight(naive, now=now) == pytest.approx(0.5, abs=1e-4)

    def test_custom_half_life(self):
        now = datetime.now(timezone.utc)
        one_day = (now - timedelta(days=1)).isoformat()
        assert decay_weight(one_day, now=now, half_life_days=1.0) == pytest.approx(0.5, abs=1e-4)
        # Non-positive half-life disables decay instead of dividing by zero.
        assert decay_weight(one_day, now=now, half_life_days=0) == 1.0


class TestDecayInTheLiveLoop:
    def test_old_code_errors_decay_out_of_the_moderate_band(self, tmp_path):
        fresh_db = str(tmp_path / "fresh.db")
        old_db = str(tmp_path / "old.db")

        for db, timestamp in ((fresh_db, None), (old_db, _iso(30))):
            for _ in range(3):
                log_code_error(
                    learner_id="decay-learner",
                    concept="recursion",
                    misconception_id="REC-01",
                    error_signature="missing base case",
                    retry_count=3,
                    timestamp=timestamp,
                    db_path=db,
                )

        fresh = update_clm_from_evidence("decay-learner", "recursion", db_path=fresh_db)
        old = update_clm_from_evidence("decay-learner", "recursion", db_path=old_db)

        assert fresh["severity"] == "moderate"  # 0.35 MSS
        assert old["severity"] == "low"  # 30 days -> ~5% of the weight
        # A lower MSS means a smaller confidence penalty, not a bigger one.
        assert old["confidence"] > fresh["confidence"]

    def test_decay_never_increases_severity_with_age(self, tmp_path):
        """Aging the same evidence must not push the band up (the old
        raw-count heuristic could flip a decayed value back into the
        normalized branch)."""
        bands = []
        for days in (0, 1, 3, 7, 14, 30):
            db = str(tmp_path / f"age_{days}.db")
            log_code_error(
                learner_id="monotonic-learner",
                concept="recursion",
                misconception_id="REC-01",
                error_signature="missing base case",
                retry_count=3,
                timestamp=_iso(days),
                db_path=db,
            )
            state = update_clm_from_evidence(
                "monotonic-learner", "recursion", db_path=db
            )
            bands.append(state["severity"])

        order = {"low": 0, "moderate": 1, "high": 2}
        for older, newer in zip(bands[1:], bands[:-1]):
            assert order[older] <= order[newer], bands
        assert bands[0] == "moderate"
        assert bands[-1] == "low"


class TestBandHysteresis:
    @pytest.mark.parametrize(
        "mss, previous, expected",
        [
            # Rising: needs >= 0.36 from low, >= 0.70 from moderate.
            (0.35, "low", "low"),
            (0.36, "low", "moderate"),
            (0.68, "moderate", "moderate"),
            (0.70, "moderate", "high"),
            # Falling: needs < 0.64 from high, < 0.30 from moderate.
            (0.65, "high", "high"),
            (0.63, "high", "moderate"),
            (0.32, "moderate", "moderate"),
            (0.29, "moderate", "low"),
            # No previous band (or garbage) -> plain bands.
            (0.50, None, "moderate"),
            (0.50, "", "moderate"),
            (0.50, "bogus", "moderate"),
            (0.50, "moderate", "moderate"),
        ],
    )
    def test_thresholds(self, mss, previous, expected):
        assert severity_band_hysteresis(mss, previous) == expected

    def test_plain_band_boundaries_are_unchanged(self):
        assert severity_band(0.33) == "low"
        assert severity_band(0.34) == "moderate"
        assert severity_band(0.66) == "moderate"
        assert severity_band(0.67) == "high"

    def test_small_rise_does_not_move_a_low_learner(self, tmp_path):
        db = str(tmp_path / "hyst_up.db")
        upsert_learner_concept(
            learner_id="hyst-learner",
            concept="recursion",
            mastery=0.6,
            misconceptions=[],
            severity="low",
            confidence=0.6,
            db_path=db,
        )
        # retry_count=3 -> MSS 0.35 (plain band would say "moderate").
        log_code_error(
            learner_id="hyst-learner",
            concept="recursion",
            misconception_id="REC-01",
            error_signature="missing base case",
            retry_count=3,
            db_path=db,
        )
        state = update_clm_from_evidence("hyst-learner", "recursion", db_path=db)
        assert state["severity"] == "low"

        # One extra signal lifts the MSS to 0.38 -> clears the 0.36 bar.
        log_viz_hesitation(
            learner_id="hyst-learner",
            concept="recursion",
            event_type="dwell",
            step_index=0,
            dwell_time_ms=1000,
            db_path=db,
        )
        state = update_clm_from_evidence("hyst-learner", "recursion", db_path=db)
        assert state["severity"] == "moderate"

    def test_small_drop_does_not_move_a_moderate_learner(self, tmp_path):
        db = str(tmp_path / "hyst_down.db")
        upsert_learner_concept(
            learner_id="hyst-learner",
            concept="recursion",
            mastery=0.6,
            misconceptions=[],
            severity="moderate",
            confidence=0.6,
            db_path=db,
        )
        # code(2 retries) = 0.233 + viz(2500 ms) = 0.075 -> MSS ~0.308.
        # Plain banding says "low", but the 0.30 drop bar holds the band.
        log_code_error(
            learner_id="hyst-learner",
            concept="recursion",
            misconception_id="REC-01",
            error_signature="missing base case",
            retry_count=2,
            db_path=db,
        )
        log_viz_hesitation(
            learner_id="hyst-learner",
            concept="recursion",
            event_type="dwell",
            step_index=0,
            dwell_time_ms=2500,
            db_path=db,
        )
        state = update_clm_from_evidence("hyst-learner", "recursion", db_path=db)
        assert state["severity"] == "moderate"

    def test_drop_below_the_lower_bar_moves_the_band(self, tmp_path):
        db = str(tmp_path / "hyst_drop.db")
        upsert_learner_concept(
            learner_id="hyst-learner",
            concept="recursion",
            mastery=0.6,
            misconceptions=[],
            severity="moderate",
            confidence=0.6,
            db_path=db,
        )
        # code(2 retries) = 0.233 + viz(1500 ms) = 0.045 -> MSS ~0.278.
        log_code_error(
            learner_id="hyst-learner",
            concept="recursion",
            misconception_id="REC-01",
            error_signature="missing base case",
            retry_count=2,
            db_path=db,
        )
        log_viz_hesitation(
            learner_id="hyst-learner",
            concept="recursion",
            event_type="dwell",
            step_index=0,
            dwell_time_ms=1500,
            db_path=db,
        )
        state = update_clm_from_evidence("hyst-learner", "recursion", db_path=db)
        assert state["severity"] == "low"

    def test_persisted_band_is_reused_on_the_next_update(self, tmp_path):
        db = str(tmp_path / "hyst_persist.db")
        upsert_learner_concept(
            learner_id="hyst-learner",
            concept="recursion",
            mastery=0.6,
            misconceptions=[],
            severity="low",
            confidence=0.6,
            db_path=db,
        )
        log_code_error(
            learner_id="hyst-learner",
            concept="recursion",
            misconception_id="REC-01",
            error_signature="missing base case",
            retry_count=3,
            db_path=db,
        )
        first = update_clm_from_evidence("hyst-learner", "recursion", db_path=db)
        second = update_clm_from_evidence("hyst-learner", "recursion", db_path=db)
        assert first["severity"] == "low"
        assert second["severity"] == "low"
        assert get_learner_concept("hyst-learner", "recursion", db_path=db)["severity"] == "low"
