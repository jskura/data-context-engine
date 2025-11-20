# ADR-005: Proactive Rate Limiting Strategy

**Status**: Accepted
**Date**: 2025-01-20
**Decision Makers**: Knowledge Extraction Team, Architecture Team
**Stakeholders**: Operations, Plugin Developers, Platform Reliability

## Context

Our knowledge extraction platform makes API calls to external services (Dataplex, BigQuery, GitHub, etc.). These APIs have rate limits (quotas) to prevent abuse and ensure fair usage.

### The API Quota Challenge

**Google Cloud Dataplex API Quotas** (Example):
- Standard APIs: **60 requests per minute**
- Search API: **6 requests per minute**
- List APIs: **60 requests per minute**

**Problem**: Extracting 10,000 entries requires 10+ search requests. Without rate limiting, we hit quota limits and fail.

### Current Reactive Approach (Problematic)

```python
@with_retry(
    max_attempts=3,
    backoff_factor=2.0,
    exceptions=(TooManyRequests,)
)
def search_entries():
    return client.search_entries(request)  # May hit rate limit
```

**What Happens**:
1. Make API call
2. API returns `429 Too Many Requests`
3. Wait 2 seconds, retry
4. API returns `429` again
5. Wait 4 seconds, retry
6. **Finally succeeds**

**Problems**:
- Wastes time on failed requests
- Unpredictable extraction duration
- API sees errors in logs
- Poor user experience (extraction stalls)
- May exhaust all retries and fail completely

### Real-World Scenario

**Extraction with Reactive Retry**:
```
10:00:00 - Start extraction
10:00:01 - Request 1-60: Success (using full quota)
10:00:02 - Request 61: 429 Error (hit limit!)
10:00:04 - Request 61 retry: 429 Error
10:00:08 - Request 61 retry: Success
10:00:09 - Request 62: 429 Error
...
Total time: 15 minutes (with many errors)
```

**Extraction with Proactive Rate Limiting**:
```
10:00:00 - Start extraction
10:00:01 - Request 1-50: Success (staying under limit)
10:00:02 - [Wait 1 second - proactive pause]
10:00:03 - Request 51-100: Success
...
Total time: 12 minutes (no errors, predictable)
```

### Requirements

1. **Prevent Rate Limit Errors**: Stay under API quotas proactively
2. **Predictable Performance**: Consistent extraction times
3. **Different Quotas**: Support different limits for different APIs
4. **Observable**: Monitor current rate and quota usage
5. **Configurable**: Adjust limits per environment
6. **Fail-Safe**: Combine with reactive retry as backup

## Decision

**We will implement proactive rate limiting using a sliding window algorithm that prevents hitting API quotas before they occur, complemented by reactive retry as a safety net.**

### Strategy: Proactive Sliding Window Rate Limiter

```
┌────────────────────────────────────────────┐
│         RateLimiter                        │
├────────────────────────────────────────────┤
│ Configuration:                             │
│   - requests_per_minute: 55 (conservative) │
│   - window_seconds: 60                     │
├────────────────────────────────────────────┤
│ State:                                     │
│   - request_times: deque([...])           │
│                                            │
│ Logic:                                     │
│   1. Remove old requests (>60s ago)       │
│   2. If len(request_times) >= RPM:        │
│      - Calculate wait time                │
│      - Sleep until safe                   │
│   3. Record new request time              │
└────────────────────────────────────────────┘
```

### Core Implementation

