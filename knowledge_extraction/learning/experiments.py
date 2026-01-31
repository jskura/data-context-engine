"""
A/B Path Testing (Experiments) for Adaptive Learning.

This module implements evolutionary improvement through experiments:
1. Define path selection variants
2. Randomly assign traffic to variants
3. Track success metrics
4. Determine winner with statistical significance
"""

import logging
import math
import random
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from ..core.storage_adapter import GraphStorageAdapter

from .models import (
    Experiment,
    ExperimentConfig,
    ExperimentResult,
    ExperimentStatus,
    ExperimentVariant,
)

logger = logging.getLogger(__name__)


class PathExperiments:
    """
    A/B testing framework for path selection strategies.

    Enables evolutionary improvement by:
    1. Testing alternative path selection algorithms
    2. Comparing different weight configurations
    3. Evaluating new heuristics before full rollout
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: Optional[ExperimentConfig] = None,
    ):
        """
        Initialize the experiments manager.

        Args:
            storage: Graph storage adapter
            config: Experiment configuration
        """
        self._storage = storage
        self._config = config or ExperimentConfig()

        # Active experiments
        self._experiments: Dict[str, Experiment] = {}

        # User -> experiment assignments (for consistent experience)
        self._user_assignments: Dict[str, Dict[str, str]] = {}  # user_id -> {exp_id -> variant_id}

    async def create_experiment(
        self,
        name: str,
        description: str,
        hypothesis: str,
        metric_name: str,
        control_config: Dict[str, Any],
        treatment_config: Dict[str, Any],
        traffic_split: float = 0.5,
        min_samples: Optional[int] = None,
        max_duration_days: Optional[int] = None,
    ) -> Experiment:
        """
        Create a new A/B experiment.

        Args:
            name: Experiment name
            description: What we're testing
            hypothesis: Expected outcome
            metric_name: Primary metric to evaluate
            control_config: Configuration for control variant
            treatment_config: Configuration for treatment variant
            traffic_split: Percentage of traffic for treatment (0.0-1.0)
            min_samples: Minimum samples per variant
            max_duration_days: Maximum experiment duration

        Returns:
            Created Experiment
        """
        # Check concurrent experiment limit
        active_count = sum(
            1 for exp in self._experiments.values()
            if exp.status == ExperimentStatus.RUNNING
        )
        if active_count >= self._config.max_concurrent_experiments:
            raise ValueError(
                f"Maximum concurrent experiments ({self._config.max_concurrent_experiments}) reached"
            )

        experiment_id = str(uuid.uuid4())

        control = ExperimentVariant(
            variant_id=f"{experiment_id}_control",
            name="control",
            description="Current production behavior",
            config=control_config,
            traffic_percentage=1.0 - traffic_split,
        )

        treatment = ExperimentVariant(
            variant_id=f"{experiment_id}_treatment",
            name="treatment",
            description="New behavior being tested",
            config=treatment_config,
            traffic_percentage=traffic_split,
        )

        experiment = Experiment(
            experiment_id=experiment_id,
            name=name,
            description=description,
            status=ExperimentStatus.DRAFT,
            hypothesis=hypothesis,
            metric_name=metric_name,
            control=control,
            treatment=treatment,
            min_sample_size=min_samples or self._config.default_min_samples,
            max_duration_days=max_duration_days or self._config.default_max_duration_days,
        )

        self._experiments[experiment_id] = experiment

        # Persist to Neo4j
        await self._persist_experiment(experiment)

        logger.info(f"Created experiment: {name} ({experiment_id})")

        return experiment

    async def start_experiment(self, experiment_id: str) -> Experiment:
        """
        Start a draft experiment.

        Args:
            experiment_id: ID of experiment to start

        Returns:
            Updated Experiment
        """
        if experiment_id not in self._experiments:
            raise ValueError(f"Experiment not found: {experiment_id}")

        experiment = self._experiments[experiment_id]

        if experiment.status != ExperimentStatus.DRAFT:
            raise ValueError(f"Can only start DRAFT experiments, current: {experiment.status}")

        experiment.status = ExperimentStatus.RUNNING
        experiment.started_at = datetime.utcnow()

        await self._update_experiment_status(experiment)

        logger.info(f"Started experiment: {experiment.name}")

        return experiment

    async def pause_experiment(self, experiment_id: str) -> Experiment:
        """Pause a running experiment."""
        if experiment_id not in self._experiments:
            raise ValueError(f"Experiment not found: {experiment_id}")

        experiment = self._experiments[experiment_id]
        experiment.status = ExperimentStatus.PAUSED

        await self._update_experiment_status(experiment)

        return experiment

    async def complete_experiment(
        self,
        experiment_id: str,
        winner: Optional[str] = None,
    ) -> Experiment:
        """
        Complete an experiment and record results.

        Args:
            experiment_id: ID of experiment to complete
            winner: Optional manual winner selection

        Returns:
            Completed Experiment
        """
        if experiment_id not in self._experiments:
            raise ValueError(f"Experiment not found: {experiment_id}")

        experiment = self._experiments[experiment_id]

        # Evaluate results if not manually specified
        if winner is None:
            result = await self.evaluate_experiment(experiment_id)
            winner = result.winner

        experiment.status = ExperimentStatus.COMPLETED
        experiment.completed_at = datetime.utcnow()
        experiment.winner = winner

        await self._update_experiment_status(experiment)

        logger.info(f"Completed experiment: {experiment.name}, winner: {winner}")

        return experiment

    async def suggest_path(
        self,
        source_id: str,
        target_id: str,
        user_id: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], Optional[str]]:
        """
        Suggest a path with experiment assignment.

        Returns the path configuration to use and experiment tracking ID.

        Args:
            source_id: Source entity ID
            target_id: Target entity ID
            user_id: Optional user ID for consistent assignment

        Returns:
            Tuple of (config_to_use, experiment_tracking_id)
        """
        # Get active experiments
        active_experiments = [
            exp for exp in self._experiments.values()
            if exp.status == ExperimentStatus.RUNNING
        ]

        if not active_experiments:
            return {}, None

        # For simplicity, use first active experiment
        # In production, could select based on targeting rules
        experiment = active_experiments[0]

        # Determine variant assignment
        variant = self._assign_variant(experiment, user_id)

        # Return config for assigned variant
        if variant.name == "control":
            return experiment.control.config, f"{experiment.experiment_id}:{variant.variant_id}"
        else:
            return experiment.treatment.config, f"{experiment.experiment_id}:{variant.variant_id}"

    async def record_outcome(
        self,
        experiment_tracking_id: str,
        success: bool,
        latency_ms: int,
    ) -> None:
        """
        Record the outcome of a path selection.

        Args:
            experiment_tracking_id: Tracking ID from suggest_path
            success: Whether the path was successful
            latency_ms: Latency in milliseconds
        """
        if not experiment_tracking_id or ":" not in experiment_tracking_id:
            return

        experiment_id, variant_id = experiment_tracking_id.split(":", 1)

        if experiment_id not in self._experiments:
            return

        experiment = self._experiments[experiment_id]

        # Update appropriate variant
        if variant_id == experiment.control.variant_id:
            variant = experiment.control
        elif variant_id == experiment.treatment.variant_id:
            variant = experiment.treatment
        else:
            return

        variant.sample_count += 1
        if success:
            variant.success_count += 1
        variant.total_latency_ms += latency_ms
        variant.avg_latency_ms = variant.total_latency_ms / variant.sample_count

        # Check if experiment should be auto-completed
        if experiment.has_sufficient_samples():
            result = await self.evaluate_experiment(experiment_id)
            if result.is_significant:
                await self.complete_experiment(experiment_id, result.winner)

    async def evaluate_experiment(
        self,
        experiment_id: str,
    ) -> ExperimentResult:
        """
        Evaluate experiment results for statistical significance.

        Uses two-proportion z-test for comparing success rates.

        Args:
            experiment_id: ID of experiment to evaluate

        Returns:
            ExperimentResult with statistical analysis
        """
        if experiment_id not in self._experiments:
            raise ValueError(f"Experiment not found: {experiment_id}")

        experiment = self._experiments[experiment_id]
        control = experiment.control
        treatment = experiment.treatment

        # Calculate success rates
        control_rate = control.success_rate
        treatment_rate = treatment.success_rate

        # Calculate p-value using two-proportion z-test
        p_value = self._calculate_p_value(
            control.success_count, control.sample_count,
            treatment.success_count, treatment.sample_count,
        )

        # Determine significance
        is_significant = p_value < experiment.significance_level

        # Calculate relative improvement
        if control_rate > 0:
            relative_improvement = (treatment_rate - control_rate) / control_rate
        else:
            relative_improvement = 0.0 if treatment_rate == 0 else float('inf')

        # Calculate confidence interval for difference
        ci_low, ci_high = self._calculate_confidence_interval(
            control.success_count, control.sample_count,
            treatment.success_count, treatment.sample_count,
            experiment.significance_level,
        )

        # Determine winner
        winner = None
        if is_significant:
            if treatment_rate > control_rate:
                winner = "treatment"
            elif control_rate > treatment_rate:
                winner = "control"

        # Generate recommendation
        if not is_significant:
            if control.sample_count < experiment.min_sample_size:
                recommendation = "Continue experiment to gather more samples"
            else:
                recommendation = "No significant difference detected. Consider continuing or concluding as inconclusive."
        elif winner == "treatment":
            recommendation = f"Treatment shows {relative_improvement:.1%} improvement. Consider rolling out."
        else:
            recommendation = "Control performs better. Do not roll out treatment."

        # Update experiment with results
        experiment.p_value = p_value
        experiment.effect_size = relative_improvement

        return ExperimentResult(
            experiment_id=experiment_id,
            evaluated_at=datetime.utcnow(),
            control_samples=control.sample_count,
            treatment_samples=treatment.sample_count,
            control_success_rate=control_rate,
            treatment_success_rate=treatment_rate,
            control_avg_latency=control.avg_latency_ms,
            treatment_avg_latency=treatment.avg_latency_ms,
            p_value=p_value,
            is_significant=is_significant,
            confidence_interval=(ci_low, ci_high),
            relative_improvement=relative_improvement,
            winner=winner,
            recommendation=recommendation,
        )

    async def get_active_experiments(self) -> List[Experiment]:
        """Get all active (running) experiments."""
        return [
            exp for exp in self._experiments.values()
            if exp.status == ExperimentStatus.RUNNING
        ]

    async def get_experiment(self, experiment_id: str) -> Optional[Experiment]:
        """Get experiment by ID."""
        return self._experiments.get(experiment_id)

    async def get_all_experiments(
        self,
        status: Optional[ExperimentStatus] = None,
    ) -> List[Experiment]:
        """Get all experiments, optionally filtered by status."""
        experiments = list(self._experiments.values())

        if status:
            experiments = [exp for exp in experiments if exp.status == status]

        return experiments

    def _assign_variant(
        self,
        experiment: Experiment,
        user_id: Optional[str],
    ) -> ExperimentVariant:
        """
        Assign a user to an experiment variant.

        Uses consistent hashing for users, random for anonymous.
        """
        # Check for existing assignment
        if user_id and user_id in self._user_assignments:
            if experiment.experiment_id in self._user_assignments[user_id]:
                variant_id = self._user_assignments[user_id][experiment.experiment_id]
                if variant_id == experiment.control.variant_id:
                    return experiment.control
                else:
                    return experiment.treatment

        # Determine assignment based on traffic split
        if user_id:
            # Consistent hash for logged-in users
            hash_val = hash(f"{user_id}:{experiment.experiment_id}") % 100
            in_treatment = hash_val < (experiment.treatment.traffic_percentage * 100)
        else:
            # Random for anonymous
            in_treatment = random.random() < experiment.treatment.traffic_percentage

        variant = experiment.treatment if in_treatment else experiment.control

        # Store assignment
        if user_id:
            if user_id not in self._user_assignments:
                self._user_assignments[user_id] = {}
            self._user_assignments[user_id][experiment.experiment_id] = variant.variant_id

        return variant

    def _calculate_p_value(
        self,
        success_a: int, n_a: int,
        success_b: int, n_b: int,
    ) -> float:
        """
        Calculate p-value using two-proportion z-test.

        Args:
            success_a: Successes in group A (control)
            n_a: Total samples in group A
            success_b: Successes in group B (treatment)
            n_b: Total samples in group B

        Returns:
            Two-tailed p-value
        """
        if n_a == 0 or n_b == 0:
            return 1.0

        p_a = success_a / n_a
        p_b = success_b / n_b

        # Pooled proportion
        p_pooled = (success_a + success_b) / (n_a + n_b)

        if p_pooled == 0 or p_pooled == 1:
            return 1.0

        # Standard error
        se = math.sqrt(p_pooled * (1 - p_pooled) * (1/n_a + 1/n_b))

        if se == 0:
            return 1.0

        # Z-statistic
        z = (p_b - p_a) / se

        # Two-tailed p-value (approximate using normal CDF)
        p_value = 2 * (1 - self._normal_cdf(abs(z)))

        return p_value

    def _calculate_confidence_interval(
        self,
        success_a: int, n_a: int,
        success_b: int, n_b: int,
        alpha: float,
    ) -> Tuple[float, float]:
        """Calculate confidence interval for difference in proportions."""
        if n_a == 0 or n_b == 0:
            return (0.0, 0.0)

        p_a = success_a / n_a
        p_b = success_b / n_b
        diff = p_b - p_a

        # Standard error for difference
        se = math.sqrt(
            (p_a * (1 - p_a) / n_a) + (p_b * (1 - p_b) / n_b)
        )

        # Z-score for confidence level
        z = self._normal_ppf(1 - alpha / 2)

        margin = z * se

        return (diff - margin, diff + margin)

    def _normal_cdf(self, x: float) -> float:
        """Approximate normal CDF using error function."""
        return 0.5 * (1 + math.erf(x / math.sqrt(2)))

    def _normal_ppf(self, p: float) -> float:
        """Approximate normal PPF (inverse CDF) for common values."""
        # Approximate for common confidence levels
        if p >= 0.99:
            return 2.576
        elif p >= 0.975:
            return 1.96
        elif p >= 0.95:
            return 1.645
        elif p >= 0.9:
            return 1.282
        else:
            # Rough approximation using Abramowitz and Stegun
            t = math.sqrt(-2 * math.log(1 - p))
            c0, c1, c2 = 2.515517, 0.802853, 0.010328
            d1, d2, d3 = 1.432788, 0.189269, 0.001308
            return t - (c0 + c1*t + c2*t*t) / (1 + d1*t + d2*t*t + d3*t*t*t)

    async def _persist_experiment(self, experiment: Experiment) -> None:
        """Persist experiment to Neo4j."""
        query = """
        CREATE (e:Experiment {
            experiment_id: $experiment_id,
            name: $name,
            description: $description,
            status: $status,
            hypothesis: $hypothesis,
            metric_name: $metric_name,
            created_at: datetime($created_at),
            min_sample_size: $min_sample_size,
            max_duration_days: $max_duration_days
        })
        """
        try:
            self._storage.query(query, {
                "experiment_id": experiment.experiment_id,
                "name": experiment.name,
                "description": experiment.description,
                "status": experiment.status.value,
                "hypothesis": experiment.hypothesis,
                "metric_name": experiment.metric_name,
                "created_at": experiment.created_at.isoformat(),
                "min_sample_size": experiment.min_sample_size,
                "max_duration_days": experiment.max_duration_days,
            })
        except Exception as e:
            logger.warning(f"Failed to persist experiment: {e}")

    async def _update_experiment_status(self, experiment: Experiment) -> None:
        """Update experiment status in Neo4j."""
        query = """
        MATCH (e:Experiment {experiment_id: $experiment_id})
        SET e.status = $status,
            e.started_at = $started_at,
            e.completed_at = $completed_at,
            e.winner = $winner,
            e.p_value = $p_value
        """
        try:
            self._storage.query(query, {
                "experiment_id": experiment.experiment_id,
                "status": experiment.status.value,
                "started_at": experiment.started_at.isoformat() if experiment.started_at else None,
                "completed_at": experiment.completed_at.isoformat() if experiment.completed_at else None,
                "winner": experiment.winner,
                "p_value": experiment.p_value,
            })
        except Exception as e:
            logger.warning(f"Failed to update experiment status: {e}")
