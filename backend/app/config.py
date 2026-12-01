"""Settings, read from environment variables each time so tests can change them."""
import os
from dataclasses import dataclass
from pathlib import Path


def _load_env_file() -> None:
    """For local runs: read KEY=value lines from backend/.env (or $ENV_FILE; empty disables) into the environment.
    Variables already set win, so Docker/hosting settings and tests are never overridden. The file is not in git
    and not copied into the Docker image (only app/ is)."""
    path = os.environ.get("ENV_FILE", str(Path(__file__).resolve().parent.parent / ".env"))
    if not path or not os.path.isfile(path):
        return
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key.strip(), value)


_load_env_file()

DEFAULT_JWT_SECRET = "dev-secret-change-me-dev-secret-change-me"
DEFAULT_INTEGRATION_KEY = "dev-integration-key"


@dataclass
class Settings:
    app_env: str
    database_url: str
    jwt_secret: str
    allow_dev_header: bool
    integration_api_key: str
    taal_mode: str  # "sample" or "http"
    taal_api_base_url: str
    taal_api_token: str
    taal_login_name: str
    taal_login_password: str
    taal_cache_seconds: int
    auth_mode: str  # "taal": sign in with TA'AL editor accounts; "local": hub passwords (tests/offline demo)
    cookie_secure: bool
    expiring_days: int
    vat_rate: float

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


def _flag(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def get_settings() -> Settings:
    env = os.environ.get("APP_ENV", "development")
    return Settings(
        app_env=env,
        database_url=os.environ.get("DATABASE_URL", "sqlite:///./license_hub.db"),
        jwt_secret=os.environ.get("JWT_SECRET", DEFAULT_JWT_SECRET),
        allow_dev_header=_flag("ALLOW_DEV_HEADER", False),
        integration_api_key=os.environ.get("INTEGRATION_API_KEY", DEFAULT_INTEGRATION_KEY),
        taal_mode=os.environ.get("TAAL_MODE", "sample"),
        taal_api_base_url=os.environ.get("TAAL_API_BASE_URL", ""),
        taal_api_token=os.environ.get("TAAL_API_TOKEN", ""),
        taal_login_name=os.environ.get("TAAL_LOGIN_NAME", ""),
        taal_login_password=os.environ.get("TAAL_LOGIN_PASSWORD", ""),
        taal_cache_seconds=int(os.environ.get("TAAL_CACHE_SECONDS", "45")),
        auth_mode=os.environ.get("AUTH_MODE", "taal").strip().lower(),
        cookie_secure=_flag("COOKIE_SECURE", env == "production"),
        expiring_days=int(os.environ.get("EXPIRING_DAYS", "30")),
        vat_rate=float(os.environ.get("VAT_RATE", "0.18")),
    )


def check_production_settings() -> None:
    """Refuse to start in production with unsafe settings."""
    s = get_settings()
    if not s.is_production:
        return
    problems = []
    if s.allow_dev_header:
        problems.append("ALLOW_DEV_HEADER must be false")
    if s.jwt_secret == DEFAULT_JWT_SECRET or len(s.jwt_secret) < 32:
        problems.append("JWT_SECRET must be a long random value (32+ characters)")
    if s.integration_api_key == DEFAULT_INTEGRATION_KEY:
        problems.append("INTEGRATION_API_KEY must not be the default")
    if s.taal_mode == "http" and not (s.taal_api_base_url and (s.taal_api_token or (s.taal_login_name and s.taal_login_password))):
        problems.append("TAAL_MODE=http needs TAAL_API_BASE_URL and either TAAL_API_TOKEN or TAAL_LOGIN_NAME + TAAL_LOGIN_PASSWORD")
    if s.auth_mode not in ("taal", "local"):
        problems.append("AUTH_MODE must be 'taal' or 'local'")
    if s.auth_mode == "taal" and not s.taal_api_base_url:
        problems.append("AUTH_MODE=taal needs TAAL_API_BASE_URL (sign-in checks passwords against TA'AL)")
    if s.auth_mode == "taal" and s.taal_mode != "http":
        problems.append("AUTH_MODE=taal needs TAAL_MODE=http (live TA'AL data, not sample data)")
    if problems:
        raise RuntimeError("Unsafe production settings: " + "; ".join(problems))