```python
import time
from collections import deque
from typing import Dict, Any


class RateLimiter:
    """
    Proactive rate limiter using sliding window algorithm.

    Prevents API rate limit errors by tracking request times and
    waiting when approaching quota limits.
    """

    def __init__(
        self,
        requests_per_minute: int = 55,  # Conservative (actual limit: 60)
        window_seconds: int = 60,
    ):
        """
        Initialize rate limiter.

        Args:
            requests_per_minute: Max requests allowed per minute
            window_seconds: Time window for rate limiting
        """
        self.rpm = requests_per_minute
        self.window_seconds = window_seconds
        self.request_times = deque()  # Sliding window of timestamps

    def wait_if_needed_sync(self):
        """
        Wait if approaching rate limit (synchronous).

        Blocks until it's safe to make another request.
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
                logger.info(f"Rate limit approaching. Waiting {sleep_time:.2f}s")
                time.sleep(sleep_time)

        # Record this request
        self.request_times.append(time.time())

    async def wait_if_needed(self):
        """Wait if approaching rate limit (async version)."""
        # Similar to sync version but uses asyncio.sleep()
        ...

    def get_current_rate(self) -> float:
        """Get current request rate in requests/minute."""
        now = time.time()

        # Remove old requests
        while self.request_times and (now - self.request_times[0]) > self.window_seconds:
            self.request_times.popleft()

        if not self.request_times:
            return 0.0

        window_duration = now - self.request_times[0]
        if window_duration == 0:
            return 0.0

        return (len(self.request_times) / window_duration) * 60
```

### Multi-Method Rate Limiter

**Problem**: Different API methods have different quotas

**Solution**: Separate rate limiters per method

```python
class MultiMethodRateLimiter:
    """
    Rate limiter with different limits for different API methods.

    Dataplex has different quotas:
    - Standard APIs: 60 requests/minute
    - Search API: 6 requests/minute
    """

    def __init__(
        self,
        default_rpm: int = 55,
        method_limits: Optional[Dict[str, int]] = None,
    ):
        """
        Initialize multi-method rate limiter.

        Args:
            default_rpm: Default requests per minute
            method_limits: Per-method RPM limits
                {"search_entries": 5, "list_entries": 55}
        """
        self.default_rpm = default_rpm
        self.method_limits = method_limits or {}
        self.limiters: Dict[str, RateLimiter] = {}

    def wait_if_needed_sync(self, method: str = "default"):
        """
        Wait if needed for specific API method.

        Args:
            method: API method name (e.g., "search_entries")
        """
        limiter = self._get_limiter(method)
        limiter.wait_if_needed_sync()

    def _get_limiter(self, method: str) -> RateLimiter:
        """Get or create rate limiter for method."""
        if method not in self.limiters:
            rpm = self.method_limits.get(method, self.default_rpm)
            self.limiters[method] = RateLimiter(requests_per_minute=rpm)
        return self.limiters[method]

    def get_stats(self) -> Dict[str, Dict[str, Any]]:
        """Get statistics for all rate limiters."""
        return {
            method: {
                "current_rate": limiter.get_current_rate(),
                "rpm_limit": limiter.rpm,
                "requests_in_window": len(limiter.request_times),
            }
            for method, limiter in self.limiters.items()
        }
```

### Integration with Extractor

```python
class DataplexCatalogExtractor:
    def __init__(self, config):
        # Initialize rate limiter
        if config.enable_rate_limiting:
            self.rate_limiter = MultiMethodRateLimiter(
                default_rpm=config.requests_per_minute,
                method_limits={
                    "search_entries": config.search_requests_per_minute,
                }
            )
        else:
            self.rate_limiter = None

    def _discover_entries_search(self):
        """Discover entries with rate limiting."""
        while True:
            # Wait if needed (proactive)
            if self.rate_limiter:
                self.rate_limiter.wait_if_needed_sync("search_entries")

            # Make API call (with reactive retry as backup)
            try:
                response = self._client.search_entries(request)
            except TooManyRequests:
                # Fallback: reactive retry
                logger.warning("Hit rate limit despite proactive limiting")
                time.sleep(2)
                response = self._client.search_entries(request)

            # Process response
            ...
```

## Use Cases Enabled

### 1. Large Catalog Extraction

**Scenario**: Extract 50,000 Dataplex entries

**Without Rate Limiting**: Fails after ~100 requests with 429 errors

**With Proactive Rate Limiting**:
- Automatically paces requests
- Completes in predictable time (~17 minutes)
- Zero rate limit errors

### 2. Multi-Tenant Platform

**Scenario**: Multiple users running extractions simultaneously

**Solution**: Shared rate limiter pool
```python
# Global rate limiter shared across all extractors
global_rate_limiter = MultiMethodRateLimiter(default_rpm=50)

# Each extractor uses shared limiter
extractor = DataplexCatalogExtractor(config, rate_limiter=global_rate_limiter)
```

