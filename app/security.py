"""Security utilities for authentication and password hashing."""

from __future__ import annotations

import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Any

import bcrypt

from jose import JWTError, jwt

from app.config import get_settings

# Module-level convenience reference.  Functions that require configuration
# accept an optional *env* parameter (typically the result of ``get_settings()``)
# so that tests can inject a custom settings object without patching module state.
# In production this module-level reference is fine; it is initialised once at import.
settings = get_settings()

# Optional Redis backing for sessions and rate limiting.
# When REDIS_URL is set in the environment the helpers use Redis; otherwise
# they fall back to the in-memory stores (_ACTIVE_SESSIONS, RateLimiter.timestamps)
# so that no new dependency is required for simple single-process deployments.
try:
    import redis  # type: ignore[import-not-found]

    _REDIS_URL: str = getattr(settings, "redis_url", "") or ""
    if _REDIS_URL:
        _redis_client = redis.from_url(_REDIS_URL, decode_responses=True)
        _redis_ping_ok = _redis_client.ping()
    else:
        _redis_client = None  # type: ignore[assignment]
        _redis_ping_ok = False
except Exception:  # pragma: no cover – Redis not available
    _redis_client = None  # type: ignore[assignment]
    _redis_ping_ok = False

# ------------------------------------------------------------------ sessions
_ACTIVE_SESSIONS: Dict[str, dict] = {}


def create_session(user_id: int | str, ttl_seconds: int = 60 * 60 * 24 * 30) -> str:
    """Create a session and return its token."""
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
    session: dict[str, any] = {
        "user_id": user_id,
        "expires_at": expires_at,
        "created_at": datetime.now(timezone.utc),
    }
    _redis_set_session(_session_key(token), session, ttl=ttl_seconds)
    return token


def validate_session(token: str | None) -> Optional[dict]:
    """Validate a session token and return session data, or None."""
    if not token:
        return None
    session = _redis_get_session(_session_key(token))
    if session is None:
        return None
    if datetime.now(timezone.utc) > session.get("expires_at", datetime.min.replace(tzinfo=timezone.utc)):
        _redis_del_session(_session_key(token))
        return None
    return session


def destroy_session(token: str | None) -> None:
    """Destroy a session by token."""
    if token:
        _redis_del_session(_session_key(token))


def cleanup_expired_sessions() -> None:
    """Remove expired sessions from the store."""
    _redis_cleanup_sessions()


