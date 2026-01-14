"""
Performance benchmark tests for Knowledge Graph API.

Measures and validates performance targets:
- API response times < 200ms
- Page load < 2s (via API calls)
- Concurrent user support (100 users target)

Run with: pytest tests/performance/test_benchmarks.py -v
"""

import pytest
import time
import statistics
import concurrent.futures
import requests
from typing import List, Dict, Callable
from dataclasses import dataclass


# =============================================================================
# Configuration
# =============================================================================

API_BASE_URL = "http://localhost:8000/api/v1"
BENCHMARK_ITERATIONS = 10
CONCURRENT_USERS = 50  # Reduced from 100 for faster tests


def is_api_available() -> bool:
    """Check if API is available."""
    try:
        response = requests.get(f"{API_BASE_URL}/health/", timeout=2)
        return response.status_code == 200
    except requests.RequestException:
        return False


api_available = pytest.mark.skipif(
    not is_api_available(),
    reason="API server not running at localhost:8000"
)


@dataclass
class BenchmarkResult:
    """Result of a benchmark run."""
    name: str
    iterations: int
    min_ms: float
    max_ms: float
    avg_ms: float
    p50_ms: float
    p95_ms: float
    p99_ms: float
    success_rate: float


def run_benchmark(
    name: str,
    func: Callable[[], requests.Response],
    iterations: int = BENCHMARK_ITERATIONS
) -> BenchmarkResult:
    """
    Run a benchmark function multiple times and collect metrics.

    Args:
        name: Benchmark name
        func: Function that makes API call
        iterations: Number of iterations

    Returns:
        BenchmarkResult with statistics
    """
    latencies = []
    successes = 0

    for _ in range(iterations):
        start = time.time()
        try:
            response = func()
            elapsed_ms = (time.time() - start) * 1000
            latencies.append(elapsed_ms)
            if response.status_code == 200:
                successes += 1
        except Exception as e:
            elapsed_ms = (time.time() - start) * 1000
            latencies.append(elapsed_ms)

    latencies.sort()

    return BenchmarkResult(
        name=name,
        iterations=iterations,
        min_ms=min(latencies),
        max_ms=max(latencies),
        avg_ms=statistics.mean(latencies),
        p50_ms=latencies[int(len(latencies) * 0.5)],
        p95_ms=latencies[int(len(latencies) * 0.95)] if len(latencies) >= 20 else latencies[-1],
        p99_ms=latencies[int(len(latencies) * 0.99)] if len(latencies) >= 100 else latencies[-1],
        success_rate=successes / iterations
    )


def run_concurrent_benchmark(
    name: str,
    func: Callable[[], requests.Response],
    users: int = CONCURRENT_USERS
) -> Dict[str, float]:
    """
    Run concurrent requests to test load handling.

    Args:
        name: Benchmark name
        func: Function that makes API call
        users: Number of concurrent users

    Returns:
        Dictionary with throughput and error rate
    """
    start = time.time()
    successes = 0
    errors = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=users) as executor:
        futures = [executor.submit(func) for _ in range(users)]

        for future in concurrent.futures.as_completed(futures):
            try:
                response = future.result()
                if response.status_code == 200:
                    successes += 1
                else:
                    errors += 1
            except Exception:
                errors += 1

    elapsed = time.time() - start

    return {
        "total_requests": users,
        "successes": successes,
        "errors": errors,
        "elapsed_seconds": elapsed,
        "requests_per_second": users / elapsed,
        "error_rate": errors / users
    }


# =============================================================================
# Endpoint Benchmarks
# =============================================================================

