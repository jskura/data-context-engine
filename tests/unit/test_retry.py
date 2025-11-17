"""
Unit tests for retry utilities.

This module tests the retry decorator, RetryConfig, and retry helper functions.
"""

import pytest
import time
from unittest.mock import Mock, patch

from knowledge_extraction.utils.retry import (
    RetryConfig,
    with_retry,
    RetryContext,
    retry_on_exception,
    calculate_delay,
)
from knowledge_extraction.core.exceptions import RetryExhaustedException


class TestRetryConfig:
    """Tests for RetryConfig class."""

    def test_create_default_config(self):
        """Test creating config with default values."""
        config = RetryConfig()

        assert config.max_attempts == 3
        assert config.initial_delay == 1.0
        assert config.max_delay == 60.0
        assert config.exponential_base == 2.0
        assert config.jitter is True
        assert config.retryable_exceptions == (Exception,)

    def test_create_custom_config(self):
        """Test creating config with custom values."""
        config = RetryConfig(
            max_attempts=5,
            initial_delay=2.0,
            max_delay=120.0,
            exponential_base=3.0,
            jitter=False,
            retryable_exceptions=(ValueError, TypeError),
        )

        assert config.max_attempts == 5
        assert config.initial_delay == 2.0
        assert config.max_delay == 120.0
        assert config.exponential_base == 3.0
        assert config.jitter is False
        assert config.retryable_exceptions == (ValueError, TypeError)

    def test_config_validation_invalid_max_attempts(self):
        """Test that validation fails with invalid max_attempts."""
        config = RetryConfig(max_attempts=0)

        with pytest.raises(ValueError, match="max_attempts must be at least 1"):
            config.validate()

    def test_config_validation_invalid_initial_delay(self):
        """Test that validation fails with invalid initial_delay."""
        config = RetryConfig(initial_delay=0)

        with pytest.raises(ValueError, match="initial_delay must be positive"):
            config.validate()

        config = RetryConfig(initial_delay=-1.0)
        with pytest.raises(ValueError, match="initial_delay must be positive"):
            config.validate()

    def test_config_validation_invalid_max_delay(self):
        """Test that validation fails when max_delay < initial_delay."""
        config = RetryConfig(initial_delay=10.0, max_delay=5.0)

        with pytest.raises(ValueError, match="max_delay must be >= initial_delay"):
            config.validate()

    def test_config_validation_invalid_exponential_base(self):
        """Test that validation fails with invalid exponential_base."""
        config = RetryConfig(exponential_base=0.5)

        with pytest.raises(ValueError, match="exponential_base must be >= 1"):
            config.validate()

    def test_config_validation_success(self):
        """Test that validation succeeds with valid config."""
        config = RetryConfig(
            max_attempts=5,
            initial_delay=1.0,
            max_delay=60.0,
            exponential_base=2.0,
        )

        # Should not raise
        config.validate()


class TestCalculateDelay:
    """Tests for calculate_delay function."""

    def test_calculate_delay_exponential(self):
        """Test exponential backoff calculation."""
        # Attempt 0: 1.0 * 2^0 = 1.0
        delay = calculate_delay(0, 1.0, 60.0, 2.0, jitter=False)
        assert delay == 1.0

        # Attempt 1: 1.0 * 2^1 = 2.0
        delay = calculate_delay(1, 1.0, 60.0, 2.0, jitter=False)
        assert delay == 2.0

        # Attempt 2: 1.0 * 2^2 = 4.0
        delay = calculate_delay(2, 1.0, 60.0, 2.0, jitter=False)
        assert delay == 4.0

    def test_calculate_delay_max_capping(self):
        """Test that delay is capped at max_delay."""
        # With base 2 and initial delay 1, attempt 10 would be 1024
        # But should be capped at max_delay
        delay = calculate_delay(10, 1.0, 60.0, 2.0, jitter=False)
        assert delay == 60.0

    def test_calculate_delay_with_jitter(self):
        """Test that jitter adds variation."""
        delays = [
            calculate_delay(1, 1.0, 60.0, 2.0, jitter=True)
            for _ in range(10)
        ]

        # Expected base delay is 2.0
        # With jitter, should vary by ±25%
        # So range is [1.5, 2.5]
        assert all(1.5 <= d <= 2.5 for d in delays)

        # Delays should not all be identical (extremely unlikely)
        assert len(set(delays)) > 1

    def test_calculate_delay_non_negative(self):
        """Test that delay is never negative."""
        # Even with jitter, delay should be non-negative
        for attempt in range(10):
            delay = calculate_delay(attempt, 0.1, 60.0, 2.0, jitter=True)
            assert delay >= 0


