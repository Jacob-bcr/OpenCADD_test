"""
Retry/backoff helper for ChEMBL web-client calls (identical copy in each
node directory so node_runner's flat sys.path layout works whether the
whole package or a single node is installed).

Retry semantics:
- 3 attempts by default, 2s/4s/8s exponential backoff.
- Retried: chembl_webresource_client.http_errors.HttpApplicationError (500) /
  HttpBadGateway (502) / HttpServiceUnavailable (503) / HttpGatewayTimeout
  (504), requests' ConnectionError / Timeout / ChunkedEncodingError. A
  string-match fallback catches module-import exceptions
  ("Error getting schema ... status 5xx ...") and the HTML error pages
  EBI returns on 500s, which don't go through the typed classes.
- After the last attempt the original exception is re-raised unchanged.
"""

from __future__ import annotations

import time
from typing import Callable, Iterable, TypeVar

T = TypeVar("T")


def _is_retryable(exc: BaseException) -> bool:
    try:
        from chembl_webresource_client.http_errors import (
            HttpApplicationError,
            HttpBadGateway,
            HttpGatewayTimeout,
            HttpServiceUnavailable,
        )
        # HttpApplicationError is the chembl client's class for upstream 500s
        # (EBI returns an HTML error page under load); treat as transient.
        if isinstance(exc, (HttpApplicationError, HttpBadGateway,
                            HttpGatewayTimeout, HttpServiceUnavailable)):
            return True
    except ImportError:
        pass

    try:
        from requests.exceptions import (
            ChunkedEncodingError,
            ConnectionError as RequestsConnectionError,
            ReadTimeout,
            Timeout,
        )
        if isinstance(exc, (RequestsConnectionError, Timeout, ReadTimeout, ChunkedEncodingError)):
            return True
    except ImportError:
        pass

    msg = str(exc)
    retryable_markers = (
        "status 500",
        "status 502",
        "status 503",
        "status 504",
        "Error: 500",
        "Error: 502",
        "Error: 503",
        "Error: 504",
        "Bad Gateway",
        "Service Unavailable",
        "Gateway Time-out",
        "GatewayTimeout",
        "technical error",  # EBI 500 HTML page
        "currently unavailable",  # EBI 500 HTML page
        "timed out",
        "Connection reset",
        "ConnectionResetError",
    )
    return any(marker in msg for marker in retryable_markers)


def retry_transient(
    fn: Callable[[], T],
    *,
    attempts: int = 3,
    backoff_seconds: Iterable[float] = (2.0, 4.0, 8.0),
    on_retry: Callable[[int, BaseException, float], None] | None = None,
) -> T:
    """Run `fn()`; retry on transient network/5xx errors with backoff.

    `on_retry(attempt_number_just_failed, exception, sleep_seconds)` is
    called before each sleep — the node uses it to emit a stream_log line.
    """
    backoff = list(backoff_seconds)
    last_exc: BaseException | None = None
    for i in range(attempts):
        try:
            return fn()
        except BaseException as e: # noqa: BLE001 — re-raised unchanged below
            last_exc = e
            if i == attempts - 1 or not _is_retryable(e):
                raise
            sleep_s = backoff[min(i, len(backoff) - 1)]
            if on_retry is not None:
                try:
                    on_retry(i + 1, e, sleep_s)
                except Exception:
                    pass
            time.sleep(sleep_s)
    assert last_exc is not None
    raise last_exc
