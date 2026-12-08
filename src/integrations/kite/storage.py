"""Local git-ignored storage for the Kite Connect access token."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile

from src.integrations.kite.errors import KiteAuthError
from src.integrations.kite.redact import REDACTED, redact_text


def _mask_key(api_key):
    if not api_key or len(api_key) <= 4:
        return REDACTED
    return f"***{api_key[-4:]}"


@dataclass(frozen=True)
class KiteSession:
    """Stored Kite Connect session metadata and access token.

    Never stores api_secret or request_token.
    """

    access_token: str = field(repr=False)
    user_id: str | None
    user_shortname: str | None
    broker: str | None
    created_at: datetime
    api_key_hint: str | None = None

    def __post_init__(self):
        if not isinstance(self.access_token, str) or not self.access_token.strip():
            raise KiteAuthError("access_token must be a non-empty string")
        if not isinstance(self.created_at, datetime) or self.created_at.tzinfo is None:
            raise KiteAuthError("created_at must be a timezone-aware datetime")

    def __str__(self):
        return (
            f"KiteSession(user_id={self.user_id!r}, "
            f"broker={self.broker!r}, created_at={self.created_at.isoformat()})"
        )


class LocalTokenStore:
    """Atomic JSON file storage for KiteSession in a git-ignored directory."""

    def __init__(self, path):
        self.path = Path(path)

    def save(self, session):
        """Persist the session atomically without storing api_secret or request_token."""
        if not isinstance(session, KiteSession):
            raise KiteAuthError("session must be a KiteSession")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "access_token": session.access_token,
            "user_id": session.user_id,
            "user_shortname": session.user_shortname,
            "broker": session.broker,
            "created_at": session.created_at.astimezone(timezone.utc).isoformat(),
            "api_key_hint": session.api_key_hint,
        }
        fd, tmp_name = tempfile.mkstemp(
            dir=str(self.path.parent),
            prefix=".kite_session_",
            suffix=".tmp",
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2)
            try:
                os.chmod(tmp_name, 0o600)
            except OSError:
                pass
            os.replace(tmp_name, self.path)
        except Exception as error:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise KiteAuthError(
                f"Failed to store Kite session: {redact_text(error, (session.access_token,))}"
            ) from error
        return self.path

    def load(self):
        """Load the stored KiteSession, or return None if no session file exists."""
        if not self.path.is_file():
            return None
        try:
            raw = self.path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except Exception as error:
            raise KiteAuthError(
                f"Failed to read stored Kite session: {type(error).__name__}"
            ) from error
        if not isinstance(data, dict) or not data.get("access_token"):
            raise KiteAuthError("Stored Kite session is missing access_token")
        try:
            created_at = datetime.fromisoformat(data["created_at"])
        except Exception as error:
            raise KiteAuthError("Stored Kite session has invalid created_at") from error
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        return KiteSession(
            access_token=str(data["access_token"]),
            user_id=data.get("user_id"),
            user_shortname=data.get("user_shortname"),
            broker=data.get("broker"),
            created_at=created_at,
            api_key_hint=data.get("api_key_hint"),
        )

    def clear(self):
        """Delete the stored session file if it exists."""
        if self.path.is_file():
            self.path.unlink()


def build_session(access_token, session_data, api_key):
    """Create a KiteSession from a generate_session response dictionary."""
    data = session_data if isinstance(session_data, dict) else {}
    return KiteSession(
        access_token=access_token,
        user_id=data.get("user_id"),
        user_shortname=data.get("user_shortname"),
        broker=data.get("broker"),
        created_at=datetime.now(timezone.utc),
        api_key_hint=_mask_key(api_key),
    )