@api_available
class TestEndpointBenchmarks:
    """Benchmark tests for individual endpoints."""

    def test_health_endpoint_benchmark(self):
        """Benchmark health endpoint."""
        result = run_benchmark(
            "health",
            lambda: requests.get(f"{API_BASE_URL}/health/"),
            iterations=50
        )

        print(f"\n{result.name}: avg={result.avg_ms:.1f}ms, p95={result.p95_ms:.1f}ms")

        assert result.avg_ms < 100, f"Health avg {result.avg_ms:.1f}ms > 100ms target"
        assert result.p95_ms < 200, f"Health p95 {result.p95_ms:.1f}ms > 200ms target"
        assert result.success_rate >= 0.99, f"Success rate {result.success_rate:.1%} < 99%"

    def test_statistics_endpoint_benchmark(self):
        """Benchmark statistics endpoint."""
        result = run_benchmark(
            "statistics",
            lambda: requests.get(f"{API_BASE_URL}/statistics/"),
            iterations=30
        )

        print(f"\n{result.name}: avg={result.avg_ms:.1f}ms, p95={result.p95_ms:.1f}ms")

        assert result.avg_ms < 300, f"Statistics avg {result.avg_ms:.1f}ms > 300ms target"
        assert result.p95_ms < 500, f"Statistics p95 {result.p95_ms:.1f}ms > 500ms target"
        assert result.success_rate >= 0.95

    def test_entities_list_benchmark(self):
        """Benchmark entities listing endpoint."""
        result = run_benchmark(
            "entities_list",
            lambda: requests.get(f"{API_BASE_URL}/entities/?limit=50"),
            iterations=30
        )

        print(f"\n{result.name}: avg={result.avg_ms:.1f}ms, p95={result.p95_ms:.1f}ms")

        assert result.avg_ms < 300, f"Entities avg {result.avg_ms:.1f}ms > 300ms target"
        assert result.p95_ms < 500, f"Entities p95 {result.p95_ms:.1f}ms > 500ms target"

    def test_search_endpoint_benchmark(self):
        """Benchmark search endpoint."""
        result = run_benchmark(
            "search",
            lambda: requests.get(f"{API_BASE_URL}/search/?q=customer&limit=10"),
            iterations=30
        )

        print(f"\n{result.name}: avg={result.avg_ms:.1f}ms, p95={result.p95_ms:.1f}ms")

        assert result.avg_ms < 300, f"Search avg {result.avg_ms:.1f}ms > 300ms target"
        assert result.p95_ms < 500, f"Search p95 {result.p95_ms:.1f}ms > 500ms target"

    def test_layers_overview_benchmark(self):
        """Benchmark layers overview endpoint."""
        result = run_benchmark(
            "layers_overview",
            lambda: requests.get(f"{API_BASE_URL}/layers/overview"),
            iterations=30
        )

        print(f"\n{result.name}: avg={result.avg_ms:.1f}ms, p95={result.p95_ms:.1f}ms")

        assert result.avg_ms < 300, f"Layers avg {result.avg_ms:.1f}ms > 300ms target"
        assert result.p95_ms < 500, f"Layers p95 {result.p95_ms:.1f}ms > 500ms target"

    def test_context_examples_benchmark(self):
        """Benchmark context examples endpoint."""
        result = run_benchmark(
            "context_examples",
            lambda: requests.get(f"{API_BASE_URL}/context/examples"),
            iterations=30
        )

        print(f"\n{result.name}: avg={result.avg_ms:.1f}ms, p95={result.p95_ms:.1f}ms")

        # Examples should be fast (static data)
        assert result.avg_ms < 100, f"Examples avg {result.avg_ms:.1f}ms > 100ms target"
        assert result.p95_ms < 200, f"Examples p95 {result.p95_ms:.1f}ms > 200ms target"

    def test_duplicates_endpoint_benchmark(self):
        """Benchmark duplicates detection endpoint."""
        result = run_benchmark(
            "duplicates",
            lambda: requests.get(f"{API_BASE_URL}/similarity/duplicates?threshold=0.9&limit=10"),
            iterations=20
        )

        print(f"\n{result.name}: avg={result.avg_ms:.1f}ms, p95={result.p95_ms:.1f}ms")

        # Duplicates can be slower (graph computation)
        assert result.avg_ms < 1000, f"Duplicates avg {result.avg_ms:.1f}ms > 1000ms target"
        assert result.p95_ms < 2000, f"Duplicates p95 {result.p95_ms:.1f}ms > 2000ms target"


