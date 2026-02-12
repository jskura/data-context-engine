"""Confidence calibration across extraction strategies."""


class ConfidenceCalibrator:
    """
    Calibrates confidence scores across strategies to a comparable range.

    Each strategy has different raw score distributions. The calibrator
    normalizes them so a confidence of 0.85 means roughly the same thing
    regardless of which strategy produced it.
    """

    def calibrate_regex(self, raw: float) -> float:
        """Regex scores are already well-tuned. No change."""
        return raw

    def calibrate_embedding(self, raw_similarity: float) -> float:
        """
        Map embedding similarity [0.3, 0.95] -> [0.50, 0.95].

        Linear transformation: calibrated = 0.5 + 0.45 * (raw - 0.3) / 0.65
        """
        if raw_similarity <= 0.3:
            return 0.5
        if raw_similarity >= 0.95:
            return 0.95
        return 0.5 + 0.45 * (raw_similarity - 0.3) / 0.65

    def calibrate_llm_hybrid(
        self,
        llm_confidence: float,
        grounding_score: float | None,
        llm_weight: float = 0.6,
        embedding_weight: float = 0.4,
    ) -> float:
        """
        Fuse LLM confidence with grounding score, then calibrate.

        fused = llm_weight * llm + embedding_weight * grounding
        calibrated = linear map of fused to [0.50, 0.95]
        """
        ground = grounding_score if grounding_score is not None else 0.5
        fused = llm_weight * llm_confidence + embedding_weight * ground

        # Calibrate fused [0.3, 1.0] -> [0.50, 0.95]
        if fused <= 0.3:
            return 0.5
        if fused >= 1.0:
            return 0.95
        return 0.5 + 0.45 * (fused - 0.3) / 0.7
