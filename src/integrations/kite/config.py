"""Configuration loader for Kite Connect authentication.

Credentials are read from environment variables (optionally loaded from a
local .env file via python-dotenv without modifying or printing it).
"""

from dataclasses import dataclass, field
import os
from pathlib import Path

from dotenv import dotenv_values

from src.integrations.kite.errors import KiteConfigError

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ENV_PATH = PROJECT_ROOT / ".env"
DEFAULT_TOKEN_STORE_PATH = PROJECT_ROOT / ".kite" / "session.json"

LOCALHOST_IP = "127.0.0.1"
DEFAULT_CALLBACK_PORT = 8000
DEFAULT_CALLBACK_PATH = "/callback"


def _require_non_empty(value, name):
    if not isinstance(value, str) or not value.strip():
        raise KiteConfigError(f"Missing or empty required setting: {name}")
    return value.strip()


@dataclass(frozen=True)
class KiteAuthConfig:
    """Configuration for local Kite Connect v3 authentication."""

    api_key: str
    api_secret: str = field(repr=False)
    callback_host: str = LOCALHOST_IP
    callback_port: int = DEFAULT_CALLBACK_PORT
    callback_path: str = DEFAULT_CALLBACK_PATH
    token_store_path: Path = DEFAULT_TOKEN_STORE_PATH

    def __post_init__(self):
        object.__setattr__(self, "api_key", _require_non_empty(self.api_key, "KITE_API_KEY"))
        object.__setattr__(
            self, "api_secret", _require_non_empty(self.api_secret, "KITE_API_SECRET")
        )
        if self.callback_host != LOCALHOST_IP:
            raise KiteConfigError(
                f"callback_host must be {LOCALHOST_IP} (localhost only)"
            )
        if (
            isinstance(self.callback_port, bool)
            or not isinstance(self.callback_port, int)
            or not (1 <= self.callback_port <= 65535)
        ):
            raise KiteConfigError("callback_port must be an integer between 1 and 65535")
        if not isinstance(self.callback_path, str) or not self.callback_path.startswith("/"):
            raise KiteConfigError("callback_path must start with '/'")
        object.__setattr__(self, "token_store_path", Path(self.token_store_path))

    @property
    def redirect_url(self):
        """Registered local redirect URL (contains no secrets)."""
        return f"http://{self.callback_host}:{self.callback_port}{self.callback_path}"

    def __str__(self):
        return (
            f"KiteAuthConfig(callback={self.redirect_url}, "
            f"token_store_path={self.token_store_path})"
        )


def load_kite_config(
    env_path=None,
    environ=None,
    *,
    callback_host=LOCALHOST_IP,
    callback_port=DEFAULT_CALLBACK_PORT,
    callback_path=DEFAULT_CALLBACK_PATH,
    token_store_path=DEFAULT_TOKEN_STORE_PATH,
):
    """Load KITE_API_KEY and KITE_API_SECRET from environment or .env.

    Existing process environment variables take precedence over .env entries.
    Never modifies or prints the .env file.
    """
    env_values = {}
    candidate_env = DEFAULT_ENV_PATH if env_path is None else Path(env_path)
    if candidate_env.is_file():
        env_values = dotenv_values(candidate_env)

    source = os.environ if environ is None else environ
    api_key = source.get("KITE_API_KEY") or env_values.get("KITE_API_KEY")
    api_secret = source.get("KITE_API_SECRET") or env_values.get("KITE_API_SECRET")

    return KiteAuthConfig(
        api_key=api_key or "",
        api_secret=api_secret or "",
        callback_host=callback_host,
        callback_port=callback_port,
        callback_path=callback_path,
        token_store_path=token_store_path,
    )
