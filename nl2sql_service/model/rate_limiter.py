"""
Model Chat Rate Limiter - Request throttling for Talk to My Data Model (Phase 19)

Per TDD Section 12 (Key Parameters):
- Rate limit (per minute): 10 questions
- Rate limit (per hour): 100 questions
- Purpose: Prevent LLM cost runaway

Implementation uses in-memory token bucket algorithm with sliding window.
For production, consider using Redis for distributed rate limiting.
"""

import asyncio
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


# =============================================================================
# Configuration
# =============================================================================

@dataclass
class RateLimitConfig:
    """Rate limit configuration per TDD."""
    requests_per_minute: int = 10
    requests_per_hour: int = 100
    # Grace period for tests and internal calls
    enable_rate_limiting: bool = True


# Default config (can be overridden for testing)
DEFAULT_CONFIG = RateLimitConfig()


# =============================================================================
# Rate Limit Tracking
# =============================================================================

@dataclass
class UserRateLimit:
    """Track rate limits for a single user."""
    minute_requests: list = field(default_factory=list)
    hour_requests: list = field(default_factory=list)

    def cleanup_old_requests(self, now: float) -> None:
        """Remove expired request timestamps."""
        minute_ago = now - 60
        hour_ago = now - 3600

        self.minute_requests = [t for t in self.minute_requests if t > minute_ago]
        self.hour_requests = [t for t in self.hour_requests if t > hour_ago]

    def can_make_request(self, config: RateLimitConfig, now: float) -> Tuple[bool, Optional[str]]:
        """
        Check if user can make a request.

        Returns:
            Tuple of (allowed, reason_if_denied)
        """
        self.cleanup_old_requests(now)

        if len(self.minute_requests) >= config.requests_per_minute:
            wait_seconds = int(60 - (now - self.minute_requests[0])) + 1
            return False, f"Rate limit exceeded. Maximum {config.requests_per_minute} requests per minute. Try again in {wait_seconds} seconds."

        if len(self.hour_requests) >= config.requests_per_hour:
            wait_seconds = int(3600 - (now - self.hour_requests[0])) + 1
            wait_minutes = wait_seconds // 60
            return False, f"Hourly rate limit exceeded. Maximum {config.requests_per_hour} requests per hour. Try again in {wait_minutes} minutes."

        return True, None

    def record_request(self, now: float) -> None:
        """Record a successful request."""
        self.minute_requests.append(now)
        self.hour_requests.append(now)

    def get_usage(self, config: RateLimitConfig, now: float) -> Dict[str, any]:
        """Get current usage stats."""
        self.cleanup_old_requests(now)
        return {
            "minute": {
                "used": len(self.minute_requests),
                "limit": config.requests_per_minute,
                "remaining": max(0, config.requests_per_minute - len(self.minute_requests))
            },
            "hour": {
                "used": len(self.hour_requests),
                "limit": config.requests_per_hour,
                "remaining": max(0, config.requests_per_hour - len(self.hour_requests))
            }
        }


# =============================================================================
# Rate Limiter Singleton
# =============================================================================

class ModelChatRateLimiter:
    """
    Rate limiter for model chat endpoints.

    Per TDD: Prevent LLM cost runaway with per-user limits.

    Usage:
        limiter = get_rate_limiter()
        allowed, message = await limiter.check_rate_limit("user_123")
        if not allowed:
            raise HTTPException(429, message)
    """

    _instance = None

    def __new__(cls, *args, **kwargs):
        """Singleton pattern."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, config: Optional[RateLimitConfig] = None):
        """Initialize rate limiter."""
        if self._initialized:
            return

        self._config = config or DEFAULT_CONFIG
        self._user_limits: Dict[str, UserRateLimit] = defaultdict(UserRateLimit)
        self._lock = asyncio.Lock()
        self._initialized = True
        logger.info(
            f"Rate limiter initialized: {self._config.requests_per_minute}/min, "
            f"{self._config.requests_per_hour}/hour"
        )

    def set_config(self, config: RateLimitConfig) -> None:
        """Update rate limit configuration."""
        self._config = config

    def disable(self) -> None:
        """Disable rate limiting (for tests)."""
        self._config.enable_rate_limiting = False

    def enable(self) -> None:
        """Enable rate limiting."""
        self._config.enable_rate_limiting = True

    async def check_rate_limit(
        self,
        user_id: Optional[str] = None
    ) -> Tuple[bool, Optional[str]]:
        """
        Check if a user can make a request.

        Args:
            user_id: User identifier. If None, uses "anonymous".

        Returns:
            Tuple of (allowed, reason_if_denied)
        """
        if not self._config.enable_rate_limiting:
            return True, None

        user_key = user_id or "anonymous"
        now = time.time()

        async with self._lock:
            user_limit = self._user_limits[user_key]
            allowed, reason = user_limit.can_make_request(self._config, now)

            if allowed:
                user_limit.record_request(now)
                logger.debug(f"Rate limit check passed for user {user_key}")
            else:
                logger.warning(f"Rate limit exceeded for user {user_key}: {reason}")

            return allowed, reason

    async def get_user_usage(
        self,
        user_id: Optional[str] = None
    ) -> Dict[str, any]:
        """
        Get rate limit usage for a user.

        Args:
            user_id: User identifier

        Returns:
            Dict with minute and hour usage stats
        """
        user_key = user_id or "anonymous"
        now = time.time()

        async with self._lock:
            user_limit = self._user_limits[user_key]
            return user_limit.get_usage(self._config, now)

    def reset_user(self, user_id: str) -> None:
        """Reset rate limits for a user (for testing)."""
        if user_id in self._user_limits:
            del self._user_limits[user_id]

    def reset_all(self) -> None:
        """Reset all rate limits (for testing)."""
        self._user_limits.clear()


# =============================================================================
# Singleton Access
# =============================================================================

_rate_limiter: Optional[ModelChatRateLimiter] = None


def get_rate_limiter(config: Optional[RateLimitConfig] = None) -> ModelChatRateLimiter:
    """
    Get the singleton rate limiter instance.

    Args:
        config: Optional configuration (only used on first call)

    Returns:
        ModelChatRateLimiter singleton
    """
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = ModelChatRateLimiter(config)
    return _rate_limiter


def reset_rate_limiter() -> None:
    """Reset the rate limiter singleton (for testing)."""
    global _rate_limiter
    if _rate_limiter is not None:
        _rate_limiter.reset_all()
        _rate_limiter._initialized = False
    _rate_limiter = None
