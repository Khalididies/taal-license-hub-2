"""Check the connection to TA'AL's live API:  python -m app.taal.check

Signs in (or uses the token), reads sites, students and last week's task-performance, and prints counts only.
No names, emails, tokens or passwords are printed. Reads settings from the environment / backend/.env.
"""
import sys

from ..config import get_settings
from . import connector


def main() -> int:
    s = get_settings()
    if s.taal_mode != "http":
        print(f"TAAL_MODE is '{s.taal_mode}'. Set TAAL_MODE=http in backend/.env to use the live API.")
        return 1
    auth = "editor login" if (s.taal_login_name and s.taal_login_password) else ("token" if s.taal_api_token else "none")
    print(f"API root: {connector.base_url() or '(not set)'}   auth: {auth}")
    try:
        sites = connector._rows(connector._http_get("/sites"))
        students = connector._rows(connector._http_get("/students"))
        perf = connector._rows(connector._http_get("/task-performance?dateFilter=lastWeek"))
    except connector.TaalUnavailable as exc:
        print(f"FAILED: {exc}")
        return 2
    print(f"OK  sites: {len(sites)}   students: {len(students)}   task-performance rows (last week): {len(perf)}")
    accounts = connector.build_accounts(sites, students, perf)
    for a in accounts[:20]:
        print(f"  {a['id']}  {a['name'][:40]:<40}  workers {a['seats_total']:>4}  active {a['seats_active']:>4}  "
              f"tasks 7d {a['metrics'].get('tasks_completed_7d', 0)}")
    if len(accounts) > 20:
        print(f"  ... and {len(accounts) - 20} more")
    return 0


if __name__ == "__main__":
    sys.exit(main())
