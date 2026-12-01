"""TA'AL connector: reads account data from TA'AL's API (or sample data) on the server.

- The API token lives only in server settings. It is never put in a response, a log line or an error.
- Only a fixed list of fields is passed on to the phone, so extra fields TA'AL sends are dropped.
- Responses are cached for a short time so screens load fast and TA'AL's API is not hit on every tap.
- Read-only. The token's permissions are not known yet, so nothing here changes TA'AL data.

Real API (taal-backend-crud v0.0.60, from its Swagger file): it has sites, students, coaches, routes, stations,
tasks and task-performance, but no accounts or licenses. In "http" mode a TA'AL *site* is shown as an account:
its workers are the site's students, and activity comes from task-performance. Only counts and times are kept.
Names, emails, phones, passwords and cognitive profiles are never read into a response.
In "sample" mode `normalize` cleans the made-up accounts in sample_data.json.
"""
import base64
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import httpx

from ..config import get_settings

SAMPLE_FILE = Path(__file__).with_name("sample_data.json")
_cache: dict[str, tuple[float, object]] = {}


class TaalUnavailable(Exception):
    """TA'AL's API could not be reached or answered badly. The message is safe to show users."""


def clear_cache() -> None:
    _cache.clear()
    _session.update(token=None, expires=0.0)


def _first(raw: dict, *names, default=None):
    for name in names:
        if raw.get(name) is not None:
            return raw[name]
    return default


