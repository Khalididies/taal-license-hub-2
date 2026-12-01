# TA'AL License Hub

A mobile-first dashboard and SaaS license manager for TA'AL's customers. Customers buy and renew seats, assign them to workers, watch utilization, download invoices and see TA'AL account data, all from a phone.

Built by a TAMID team for TA'AL (client contact: Ilana Mushkin). **This is a first version built on sample data.** Read `docs/limitations.md` before showing it to anyone as finished.

## What is in it
| Screen | Where | What it does |
|---|---|---|
| 1 Portfolio | `/` | Seats, utilization, expiry, quick actions |
| 2 Purchase | `/purchase` | Tier, term discount, VAT, quote, pay by invoice or purchase order |
| 3 Renewal | `/renewal` | Renewal quote, signature, seat count changes |
| 4 Utilization | `/utilization` | Idle seat detector, reclaim seats, 24-hour activity |
| 5 Billing | `/billing` | Payment method labels, contact, tax ID, invoices (PDF), purchase orders |
| 6 Seats | `/seats` | Department tree, assign / revoke / reassign / transfer, CSV roster import |
| 7 Audit | `/audit` | Assistance event trail, PDF export, service level (no claims we can't back) |
| 8 Alerts | `/alerts` | Alert rules, SOS contacts, notifications, admin activity log |
| Accounts | `/accounts` | TA'AL account list and detail (read-only) |
| Users | `/users` | Invite, resend invite, deactivate |

Languages: English, Hebrew, Arabic (right-to-left). Hebrew and Arabic are first drafts and **need a native speaker's review** (`docs/translations.md`).

Out of scope by decision: anything AI-related.

## Run it locally
Needs Python 3.12+ and Node 20+. From the repo root:

```bash
./dev.sh            # sets everything up on first run, then starts both servers
```

Open http://localhost:5173. Ctrl+C stops everything. `./dev.sh --reset` wipes the local database and reloads the demo data.

It uses built-in sample TA'AL data unless `backend/.env` exists. To use TA'AL's live API, copy `backend/.env.example` to `backend/.env` and fill in the editor login (see `docs/taal-connector.md`).

<details><summary>What dev.sh does (to run the pieces by hand)</summary>

```bash
cd backend && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && python -m app.seed
uvicorn app.main:app --reload      # API on :8000
cd frontend && npm install && npm run dev   # pages on :5173, forwards /api to :8000
```
</details>

Demo logins (password `DemoPass2026!`, demo only):
- `admin@taal.example` – TA'AL platform admin (sees every customer, approves purchase orders)
- `dana.levi@golan-logistics.example` – customer org admin
- `yoni.coach@golan-logistics.example` – job coach (view only, can't change licenses)
- `noa.admin@negev-services.example` – second customer, to check customers can't see each other

## Tests
```bash
cd backend && python -m pytest -q     # 87 tests
cd frontend && npm run build          # typecheck + production build
```

## Docs
- `docs/deployment.md` – Docker, secrets, first admin, what production refuses to do
- `docs/taal-connector.md` – how it talks to TA'AL's API, and what we still need from Khalid
- `docs/integration-guide.md` – hooks TA'AL's app calls (entitlement, activity, events)
- `docs/translations.md` – Hebrew / Arabic status
- `docs/limitations.md` – what is not built, assumptions, and conflicts in the brief
- `contracts/openapi.json` – full API description

## Security in one paragraph
Sessions use an HttpOnly cookie. Customers can only see their own organization (other orgs return 404). Passwords need 10+ characters and are hashed; invite and reset links are single-use, hashed in the database and expire. The 6th wrong login in 15 minutes is blocked. Card numbers are never stored, only a label and last 4 digits. The TA'AL API token stays on the server and is never sent to a phone or written in an error. In production the app refuses to start with default secrets.