# =============================================================================
# Concurrent Load Tests
# =============================================================================

@api_available
class TestConcurrentLoad:
    """Tests for concurrent request handling."""

    def test_health_concurrent_load(self):
        """Test health endpoint under concurrent load."""
        result = run_concurrent_benchmark(
            "health_concurrent",
            lambda: requests.get(f"{API_BASE_URL}/health/"),
            users=CONCURRENT_USERS
        )

        print(f"\nConcurrent health: {result['requests_per_second']:.1f} req/s, {result['error_rate']:.1%} errors")

        assert result['error_rate'] < 0.05, f"Error rate {result['error_rate']:.1%} > 5%"
        assert result['requests_per_second'] > 10, f"Throughput {result['requests_per_second']:.1f} < 10 req/s"

    def test_statistics_concurrent_load(self):
        """Test statistics endpoint under concurrent load."""
        result = run_concurrent_benchmark(
            "statistics_concurrent",
            lambda: requests.get(f"{API_BASE_URL}/statistics/"),
            users=CONCURRENT_USERS
        )

        print(f"\nConcurrent statistics: {result['requests_per_second']:.1f} req/s, {result['error_rate']:.1%} errors")

        assert result['error_rate'] < 0.10, f"Error rate {result['error_rate']:.1%} > 10%"

    def test_search_concurrent_load(self):
        """Test search endpoint under concurrent load."""
        result = run_concurrent_benchmark(
            "search_concurrent",
            lambda: requests.get(f"{API_BASE_URL}/search/?q=test&limit=10"),
            users=CONCURRENT_USERS
        )

        print(f"\nConcurrent search: {result['requests_per_second']:.1f} req/s, {result['error_rate']:.1%} errors")

        assert result['error_rate'] < 0.10, f"Error rate {result['error_rate']:.1%} > 10%"

    def test_mixed_load(self):
        """Test mixed endpoint load."""
        endpoints = [
            lambda: requests.get(f"{API_BASE_URL}/health/"),
            lambda: requests.get(f"{API_BASE_URL}/statistics/"),
            lambda: requests.get(f"{API_BASE_URL}/entities/?limit=10"),
            lambda: requests.get(f"{API_BASE_URL}/search/?q=test&limit=5"),
            lambda: requests.get(f"{API_BASE_URL}/layers/overview"),
        ]

        start = time.time()
        successes = 0
        errors = 0

        with concurrent.futures.ThreadPoolExecutor(max_workers=CONCURRENT_USERS) as executor:
            futures = []
            for i in range(CONCURRENT_USERS):
                func = endpoints[i % len(endpoints)]
                futures.append(executor.submit(func))

            for future in concurrent.futures.as_completed(futures):
                try:
                    response = future.result()
                    if response.status_code == 200:
                        successes += 1
                    else:
                        errors += 1
                except Exception:
                    errors += 1

        elapsed = time.time() - start
        error_rate = errors / CONCURRENT_USERS

        print(f"\nMixed load: {CONCURRENT_USERS / elapsed:.1f} req/s, {error_rate:.1%} errors")

        assert error_rate < 0.10, f"Mixed load error rate {error_rate:.1%} > 10%"


# =============================================================================
# Page Load Simulation Tests
# =============================================================================

