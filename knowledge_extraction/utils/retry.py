"""
Retry utilities with exponential backoff.

This module provides decorators and functions for retrying failed operations
with configurable backoff strategies.
"""

import time
import logging
from typing import Callable, Type, Tuple, Optional, Any
from dataclasses import dataclass
from functools import wraps

from ..core.exceptions import RetryExhaustedException


logger = logging.getLogger(__name__)


@dataclass
class RetryConfig:
    """
    Configuration for retry behavior.

    Attributes:
        max_attempts: Maximum number of retry attempts
        initial_delay: Initial delay between retries in seconds
        max_delay: Maximum delay between retries in seconds
        exponential_base: Base for exponential backoff (delay *= base^attempt)
        jitter: Whether to add random jitter to delays
        retryable_exceptions: Tuple of exception types to retry on
    """

    max_attempts: int = 3
    initial_delay: float = 1.0
    max_delay: float = 60.0
    exponential_base: float = 2.0
    jitter: bool = True
    retryable_exceptions: Tuple[Type[Exception], ...] = (Exception,)

    def validate(self) -> None:
        """
        Validate retry configuration.

        Raises:
            ValueError: If configuration is invalid
        """
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")

        if self.initial_delay <= 0:
            raise ValueError("initial_delay must be positive")

        if self.max_delay < self.initial_delay:
            raise ValueError("max_delay must be >= initial_delay")

        if self.exponential_base < 1:
            raise ValueError("exponential_base must be >= 1")


def calculate_delay(
    attempt: int,
    initial_delay: float,
    max_delay: float,
    exponential_base: float,
    jitter: bool = True,
) -> float:
    """
    Calculate delay for a retry attempt using exponential backoff.

    Args:
        attempt: Attempt number (0-indexed)
        initial_delay: Initial delay in seconds
        max_delay: Maximum delay in seconds
        exponential_base: Base for exponential calculation
        jitter: Whether to add random jitter

    Returns:
        float: Delay in seconds
    """
    # Calculate exponential delay
    delay = initial_delay * (exponential_base ** attempt)

    # Cap at max_delay
    delay = min(delay, max_delay)

    # Add jitter if requested (±25% random variation)
    if jitter:
        import random
        jitter_range = delay * 0.25
        delay += random.uniform(-jitter_range, jitter_range)

    return max(0, delay)  # Ensure non-negative


def with_retry(
    config: Optional[RetryConfig] = None,
    max_attempts: Optional[int] = None,
    initial_delay: Optional[float] = None,
    max_delay: Optional[float] = None,
    backoff_factor: Optional[float] = None,
    exponential_base: Optional[float] = None,
    jitter: Optional[bool] = None,
    retryable_exceptions: Optional[Tuple[Type[Exception], ...]] = None,
) -> Callable:
    """
    Decorator to retry a function on failure.

    Can be used with a RetryConfig object or individual parameters.

    Args:
        config: RetryConfig object (if provided, individual params are ignored)
        max_attempts: Maximum retry attempts
        initial_delay: Initial delay between retries
        max_delay: Maximum delay between retries
        backoff_factor: Alias for exponential_base (multiplier for backoff)
        exponential_base: Base for exponential backoff calculation
        jitter: Whether to add random jitter to delays
        retryable_exceptions: Exceptions to retry on

    Returns:
        Callable: Decorated function

    Raises:
        RetryExhaustedException: If all retry attempts fail

    Example:
        >>> @with_retry(max_attempts=3, initial_delay=1.0, backoff_factor=2.0)
        ... def fetch_data():
        ...     # May fail transiently
        ...     return api.get("/data")

        >>> # Or with config object
        >>> config = RetryConfig(max_attempts=5, initial_delay=2.0)
        >>> @with_retry(config=config)
        ... def connect_to_database():
        ...     return db.connect()
    """
    # Use provided config or create from individual params
    if config is None:
        # backoff_factor is an alias for exponential_base
        exp_base = exponential_base or backoff_factor or 2.0
        config = RetryConfig(
            max_attempts=max_attempts or 3,
            initial_delay=initial_delay or 1.0,
            max_delay=max_delay or 60.0,
            exponential_base=exp_base,
            jitter=jitter if jitter is not None else True,
            retryable_exceptions=retryable_exceptions or (Exception,),
        )

    config.validate()

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            last_exception = None

            for attempt in range(config.max_attempts):
                try:
                    return func(*args, **kwargs)

                except config.retryable_exceptions as e:
                    last_exception = e

                    # Don't sleep after the last attempt
                    if attempt < config.max_attempts - 1:
                        delay = calculate_delay(
                            attempt,
                            config.initial_delay,
                            config.max_delay,
                            config.exponential_base,
                            config.jitter,
                        )

                        logger.warning(
                            f"Attempt {attempt + 1}/{config.max_attempts} failed for "
                            f"{func.__name__}: {str(e)}. Retrying in {delay:.2f}s..."
                        )

                        time.sleep(delay)
                    else:
                        logger.error(
                            f"All {config.max_attempts} attempts failed for {func.__name__}"
                        )

                except Exception as e:
                    # Non-retryable exception - raise immediately
                    logger.error(
                        f"Non-retryable exception in {func.__name__}: {str(e)}"
                    )
                    raise

            # All retries exhausted
            raise RetryExhaustedException(
                f"All retry attempts failed for {func.__name__}",
                details={
                    "function": func.__name__,
                    "attempts": config.max_attempts,
                    "last_error": str(last_exception),
                },
                cause=last_exception,
            )

        return wrapper
    return decorator


