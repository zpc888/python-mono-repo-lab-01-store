from store_logging import CloudTraceMiddleware, create_traced_async_client, setup_logging

setup_logging(service_name="billing-service")

import logging

from fastapi import FastAPI

logger = logging.getLogger(__name__)
app = FastAPI()
app.add_middleware(CloudTraceMiddleware)


@app.post("/pay-invoice")
async def pay_invoice(card_number: str, amount: float) -> dict[str, str]:
    logger.info("Calling payment-service", extra={"json_fields": {"amount": amount}})

    # Automatically forwards X-Cloud-Trace-Context & traceparent headers to payment-service
    async with create_traced_async_client(base_url="http://payment-service:8080") as client:
        resp = await client.post("/charge", params={"card_number": card_number, "amount": amount})
        resp.raise_for_status()

    return {"status": "paid"}