### 3. Performance Monitoring

**Query**: "How close are we to rate limits?"

```python
stats = extractor.rate_limiter.get_stats()
print(f"Search API: {stats['search_entries']['current_rate']:.1f} / {stats['search_entries']['rpm_limit']} RPM")
print(f"List API: {stats['list_entries']['current_rate']:.1f} / {stats['list_entries']['rpm_limit']} RPM")
```

### 4. Adaptive Throttling

**Scenario**: API quotas change or shared with other processes

**Solution**: Adjust limits dynamically
```python
# Reduce limits if quota is shared
extractor.rate_limiter.limiters["search_entries"].rpm = 3  # More conservative
```

## Consequences

### Benefits

1. **Prevents Errors**: Avoids 429 rate limit errors proactively
2. **Predictable Performance**: Consistent extraction times
3. **Better UX**: No sudden stalls or errors
4. **Observability**: Can monitor current rate usage
5. **Flexible**: Different limits for different methods
6. **Fail-Safe**: Works with reactive retry as backup
7. **Efficient**: Maximizes API usage without hitting limits
8. **Scalable**: Supports multi-tenant scenarios

### Costs

1. **Slight Overhead**: Small performance cost from timestamp tracking (~1-2%)
2. **Under-Utilization**: Conservative limits (55 vs 60 RPM) leave headroom
3. **Complexity**: Additional code vs reactive-only approach
4. **Memory**: Stores request timestamps (deque of ~60 timestamps = ~500 bytes)

**Mitigation**: Benefits far outweigh costs for production systems

### Performance Impact

**Time Overhead**: Negligible (<1ms per request check)
**Memory Overhead**: ~500 bytes per rate limiter
**Throughput**: Actually **improves** throughput by avoiding failed requests

**Example**:
```
Reactive Only:  100 requests, 20 failures = 120 API calls, 15 minutes
Proactive:      100 requests, 0 failures = 100 API calls, 12 minutes
                                         ↑ 20% faster!
```

## Alternatives Considered

### Alternative 1: Reactive Retry Only

**Approach**: Only use retry logic, no proactive limiting

```python
@with_retry(max_attempts=3, backoff_factor=2.0)
def api_call():
    return client.search_entries()
```

**Rejected Because**:
- Wastes time on failed requests
- Unpredictable performance
- Many errors in logs
- May exhaust retries and fail
- Poor user experience

### Alternative 2: Fixed Delay Between Requests

**Approach**: Always sleep 1 second between requests

```python
response = client.search_entries()
time.sleep(1)  # Always wait
```

**Rejected Because**:
- Inefficient (waits even when not needed)
- Doesn't adapt to actual rate
- May still hit limits (if RPM = 120, 1s delay = 60 RPM)
- Hardcoded delay doesn't scale

### Alternative 3: Token Bucket Algorithm

**Approach**: Use token bucket instead of sliding window

```python
class TokenBucket:
    def __init__(self, capacity, refill_rate):
        self.capacity = capacity
        self.tokens = capacity
        self.refill_rate = refill_rate
        self.last_refill = time.time()

    def consume(self, tokens=1):
        self._refill()
        if self.tokens >= tokens:
            self.tokens -= tokens
            return True
        return False

    def _refill(self):
        now = time.time()
        elapsed = now - self.last_refill
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)
        self.last_refill = now
```

**Rejected Because**:
- More complex implementation
- Sliding window is simpler and more intuitive
- Both achieve same goal
- Sliding window easier to debug

### Alternative 4: API Client-Level Rate Limiting

**Approach**: Rely on API client library's built-in rate limiting

**Rejected Because**:
- Not all client libraries have rate limiting
- Less control over behavior
- Cannot customize per method
- Cannot monitor or adjust dynamically

### Alternative 5: External Rate Limiting Service

**Approach**: Use external service (Redis, etc.) for distributed rate limiting

**Rejected Because**:
- Adds external dependency
- Increased latency (network call)
- More complex deployment
- Overkill for single-process extractors
- Can add later if needed for multi-process

## Implementation Notes

### Conservative Limits