class RetryContext:
    """
    Context manager for retry logic.

    Alternative to the decorator for use in procedural code.

    Example:
        >>> config = RetryConfig(max_attempts=3)
        >>> with RetryContext(config) as retry_ctx:
        ...     for attempt in retry_ctx:
        ...         try:
        ...             result = api.call()
        ...             break  # Success - exit retry loop
        ...         except ApiError as e:
        ...             # Exception handling is done automatically
        ...             pass
    """

    def __init__(self, config: Optional[RetryConfig] = None):
        """
        Initialize retry context.

        Args:
            config: Retry configuration
        """
        self.config = config or RetryConfig()
        self.config.validate()
        self.current_attempt = 0
        self.failures = []

    def __enter__(self):
        """Enter context."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Exit context."""
        # Don't suppress exceptions
        return False

    def __iter__(self):
        """Iterate through retry attempts."""
        for attempt in range(self.config.max_attempts):
            self.current_attempt = attempt
            yield attempt

    def record_failure(self, exception: Exception) -> None:
        """
        Record a failure and sleep if not the last attempt.

        Args:
            exception: Exception that occurred
        """
        self.failures.append(exception)

        if self.current_attempt < self.config.max_attempts - 1:
            delay = calculate_delay(
                self.current_attempt,
                self.config.initial_delay,
                self.config.max_delay,
                self.config.exponential_base,
                self.config.jitter,
            )

            logger.warning(
                f"Attempt {self.current_attempt + 1}/{self.config.max_attempts} failed: "
                f"{str(exception)}. Retrying in {delay:.2f}s..."
            )

            time.sleep(delay)

    @property
    def max_attempts(self) -> int:
        """Get maximum attempts."""
        return self.config.max_attempts


def retry_on_exception(
    func: Callable,
    args: tuple = (),
    kwargs: Optional[dict] = None,
    config: Optional[RetryConfig] = None,
) -> Any:
    """
    Retry a function call with the given configuration.

    Functional alternative to the decorator.

    Args:
        func: Function to call
        args: Positional arguments
        kwargs: Keyword arguments
        config: Retry configuration

    Returns:
        Any: Function result

    Raises:
        RetryExhaustedException: If all retry attempts fail

    Example:
        >>> result = retry_on_exception(
        ...     api.fetch_data,
        ...     args=("dataset_id",),
        ...     config=RetryConfig(max_attempts=5)
        ... )
    """
    if kwargs is None:
        kwargs = {}

    if config is None:
        config = RetryConfig()

    config.validate()

    # Create a wrapped version of the function
    @with_retry(config=config)
    def wrapped():
        return func(*args, **kwargs)

    return wrapped()
