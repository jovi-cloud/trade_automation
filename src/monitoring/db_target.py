"""Shared, fail-closed database-target validation (P0.1, hardened).

Every connection that must reach one approved database goes through this module. The checks run
in this order, and the first failure refuses:

1. The connection string is tokenised by this module. A parameter keyword that appears more than
   once is refused. libpq and psycopg both keep only the last value for a repeated keyword without
   reporting it, so a repeat could silently select a different host or database.
2. The string is parsed by psycopg (``conninfo_to_dict``). The keyword set must equal the tokenised
   set, or the string is refused as ambiguous.
3. Unsupported parameters are refused: ``service``, ``servicefile``, ``hostaddr``, ``passfile``.
4. ``dbname``, ``host``, ``port``, ``user`` and ``password`` must all be stated and non-empty.
   Multi-host lists are refused. An explicit password means libpq does not read ``PGPASSWORD`` or
   a password file for this connection.
5. ``dbname``, ``host`` and ``port`` must equal the approved target exactly.
6. Immediately before connecting, the process environment is checked. Variables that can change the
   target or the credential source are refused if present: ``PGSERVICE``, ``PGSERVICEFILE``,
   ``PGHOSTADDR``, ``PGPASSFILE``, ``PGPASSWORD``. libpq reads the process environment, so this
   check cannot be replaced by an explicit mapping.
7. The connection is opened with a bounded ``connect_timeout``.
8. The server's own report (``current_database()``, ``inet_server_addr()``, ``inet_server_port()``)
   must match the approved target. That identity query is the only statement run on the connection
   before it is returned. Any mismatch or failure closes the connection and raises.

Steps 1–5 read only the connection string, so their result does not depend on the process
environment. Nothing here reads ``.env``, ``DB_*`` settings, or any other database. Error messages
name the parameter or variable that failed, never its value, and never include a DSN, a password
or any other credential value.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass

import psycopg
from psycopg.conninfo import conninfo_to_dict

MIN_CONNECT_TIMEOUT_SECONDS = 2
MAX_CONNECT_TIMEOUT_SECONDS = 60
DEFAULT_CONNECT_TIMEOUT_SECONDS = 5

UNSUPPORTED_DSN_KEYS = frozenset({"service", "servicefile", "hostaddr", "passfile"})
REQUIRED_DSN_KEYS = ("dbname", "host", "port", "user", "password")
AMBIGUOUS_ENVIRONMENT_VARIABLES = ("PGSERVICE", "PGSERVICEFILE", "PGHOSTADDR", "PGPASSFILE", "PGPASSWORD")

IDENTITY_SQL = "SELECT current_database(), host(inet_server_addr()), inet_server_port()"

# One libpq ``keyword = value`` pair. A value is single-quoted (with backslash escapes) or runs to
# whitespace (with backslash escapes). Anything the pattern cannot consume is a parse failure.
_CONNINFO_PAIR = re.compile(
    r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?:'(?:\\.|[^'\\])*'|(?:\\.|[^\s'\\])*)"
)


@dataclass(frozen=True)
class ApprovedTarget:
    """The one database a connection is allowed to reach. ``label`` is for messages only.

    When ``user`` is set, the DSN must name that login and the live session must authenticate as it.
    """

    label: str
    dbname: str
    host: str
    port: int
    user: str | None = None


ROLE_IDENTITY_SQL = "SELECT current_user"


class DbTargetError(RuntimeError):
    """A refusal. The message names what failed, never a value that could be a secret."""


def validate_connect_timeout(seconds: int) -> int:
    if isinstance(seconds, bool) or not isinstance(seconds, int):
        raise ValueError("connect timeout must be an integer number of seconds")
    if not MIN_CONNECT_TIMEOUT_SECONDS <= seconds <= MAX_CONNECT_TIMEOUT_SECONDS:
        raise ValueError(
            f"connect timeout must be between {MIN_CONNECT_TIMEOUT_SECONDS} and "
            f"{MAX_CONNECT_TIMEOUT_SECONDS} seconds"
        )
    return seconds


def _tokenised_keywords(dsn: str, source: str) -> list[str]:
    """Every keyword in the string, in order, read by this module's own grammar (duplicates kept)."""
    keywords: list[str] = []
    position = 0
    while True:
        match = _CONNINFO_PAIR.match(dsn, position)
        if match is None:
            break
        keywords.append(match.group(1))
        position = match.end()
    remainder = dsn[position:].strip()
    if remainder:
        lower = remainder.lower()
        if lower.startswith("postgres://") or lower.startswith("postgresql://"):
            raise DbTargetError(
                f"{source} must use libpq keyword=value form, not a URI; refusing"
            )
        raise DbTargetError(f"{source} could not be parsed; refusing")
    return keywords


