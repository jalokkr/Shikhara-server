# Shikhara-server

FastAPI + PostgreSQL 16 (PostGIS) backend for **Shikhara**, an offline-first trekking safety app (Milestone 1).

## What is Included (Milestone 1)

- **Auth (`/v1/auth`)**: phone + OTP flow returning a JWT. Uses an `OtpSender` interface (`DevConsoleOtpSender` logs the OTP from `DEV_OTP_CODE`, set to `123456` in `.env.example`; `SmsGatewayOtpSender` stub is marked for production).
- **Regions (`/v1/regions`, `/v1/regions/{id}/manifest`, `/static/packs`)**: sample region (`sample-valley`) with route GeoJSON, GPX, and metadata served with HTTP Range support for resumable downloads.
- **Sync (`/v1/sync/push`, `/v1/sync/pull`)**: idempotent push by client-generated UUID (`events.id`), batch cap of 200, per-user rate limiting, future timestamp rejection (>10 min ahead), and monotonic cursor pull (`seq > cursor`).
- **Spots (`/v1/spots?bbox=...`)**: clusters reports within 150 m by category and computes age-decayed confidence using `app/services/confidence.py` (shared vectors in `tests/vectors/confidence.json`).
- **Trips (`/v1/trips`, `/v1/public/trips/{share_token}`)**: solo/group trip creation, start, batch position upload, check-in, end, and unauthenticated public JSON for family links.
- **Overdue Worker (`app/workers/overdue.py`)**: checks every 60 seconds for `active` trips past `expected_return + grace_minutes`, marks them `overdue`, and notifies contacts via the `Notifier` interface (`ConsoleNotifier` now; `SmsGatewayNotifier` stub for SMS). Checking in or ending an overdue trip sets status `safe` and notifies contacts again.

## Quick Start with Docker Compose (Recommended)

1. Copy the example environment file:

   ```bash
   cp .env.example .env
   ```

   Edit `.env` if you want a custom `JWT_SECRET` or `POSTGRES_PASSWORD` (keep `APP_ENV=dev` and `DEV_OTP_CODE=123456` for local testing).

2. Start PostgreSQL 16 + PostGIS and the API (migrations run automatically on container startup):

   ```bash
   docker compose up --build
   ```

3. Verify:
   - Health: http://localhost:8000/v1/health
   - OpenAPI docs: http://localhost:8000/docs
   - Sample region: http://localhost:8000/v1/regions
   - Sample manifest: http://localhost:8000/v1/regions/sample-valley/manifest

## Quick Smoke Test (Overdue Alert + Public Link)

```bash
# 1. Request & verify OTP (dev OTP: 123456)
curl -X POST http://localhost:8000/v1/auth/otp/request \
  -H "Content-Type: application/json" \
  -d '{"phone":"+919876543210"}'

TOKEN=$(curl -s -X POST http://localhost:8000/v1/auth/otp/verify \
  -H "Content-Type: application/json" \
  -d '{"phone":"+919876543210","otp":"123456"}' | python -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# 2. Create a trip expected to return 1 minute ago with 0 grace, start it, and upload a position
curl -X POST http://localhost:8000/v1/trips \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{
    "mode": "solo",
    "route_name": "Triund Sample Trail",
    "expected_return": "2026-12-22T00:00:00Z",
    "grace_minutes": 1,
    "contacts": [{"name": "Asha", "phone": "+919222222222"}]
  }'
```

Start the trip with `POST /v1/trips/{id}/start`, wait up to 60 seconds, and watch `docker compose logs -f api` print the `ConsoleNotifier` overdue alert including the route plan, last known position + time, and `GET /v1/public/trips/{share_token}` link.

## Running Locally & Running Tests (Python 3.12 + `uv`)

```bash
uv python install 3.12
uv venv --python 3.12
uv pip install -e ".[dev]"
uv run pytest
```

Unit tests run against an isolated in-memory SQLite adapter (strictly inside `tests/conftest.py`) so you can run `pytest` without Docker. To run migrations against a live PostGIS database:

```bash
cp .env.example .env
# point DATABASE_URL at your PostgreSQL 16 + PostGIS instance
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Shared Confidence Test Vectors

`tests/vectors/confidence.json` is the source of truth for the decay, confirmation, denial, and 150 m matching rules. It is copied verbatim into `Shikhara-apk/tests/vectors/confidence.json` and executed by both `pytest` and `jest`.

## Milestone 1 Non-Goals

Not built yet: phone-to-phone sharing, QR group joining, advisor, fall detection, photo check, chatbot, signatures/encryption, SMS gateway integration (stubbed), payments, group mode UI.
