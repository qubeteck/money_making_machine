from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.trading_config import BOOTSTRAP_FIELDS, TRADING_DEFAULTS

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Environment configuration. Secrets belong in .env, never in the database."""

    app_name: str = "Money Machine"
    environment: str = "development"
    log_level: str = "INFO"

    host: str = "127.0.0.1"
    port: int = 8000

    # Public sub-path when the app is reverse-proxied under a prefix
    # (for example "/trading/api"). Used by FastAPI for docs and OpenAPI URLs.
    # nginx must strip this prefix before forwarding requests.
    root_path: str = ""

    # Public base path of the React dashboard, used for post-login redirects
    # and OAuth error pages. Keep the default for the built-in /ui dashboard.
    # For a separately hosted Vite build under /trading use "/trading".
    ui_base_path: str = "/ui"

    # Dashboard basic auth. Leave password empty to disable (local development only).
    dashboard_username: str = "admin"
    dashboard_password: str = ""

    # Optional API token for machine clients (sent as "Authorization: Bearer ...").
    api_token: str = ""
    # Secret used to sign short-lived JWT access tokens from /auth/token.
    # Falls back to DASHBOARD_PASSWORD when empty.
    jwt_secret: str = ""
    jwt_expiry_minutes: int = 60

    # Simple in-memory rate limit for the web process. Set requests to 0 to disable.
    rate_limit_requests: int = 120
    rate_limit_window_seconds: int = 60
    trust_proxy_headers: bool = False

    # Comma-separated browser origins allowed to call the API (e.g. a separate frontend).
    # Leave empty for the built-in same-origin dashboard.
    cors_origins: str = ""

    # Server-Sent Events cadence for the live command center.
    sse_interval_seconds: int = 5
    # WebSocket ticker cadence for /ws/prices and the /live demo page.
    ws_interval_seconds: int = 3
    # Lifetime of the short-lived token embedded in the /live page.
    ws_token_expiry_minutes: int = 5

    # Automatic retries for scheduled jobs (scan, daily report, backup).
    # The value is the number of retries *after* the first attempt.
    job_max_retries: int = 2
    job_retry_backoff_seconds: float = 3.0

    # Automatic SQLite backups (scheduled daily at 00:15 UTC).
    backup_enabled: bool = True
    backup_keep_days: int = 14

    # SQLite by default. Example: sqlite:///./data/money_machine.db
    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'money_machine.db').as_posix()}"

    # Telegram. Create a bot with @BotFather, then send /id to your bot.
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    # Bot username (without @) for the Telegram Login Widget. It can usually be
    # discovered from getMe at startup; set it explicitly when running offline.
    telegram_bot_username: str = ""
    # Public origin used to build dashboard documentation links shared from Telegram,
    # e.g. https://money-machine.example.com. Leave empty to send the documentation
    # HTML file as a document instead.
    public_base_url: str = ""

    # Google / Gmail OAuth login. Create a Web application OAuth client in the
    # Google Cloud console and add <origin>/auth/google/callback as a redirect URI.
    google_client_id: str = ""
    google_client_secret: str = ""
    # Optional explicit callback URL. Defaults to <current origin>/auth/google/callback.
    google_redirect_uri: str = ""

    # MEXC. API key needs futures trading permission. NEVER enable withdrawals.
    mexc_api_key: str = ""
    mexc_secret: str = ""
    mexc_password: str = ""

    # Supported exchanges. Only one may be active at a time; set its API keys.
    exchange: str = "mexc"
    # cTrader. API key needs cTrader account with trading permission.
    ctrader_api_key: str = ""
    ctrader_password: str = ""
    # Pepperstone. API key needs broker login + server (demo/live).
    pepperstone_account: str = ""
    pepperstone_app_id: str = ""
    pepperstone_password: str = ""
    # Bybit. API key needs V5 public/private permissions.
    bybit_api_key: str = ""
    bybit_api_secret: str = ""
    bybit_api_passphrase: str = ""

    # Live execution is disabled unless BOTH this flag and the dashboard mode are live.
    live_trading_allowed: bool = False

    # AI / LLM configuration. Set OPENAI_API_KEY (or another provider) to enable
    # the /api/v1/signals/ai endpoint. The prompt should include market context
    # and the response is expected in a structured format the engine can consume.
    openai_api_key: str = ""

    scan_interval_seconds: int = 60
    market_cache_seconds: int = 15

    # Daily pre-signal validation gate. On the first process start of each UTC day,
    # every configured pair is backtested. Pairs passing coverage and quality are
    # eligible for new entries; excluded pairs are skipped while open positions
    # are still managed.
    daily_backtest_enabled: bool = False
    daily_backtest_days: int = 90
    # How often the scheduler checks whether the daily gate is ready. The first
    # check runs immediately at startup; failed validations retry after this delay.
    daily_backtest_check_seconds: int = 300
    daily_backtest_retry_minutes: int = 30

    # ------------------------------------------------------------------
    # Trading bootstrap
    # ------------------------------------------------------------------
    # These values are written to the database only when the settings row is
    # created for the first time. After that, the Settings UI / REST API /
    # Telegram are the source of truth. Set them in .env to make a fresh
    # deployment start with the right symbols and risk without editing code.
    trading_symbols: str = str(TRADING_DEFAULTS["symbols"])
    trading_trend_timeframe: str = str(TRADING_DEFAULTS["trend_timeframe"])
    trading_structure_timeframe: str = str(TRADING_DEFAULTS["structure_timeframe"])
    trading_entry_timeframe: str = str(TRADING_DEFAULTS["entry_timeframe"])
    trading_risk_pct: float = float(TRADING_DEFAULTS["risk_pct"])
    trading_max_daily_loss_pct: float = float(TRADING_DEFAULTS["max_daily_loss_pct"])
    trading_max_open_positions: int = int(TRADING_DEFAULTS["max_open_positions"])
    trading_min_score: float = float(TRADING_DEFAULTS["min_score"])
    trading_leverage: int = int(TRADING_DEFAULTS["leverage"])
    trading_starting_balance: float = float(TRADING_DEFAULTS["starting_balance"])
    trading_taker_fee_pct: float = float(TRADING_DEFAULTS["taker_fee_pct"])
    trading_slippage_pct: float = float(TRADING_DEFAULTS["slippage_pct"])
    trading_session_filter: bool = bool(TRADING_DEFAULTS["session_filter"])
    trading_session_start_utc: int = int(TRADING_DEFAULTS["session_start_utc"])
    trading_session_end_utc: int = int(TRADING_DEFAULTS["session_end_utc"])

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )


def effective_config(runtime: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return the *effective* configuration by merging the three layers.

    Precedence (highest to lowest):
    1. **Runtime settings** supplied by the caller (typically from the
       ``bot_settings`` database row — Settings UI / REST API / Telegram).
    2. **Environment bootstrap** from ``.env`` ``TRADING_*`` variables (applied only
       when the ``bot_settings`` row is created for the first time).
    3. **Code defaults** from ``app.trading_config`` (hard-coded fallbacks).

    This is useful for diagnostics, API responses, and ensuring the UI displays the
    currently-active values regardless of which layer provided them.

    Args:
        runtime: Optional dict of runtime settings from the database. If ``None``,
            the function falls back to env bootstrap + code defaults only.

    Returns:
        Merged dict with runtime values overriding env bootstrap and code defaults.
    """
    # Code defaults (lowest precedence — always the same).
    code_defaults: dict[str, Any] = {
        "symbols": str(TRADING_DEFAULTS["symbols"]),
        "trend_timeframe": str(TRADING_DEFAULTS["trend_timeframe"]),
        "structure_timeframe": str(TRADING_DEFAULTS["structure_timeframe"]),
        "entry_timeframe": str(TRADING_DEFAULTS["entry_timeframe"]),
        "risk_pct": float(TRADING_DEFAULTS["risk_pct"]),
        "max_daily_loss_pct": float(TRADING_DEFAULTS["max_daily_loss_pct"]),
        "max_open_positions": int(TRADING_DEFAULTS["max_open_positions"]),
        "min_score": float(TRADING_DEFAULTS["min_score"]),
        "leverage": int(TRADING_DEFAULTS["leverage"]),
        "starting_balance": float(TRADING_DEFAULTS["starting_balance"]),
        "taker_fee_pct": float(TRADING_DEFAULTS["taker_fee_pct"]),
        "slippage_pct": float(TRADING_DEFAULTS["slippage_pct"]),
        "session_filter": bool(TRADING_DEFAULTS["session_filter"]),
        "session_start_utc": int(TRADING_DEFAULTS["session_start_utc"]),
        "session_end_utc": int(TRADING_DEFAULTS["session_end_utc"]),
    }

    # Environment bootstrap (medium precedence — used only on first start).
    # These values come from the TRADING_* variables in .env.  Keeping this
    # layer separate from the code defaults makes the diagnostics endpoint show
    # what a fresh deployment will actually use.
    env = get_settings()
    env_bootstrap: dict[str, Any] = {
        field: getattr(env, f"trading_{field}") for field in BOOTSTRAP_FIELDS
    }

    # Runtime overrides (highest precedence).
    effective = dict(code_defaults)  # shallow copy
    effective.update(env_bootstrap)
    if runtime is not None:
        effective.update(runtime)

    return effective


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def ensure_data_dir() -> None:
    (BASE_DIR / "data").mkdir(parents=True, exist_ok=True)


def normalize_database_url(database_url: str) -> str:
    """Resolve relative SQLite paths against the project root.

    SQLAlchemy otherwise resolves them against the process working directory,
    which differs between cPanel, Docker, cron and manual shell sessions.
    """
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        return database_url
    raw = database_url[len(prefix) :]
    if not raw or raw == ":memory:":
        return database_url
    path = Path(raw)
    if not path.is_absolute():
        path = (BASE_DIR / path).resolve()
    return f"{prefix}{path.as_posix()}"
