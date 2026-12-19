import json
import logging

import httpx
import pytest
from fastapi import FastAPI
from store_logging import (
    CloudTraceMiddleware,
    create_traced_async_client,
    setup_logging,
)
from store_logging.filters import GKEContextAndMaskingFilter, span_id_var, trace_id_var


def test_pii_and_card_masking_in_message_and_json_fields() -> None:
    log_filter = GKEContextAndMaskingFilter(service_name="billing-service")
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="Charging card 4532-0151-1283-0366 for SSN 123-45-6789",
        args=(),
        exc_info=None,
    )
    record.json_fields = {
        "card_number": "4532015112830366",
        "nested": {"ssn": "123-45-6789", "note": "Card 4532 0151 1283 0366"},
        "amount": 50.0,
    }

    assert log_filter.filter(record) is True
    assert record.msg == "Charging card ****-****-****-0366 for SSN ***-**-****"
    assert record.json_fields["card_number"] == "***REDACTED***"
    assert record.json_fields["nested"]["ssn"] == "***REDACTED***"
    assert record.json_fields["nested"]["note"] == "Card ****-****-****-0366"
    assert record.json_fields["amount"] == 50.0
    assert record.json_fields["service"] == "billing-service"


def test_masking_formatted_httpx_url() -> None:
    record = logging.LogRecord(
        name="httpx",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="HTTP Request: %s %s",
        args=("POST", httpx.URL("http://payment/charge?card_number=4532-0151-1283-0366")),
        exc_info=None,
    )

    GKEContextAndMaskingFilter(service_name="billing-service").filter(record)

    assert record.getMessage() == "HTTP Request: POST http://payment/charge?card_number=****-****-****-0366"


def test_masking_mapping_format_arguments() -> None:
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Card %(card)s token %(token)s",
        args=({"card": "4532015112830366", "token": "secret-value"},),
        exc_info=None,
    )

    GKEContextAndMaskingFilter(service_name="billing-service").filter(record)

    assert record.getMessage() == "Card ****-****-****-0366 token ***REDACTED***"


def test_gke_structured_json_output(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("ENV", "GKE")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "test-gcp-proj")
    setup_logging(service_name="payment-service")

    t_token = trace_id_var.set("105445aa7843bc8bf206b12000100000")
    s_token = span_id_var.set("0000000000003039")
    try:
        logger = logging.getLogger("payment_service.test")
        logger.info("Card 4532015112830366 approved", extra={"json_fields": {"token": "secret-abc"}})
    finally:
        trace_id_var.reset(t_token)
        span_id_var.reset(s_token)

    captured = capsys.readouterr()
    raw_output = captured.out.strip().splitlines()[-1]
    payload = json.loads(raw_output)

    assert payload["severity"] == "INFO"
    assert payload["message"] == "Card ****-****-****-0366 approved"
    assert payload["token"] == "***REDACTED***"
    assert payload["service"] == "payment-service"
    assert payload["logging.googleapis.com/trace"] == "projects/test-gcp-proj/traces/105445aa7843bc8bf206b12000100000"
    assert payload["logging.googleapis.com/spanId"] == "0000000000003039"


@pytest.mark.anyio
async def test_middleware_and_outbound_httpx_trace_propagation() -> None:
    captured_outbound_headers: dict[str, str] = {}

    def mock_payment_handler(request: httpx.Request) -> httpx.Response:
        captured_outbound_headers.update(dict(request.headers))
        return httpx.Response(200, json={"status": "ok"})

    app = FastAPI()
    app.add_middleware(CloudTraceMiddleware)

    @app.get("/trigger")
    async def trigger_downstream() -> dict[str, str]:
        transport = httpx.MockTransport(mock_payment_handler)
        async with create_traced_async_client(base_url="http://payment-service", transport=transport) as client:
            await client.post("/charge")
        return {"status": "done"}

    asgi_transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=asgi_transport, base_url="http://billing-service") as test_client:
        res = await test_client.get(
            "/trigger",
            headers={"X-Cloud-Trace-Context": "105445aa7843bc8bf206b12000100000/12345;o=1"},
        )

    assert res.status_code == 200
    assert captured_outbound_headers["x-cloud-trace-context"] == "105445aa7843bc8bf206b12000100000/12345;o=1"
    assert captured_outbound_headers["traceparent"] == "00-105445aa7843bc8bf206b12000100000-0000000000003039-01"
