import httpx

from store_logging.filters import span_id_var, trace_id_var


def _inject_trace_headers(request: httpx.Request) -> None:
    """httpx request hook that attaches active trace/span IDs to outbound headers."""
    trace_id = trace_id_var.get()
    if not trace_id:
        return

    span_id = span_id_var.get() or "0000000000000000"
    # Convert 16-char hex span_id back to decimal if needed for X-Cloud-Trace-Context
    decimal_span = int(span_id, 16) if len(span_id) == 16 else 0

    request.headers.setdefault("X-Cloud-Trace-Context", f"{trace_id}/{decimal_span};o=1")
    request.headers.setdefault("traceparent", f"00-{trace_id}-{span_id}-01")


async def _inject_trace_headers_async(request: httpx.Request) -> None:
    _inject_trace_headers(request)


def create_traced_async_client(**kwargs: object) -> httpx.AsyncClient:
    """Returns an httpx.AsyncClient pre-configured to propagate trace context."""
    existing_hooks = kwargs.pop("event_hooks", None)
    hooks: dict[str, list[object]] = dict(existing_hooks) if isinstance(existing_hooks, dict) else {}
    request_hooks = list(hooks.get("request", []))
    request_hooks.append(_inject_trace_headers_async)
    hooks["request"] = request_hooks
    return httpx.AsyncClient(event_hooks=hooks, **kwargs)  # type: ignore[arg-type]


def create_traced_client(**kwargs: object) -> httpx.Client:
    """Returns a synchronous httpx.Client pre-configured to propagate trace context."""
    existing_hooks = kwargs.pop("event_hooks", None)
    hooks: dict[str, list[object]] = dict(existing_hooks) if isinstance(existing_hooks, dict) else {}
    request_hooks = list(hooks.get("request", []))
    request_hooks.append(_inject_trace_headers)
    hooks["request"] = request_hooks
    return httpx.Client(event_hooks=hooks, **kwargs)  # type: ignore[arg-type]
