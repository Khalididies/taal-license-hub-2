# Deployment

## Docker (recommended)
```bash
cp .env.example .env     # fill in POSTGRES_PASSWORD, JWT_SECRET, INTEGRATION_API_KEY
docker compose up --build -d
docker compose exec backend python -m app.create_admin you@example.com "Your Name"
```
Open http://localhost:8080. The last command prints a one-time set-password link in the backend log (`docker compose logs backend`); open it and choose a password.

Put it behind HTTPS (a load balancer or reverse proxy). Cookies are `Secure` in production, so sign-in will not work over plain http.

## Secrets
- Generate with `python -c "import secrets;print(secrets.token_urlsafe(48))"`.
- `.env` is git-ignored. **Never commit it and never paste the TA'AL token or any password into GitHub, chat or docs.**
- If a password was shared in a chat or email (the staging password was), ask Khalid to rotate it.

## What production refuses
With `APP_ENV=production` the app will not start if: the dev header login is on, `JWT_SECRET` is the default or under 32 characters, the integration key is the default, or `TAAL_MODE=http` has no URL or token. The demo seed refuses to run.

## Database
SQLite is used in development and tests. The compose file uses Postgres 16 with a named volume. Tables are created on start (`create_all`). **There are no Alembic migrations yet and the test suite has not been run against Postgres**; do both before real customer data goes in.

## Without Docker
Run `npm run build` in `frontend`, then start the backend with `FRONTEND_DIST=/path/to/frontend/dist`; it serves the site and the API from one port.

## Not wired up
Real email, SMS and WhatsApp (invite and reset links print to the server log), payment processing, uptime monitoring.
