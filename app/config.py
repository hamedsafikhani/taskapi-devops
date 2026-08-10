import os
from functools import lru_cache


class ConfigError(RuntimeError):
    """Raised when required configuration is missing or invalid."""


def _required(name: str) -> str:
    """Read a mandatory env var. Fail loudly if absent."""
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        raise ConfigError(f"Missing required environment variable: {name}")
    return value


def _optional(name: str, default: str) -> str:
    return os.environ.get(name, default)


def _as_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _as_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got: {raw!r}") from exc


class Settings:
    def __init__(self) -> None:
        # Database — no defaults for credentials
        self.db_host = _optional("DB_HOST", "localhost")
        self.db_port = _as_int("DB_PORT", 5432)
        self.db_name = _required("DB_NAME")
        self.db_user = _required("DB_USER")
        self.db_password = _required("DB_PASSWORD")

        # Redis
        self.redis_host = _optional("REDIS_HOST", "localhost")
        self.redis_port = _as_int("REDIS_PORT", 6379)
        self.redis_password = os.environ.get("REDIS_PASSWORD") or None

        # Application
        self.debug = _as_bool("DEBUG", False)
        self.cache_ttl = _as_int("CACHE_TTL", 30)

    def __repr__(self) -> str:
        # Never leak secrets in logs or tracebacks
        return (
            f"Settings(db_host={self.db_host!r}, db_port={self.db_port}, "
            f"db_name={self.db_name!r}, db_user={self.db_user!r}, "
            f"db_password='***', redis_host={self.redis_host!r}, "
            f"redis_port={self.redis_port}, debug={self.debug})"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
