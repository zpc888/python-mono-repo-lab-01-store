from store_logging import CloudTraceMiddleware, setup_logging

setup_logging(service_name="payment-service")

import logging

from fastapi import FastAPI

logger = logging.getLogger(__name__)
app = FastAPI()
app.add_middleware(CloudTraceMiddleware)


@app.post("/charge")
async def charge_card(card_number: str, amount: float) -> dict[str, str]:
    # Card number in message becomes ****-****-****-1111; 'card_number' key becomes ***REDACTED***
    logger.info(
        f"Processing payment with card {card_number}",
        extra={"json_fields": {"card_number": card_number, "amount": amount}},
    )
    return {"status": "charged"}