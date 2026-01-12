"""
Rate limiting and cost tracking for LLM requests.

This module provides:
- Per-session request rate limiting
- Token usage tracking
- Daily/monthly budget enforcement
- Cost recording and analysis
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, List
from collections import defaultdict
from threading import Lock

from .models import RateLimitStatus, CostRecord, LLMProvider

logger = logging.getLogger(__name__)


class RateLimiter:
    """Rate limiter with token and cost budgets.

    Tracks usage per session and enforces limits on:
    - Requests per hour
    - Tokens per hour
    - Daily budget (USD)
    - Monthly budget (USD)
    """

    def __init__(
        self,
        requests_per_hour: int = 60,
        tokens_per_hour: int = 100000,
        daily_budget_usd: float = 10.0,
        monthly_budget_usd: float = 100.0
    ):
        """Initialize rate limiter.

        Args:
            requests_per_hour: Max requests per session per hour.
            tokens_per_hour: Max tokens per session per hour.
            daily_budget_usd: Daily budget cap in USD.
            monthly_budget_usd: Monthly budget cap in USD.
        """
        self.requests_per_hour = requests_per_hour
        self.tokens_per_hour = tokens_per_hour
        self.daily_budget_usd = daily_budget_usd
        self.monthly_budget_usd = monthly_budget_usd

        # Per-session tracking
        self._session_requests: Dict[str, List[datetime]] = defaultdict(list)
        self._session_tokens: Dict[str, int] = defaultdict(int)
        self._session_tokens_timestamps: Dict[str, List[tuple]] = defaultdict(list)

        # Global cost tracking
        self._cost_records: List[CostRecord] = []
        self._lock = Lock()

    def _cleanup_old_requests(self, session_id: str) -> None:
        """Remove requests older than 1 hour.

        Args:
            session_id: Session to clean up.
        """
        now = datetime.utcnow()
        hour_ago = now - timedelta(hours=1)

        self._session_requests[session_id] = [
            t for t in self._session_requests[session_id]
            if t > hour_ago
        ]

        # Clean up token tracking too
        valid_tokens = [
            (tokens, timestamp) for tokens, timestamp
            in self._session_tokens_timestamps[session_id]
            if timestamp > hour_ago
        ]
        self._session_tokens_timestamps[session_id] = valid_tokens
        self._session_tokens[session_id] = sum(t[0] for t in valid_tokens)

    def check_limit(self, session_id: str) -> RateLimitStatus:
        """Check if request is allowed within limits.

        Args:
            session_id: Session identifier.

        Returns:
            RateLimitStatus with current limits and allowance.
        """
        with self._lock:
            now = datetime.utcnow()

            # Clean old requests
            self._cleanup_old_requests(session_id)

            # Calculate requests remaining
            current_requests = len(self._session_requests[session_id])
            requests_remaining = max(0, self.requests_per_hour - current_requests)

            # Calculate tokens remaining
            current_tokens = self._session_tokens.get(session_id, 0)
            tokens_remaining = max(0, self.tokens_per_hour - current_tokens)

            # Calculate reset time (1 hour from now)
            reset_time = now + timedelta(hours=1)

            # Calculate budget remaining
            budget_remaining = self._calculate_budget_remaining(now)

            # Determine if allowed
            is_allowed = (
                requests_remaining > 0 and
                tokens_remaining > 0 and
                budget_remaining > 0
            )

            return RateLimitStatus(
                requests_remaining=requests_remaining,
                tokens_remaining=tokens_remaining,
                reset_time=reset_time,
                budget_remaining_usd=budget_remaining,
                is_allowed=is_allowed
            )

    async def check_limit_async(self, session_id: str) -> RateLimitStatus:
        """Async version of check_limit.

        Args:
            session_id: Session identifier.

        Returns:
            RateLimitStatus.
        """
        return self.check_limit(session_id)

    def _calculate_budget_remaining(self, now: datetime) -> float:
        """Calculate remaining budget.

        Args:
            now: Current timestamp.

        Returns:
            Remaining budget in USD.
        """
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        daily_cost = sum(
            r.cost_usd for r in self._cost_records
            if r.timestamp >= day_start
        )
        monthly_cost = sum(
            r.cost_usd for r in self._cost_records
            if r.timestamp >= month_start
        )

        daily_remaining = self.daily_budget_usd - daily_cost
        monthly_remaining = self.monthly_budget_usd - monthly_cost

        return max(0.0, min(daily_remaining, monthly_remaining))

    def record_usage(
        self,
        session_id: str,
        cost_record: CostRecord
    ) -> None:
        """Record token and cost usage.

        Args:
            session_id: Session identifier.
            cost_record: Record of the usage.
        """
        with self._lock:
            now = datetime.utcnow()

            # Record request
            self._session_requests[session_id].append(now)

            # Record tokens
            total_tokens = cost_record.input_tokens + cost_record.output_tokens
            self._session_tokens[session_id] += total_tokens
            self._session_tokens_timestamps[session_id].append((total_tokens, now))

            # Record cost
            self._cost_records.append(cost_record)

            logger.debug(
                f"Recorded usage for {session_id}: "
                f"{total_tokens} tokens, ${cost_record.cost_usd:.4f}"
            )

    async def record_usage_async(
        self,
        session_id: str,
        cost_record: CostRecord
    ) -> None:
        """Async version of record_usage.

        Args:
            session_id: Session identifier.
            cost_record: Record of the usage.
        """
        self.record_usage(session_id, cost_record)

    def is_allowed(self, status: RateLimitStatus) -> bool:
        """Check if request should be allowed.

        Args:
            status: Rate limit status to check.

        Returns:
            True if request is allowed.
        """
        return status.is_allowed

    def get_usage_stats(
        self,
        session_id: Optional[str] = None,
        period: str = "day"
    ) -> Dict:
        """Get usage statistics.

        Args:
            session_id: Specific session or None for global.
            period: "hour", "day", or "month".

        Returns:
            Usage statistics dictionary.
        """
        now = datetime.utcnow()

        if period == "hour":
            start = now - timedelta(hours=1)
        elif period == "day":
            start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        else:  # month
            start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        with self._lock:
            records = [
                r for r in self._cost_records
                if r.timestamp >= start
            ]

            if session_id:
                records = [r for r in records if r.session_id == session_id]

            total_cost = sum(r.cost_usd for r in records)
            total_tokens = sum(r.input_tokens + r.output_tokens for r in records)
            request_count = len(records)

            # Cost by provider
            by_provider: Dict[str, float] = defaultdict(float)
            for r in records:
                by_provider[r.provider.value] += r.cost_usd

            return {
                "period": period,
                "session_id": session_id,
                "request_count": request_count,
                "total_tokens": total_tokens,
                "total_cost_usd": total_cost,
                "cost_by_provider": dict(by_provider),
                "budget_daily": self.daily_budget_usd,
                "budget_monthly": self.monthly_budget_usd,
                "budget_remaining": self._calculate_budget_remaining(now),
            }

    def cleanup_old_records(self, days: int = 30) -> int:
        """Clean up old cost records.

        Args:
            days: Remove records older than this many days.

        Returns:
            Number of records removed.
        """
        cutoff = datetime.utcnow() - timedelta(days=days)

        with self._lock:
            old_count = len(self._cost_records)
            self._cost_records = [
                r for r in self._cost_records
                if r.timestamp >= cutoff
            ]
            removed = old_count - len(self._cost_records)

        if removed > 0:
            logger.info(f"Cleaned up {removed} old cost records")

        return removed

    def reset_session(self, session_id: str) -> None:
        """Reset rate limits for a session.

        Args:
            session_id: Session to reset.
        """
        with self._lock:
            self._session_requests.pop(session_id, None)
            self._session_tokens.pop(session_id, None)
            self._session_tokens_timestamps.pop(session_id, None)

    def get_all_sessions(self) -> List[str]:
        """Get all active session IDs.

        Returns:
            List of session IDs with recent activity.
        """
        with self._lock:
            return list(self._session_requests.keys())


class AsyncRateLimiter:
    """Async-compatible rate limiter wrapper.

    Provides asyncio-native interface for the rate limiter.
    """

    def __init__(
        self,
        requests_per_hour: int = 60,
        tokens_per_hour: int = 100000,
        daily_budget_usd: float = 10.0,
        monthly_budget_usd: float = 100.0
    ):
        """Initialize async rate limiter.

        Args:
            requests_per_hour: Max requests per hour.
            tokens_per_hour: Max tokens per hour.
            daily_budget_usd: Daily budget cap.
            monthly_budget_usd: Monthly budget cap.
        """
        self._limiter = RateLimiter(
            requests_per_hour=requests_per_hour,
            tokens_per_hour=tokens_per_hour,
            daily_budget_usd=daily_budget_usd,
            monthly_budget_usd=monthly_budget_usd
        )
        self._lock = asyncio.Lock()

    async def check_limit(self, session_id: str) -> RateLimitStatus:
        """Check rate limit status.

        Args:
            session_id: Session identifier.

        Returns:
            RateLimitStatus.
        """
        async with self._lock:
            return self._limiter.check_limit(session_id)

    async def record_usage(
        self,
        session_id: str,
        cost_record: CostRecord
    ) -> None:
        """Record usage.

        Args:
            session_id: Session identifier.
            cost_record: Usage record.
        """
        async with self._lock:
            self._limiter.record_usage(session_id, cost_record)

    def is_allowed(self, status: RateLimitStatus) -> bool:
        """Check if request is allowed.

        Args:
            status: Rate limit status.

        Returns:
            True if allowed.
        """
        return self._limiter.is_allowed(status)

    def get_usage_stats(
        self,
        session_id: Optional[str] = None,
        period: str = "day"
    ) -> Dict:
        """Get usage statistics.

        Args:
            session_id: Optional session filter.
            period: Time period.

        Returns:
            Statistics dictionary.
        """
        return self._limiter.get_usage_stats(session_id, period)
