"""Tests for confidence calibration."""

import pytest

from knowledge_extraction.context.extraction_strategies.calibration import (
    ConfidenceCalibrator,
)


class TestConfidenceCalibrator:
    def setup_method(self):
        self.cal = ConfidenceCalibrator()

    # Regex calibration
    def test_regex_passthrough(self):
        assert self.cal.calibrate_regex(0.85) == 0.85
        assert self.cal.calibrate_regex(0.0) == 0.0
        assert self.cal.calibrate_regex(1.0) == 1.0

    # Embedding calibration
    def test_embedding_low_floor(self):
        assert self.cal.calibrate_embedding(0.0) == 0.5
        assert self.cal.calibrate_embedding(0.3) == 0.5

    def test_embedding_high_cap(self):
        assert self.cal.calibrate_embedding(0.95) == 0.95
        assert self.cal.calibrate_embedding(1.0) == 0.95

    def test_embedding_midrange(self):
        result = self.cal.calibrate_embedding(0.625)
        assert 0.7 < result < 0.8

    def test_embedding_monotonic(self):
        """Higher similarity should give higher calibrated score."""
        prev = 0.0
        for raw in [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]:
            calibrated = self.cal.calibrate_embedding(raw)
            assert calibrated >= prev
            prev = calibrated

    # LLM hybrid calibration
    def test_llm_hybrid_both_high(self):
        result = self.cal.calibrate_llm_hybrid(0.9, 0.9)
        assert result > 0.85

    def test_llm_hybrid_both_low(self):
        result = self.cal.calibrate_llm_hybrid(0.2, 0.2)
        assert result == 0.5

    def test_llm_hybrid_none_grounding(self):
        """When grounding_score is None, use 0.5 as default."""
        result = self.cal.calibrate_llm_hybrid(0.8, None)
        # fused = 0.6 * 0.8 + 0.4 * 0.5 = 0.68
        assert 0.7 < result < 0.8

    def test_llm_hybrid_high_llm_low_ground(self):
        result = self.cal.calibrate_llm_hybrid(0.95, 0.2)
        # fused = 0.6 * 0.95 + 0.4 * 0.2 = 0.65
        assert 0.7 < result < 0.8

    def test_llm_hybrid_max_cap(self):
        result = self.cal.calibrate_llm_hybrid(1.0, 1.0)
        assert result == 0.95
