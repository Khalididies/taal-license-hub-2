# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is
TA'AL License Hub: a mobile-first SaaS license manager for TA'AL's customers (buy/renew seats, assign them to workers, utilization, invoices, alerts). FastAPI backend plus a React/Vite frontend. English, Hebrew and Arabic (RTL). Anything AI-related is out of scope by decision. `docs/limitations.md` lists what is unbuilt and the open questions with the client.

## Commands
`./dev.sh` (repo root) is the one-step local run: it creates the venv, installs packages, seeds `backend/license_hub.db` on first run (`--reset` reseeds), and runs uvicorn on :8000 plus Vite on :5173 together. Ctrl+C stops both.

Backend (Python 3.12, run from `backend/`):
```bash
python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
python -m app.seed                  # demo data into sqlite ./license_hub.db (refuses in production)
uvicorn app.main:app --reload       # http://localhost:8000
python -m pytest -q                 # all tests
python -m pytest -q tests/test_monitoring_taal.py::test_hub_logs_in_once_and_reuses_the_token   # one test
python -m app.taal.check            # verify the live TA'AL connection (counts only)
python -m app.create_admin          # first platform admin for a real deployment
```
Frontend (Node 20, run from `frontend/`): `npm install`, `npm run dev` (http://localhost:5173, proxies `/api` to :8000), `npm run build` (runs `tsc --noEmit` and then the Vite build; this is the frontend's check, since it has no test files).

Docker: copy root `.env.example` to `.env`, then `docker compose up` (Postgres + backend + nginx frontend on :8080). See `docs/deployment.md`.

Sign-in is with TA'AL editor accounts (`AUTH_MODE=taal`, the default). The seeded demo logins (`admin@taal.example` etc., password `DemoPass2026!`) only work with `AUTH_MODE=local`, which tests and the offline `./dev.sh` (no `backend/.env`) use.

## Architecture
- **Two data sources.** Licenses, seats, workers, billing, alerts and users live only in the hub's own database (SQLAlchemy models in `backend/app/models.py`; tables are created on startup with `create_all`, and there are no migrations). TA'AL's API has **no** accounts, organizations or licenses. The hub reads it (GET only) for activity: a TA'AL *site* is shown as an "account" (`backend/app/taal/connector.py` → `routers/taal.py` → `frontend/src/pages/Accounts.tsx`).
- **TA'AL connector.** `TAAL_MODE=sample` uses `taal/sample_data.json`; `TAAL_MODE=http` calls the live API. Auth is either `TAAL_LOGIN_NAME`/`TAAL_LOGIN_PASSWORD` (`POST /editor/login`, token kept in memory, re-login on expiry or 401) or a static `TAAL_API_TOKEN`. `build_accounts` turns `/sites`, `/students` and `/task-performance?dateFilter=lastWeek` into counts and times only. Student PII (names, emails, phones, the `password` field TA'AL returns) is dropped there, and cognitive profiles, evaluation and AI endpoints are deliberately never read. The cache (45 s) is shared across users, and per-user filtering happens after it in the router.
- **TA'AL base URL quirk.** On TA'AL's server, `/api` is only the Swagger page; the routes are at the host root. `connector.base_url()` trims a trailing `/api`. Staging: `https://staging-gfa2eybwcweaerds.westus2-01.azurewebsites.net/api`. The spec is saved in `contracts/taal-backend-openapi.json` (live copy at `<host>/api-json`).
- **Tenancy and roles** (`backend/app/security.py`): `platform_admin` (TA'AL staff, sees every org), `org_admin`, and `job_coach` (view-only). Another org's resources must return **404, not 403** (`check_org_access`). Customers see only TA'AL sites linked to their org through `TaalAccountLink` (staff manage the links in Accounts).
- **Sign-in** (`routers/auth.py`): with `AUTH_MODE=taal` the hub verifies the username and password with `connector.editor_login` (`POST /editor/login`), discards TA'AL's token, and upserts a `User` by `taal_editor_id`. TA'AL role `ADMIN` maps to `platform_admin`. Other editors get the org from a pre-added hub user with the same email, or else from `TaalAccountLink` on one of their sites; otherwise they get 403. Name, email and role are refreshed from TA'AL on every sign-in. `AUTH_MODE=local` keeps hub passwords, invites and resets (`conftest.py` sets it, and the TA'AL sign-in tests switch to `taal`). Columns added after v1 are patched in `main._add_missing_columns` because there are no migrations.
- **Auth**: JWT in an HttpOnly `session` cookie (8 h). The frontend never handles tokens. All calls go same-origin to `/api` (`frontend/src/api.ts`), served in production by nginx or by the backend itself via `FRONTEND_DIST`.
- **Settings** (`backend/app/config.py`) are re-read from the environment on every `get_settings()` call, so tests use `monkeypatch.setenv`. For local runs `backend/.env` is loaded (existing env vars win; `ENV_FILE=""` disables it). The root `.env` is for Docker Compose. With `APP_ENV=production` the app refuses to start on default secrets, an enabled dev header, or an incomplete `TAAL_MODE=http` config.
- **Tests** (`backend/tests/`): `conftest.py` sets env vars *before* importing the app (in-memory sqlite, sample mode, no `.env`), then reseeds the database and clears the connector cache for every test. Fixtures `admin`/`dana`/`coach`/`noa` are logged-in `TestClient`s. HTTP mode is tested by monkeypatching `httpx.get`/`httpx.post`. Security tests assert that tokens, URLs and PII never appear in responses, so keep those passing when touching the connector.
- **Frontend**: the session context (`session.tsx`) holds the user and the selected org (staff can switch). All UI strings go through `i18n.tsx` (`t("key")`) with en/he/ar entries, and Hebrew and Arabic need native review (`docs/translations.md`). Pricing rules (tiers, term discounts, 18% VAT) are in `backend/app/pricing.py`.
