from collections.abc import Callable
from typing import Any

from store_logging.filters import span_id_var, trace_id_var


class CloudTraceMiddleware:
    """Framework-agnostic ASGI middleware (works with FastAPI, Starlette, Litestar)."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Callable[..., Any], send: Callable[..., Any]) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        trace_id: str | None = None
        span_id: str | None = None

        # Format: X-Cloud-Trace-Context: TRACE_ID/SPAN_ID;o=TRACE_TRUE
        cloud_trace = headers.get(b"x-cloud-trace-context", b"").decode("latin1")
        if cloud_trace:
            parts = cloud_trace.split(";")[0].split("/")
            trace_id = parts[0] or None
            if len(parts) > 1 and parts[1]:
                span_id = f"{int(parts[1]):016x}" if parts[1].isdigit() else parts[1]

        # Fallback to W3C traceparent: 00-TRACE_ID-SPAN_ID-01
        if not trace_id:
            traceparent = headers.get(b"traceparent", b"").decode("latin1")
            tp_parts = traceparent.split("-")
            if len(tp_parts) >= 3:
                trace_id, span_id = tp_parts[1], tp_parts[2]

        t_token = trace_id_var.set(trace_id)
        s_token = span_id_var.set(span_id)
        try:
            await self.app(scope, receive, send)
        finally:
            trace_id_var.reset(t_token)
            span_id_var.reset(s_token)
