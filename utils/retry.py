"""
Robust retry logic with exponential backoff for API calls and network operations.

Implements retry-with-backoff pattern suitable for rate-limited REST APIs and
transient WebSocket connection failures. Distinguishes between recoverable and
fatal errors.
"""
from __future__ import annotations

import asyncio
import logging
import random
from typing import Any, Awaitable, Callable, TypeVar

from config import MAX_RETRY_ATTEMPTS, RETRY_BACKOFF_SECONDS

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Exceptions that are considered permanent failures and should not be retried
FATAL_ERRORS = (
    ValueError,
    TypeError,
    KeyError,
    AttributeError,
)

# Exceptions that are temporary and should trigger retry
RECOVERABLE_ERRORS = (
    ConnectionError,
    TimeoutError,
    BrokenPipeError,
    OSError,
)


class RetryExhaustedError(Exception):
    """Raised when maximum retry attempts are exceeded."""

    pass


async def retry_with_backoff(
    func: Callable[..., Awaitable[T]],
    *args: Any,
    max_attempts: int | None = None,
    backoff_seconds: float | None = None,
    jitter: bool = True,
    on_retry: Callable[[int, Exception], None] | None = None,
) -> T:
    """
    Execute an async function with exponential backoff retry.

    Args:
        func: Async function to retry
        *args: Positional arguments to pass to func
        max_attempts: Maximum number of attempts (default: MAX_RETRY_ATTEMPTS)
        backoff_seconds: Initial backoff in seconds (default: RETRY_BACKOFF_SECONDS)
        jitter: Add randomness to backoff to prevent thundering herd
        on_retry: Optional callback(attempt, exception) called on retry

    Returns:
        Result of func(*args)

    Raises:
        RetryExhaustedError: If max_attempts exceeded
        Exception: Any exception raised by func that is not recoverable
    """
    max_attempts = max_attempts or MAX_RETRY_ATTEMPTS
    backoff_seconds = backoff_seconds or RETRY_BACKOFF_SECONDS

    attempt = 0
    last_exception: Exception | None = None

    while attempt < max_attempts:
        try:
            return await func(*args)
        except FATAL_ERRORS as exc:
            # Don't retry for programming errors
            logger.error("Fatal error in %s: %s", func.__name__, exc, exc_info=True)
            raise
        except Exception as exc:
            attempt += 1
            last_exception = exc

            if attempt >= max_attempts:
                break

            # Calculate backoff delay with exponential increase
            delay = backoff_seconds * (2 ** (attempt - 1))

            # Add jitter to prevent synchronized retries
            if jitter:
                delay += random.uniform(0, delay * 0.1)

            logger.warning(
                "Attempt %d/%d failed for %s: %s. Retrying in %.2fs",
                attempt,
                max_attempts,
                func.__name__,
                exc,
                delay,
            )

            if on_retry:
                on_retry(attempt, exc)

            await asyncio.sleep(delay)

    # All attempts exhausted
    raise RetryExhaustedError(
        f"Failed after {max_attempts} attempts for {func.__name__}. Last error: {last_exception}"
    ) from last_exception


def retry_sync(
    func: Callable[..., T],
    *args: Any,
    max_attempts: int | None = None,
    backoff_seconds: float | None = None,
    jitter: bool = True,
    on_retry: Callable[[int, Exception], None] | None = None,
) -> T:
    """
    Execute a sync function with exponential backoff retry.

    Args:
        func: Synchronous function to retry
        *args: Positional arguments to pass to func
        max_attempts: Maximum number of attempts
        backoff_seconds: Initial backoff in seconds
        jitter: Add randomness to backoff
        on_retry: Optional callback(attempt, exception) called on retry

    Returns:
        Result of func(*args)

    Raises:
        RetryExhaustedError: If max_attempts exceeded
        Exception: Any exception raised by func that is not recoverable
    """
    max_attempts = max_attempts or MAX_RETRY_ATTEMPTS
    backoff_seconds = backoff_seconds or RETRY_BACKOFF_SECONDS

    attempt = 0
    last_exception: Exception | None = None

    while attempt < max_attempts:
        try:
            return func(*args)
        except FATAL_ERRORS as exc:
            logger.error("Fatal error in %s: %s", func.__name__, exc, exc_info=True)
            raise
        except Exception as exc:
            attempt += 1
            last_exception = exc

            if attempt >= max_attempts:
                break

            delay = backoff_seconds * (2 ** (attempt - 1))

            if jitter:
                delay += random.uniform(0, delay * 0.1)

            logger.warning(
                "Attempt %d/%d failed for %s: %s. Retrying in %.2fs",
                attempt,
                max_attempts,
                func.__name__,
                exc,
                delay,
            )

            if on_retry:
                on_retry(attempt, exc)

            import time

            time.sleep(delay)

    raise RetryExhaustedError(
        f"Failed after {max_attempts} attempts for {func.__name__}. Last error: {last_exception}"
    ) from last_exception


def async_retry(
    retries: int = 3,
    delay: float = 2.0,
    backoff: float = 2.0,
    logger: logging.Logger | None = None,
    on_retry: Callable[[Exception, int], None] | None = None,
) -> Callable[..., Any]:
    """
    Decorator for retrying async functions with exponential backoff.

    Args:
        retries:  Maximum number of retry attempts.
        delay:    Initial delay between retries (seconds).
        backoff:  Multiplier applied to delay after each attempt.
        logger:   Optional logger for retry/failure messages.
        on_retry: Optional callback(exception, attempt) called before each retry.
    """
    import functools

    def decorator(func: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            attempt = 0
            current_delay = delay
            while True:
                try:
                    return await func(*args, **kwargs)
                except FATAL_ERRORS as exc:
                    if logger:
                        logger.error("Fatal error in %s: %s", func.__name__, exc, exc_info=True)
                    raise
                except Exception as exc:
                    attempt += 1
                    if attempt >= retries:
                        if logger:
                            logger.error("All retry attempts exhausted for %s: %s", func.__name__, exc)
                        raise
                    if logger:
                        logger.warning(
                            "Attempt %d/%d failed for %s: %s. Retrying in %.2fs",
                            attempt,
                            retries,
                            func.__name__,
                            exc,
                            current_delay,
                        )
                    # Fire on_retry callback if provided (signature: exc, attempt)
                    if on_retry:
                        try:
                            on_retry(exc, attempt)
                        except Exception:
                            pass  # Never let a callback kill the retry loop
                    await asyncio.sleep(current_delay)
                    current_delay *= backoff

        return wrapper

    return decorator