**Recommendation**: Set limits 10-20% below actual quotas

```python
# API quota: 60 RPM
# Configured: 50-55 RPM (conservative)

rate_limiter = RateLimiter(requests_per_minute=50)  # 83% of limit
```

**Rationale**:
- Accounts for timing variations
- Leaves headroom for concurrent processes
- Prevents rare edge cases

### Combining with Reactive Retry

**Best Practice**: Use both proactive and reactive

```python
# Proactive
if self.rate_limiter:
    self.rate_limiter.wait_if_needed_sync()

# Reactive (backup)
@with_retry(max_attempts=3)
def make_request():
    return client.search_entries(request)
```

### Testing Strategy

Tests should cover:
- Rate limiter allows requests under limit
- Rate limiter blocks when at limit
- Sliding window removes old requests
- Current rate calculation accuracy
- Multi-method limiter independence
- Statistics reporting

### Monitoring

**Metrics to Track**:
- Current rate per method
- Number of waits triggered
- Average wait time
- Requests in sliding window
- Near-miss events (came close to limit)

### Configuration

**Extractor Config**:
```python
@dataclass
class DataplexCatalogExtractorConfig(PluginConfig):
    # Rate limiting
    enable_rate_limiting: bool = True
    requests_per_minute: int = 50  # Conservative (limit: 60)
    search_requests_per_minute: int = 5  # Conservative (limit: 6)
```

## References

- [Google Cloud API Quotas](https://cloud.google.com/docs/quota)
- [Dataplex API Reference](https://cloud.google.com/dataplex/docs/reference/rest)
- [Rate Limiting Algorithms](https://en.wikipedia.org/wiki/Rate_limiting)
- [Token Bucket Algorithm](https://en.wikipedia.org/wiki/Token_bucket)
- [Sliding Window Algorithm](https://en.wikipedia.org/wiki/Sliding_window_protocol)

## Decision Log

- **2025-01-20**: Decision proposed based on critical analysis finding (#4)
- **2025-01-20**: Evaluated 5 alternatives
- **2025-01-20**: Approved proactive sliding window strategy
- **2025-01-20**: ADR documented, ready for implementation
- **Next**: Implement RateLimiter and MultiMethodRateLimiter classes

## Related ADRs

- None currently (first ADR on rate limiting)

## Future Considerations

### Distributed Rate Limiting

For multi-process deployments:
```python
class RedisRateLimiter(RateLimiter):
    """Distributed rate limiter using Redis."""

    def __init__(self, redis_client, key_prefix, rpm):
        self.redis = redis_client
        self.key_prefix = key_prefix
        self.rpm = rpm

    def wait_if_needed_sync(self):
        # Use Redis sorted sets for distributed sliding window
        # ZADD key timestamp timestamp
        # ZREMRANGEBYSCORE key 0 (now - 60)
        # ZCARD key --> count in window
        ...
```

### Adaptive Rate Limiting

Learn optimal rates based on actual API behavior:
```python
class AdaptiveRateLimiter(RateLimiter):
    """Rate limiter that adapts to actual API quotas."""

    def __init__(self, initial_rpm=50):
        super().__init__(requests_per_minute=initial_rpm)
        self.error_count = 0

    def on_rate_limit_error(self):
        """Called when 429 error occurs."""
        self.error_count += 1
        if self.error_count > 3:
            # Reduce RPM by 10%
            self.rpm = int(self.rpm * 0.9)
            logger.warning(f"Reduced rate limit to {self.rpm} RPM")

    def on_success(self):
        """Called on successful request."""
        # Gradually increase RPM if stable
        if self.error_count == 0:
            self.rpm = min(60, int(self.rpm * 1.05))
```

### Cost Optimization

For APIs with per-request costs:
```python
class CostAwareRateLimiter(RateLimiter):
    """Rate limiter that also tracks API costs."""

    def __init__(self, rpm, cost_per_request=0.01):
        super().__init__(requests_per_minute=rpm)
        self.cost_per_request = cost_per_request
        self.total_cost = 0.0

    def wait_if_needed_sync(self):
        super().wait_if_needed_sync()
        self.total_cost += self.cost_per_request
```
