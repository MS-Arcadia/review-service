"""The correlation id survives an unhandled exception.

`install_error_handlers`'s catch-all `Exception` handler logs "unhandled exception", and
Starlette pulls a handler registered for `Exception` (or 500) out of the normal chain into
`ServerErrorMiddleware`, which sits *outside every user middleware*. Two independent bugs
each hid the id from it, and either alone was enough:

1. `CorrelationIdMiddleware` was registered *before* `_observe` (the metrics middleware,
   applied via `@app.middleware("http")`) — and Starlette's `add_middleware()` prepends, so
   the middleware added *last* ends up *outer*most. That put metrics outside correlation.
   `BaseHTTPMiddleware` runs everything inside it in a separate `anyio` task and, on an
   exception, re-raises it back in the *parent* task rather than the one where it
   originated — so `correlation_id_var.set(...)`, made inside correlation's own (inner,
   child) task, was invisible once the exception hopped back out into metrics' task.

2. `CorrelationIdMiddleware.dispatch()` itself had a bare `finally: correlation_id_var.reset(token)`,
   which ran as the exception unwound through *this* frame — before it ever reached
   `install_error_handlers`, regardless of the ordering bug above.

`ContextLogger._log` reads `correlation_id_var.get()` directly at the call site and puts it
into `extra["correlation_id"]`, which stdlib `logging` turns into a plain attribute on the
`LogRecord` — so, unlike some other services on this platform, `caplog`'s raw records already
carry it; no custom handler is needed here.
"""

from __future__ import annotations

import logging
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.core.errors import install_error_handlers
from src.interfaces.middleware.correlation import (
    CorrelationIdMiddleware,
)

_HEADER = "X-Correlation-ID"


def _new_id() -> str:
    """`CorrelationIdMiddleware` only trusts a header that parses as a UUID — anything
    else is discarded and a fresh one minted — unlike every other service on this
    platform, which reuses whatever string arrives. Real UUIDs sidestep that here."""
    return str(uuid.uuid4())


def _build_app() -> FastAPI:
    """Mirrors `src/main.py`'s current (fixed) wiring: `_observe` registered first,
    `CorrelationIdMiddleware` added last so it ends up outermost."""
    app = FastAPI()

    @app.middleware("http")
    async def _observe(request, call_next):
        return await call_next(request)

    install_error_handlers(app)
    app.add_middleware(CorrelationIdMiddleware)

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("deliberate failure for the test")

    @app.get("/ok")
    async def ok() -> dict[str, str]:
        return {"status": "fine"}

    return app


@pytest.fixture
def client() -> TestClient:
    return TestClient(_build_app(), raise_server_exceptions=False)


def test_the_error_log_line_carries_the_same_id(
    client: TestClient, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.INFO)
    sent = _new_id()

    client.get("/boom", headers={_HEADER: sent})

    # Specifically the line install_error_handlers's catch-all writes — not
    # CorrelationIdMiddleware's own "Request failed" line, logged one frame further in,
    # before any hop, which correctly carries the id regardless of this bug.
    unhandled = [r for r in caplog.records if "unhandled exception" in r.getMessage()]
    assert unhandled, "the unhandled-exception handler must log something"
    logged_ids = {getattr(r, "correlation_id", None) for r in unhandled}
    assert sent in logged_ids, (
        f"the unhandled-exception log line did not carry the request's correlation id "
        f"(saw {logged_ids!r})"
    )


def test_a_successful_request_still_gets_its_id_back(client: TestClient):
    sent = _new_id()
    response = client.get("/ok", headers={_HEADER: sent})

    assert response.status_code == 200
    assert response.headers[_HEADER] == sent


def test_the_old_registration_order_reproduces_the_bug(
    caplog: pytest.LogCaptureFixture,
):
    """Pins the actual failure mode down: with the middleware added *before* `_observe`
    (the order this shipped with), the id is lost. If this test ever starts failing, the
    bug it documents is a regression risk again even though the tests above still pass."""
    app = FastAPI()
    app.add_middleware(CorrelationIdMiddleware)
    install_error_handlers(app)

    @app.middleware("http")
    async def _observe(request, call_next):
        return await call_next(request)

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("deliberate failure for the test")

    caplog.set_level(logging.INFO)
    broken_client = TestClient(app, raise_server_exceptions=False)
    sent = _new_id()

    broken_client.get("/boom", headers={_HEADER: sent})

    unhandled = [r for r in caplog.records if "unhandled exception" in r.getMessage()]
    assert unhandled
    logged_ids = {getattr(r, "correlation_id", None) for r in unhandled}
    assert sent not in logged_ids