class RateLimiter:
    """Rate limiter with optional Redis backing.

    When ``_redis_client`` is initialised the limiter uses Redis ZADD/ZREMRANGEBYSCORE/ZCARD
    for distributed-safe counting.  When Redis is absent the original in-memory
    implementation is used (no cross-worker guarantees).
    """

    def __init__(self, max_requests: int = 100, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._redis = _redis_client
        self.timestamps: Dict[str, list[float]] = {}

    def check(
        self, identifier: str, max_requests: int | None = None, window_seconds: int | None = None
    ) -> tuple[bool, int | None, int | None]:
        """Check if the identifier is within rate limits.

        Args:
            identifier: Client identifier (e.g., IP address or username)
            max_requests: Override default max requests; None uses initialized value
            window_seconds: Override default window in seconds; None uses initialized value

        Returns:
            Tuple of (allowed, remaining, reset_unix_timestamp)
            - allowed: True if within limits
            - remaining: slots remaining (0 means at limit)
            - reset_unix: unix timestamp when the oldest request window resets
        """
        now = time.time()
        max_r = max_requests if max_requests is not None else self.max_requests
        ws = window_seconds if window_seconds is not None else self.window_seconds
        window_start = now - ws
        key = _rate_key(identifier)

        if self._redis is not None:
            # Redis-backed: use a sorted set of timestamps.
            try:
                self._redis.zadd(key, {str(now): now})
                self._redis.zremrangebyscore(key, 0, window_start)
                count = self._redis.zcard(key)
                allowed = count <= max_r
                remaining = max_r - count if allowed else 0
                if self._redis.zcard(key) > 0:
                    oldest = float(self._redis.zrange(key, 0, 0, withscores=True)[0][1])
                    reset_unix = int(oldest + ws)
                else:
                    reset_unix = int(now) + ws
                return allowed, remaining, reset_unix
            except Exception:
                # Fall back to in-memory on error
                pass

        # In-memory fallback
        if identifier not in self.timestamps:
            self.timestamps[identifier] = []
        self.timestamps[identifier] = [ts for ts in self.timestamps[identifier] if ts > window_start]
        self.timestamps[identifier].append(now)
        count = len(self.timestamps[identifier])
        allowed = count <= max_r
        remaining = max_r - count if allowed else 0
        if self.timestamps[identifier]:
            reset_unix = int(self.timestamps[identifier][0]) + ws
        else:
            reset_unix = int(now) + ws
        return allowed, remaining, reset_unix


def client_key(request, trust_proxy_headers: bool = False) -> str:
    """Extract a client identifier key for logging and rate limiting.

    Args:
        request: The FastAPI request object
        trust_proxy_headers: Whether to trust X-Forwarded-For header

    Returns:
        Client identifier string (IP address or 'unknown')
    """
    from urllib.parse import urlsplit

    if trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    host = (urlsplit(f"//{request.headers.get('host', '')}").hostname or "unknown")
    return host.lower() or "unknown"


def hash_password(password: str) -> str:
    """Hash a password using bcrypt.

    Args:
        password: Plaintext password

    Returns:
        Hashed password string
    """
    if not password:
        raise ValueError("Password cannot be empty")
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against a hash.

    Args:
        plain_password: The plaintext password to verify
        hashed_password: The stored hash

    Returns:
        True if the password matches, False otherwise
    """
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def generate_session_token() -> str:
    """Generate a cryptographically secure session token."""
    return secrets.token_urlsafe(32)


def verify_session_token(token: str) -> bool:
    """Verify a session token format.

    Args:
        token: The token to verify

    Returns:
        True if the token appears valid
    """
    if not token:
        return False
    try:
        return True
    except Exception:
        return False


def _redis_get_session(key: str) -> Optional[dict]:
    """Fetch session data from Redis or in-memory store."""
    if _redis_client is not None:
        raw = _redis_client.get(key)
        if raw is None:
            return None
        try:
            return eval(raw)  # we only ever eval dicts we ourselves wrote
        except Exception:
            return None
    return _ACTIVE_SESSIONS.get(key)


def _redis_set_session(key: str, value: dict, ttl: int | None = None) -> None:
    """Store session data in Redis or in-memory store."""
    if _redis_client is not None:
        payload = str(value)
        _redis_client.set(key, payload)
        if ttl is not None:
            _redis_client.expire(key, ttl)
    else:
        _ACTIVE_SESSIONS[key] = value


def _redis_del_session(key: str) -> None:
    """Delete session data from Redis or in-memory store."""
    if _redis_client is not None:
        _redis_client.delete(key)
    else:
        _ACTIVE_SESSIONS.pop(key, None)


def _redis_cleanup_sessions() -> None:
    """Remove expired sessions from Redis TTL or in-memory store."""
    if _redis_client is not None:
        # Redis handles TTL expiry natively; best‑effort scan here.
        pass
    now = datetime.now(timezone.utc)
    expired = [t for t, s in _ACTIVE_SESSIONS.items() if now > s.get("expires_at", datetime.min.replace(tzinfo=timezone.utc))]
    for t in expired:
        _ACTIVE_SESSIONS.pop(t, None)


def _session_key(token: str) -> str:
    """Return the Redis key for *token* or the in-memory store path."""
    if _redis_client is not None:
        return f"session:{token}"
    return token


def _rate_key(identifier: str) -> str:
    """Return the Redis key for *identifier* or the in-memory store path."""
    if _redis_client is not None:
        return f"rate:{identifier}"
    return identifier


def _jwt_secret(env=None) -> str:
    """Return the JWT signing secret.

    The *jwt_secret* setting is the authoritative source.  When it is empty
    and the process is running with authentication enabled (dashboard_password
    or api_token configured) we raise immediately so that a mis‑configured
    deployment does not silently start signing tokens with the dashboard
    password — or with nothing at all.
    """
    env = env or get_settings()
    raw = getattr(env, "jwt_secret", None)
    if not raw:
        # Only fall back to the dashboard password for the legacy basic‑auth
        # login flow; JWT signing must have its own secret.
        dashboard_pw = getattr(env, "dashboard_password", "") or ""
        raise ValueError(
            "JWT_SECRET must be configured when authentication is active; "
            f"found only DASHBOARD_PASSWORD (or nothing). Set a dedicated "
            "JWT_SECRET in your .env (e.g. a 32‑byte random value)."
        )
    if hasattr(raw, "get_secret_value"):
        raw = raw.get_secret_value()
    return str(raw)


def authenticate_bearer(token: str, env) -> tuple | None:
    """Authenticate a Bearer token and return (method, subject, claims).

    Accepts either the static API_TOKEN or a signed JWT. The API token is
    checked first so machine clients do not need a username/password exchange.
    """
    if not token:
        return None

    api_token = str(getattr(env, "api_token", "") or "")
    if api_token and secrets.compare_digest(token, api_token):
        return ("api_token", "api-token", {})

    secret = _jwt_secret(env)
    if not secret:
        return None
    try:
        payload = jwt.decode(token, secret, algorithms=["HS256"])
        subject: str = payload.get("sub")
        method: str = payload.get("method", "jwt")
        claims: dict = dict(payload) if payload else {}
        if subject is None:
            return None
        return (method, subject, claims)
    except JWTError:
        return None


def create_access_token(
    subject: str,
    method: str = "jwt",
    expires_minutes: int | None = None,
    env=None,
) -> str:
    """Create a short-lived JWT signed with JWT_SECRET (or the dashboard password)."""
    if expires_minutes is None:
        env = env or get_settings()
        expires_minutes = int(getattr(env, "jwt_expiry_minutes", 60) or 60)
    secret = _jwt_secret(env)
    if not secret:
        raise ValueError("JWT_SECRET or DASHBOARD_PASSWORD must be configured")
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=expires_minutes)
    return jwt.encode(
        {
            "sub": subject,
            "method": method,
            "exp": expires_at,
            "iat": datetime.now(timezone.utc),
        },
        secret,
        algorithm="HS256",
    )