def validate_dsn_target(dsn: str, target: ApprovedTarget, *, source: str = "DSN") -> None:
    """Refuse any connection string that does not explicitly and unambiguously name ``target``.

    Reads only the string. Opens no connection and consults no environment variable.
    """
    stripped = dsn.strip().lower()
    if stripped.startswith("postgres://") or stripped.startswith("postgresql://"):
        raise DbTargetError(
            f"{source} must use libpq keyword=value form, not a URI; refusing"
        )
    try:
        parts = conninfo_to_dict(dsn)
    except Exception:  # the parser error may echo the input, so it is not re-raised
        raise DbTargetError(f"{source} could not be parsed; refusing") from None

    keywords = _tokenised_keywords(dsn, source)
    repeated = sorted({key for key in keywords if keywords.count(key) > 1})
    if repeated:
        raise DbTargetError(f"{source} repeats parameter {repeated[0]!r}; refusing as ambiguous")
    if set(keywords) != set(parts):
        raise DbTargetError(f"{source} parameters could not be read unambiguously; refusing")

    for key in sorted(UNSUPPORTED_DSN_KEYS & set(parts)):
        raise DbTargetError(f"{source} uses unsupported parameter {key!r}; refusing")

    for key in REQUIRED_DSN_KEYS:
        if not parts.get(key):
            raise DbTargetError(f"{source} does not state a non-empty {key!r}; refusing")

    if "," in str(parts["host"]) or "," in str(parts["port"]):
        raise DbTargetError(f"{source} names more than one host; refusing")

    if parts["dbname"] != target.dbname:
        raise DbTargetError(f"refusing: dbname must be {target.dbname!r} for {target.label}")
    if parts["host"] != target.host:
        raise DbTargetError(f"refusing: host must be explicitly {target.host!r} for {target.label}")
    if str(parts["port"]) != str(target.port):
        raise DbTargetError(f"refusing: port must be {target.port} for {target.label}")
    if target.user is not None and parts["user"] != target.user:
        raise DbTargetError(f"refusing: user must be {target.user!r} for {target.label}")


def check_ambient_libpq_environment() -> None:
    """Refuse if the process environment can change the target or the credential source.

    This reads the real process environment, because libpq does. Presence is enough to refuse, even
    if the value is empty.
    """
    for name in AMBIGUOUS_ENVIRONMENT_VARIABLES:
        if name in os.environ:
            raise DbTargetError(f"environment variable {name} is set and can change the target; refusing")


def require_dsn(environ: Mapping[str, str], name: str) -> str:
    """Return the named DSN, or refuse. No other configuration source is consulted."""
    dsn = environ.get(name)
    if not dsn:
        raise DbTargetError(f"{name} is not set; refusing to connect")
    return dsn


def verify_connection_identity(connection, target: ApprovedTarget) -> None:
    """Read-only identity check of an existing connection (SELECT only). Raises DbTargetError; no DSN."""
    try:
        with connection.cursor() as cur:
            cur.execute(IDENTITY_SQL)
            database, address, port = cur.fetchone()
    except Exception:
        raise DbTargetError("could not verify the connected database identity") from None
    if (database, address, str(port)) != (target.dbname, target.host, str(target.port)):
        raise DbTargetError(f"connected server identity does not match {target.label}")
    if target.user is not None:
        try:
            with connection.cursor() as cur:
                cur.execute(ROLE_IDENTITY_SQL)
                (role,) = cur.fetchone()
        except Exception:
            raise DbTargetError("could not verify the authenticated database role") from None
        if role != target.user:
            raise DbTargetError(f"connected role does not match {target.label}")


def connect_verified(
    dsn: str,
    target: ApprovedTarget,
    *,
    connect_timeout_seconds: int = DEFAULT_CONNECT_TIMEOUT_SECONDS,
    source: str = "DSN",
    autocommit: bool = True,
) -> psycopg.Connection:
    """Validate, check the process environment, connect with a bounded timeout, verify identity.

    ``autocommit`` defaults to True for read-only probes. Transactional writers (collector
    persistence / reconciliation) must pass ``autocommit=False``.
    """
    timeout = validate_connect_timeout(connect_timeout_seconds)
    validate_dsn_target(dsn, target, source=source)
    check_ambient_libpq_environment()

    try:
        conn = psycopg.connect(dsn, autocommit=autocommit, connect_timeout=timeout)
    except psycopg.Error as exc:
        # libpq messages are not copied: only the exception class is reported.
        raise DbTargetError(f"connection to {target.label} failed ({type(exc).__name__})") from None

    try:
        verify_connection_identity(conn, target)
    except DbTargetError as exc:
        conn.close()
        raise DbTargetError(f"{exc}; closed") from None
    except Exception:
        conn.close()
        raise DbTargetError("could not verify the connected database identity; closed") from None
    return conn