class TestWithRetryDecorator:
    """Tests for with_retry decorator."""

    def test_retry_success_first_attempt(self):
        """Test that successful function doesn't retry."""
        mock_func = Mock(return_value="success")

        @with_retry(max_attempts=3, initial_delay=0.1)
        def test_func():
            return mock_func()

        result = test_func()

        assert result == "success"
        assert mock_func.call_count == 1

    def test_retry_success_after_failures(self):
        """Test that function retries until success."""
        call_count = 0

        @with_retry(max_attempts=3, initial_delay=0.1)
        def test_func():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("Temporary error")
            return "success"

        result = test_func()

        assert result == "success"
        assert call_count == 3

    def test_retry_exhausted(self):
        """Test that retry raises RetryExhaustedException when all attempts fail."""
        @with_retry(max_attempts=3, initial_delay=0.1)
        def test_func():
            raise ValueError("Always fails")

        with pytest.raises(RetryExhaustedException) as exc_info:
            test_func()

        exception = exc_info.value
        assert "All retry attempts failed" in exception.message
        assert exception.details["attempts"] == 3
        assert exception.cause is not None

    def test_retry_with_config_object(self):
        """Test using RetryConfig object."""
        config = RetryConfig(max_attempts=2, initial_delay=0.1)
        call_count = 0

        @with_retry(config=config)
        def test_func():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise ValueError("Fail once")
            return "success"

        result = test_func()

        assert result == "success"
        assert call_count == 2

    def test_retry_specific_exceptions_only(self):
        """Test that only specified exceptions are retried."""
        @with_retry(
            max_attempts=3,
            initial_delay=0.1,
            retryable_exceptions=(ValueError,)
        )
        def test_func_retryable():
            raise ValueError("Retryable")

        @with_retry(
            max_attempts=3,
            initial_delay=0.1,
            retryable_exceptions=(ValueError,)
        )
        def test_func_non_retryable():
            raise TypeError("Not retryable")

        # ValueError should be retried
        with pytest.raises(RetryExhaustedException):
            test_func_retryable()

        # TypeError should raise immediately
        with pytest.raises(TypeError):
            test_func_non_retryable()

    @patch('time.sleep')
    def test_retry_delays(self, mock_sleep):
        """Test that retry delays are correct."""
        call_count = 0

        @with_retry(max_attempts=3, initial_delay=1.0)
        def test_func():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("Fail")
            return "success"

        test_func()

        # Should have slept twice (after 1st and 2nd failures)
        assert mock_sleep.call_count == 2

    def test_retry_preserves_function_metadata(self):
        """Test that decorator preserves function metadata."""
        @with_retry(max_attempts=3)
        def my_function():
            """My docstring."""
            pass

        assert my_function.__name__ == "my_function"
        assert my_function.__doc__ == "My docstring."


class TestRetryContext:
    """Tests for RetryContext context manager."""

    def test_retry_context_success(self):
        """Test successful retry with context manager."""
        config = RetryConfig(max_attempts=3, initial_delay=0.1)
        call_count = 0

        with RetryContext(config) as ctx:
            for attempt in ctx:
                call_count += 1
                try:
                    if call_count < 2:
                        raise ValueError("Fail once")
                    break  # Success
                except ValueError as e:
                    ctx.record_failure(e)
                    if attempt == ctx.max_attempts - 1:
                        raise

        assert call_count == 2

    def test_retry_context_exhausted(self):
        """Test that all attempts are used."""
        config = RetryConfig(max_attempts=3, initial_delay=0.1)
        attempts_made = []

        try:
            with RetryContext(config) as ctx:
                for attempt in ctx:
                    attempts_made.append(attempt)
                    try:
                        raise ValueError("Always fails")
                    except ValueError as e:
                        ctx.record_failure(e)
                        if attempt == ctx.max_attempts - 1:
                            raise
        except ValueError:
            pass

        assert len(attempts_made) == 3
        assert attempts_made == [0, 1, 2]

    def test_retry_context_record_failure(self):
        """Test recording failures."""
        config = RetryConfig(max_attempts=3, initial_delay=0.1)
        ctx = RetryContext(config)

        error1 = ValueError("Error 1")
        error2 = ValueError("Error 2")

        ctx.record_failure(error1)
        ctx.record_failure(error2)

        assert len(ctx.failures) == 2
        assert ctx.failures[0] == error1
        assert ctx.failures[1] == error2


class TestRetryOnException:
    """Tests for retry_on_exception function."""

    def test_retry_function_success(self):
        """Test retrying a function call."""
        mock_func = Mock(return_value="success")

        result = retry_on_exception(
            mock_func,
            args=("arg1", "arg2"),
            kwargs={"key": "value"},
            config=RetryConfig(max_attempts=3, initial_delay=0.1),
        )

        assert result == "success"
        mock_func.assert_called_once_with("arg1", "arg2", key="value")

    def test_retry_function_with_retries(self):
        """Test that function is retried on failure."""
        call_count = 0

        def test_func():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise ValueError("Fail once")
            return "success"

        result = retry_on_exception(
            test_func,
            config=RetryConfig(max_attempts=3, initial_delay=0.1),
        )

        assert result == "success"
        assert call_count == 2

    def test_retry_function_exhausted(self):
        """Test that RetryExhaustedException is raised."""
        def always_fails():
            raise ValueError("Always fails")

        with pytest.raises(RetryExhaustedException):
            retry_on_exception(
                always_fails,
                config=RetryConfig(max_attempts=3, initial_delay=0.1),
            )


class TestRetryIntegration:
    """Integration tests for retry functionality."""

    @patch('time.sleep')
    def test_realistic_api_retry(self, mock_sleep):
        """Test realistic API retry scenario."""
        attempts = []

        class ApiClient:
            def __init__(self):
                self.call_count = 0

            @with_retry(
                max_attempts=5,
                initial_delay=1.0,
                retryable_exceptions=(ConnectionError, TimeoutError)
            )
            def fetch_data(self):
                self.call_count += 1
                attempts.append(self.call_count)

                # Simulate transient failures
                if self.call_count <= 2:
                    raise ConnectionError("Network error")
                elif self.call_count == 3:
                    raise TimeoutError("Timeout")
                else:
                    return {"data": "success"}

        client = ApiClient()
        result = client.fetch_data()

        assert result == {"data": "success"}
        assert client.call_count == 4
        assert attempts == [1, 2, 3, 4]
        # Should have slept 3 times
        assert mock_sleep.call_count == 3
