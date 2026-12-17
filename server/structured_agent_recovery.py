"""Bounded HTTP retries for specification analysis; no build side effects."""

import asyncio
import random
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Optional

import httpx


class StructuredAgentFailure(Exception):
    def __init__(self, kind: str, *, retryable: bool = False, details: Optional[dict] = None):
        super().__init__(kind)
        self.kind = kind
        self.retryable = retryable
        self.details = details or {}


def redact_failure_data(value: Any, api_key: str) -> Any:
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if str(key).lower().replace("-", "_") in {
                "authorization", "api_key", "access_token", "refresh_token", "password", "secret",
            } else redact_failure_data(item, api_key)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_failure_data(item, api_key) for item in value]
    if isinstance(value, str):
        if api_key:
            value = value.replace(api_key, "[REDACTED]")
        return re.sub(r"(?i)Bearer\s+[^\s\"']+", "Bearer [REDACTED]", value)
    return value


def retry_after_seconds(response: httpx.Response) -> Optional[float]:
    milliseconds = response.headers.get("retry-after-ms")
    value = response.headers.get("retry-after")
    try:
        if milliseconds is not None:
            return max(0.0, float(milliseconds) / 1000)
        if value is not None:
            try:
                return max(0.0, float(value))
            except ValueError:
                date = parsedate_to_datetime(value)
                if date.tzinfo is None:
                    date = date.replace(tzinfo=timezone.utc)
                return max(0.0, (date - datetime.now(timezone.utc)).total_seconds())
    except (ValueError, TypeError, OverflowError):
        pass
    return None


def response_failure(response: httpx.Response) -> StructuredAgentFailure:
    try:
        body = response.json()
    except ValueError:
        body = response.text
    error = body.get("error") if isinstance(body, dict) else None
    code = str(error.get("code") or error.get("type") or "") if isinstance(error, dict) else ""
    quota_error = code in {"insufficient_quota", "billing_hard_limit_reached", "organization_usage_limit_exceeded", "credit_balance_exhausted"}
    retryable = (response.status_code in {408, 409, 429} or response.status_code >= 500) and not quota_error
    # A provider can explicitly decline retry even for a normally transient status.
    if response.headers.get("x-should-retry") == "false":
        retryable = False
    return StructuredAgentFailure(
        "quota_exceeded" if quota_error else "http_error", retryable=retryable,
        details={"http_status": response.status_code, "provider_error_code": code,
                 "request_id": response.headers.get("x-request-id", ""),
                 "raw_response": body},
    )


async def request_with_recovery(
    *, url: str, api_key: str, payload: dict, timeout_seconds: float,
    deadline: float, max_retries: int, parse_response: Callable[[httpx.Response], Any],
    on_failure: Callable[[dict], None],
) -> Any:
    started = time.monotonic()
    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout_seconds, connect=min(10.0, timeout_seconds))) as client:
        for attempt in range(1, max_retries + 2):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                on_failure({"error_kind": "deadline_exceeded", "attempt": attempt - 1,
                            "retryable": True, "will_retry": False,
                            "elapsed_seconds": round(time.monotonic() - started, 3)})
                return None
            response = None
            try:
                response = await asyncio.wait_for(
                    client.post(url, headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}, json=payload),
                    timeout=min(timeout_seconds, remaining),
                )
                if response.is_error:
                    raise response_failure(response)
                result = parse_response(response)
                return result
            except (asyncio.TimeoutError, httpx.TimeoutException):
                failure = StructuredAgentFailure("timeout", retryable=True)
            except httpx.TransportError:
                failure = StructuredAgentFailure("connection_error", retryable=True)
            except StructuredAgentFailure as exc:
                failure = exc
            except (httpx.HTTPError, ValueError):
                failure = StructuredAgentFailure("invalid_request")

            remaining = deadline - time.monotonic()
            delay = retry_after_seconds(response) if response is not None else None
            if delay is None:
                delay = min(8.0, 2 ** (attempt - 1)) + random.uniform(0, 0.25)
            will_retry = failure.retryable and attempt <= max_retries and remaining > delay
            diagnostic = redact_failure_data({
                **failure.details, "error_kind": failure.kind, "attempt": attempt,
                "retryable": failure.retryable, "will_retry": will_retry,
                "retry_delay_seconds": round(delay, 3) if will_retry else None,
                "elapsed_seconds": round(time.monotonic() - started, 3),
            }, api_key)
            on_failure(diagnostic)
            if not will_retry:
                return None
            await asyncio.sleep(delay)
    return None


def run_request_with_recovery(**kwargs: Any) -> Any:
    # The FastAPI /generate route is synchronous and runs in its worker thread.
    # wait_for cancels a timed-out HTTP request, rather than leaving a late worker
    # to finish after another attempt has started.
    return asyncio.run(request_with_recovery(**kwargs))