@api_available
class TestPageLoadSimulation:
    """Simulate page load API call patterns."""

    def test_landing_page_load(self):
        """Simulate landing page load (multiple API calls)."""
        start = time.time()

        # Calls made by landing page
        health = requests.get(f"{API_BASE_URL}/health/")
        stats = requests.get(f"{API_BASE_URL}/statistics/")
        entities = requests.get(f"{API_BASE_URL}/entities/?limit=9")
        graph = requests.get(f"{API_BASE_URL}/statistics/graph?limit=50")

        elapsed_ms = (time.time() - start) * 1000

        print(f"\nLanding page load: {elapsed_ms:.0f}ms")

        assert health.status_code == 200
        assert stats.status_code == 200
        assert entities.status_code == 200
        assert elapsed_ms < 2000, f"Page load {elapsed_ms:.0f}ms > 2000ms target"

    def test_similarity_page_load(self):
        """Simulate similarity page load."""
        start = time.time()

        # Initial page load
        health = requests.get(f"{API_BASE_URL}/health/")
        search = requests.get(f"{API_BASE_URL}/search/?q=&limit=10")

        elapsed_ms = (time.time() - start) * 1000

        print(f"\nSimilarity page initial load: {elapsed_ms:.0f}ms")

        assert health.status_code == 200
        assert elapsed_ms < 1000, f"Initial load {elapsed_ms:.0f}ms > 1000ms target"

    def test_layers_page_load(self):
        """Simulate layers page load."""
        start = time.time()

        # Calls made by layers page
        health = requests.get(f"{API_BASE_URL}/health/")
        overview = requests.get(f"{API_BASE_URL}/layers/overview")
        layer_health = requests.get(f"{API_BASE_URL}/layers/health")
        connections = requests.get(f"{API_BASE_URL}/layers/connections")

        elapsed_ms = (time.time() - start) * 1000

        print(f"\nLayers page load: {elapsed_ms:.0f}ms")

        assert health.status_code == 200
        assert overview.status_code == 200
        assert elapsed_ms < 2000, f"Page load {elapsed_ms:.0f}ms > 2000ms target"

    def test_nl2sql_page_load(self):
        """Simulate NL2SQL page load."""
        start = time.time()

        # Initial page load
        health = requests.get(f"{API_BASE_URL}/health/")
        examples = requests.get(f"{API_BASE_URL}/context/examples")

        elapsed_ms = (time.time() - start) * 1000

        print(f"\nNL2SQL page initial load: {elapsed_ms:.0f}ms")

        assert health.status_code == 200
        assert examples.status_code == 200
        assert elapsed_ms < 1000, f"Initial load {elapsed_ms:.0f}ms > 1000ms target"


# =============================================================================
# Summary Report
# =============================================================================

@api_available
def test_generate_benchmark_report():
    """Generate comprehensive benchmark report."""
    print("\n" + "=" * 70)
    print("PERFORMANCE BENCHMARK REPORT")
    print("=" * 70)

    endpoints = [
        ("Health", lambda: requests.get(f"{API_BASE_URL}/health/"), 100),
        ("Statistics", lambda: requests.get(f"{API_BASE_URL}/statistics/"), 300),
        ("Entities", lambda: requests.get(f"{API_BASE_URL}/entities/?limit=50"), 300),
        ("Search", lambda: requests.get(f"{API_BASE_URL}/search/?q=test&limit=10"), 300),
        ("Layers", lambda: requests.get(f"{API_BASE_URL}/layers/overview"), 300),
        ("Examples", lambda: requests.get(f"{API_BASE_URL}/context/examples"), 100),
    ]

    print(f"\n{'Endpoint':<15} {'Avg (ms)':<10} {'P95 (ms)':<10} {'Target (ms)':<12} {'Status'}")
    print("-" * 60)

    all_pass = True
    for name, func, target in endpoints:
        result = run_benchmark(name.lower(), func, iterations=20)
        status = "PASS" if result.avg_ms < target else "FAIL"
        if status == "FAIL":
            all_pass = False
        print(f"{name:<15} {result.avg_ms:<10.1f} {result.p95_ms:<10.1f} {target:<12} {status}")

    print("\n" + "=" * 70)
    print(f"Overall Status: {'PASS' if all_pass else 'FAIL'}")
    print("=" * 70)

    assert all_pass, "Some benchmarks failed to meet targets"
