# Deployment

## Docker (recommended)
```bash
cp .env.example .env     # fill in POSTGRES_PASSWORD, JWT_SECRET, INTEGRATION_API_KEY and the TA'AL settings
docker compose up --build -d
```
Open http://localhost:8080 and sign in with a TA'AL editor account. TA'AL `ADMIN` editors are the hub's admins; there are no separate hub passwords.

Put it behind HTTPS (a load balancer or reverse proxy). Cookies are `Secure` in production, so sign-in will not work over plain http.

## Secrets
- Generate with `python -c "import secrets;print(secrets.token_urlsafe(48))"`.
- `.env` is git-ignored. **Never commit it and never paste the TA'AL token or any password into GitHub, chat or docs.**
- If a password was shared in a chat or email (the staging password was), ask Khalid to rotate it.

## What production refuses
With `APP_ENV=production` the app will not start if: the dev header login is on, `JWT_SECRET` is the default or under 32 characters, the integration key is the default, TA'AL's URL and service login are missing, or `AUTH_MODE` is not `taal`. There is no demo data to load.

## Database
SQLite is used in development and tests. The compose file uses Postgres 16 with a named volume. Tables are created on start (`create_all`). **There are no Alembic migrations yet and the test suite has not been run against Postgres**; do both before real customer data goes in.

## Without Docker
Run `npm run build` in `frontend`, then start the backend with `FRONTEND_DIST=/path/to/frontend/dist`; it serves the site and the API from one port.

## Not wired up
Real email, SMS and WhatsApp, payment processing, uptime monitoring.
