"""
Proactive rate limiting for API calls.

This module provides rate limiters that prevent hitting API quotas by
proactively waiting when approaching limits, rather than reactively
retrying after failures.

See ADR-005 for architectural decisions.
"""

import time
import asyncio
from typing import Optional, Dict, Any
from collections import deque

from knowledge_extraction.utils.logging import get_logger


class RateLimiter:
    """
    Proactive rate limiter using sliding window algorithm.

    Prevents API rate limit errors by tracking request times and
    waiting when approaching quota limits.

    Features:
    - Sliding window rate limiting
    - Proactive waiting (prevents errors)
    - Sync and async support
    - Observable (can query current rate)

    Example:
        >>> limiter = RateLimiter(requests_per_minute=50)
        >>> limiter.wait_if_needed_sync()  # Blocks if approaching limit
        >>> # Make API call
        >>> response = api_client.search()
    """

    def __init__(
        self,
        requests_per_minute: int = 55,
        window_seconds: int = 60,
    ):
        """
        Initialize rate limiter.

        Args:
            requests_per_minute: Maximum requests allowed per minute
                Recommended: Set 10-20% below actual quota for safety
            window_seconds: Time window for rate limiting (default: 60s)

        Example:
            >>> # API quota is 60 RPM, set to 50 for safety
            >>> limiter = RateLimiter(requests_per_minute=50)
        """
        self.rpm = requests_per_minute
        self.window_seconds = window_seconds
        self.request_times = deque()  # Sliding window of request timestamps
        self._logger = get_logger(__name__)

    async def wait_if_needed(self):
        """
        Wait if approaching rate limit (async version).

        Blocks until it's safe to make another request.
        Use this version with async API clients.

        Example:
            >>> limiter = RateLimiter(requests_per_minute=50)
            >>> await limiter.wait_if_needed()
            >>> response = await api_client.search()
        """
        now = time.time()

        # Remove requests outside the window (>60s ago)
        while self.request_times and (now - self.request_times[0]) > self.window_seconds:
            self.request_times.popleft()

        # Check if we're at the limit
        if len(self.request_times) >= self.rpm:
            # Calculate how long to wait
            oldest_request = self.request_times[0]
            sleep_time = self.window_seconds - (now - oldest_request)

            if sleep_time > 0:
                self._logger.warning(
                    f"Rate limit approaching. Waiting {sleep_time:.2f}s",
                    extra={
                        "requests_in_window": len(self.request_times),
                        "rpm_limit": self.rpm,
                        "current_rate": self.get_current_rate(),
                    }
                )
                await asyncio.sleep(sleep_time)

                # Remove old requests again after sleeping
                now = time.time()
                while self.request_times and (now - self.request_times[0]) > self.window_seconds:
                    self.request_times.popleft()

        # Record this request
        self.request_times.append(time.time())

    def wait_if_needed_sync(self):
        """
        Wait if approaching rate limit (synchronous version).

        Blocks until it's safe to make another request.
        Use this version with synchronous API clients.

        Example:
            >>> limiter = RateLimiter(requests_per_minute=50)
            >>> limiter.wait_if_needed_sync()
            >>> response = api_client.search()
        """
        now = time.time()

        # Remove requests outside the window (>60s ago)
        while self.request_times and (now - self.request_times[0]) > self.window_seconds:
            self.request_times.popleft()

        # Check if we're at the limit
        if len(self.request_times) >= self.rpm:
            # Calculate how long to wait
            oldest_request = self.request_times[0]
            sleep_time = self.window_seconds - (now - oldest_request)

            if sleep_time > 0:
                self._logger.warning(
                    f"Rate limit approaching. Waiting {sleep_time:.2f}s",
                    extra={
                        "requests_in_window": len(self.request_times),
                        "rpm_limit": self.rpm,
                        "current_rate": self.get_current_rate(),
                    }
                )
                time.sleep(sleep_time)

                # Remove old requests again after sleeping
                now = time.time()
                while self.request_times and (now - self.request_times[0]) > self.window_seconds:
                    self.request_times.popleft()

        # Record this request
        self.request_times.append(time.time())

    def get_current_rate(self) -> float:
        """
        Get current request rate in requests per minute.

        Returns:
            Current rate (requests/minute)

        Example:
            >>> limiter = RateLimiter(requests_per_minute=50)
            >>> # ... make some requests ...
            >>> print(f"Current rate: {limiter.get_current_rate():.1f} RPM")
            Current rate: 42.5 RPM
        """
        now = time.time()

        # Remove old requests
        while self.request_times and (now - self.request_times[0]) > self.window_seconds:
            self.request_times.popleft()

        if not self.request_times:
            return 0.0

        window_duration = now - self.request_times[0]
        if window_duration == 0:
            return 0.0

        # Calculate rate: (requests / seconds) * 60
        return (len(self.request_times) / window_duration) * 60

    def get_requests_in_window(self) -> int:
        """
        Get number of requests in current sliding window.

        Returns:
            Count of requests in the last window_seconds

        Example:
            >>> limiter = RateLimiter(requests_per_minute=50)
            >>> print(f"{limiter.get_requests_in_window()} / {limiter.rpm} requests")
            42 / 50 requests
        """
        now = time.time()

        # Remove old requests
        while self.request_times and (now - self.request_times[0]) > self.window_seconds:
            self.request_times.popleft()

        return len(self.request_times)

    def reset(self):
        """
        Reset the rate limiter (clear all request history).

        Useful for testing or when starting a new extraction batch.

        Example:
            >>> limiter = RateLimiter(requests_per_minute=50)
            >>> # ... do some work ...
            >>> limiter.reset()  # Start fresh
        """
        self.request_times.clear()
        self._logger.debug("Rate limiter reset")

    def get_stats(self) -> Dict[str, Any]:
        """
        Get comprehensive statistics about rate limiter state.

        Returns:
            Dictionary with statistics

        Example:
            >>> limiter = RateLimiter(requests_per_minute=50)
            >>> stats = limiter.get_stats()
            >>> print(stats)
            {
                "rpm_limit": 50,
                "current_rate": 42.5,
                "requests_in_window": 42,
                "utilization_percent": 85.0,
                "window_seconds": 60
            }
        """
        current_rate = self.get_current_rate()
        requests_in_window = self.get_requests_in_window()

        return {
            "rpm_limit": self.rpm,
            "current_rate": current_rate,
            "requests_in_window": requests_in_window,
            "utilization_percent": (requests_in_window / self.rpm) * 100 if self.rpm > 0 else 0,
            "window_seconds": self.window_seconds,
        }


