# Store logging playbook

This workspace demonstrates shared logging and trace propagation across billing and payment services. Its monorepo structure references [Apache Airflow](https://github.com/apache/airflow) and several articles using workspace style.

## Prerequisites

- Python 3.12 or later and [uv](https://docs.astral.sh/uv/)
- Docker and Docker Compose for the container example
- `jq` for pretty-printing JSON logs (optional)

Run commands from the repository root.

## Run locally

Install the workspace packages:

```sh
uv sync --all-packages
```

Start the payment service in plain-text logging mode:

```sh
uv run --package payment-service uvicorn payment_service.main:app --port 8001
```

Alternatively, start it in GKE mode for structured JSON logs and Cloud Trace correlation:

```sh
ENV=GKE GOOGLE_CLOUD_PROJECT=my-gcp-prod \
  uv run --package payment-service uvicorn payment_service.main:app --port 8001
```

In another terminal, send a request using a test card number:

```sh
curl -X POST "http://localhost:8001/charge?card_number=4532-0151-1283-0366&amount=99.50" \
  -H "X-Cloud-Trace-Context: 105445aa7843bc8bf206b12000100000/12345;o=1"
```

The response is `{"status":"charged"}`. In GKE mode, the application log includes fields like:

```json
{
  "message": "Processing payment with card ****-****-****-0366",
  "severity": "INFO",
  "logging.googleapis.com/trace": "projects/my-gcp-prod/traces/105445aa7843bc8bf206b12000100000",
  "logging.googleapis.com/spanId": "0000000000003039",
  "card_number": "***REDACTED***",
  "amount": 99.5,
  "service": "payment-service"
}
```

## Run with Docker Compose

Build and start both services:

```sh
docker compose up --build -d
```

Send a request to billing, which calls payment:

```sh
curl -X POST "http://localhost:8080/pay-invoice?card_number=4532-0151-1283-0366&amount=125.00" \
  -H "X-Cloud-Trace-Context: 105445aa7843bc8bf206b12000100000/12345;o=1"
```

The response is `{"status":"paid"}`. View both services' logs with:

```sh
docker compose logs -f
```

To export a snapshot to separate files, run:

```sh
docker logs billing-service 1> billing_stdout.log 2> billing_stderr.log
docker logs payment-service 1> payment_stdout.log 2> payment_stderr.log
```

GKE application logs are JSON lines on stdout; Uvicorn messages may appear on stderr. Pretty-print the application logs with `jq`:

```sh
jq . billing_stdout.log
jq . payment_stdout.log
```

Use only test card numbers in these examples. Request URLs and historical logs may be recorded by systems outside the application's masking filter.

## Tests and linting

```sh
uv run pytest shared/store-logging/tests
uv run ruff check .
```

To apply Ruff's automatic fixes:

```sh
uv run ruff check --fix .
```
