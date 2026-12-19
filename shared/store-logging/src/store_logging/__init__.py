import logging
import os
import sys

from store_logging.filters import GKEContextAndMaskingFilter
from store_logging.http_client import create_traced_async_client, create_traced_client
from store_logging.middleware import CloudTraceMiddleware

__all__ = ["CloudTraceMiddleware", "create_traced_async_client", "create_traced_client", "setup_logging"]


def setup_logging(service_name: str, level: int | None = None) -> None:
    log_level = level or getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO)
    is_gke = os.getenv("ENV", "").upper() == "GKE"
    gcp_project = os.getenv("GOOGLE_CLOUD_PROJECT") or os.getenv("GCP_PROJECT")

    context_filter = GKEContextAndMaskingFilter(
        service_name=service_name,
        gcp_project_id=gcp_project,
    )

    if is_gke:
        from google.cloud.logging.handlers import StructuredLogHandler

        handler: logging.Handler = StructuredLogHandler(stream=sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))
    else:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(
            logging.Formatter(f"%(asctime)s [%(levelname)s] [{service_name}] %(name)s: %(message)s")
        )

    # Attach filter to the handler so ALL loggers propagating to root get masked & traced
    handler.filters.insert(0, context_filter)
    logging.basicConfig(level=log_level, handlers=[handler], force=True)

    for noisy in ("urllib3", "google.auth", "uvicorn.access"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