def _int(value, default=0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def normalize(raw: dict) -> dict:
    """Keep only the fields the dashboard uses."""
    metrics = raw.get("metrics") if isinstance(raw.get("metrics"), dict) else {}
    activity = raw.get("recent_activity") if isinstance(raw.get("recent_activity"), list) else []
    return {
        "id": str(_first(raw, "id", "account_id", "accountId", default="")),
        "name": str(_first(raw, "name", "account_name", "accountName", "title", default="Unnamed account")),
        "status": str(_first(raw, "status", "state", default="unknown")),
        "plan": _first(raw, "plan", "tier"),
        "region": _first(raw, "region", "location", "city"),
        "seats_total": _int(_first(raw, "seats_total", "seats", "total_seats")),
        "seats_active": _int(_first(raw, "seats_active", "active_seats", "active_users")),
        "last_active_at": _first(raw, "last_active_at", "lastActiveAt", "last_activity"),
        "metrics": {str(k): v for k, v in metrics.items() if isinstance(v, (int, float))},
        "recent_activity": [
            {"at": str(e.get("at", "")), "event": str(e.get("event", ""))[:200]}
            for e in activity[:10] if isinstance(e, dict)
        ],
    }


def base_url() -> str:
    """TA'AL's API root. Its routes (/sites, /editor/login, ...) sit at the host root; `/api` on that server is only
    the Swagger page, so a configured URL ending in /api (the address people get sent) is trimmed back to the root."""
    url = get_settings().taal_api_base_url.strip().rstrip("/")
    return url[:-4] if url.endswith("/api") else url


def _check_base_url(url: str) -> None:
    parsed = urlparse(url)
    local = parsed.hostname in ("localhost", "127.0.0.1", "::1")
    if parsed.scheme != "https" and not (parsed.scheme == "http" and local):
        raise TaalUnavailable("TA'AL connection is not configured correctly.")


TIMEOUT_SECONDS = 20.0  # staging answers GET /sites in ~6 s (it embeds students, tasks, routes...)
ACTIVE_DAYS = 14  # a worker who signed in or did a task within this many days counts as active


_session: dict = {"token": None, "expires": 0.0}  # token obtained by logging in; kept in memory only


def _jwt_expiry(token: str) -> float | None:
    """The 'exp' time inside a JWT (read, not verified), as a monotonic-clock deadline, or None."""
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        exp = json.loads(base64.urlsafe_b64decode(payload))["exp"]
        return time.monotonic() + (float(exp) - time.time())
    except Exception:
        return None


def _login() -> str:
    """Sign in to TA'AL as the hub's service account (POST /editor/login) and remember the token in memory."""
    settings = get_settings()
    _check_base_url(settings.taal_api_base_url)
    url = base_url() + "/editor/login"
    try:
        resp = httpx.post(url, json={"name": settings.taal_login_name, "password": settings.taal_login_password},
                          headers={"Accept": "application/json"}, timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError:
        raise TaalUnavailable("TA'AL data is temporarily unavailable.")
    if resp.status_code in (400, 401, 403):
        raise TaalUnavailable("TA'AL did not accept the hub's login. Check the service account details.")
    if resp.status_code >= 400:
        raise TaalUnavailable("TA'AL data is temporarily unavailable.")
    try:
        body = resp.json()
    except ValueError:
        body = None
    token = None
    if isinstance(body, dict):
        token = _first(body, "access_token", "accessToken", "token", "jwt")
        if not token and isinstance(body.get("data"), dict):
            token = _first(body["data"], "access_token", "accessToken", "token", "jwt")
    elif isinstance(body, str):
        token = body
    if not isinstance(token, str) or not token:
        raise TaalUnavailable("TA'AL login worked but did not return a token we recognise.")
    deadline = _jwt_expiry(token)
    _session["token"] = token
    _session["expires"] = (deadline - 60) if deadline else time.monotonic() + 30 * 60  # renew a minute early
    return token


class EditorRejected(Exception):
    """TA'AL said the editor's username or password is wrong."""


def editor_login(name: str, password: str) -> dict:
    """Check a person's TA'AL editor username and password (POST /editor/login).

    Returns only what the hub needs: {id, name, email, role, site_ids}. The person's TA'AL token is discarded:
    the hub reads data with its own service account, so it never stores or forwards individual tokens."""
    _check_base_url(get_settings().taal_api_base_url)
    try:
        resp = httpx.post(base_url() + "/editor/login", json={"name": name, "password": password},
                          headers={"Accept": "application/json"}, timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError:
        raise TaalUnavailable("TA'AL sign-in is temporarily unavailable. Try again in a minute.")
    if resp.status_code in (400, 401, 403, 404):
        raise EditorRejected()
    if resp.status_code >= 400:
        raise TaalUnavailable("TA'AL sign-in is temporarily unavailable. Try again in a minute.")
    try:
        body = resp.json()
    except ValueError:
        body = None
    user = body.get("user") if isinstance(body, dict) else None
    if not isinstance(user, dict) or not _rid(user):
        raise TaalUnavailable("TA'AL sign-in answered in a way the hub does not recognise.")
    sites = user.get("sites") if isinstance(user.get("sites"), list) else []
    return {
        "id": _rid(user),
        "name": str(_first(user, "name", default="") or name)[:200],
        "email": str(user.get("email") or "").strip().lower()[:200],
        "role": str(user.get("role") or "").upper(),
        "site_ids": sorted({_rid(x) if isinstance(x, dict) else str(x) for x in sites} - {""}),
    }


def _current_token() -> str:
    settings = get_settings()
    if settings.taal_login_name and settings.taal_login_password:
        if not _session["token"] or time.monotonic() >= _session["expires"]:
            return _login()
        return _session["token"]
    return settings.taal_api_token


def _http_get(path: str, _retry: bool = True):
    settings = get_settings()
    can_login = bool(settings.taal_login_name and settings.taal_login_password)
    if not (settings.taal_api_base_url and (settings.taal_api_token or can_login)):
        raise TaalUnavailable("TA'AL connection is not configured yet.")
    _check_base_url(settings.taal_api_base_url)
    url = base_url() + path
    try:
        resp = httpx.get(url, headers={"Authorization": f"Bearer {_current_token()}",
                                       "Accept": "application/json"}, timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError:
        raise TaalUnavailable("TA'AL data is temporarily unavailable.")
    if resp.status_code in (401, 403):
        if can_login and _retry:  # token probably expired: sign in again once
            _session["token"] = None
            return _http_get(path, _retry=False)
        raise TaalUnavailable("TA'AL did not accept our connection. The access token may have expired.")
    if resp.status_code == 404:
        return None
    if resp.status_code >= 400:
        raise TaalUnavailable("TA'AL data is temporarily unavailable.")
    try:
        return resp.json()
    except ValueError:
        raise TaalUnavailable("TA'AL data is temporarily unavailable.")


def _rows(data) -> list[dict]:
    """The list from a response that is either a bare list or wrapped in {data: [...]} / {items: [...]}."""
    if isinstance(data, dict):
        if data and all(isinstance(k, str) and k.isdigit() for k in data):  # live /task-performance: {"0": {...}, "1": ...}
            data = [data[k] for k in sorted(data, key=int)]
        else:
            data = data.get("data") or data.get("items") or data.get("results") or []
    return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


def _rid(row: dict) -> str:
    return str(_first(row, "id", "_id", default=""))


def _when(value) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def build_accounts(sites: list[dict], students: list[dict], performance: list[dict], now: datetime | None = None) -> list[dict]:
    """Turn TA'AL sites, students and task-performance rows into dashboard accounts (counts and times only)."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=ACTIVE_DAYS)
    # Live TA'AL links students and sites both ways with embedded objects (student.sites[].id, site.students[].id);
    # older examples used student.siteIds. Use all of them. Only ids and lastLoginAt are read from these objects.
    by_id = {_rid(st): st for st in students if _rid(st)}
    members: dict[str, dict[str, dict]] = {}
    for st in students:
        refs = list(st.get("siteIds") or []) + [_rid(x) for x in st.get("sites") or [] if isinstance(x, dict)]
        for site_id in refs:
            if site_id and _rid(st):
                members.setdefault(str(site_id), {})[_rid(st)] = st
    for site in sites:
        for emb in site.get("students") or []:
            wid = _rid(emb) if isinstance(emb, dict) else str(emb)
            if wid:
                fallback = {"id": wid, "lastLoginAt": emb.get("lastLoginAt")} if isinstance(emb, dict) else {"id": wid}
                members.setdefault(_rid(site), {}).setdefault(wid, by_id.get(wid, fallback))
    by_site = {sid: list(m.values()) for sid, m in members.items()}
    perf_by_site: dict[str, list[dict]] = {}
    for p in performance:
        perf_by_site.setdefault(str(p.get("siteId", "")), []).append(p)

    out = []
    for site in sites:
        sid = _rid(site)
        if not sid:
            continue
        workers = by_site.get(sid, [])
        perf = sorted(perf_by_site.get(sid, []), key=lambda p: _when(p.get("endTime")) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        seen: dict[str, datetime] = {}  # worker id -> latest sign of life
        for w in workers:
            t = _when(w.get("lastLoginAt"))
            if t:
                seen[_rid(w)] = t
        for p in perf:
            t, wid = _when(p.get("endTime")), str(p.get("studentId", ""))
            if t and wid and (wid not in seen or t > seen[wid]):
                seen[wid] = t
        worker_ids = {_rid(w) for w in workers}
        active = sum(1 for wid, t in seen.items() if t >= cutoff and wid in worker_ids)
        last = max(seen.values(), default=None)
        minutes = [(_when(p.get("endTime")) - _when(p.get("startTime"))).total_seconds() / 60
                   for p in perf if _when(p.get("endTime")) and _when(p.get("startTime"))]
        minutes = [m for m in minutes if 0 <= m < 600]
        out.append({
            "id": sid,
            "name": str(_first(site, "nameInEnglish", "name", default="Unnamed site")),
            "status": "active" if active else "inactive",
            "plan": None, "region": None,
            "seats_total": len(workers), "seats_active": active,
            "last_active_at": last.isoformat() if last else None,
            "metrics": {"tasks_completed_7d": len(perf)} | ({"avg_session_minutes": round(sum(minutes) / len(minutes))} if minutes else {}),
            "recent_activity": [{"at": str(p.get("endTime", "")), "event": "A worker completed a task"} for p in perf[:10]],
        })
    return out


def _cached(key: str, loader):
    ttl = get_settings().taal_cache_seconds
    now = time.monotonic()
    hit = _cache.get(key)
    if hit and hit[0] > now:
        return hit[1], True
    value = loader()
    if ttl > 0:
        _cache[key] = (now + ttl, value)
    return value, False


def _sample_accounts() -> list[dict]:
    return json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))["accounts"]


def _meta(cached: bool) -> dict:
    mode = get_settings().taal_mode
    return {"source": "sample" if mode == "sample" else "taal_api", "cached": cached,
            "fetched_at": datetime.now(timezone.utc).isoformat()}


def list_accounts() -> tuple[list[dict], dict]:
    """All accounts the token can see. The caller filters them to what each user may view."""
    settings = get_settings()

    def load():
        if settings.taal_mode == "sample":
            return [normalize(a) for a in _sample_accounts() if isinstance(a, dict)]
        sites = _rows(_http_get("/sites"))
        students = _rows(_http_get("/students"))
        performance = _rows(_http_get("/task-performance?dateFilter=lastWeek"))
        return build_accounts(sites, students, performance)  # students' personal fields are dropped here

    accounts, cached = _cached(f"list:{settings.taal_mode}", load)
    return accounts, _meta(cached)


def get_account(account_id: str) -> tuple[dict | None, dict]:
    accounts, meta = list_accounts()
    return next((a for a in accounts if a["id"] == account_id), None), meta