class MultiMethodRateLimiter:
    """
    Rate limiter with different limits for different API methods.

    Some APIs have different quotas for different operations.
    For example, Dataplex has:
    - Standard APIs: 60 requests/minute
    - Search API: 6 requests/minute

    Example:
        >>> limiter = MultiMethodRateLimiter(
        ...     default_rpm=55,
        ...     method_limits={"search_entries": 5, "list_entries": 55}
        ... )
        >>> limiter.wait_if_needed_sync("search_entries")  # Uses 5 RPM limit
        >>> limiter.wait_if_needed_sync("list_entries")    # Uses 55 RPM limit
    """

    def __init__(
        self,
        default_rpm: int = 55,
        method_limits: Optional[Dict[str, int]] = None,
    ):
        """
        Initialize multi-method rate limiter.

        Args:
            default_rpm: Default requests per minute for unspecified methods
            method_limits: Per-method RPM limits
                Example: {"search_entries": 5, "list_entries": 55}

        Example:
            >>> limiter = MultiMethodRateLimiter(
            ...     default_rpm=50,
            ...     method_limits={
            ...         "search_entries": 5,  # Strict limit for expensive search
            ...         "get_entry": 55,      # More generous for single gets
            ...     }
            ... )
        """
        self.default_rpm = default_rpm
        self.method_limits = method_limits or {}

        # Create limiter for each method
        self.limiters: Dict[str, RateLimiter] = {}
        self._logger = get_logger(__name__)

    def _get_limiter(self, method: str) -> RateLimiter:
        """
        Get or create rate limiter for specific method.

        Args:
            method: API method name

        Returns:
            RateLimiter instance for the method
        """
        if method not in self.limiters:
            rpm = self.method_limits.get(method, self.default_rpm)
            self.limiters[method] = RateLimiter(requests_per_minute=rpm)
            self._logger.debug(
                f"Created rate limiter for method: {method}",
                extra={"method": method, "rpm": rpm}
            )

        return self.limiters[method]

    async def wait_if_needed(self, method: str = "default"):
        """
        Wait if needed for specific API method (async).

        Args:
            method: API method name (e.g., "search_entries", "list_entries")

        Example:
            >>> limiter = MultiMethodRateLimiter(...)
            >>> await limiter.wait_if_needed("search_entries")
            >>> response = await client.search_entries()
        """
        limiter = self._get_limiter(method)
        await limiter.wait_if_needed()

    def wait_if_needed_sync(self, method: str = "default"):
        """
        Wait if needed for specific API method (sync).

        Args:
            method: API method name (e.g., "search_entries", "list_entries")

        Example:
            >>> limiter = MultiMethodRateLimiter(...)
            >>> limiter.wait_if_needed_sync("search_entries")
            >>> response = client.search_entries()
        """
        limiter = self._get_limiter(method)
        limiter.wait_if_needed_sync()

    def get_stats(self) -> Dict[str, Dict[str, Any]]:
        """
        Get statistics for all rate limiters.

        Returns:
            Dictionary mapping method name to stats

        Example:
            >>> limiter = MultiMethodRateLimiter(...)
            >>> stats = limiter.get_stats()
            >>> print(stats)
            {
                "search_entries": {
                    "rpm_limit": 5,
                    "current_rate": 4.2,
                    "requests_in_window": 4,
                    "utilization_percent": 80.0
                },
                "list_entries": {
                    "rpm_limit": 55,
                    "current_rate": 42.1,
                    "requests_in_window": 42,
                    "utilization_percent": 76.4
                }
            }
        """
        stats = {}
        for method, limiter in self.limiters.items():
            stats[method] = limiter.get_stats()
        return stats

    def reset_all(self):
        """
        Reset all rate limiters.

        Clears request history for all methods.

        Example:
            >>> limiter = MultiMethodRateLimiter(...)
            >>> limiter.reset_all()  # Clear all history
        """
        for limiter in self.limiters.values():
            limiter.reset()
        self._logger.info("Reset all rate limiters")

    def get_method_names(self) -> list[str]:
        """
        Get list of methods with active rate limiters.

        Returns:
            List of method names

        Example:
            >>> limiter = MultiMethodRateLimiter(...)
            >>> print(limiter.get_method_names())
            ['search_entries', 'list_entries', 'get_entry']
        """
        return list(self.limiters.keys())
