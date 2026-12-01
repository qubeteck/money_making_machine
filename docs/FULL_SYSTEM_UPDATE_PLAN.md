# Money Machine — Full System Analysis & Remediation Plan

**Document type:** System audit, issue register, and update/fix plan
**Prepared:** 2026-11-27
**Repository:** `D:\Development\money_making_machine`
**Branch / commit at review:** `main` / `fc4f6a8` — “Update: sync frontend and backend changes” (2026-11-20)
**Review method:** Read-only static inspection of source, configuration, migrations, tests, CI, Docker, and documentation. No code was changed and no runtime tests were executed during the audit.

> **How to use this document**
> Work top-to-bottom through the **P0** section before deploying or trading live. Each issue has an ID, evidence, impact, required fix, and acceptance criteria. The phased plan at the end can be copied into an issue tracker. Do not delete uncommitted user work; commit it first.

---

## 1. Executive summary

Money Machine is a self-hosted algorithmic trading bot for **MEXC USDT perpetual futures**, delivered as a single FastAPI application. It combines:

- a multi-timeframe Smart Money Concepts (SMC) strategy,
- a paper/live trading engine,
- risk guards and a kill switch,
- a Telegram control plane,
- REST, SSE, and WebSocket APIs,
- a legacy Jinja2/HTMX dashboard and a React SPA,
- a backtester, job scheduler, backup service, and Prometheus metrics.

**Scale:** approximately **9,000 lines of Python** and **8,600 lines of TypeScript/TSX** across **149 tracked files**.

**Assessment:** The architecture is coherent and the project has unusually mature operational features for a self-hosted bot. However, it is **not currently deployable from a fresh clone** and **not safe for live capital** without the fixes below.

### Release blockers (P0)

1. **`app/trading_config.py` is untracked** but imported by 13+ committed modules. A fresh clone of `main` raises `ModuleNotFoundError`.
2. **`bcrypt` and `python-jose` are undeclared dependencies**, although `app/security.py` imports both. A clean `pip install -r requirements.txt` cannot run the app.
3. **The Alembic initial migration omits the `users` table.** Startup hides this with `create_all()` plus ad-hoc `ALTER TABLE` statements, so migrations are not a reliable provisioning path.
4. **Live positions have no exchange-side stop orders.** Stops are managed only by the bot loop; a crash or network outage leaves leveraged positions unprotected.
5. **JWT signing can fall back to the dashboard password**, and both may be empty.
6. **The working tree is dirty** (two dozen modified files plus untracked modules), so deployed behavior is not reproducible from `main`.

**Verdict:** Fix P0 items, add exchange-side protective orders and startup reconciliation, then this codebase is a solid base for production hardening.

---

## 2. Repository state snapshot

| Item | Value |
|---|---|
| Branch | `main` |
| Last commit | `fc4f6a8` (2026-11-20) |
| Tracked files | 149 |
| Python LOC (approx.) | 8,995 |
| Frontend LOC (approx.) | 8,576 |
| Modified files | ~24 |
| Untracked items | `app/trading_config.py`, `dd/`, `app.zip`, `ddd.zip`, `web/dfdf.zip`, `nginx-reverse-proxy.conf`, new docs, new frontend components |
| Python target | Ruff `py312`; Docker `python:3.12-slim` |
| Frontend lockfile | `web/package-lock.json` present |
| `.env` tracked? | No (correct) |

### Modified files observed

```
.env.example
app/brokers/base.py
app/brokers/mexc.py
app/brokers/paper.py
app/config.py
app/models.py
app/routers/advanced_dashboard.py
app/routers/dashboard.py
app/routers/ui_api.py
app/services/daily_backtest.py
app/services/risk.py
app/services/settings.py
app/strategy/backtest.py
app/strategy/confluence.py
app/templates/backtest.html
app/templates/settings.html
app/web.py
deploy/Caddyfile
docker-compose.yml
docs/docs.html
readme.md
web/docs.html
web/src/pages/LivePricesPage.tsx
web/vite.config.ts
```

### Untracked files observed

```
app.zip
app/trading_config.py
dd/
ddd.zip
docs/CONFIGURATION.md
docs/SAAS_ADDITIONS_ROADMAP.md
docs/SYSTEM_MANAGEMENT.md
docs/server_manual.md
nginx-reverse-proxy.conf
web/dfdf.zip
web/public/index.html
web/src/components/TradingViewChart.tsx
```

> **Warning:** `app/trading_config.py` is imported by committed code. Until it is committed, the repository cannot be cloned and run.

---

## 3. Architecture

### 3.1 Runtime topology

```
run.py
  └─ uvicorn
      └─ app/main.py (application factory + lifespan)
          ├─ APScheduler jobs
          │   ├─ market scan
          │   ├─ equity snapshot
          │   ├─ daily validation backtest
          │   ├─ database backup
          │   └─ cleanup / maintenance
          ├─ aiogram Telegram bot (polling)
          ├─ FastAPI routers
          │   ├─ Jinja2/HTMX UI        → /
          │   ├─ React SPA             → /ui, /advanced, /ui/command-center
          │   ├─ Legacy JSON API       → /api
          │   ├─ Versioned JSON API    → /api/v1
          │   ├─ Command Center API    → /api/advanced
          │   ├─ React UI API          → /api/ui
          │   ├─ Auth                   → /auth/*
          │   └─ Real-time              → SSE + /ws/prices
          ├─ Trading engine
          │   ├─ strategy/confluence.py
          │   ├─ services/risk.py
          │   └─ brokers/{paper,mexc}.py
          └─ SQLAlchemy 2 + Alembic → SQLite (default, WAL)
```

### 3.2 Technology stack

| Layer | Technology / version |
|---|---|
| Runtime | Python 3.12 |
| Web | FastAPI 0.162.4, Uvicorn 0.54.0 |
| Templating | Jinja2 3.1.6 |
| ORM / migrations | SQLAlchemy 2.1.8, Alembic 1.20.1 |
| Settings | pydantic-settings 2.16.2 |
| Scheduling | APScheduler 3.11.3 |
| Telegram | aiogram 3.31.0 |
| Exchange | ccxt 4.5.92 (MEXC) |
| HTTP client | httpx 0.28.1 |
| Auth | bcrypt (undeclared), python-jose (undeclared) |
| Frontend | React 19, Vite 8, Tailwind 4, Recharts, lightweight-charts, TanStack Query |
| Deployment | Docker, Docker Compose, Caddy, nginx, cPanel |
| CI | GitHub Actions, pytest, Ruff, pip-audit, Alembic check |

### 3.3 Project structure

```
app/
  main.py              app factory, lifespan, middleware, health, metrics
  config.py            pydantic-settings, env parsing, DB URL normalization
  trading_config.py    UNTRACKED: code defaults, limits, strategy constants
  db.py                engine, SQLite pragmas, session_scope, init_db
  models.py            User, Trade, Signal, BotSetting, EquitySnapshot,
                       BotLog, ScanResult, JobRun
  security.py          bcrypt, JWT, in-memory sessions, rate limiter
  schemas.py           Pydantic API contracts
  real_time_hub.py     SSE / WebSocket fan-out
  web.py               Jinja2 pages and forms
  spa.py               React SPA serving / fallback
  routers/
    api.py             legacy /api
    auth.py            sessions, JWT, Telegram, Google OAuth
    dashboard.py       HTML dashboard
    ui_api.py          React UI JSON API
    versioned_api.py   /api/v1
    advanced_dashboard.py  /api/advanced + /advanced page
    live.py            live prices page + /ws/prices
    compat.py          OpenAI-style /v1/models discovery
  services/
    engine.py          trading loop and broker orchestration
    risk.py            daily loss, loss streak, position sizing
    market.py          market data access
    analytics.py       equity/PnL/win-rate calculations
    settings.py        settings read/write and validation
    daily_backtest.py  validation gate
    telegram_bot.py    aiogram control plane
    notify.py          notification abstraction
    jobs.py            job-run persistence and retries
    backup.py          SQLite backup (SQLite only)
    tickers.py         ticker snapshot cache
  strategy/
    confluence.py      4H trend → 1H structure → 15M entry
    backtest.py        historical simulation
    structure.py       BOS/CHoCH, order blocks, FVGs
    indicators.py      technical indicators
    types.py           strategy data types
  brokers/
    base.py            broker interface
    paper.py           simulated broker
    mexc.py            live MEXC adapter via ccxt
  templates/ static/   legacy Jinja2 UI
web/                   React SPA (Vite)
migrations/            Alembic environment and 2 revisions
tests/                 tests/test_smoke.py (416 lines)
docs/                  system, configuration, strategy, roadmap docs
deploy/                Caddyfile, cPanel, nginx
scripts/               smoke checks and backup utility
```

### 3.4 Request and trading flow

1. Scheduler triggers a scan.
2. Market data is fetched via ccxt for each configured symbol.
3. The strategy analyzes 4H trend, 1H structure, and 15M execution triggers using BOS/CHoCH, order blocks, and fair value gaps.
4. A scored signal is persisted with entry, stop, take-profit, R:R, and component breakdown.
5. Risk filters apply: minimum score, session window, max open positions, daily loss limit, and loss-streak guard.
6. Position size is derived from risk percentage and stop distance.
7. The order is routed to the paper broker (default) or MEXC (live, two switches).
8. Open trades are monitored for TP/SL; equity snapshots and PnL are recorded.
9. Telegram notifications and dashboard APIs expose state.
10. Optional daily validation backtest gates new scans.

---

## 4. Functional inventory

### 4.1 Trading

- Multi-timeframe SMC confluence strategy.
- Market scanning with score thresholds and rejection reasons.
- Paper trading with fees and slippage.
- Live MEXC perpetual futures via ccxt.
- Position sizing from risk percentage and stop distance.
- Take-profit / stop-loss monitoring.
- Daily loss limit, loss-streak guard, max open positions.
- Session filter with UTC start/end hours.
- Pause/resume and kill switch.
- Live-mode arming through Telegram.
- Backtester and daily validation gate.

### 4.2 Web and API

- Legacy Jinja2/HTMX dashboard at `/`.
- React SPA at `/ui`, `/advanced`, `/ui/command-center`.
- Legacy JSON API at `/api`.
- Versioned API at `/api/v1` with Pydantic response models.
- Command Center API at `/api/advanced`.
- React UI API at `/api/ui`.
- SSE and WebSocket live price streams.
- Health endpoints and Prometheus `/metrics`.
- OpenAPI schema at `/openapi.json`.
- OpenAI-compatible discovery endpoint at `/v1/models` (intentional compatibility shim).

### 4.3 Auth and security

- Optional dashboard basic auth.
- Optional API bearer token.
- JWT access tokens from `/auth/token`.
- Session cookies for the React UI.
- Telegram verification code and Login Widget.
- Optional Google OAuth.
- Rate limiting and security headers.
- Request IDs and process-time headers.

### 4.4 Operations

- APScheduler jobs with retry support and persisted `JobRun` records.
- SQLite backup service with retention.
- Structured health and metrics.
- Docker and Compose deployment, optional Caddy TLS.
- Alembic migrations.
- CI with lint, dependency audit, migration smoke test, and pytest.

### 4.5 Data model

| Table | Purpose |
|---|---|
| `users` | Accounts, password hashes, Telegram linkage, last login |
| `trades` | Open/closed positions, entry/stop/TP, PnL, mode |
| `signals` | Generated signals, score, reasons, status |
| `bot_settings` | Runtime configuration singleton (`id=1`) |
| `equity_snapshots` | Equity/balance/open PnL history |
| `bot_logs` | Application log records |
| `scan_results` | Per-symbol scan snapshots |
| `job_runs` | Scheduler job history, status, duration, attempts |

---

## 5. Strengths to preserve

- Clear separation between routers, services, strategy, and brokers.
- Central trading configuration in `app/trading_config.py` (once committed).
- Typed API contracts and a meaningful OpenAPI schema.
- Paper trading by default and two explicit switches for live mode.
- Multiple risk guards and a kill switch.
- Health, metrics, request IDs, security headers, and graceful lifespan.
- Job-run persistence with retries.
- Alembic migrations and a CI migration check.
- Backups and restore utility.
- Broad functional coverage: backtest, live prices, diagnostics, settings, Telegram.
- Substantial documentation and deployment guides.

---

## 6. Issue register

Severity definitions:

- **P0** — blocks clean deployment or risks immediate capital loss.
- **P1** — significant reliability, security, or maintainability risk.
- **P2** — design debt or operational polish.

### P0 — Release and live-trading blockers

#### P0-01 — Untracked core module `app/trading_config.py`

**Evidence**

- `git status` shows `?? app/trading_config.py`.
- Imported by:
  - `app/config.py`
  - `app/models.py`
  - `app/brokers/base.py`
  - `app/brokers/mexc.py`
  - `app/brokers/paper.py`
  - `app/routers/advanced_dashboard.py`
  - `app/routers/ui_api.py`
  - `app/services/daily_backtest.py`
  - `app/services/risk.py`
  - `app/services/settings.py`
  - `app/strategy/backtest.py`
  - `app/strategy/confluence.py`

**Impact:** A fresh clone of `main` cannot import the application. Docker builds from a clean checkout also fail.

**Fix**

1. Review the file for correctness and encoding.
2. `git add app/trading_config.py` and commit it with the dependent changes.
3. Add an import smoke test that runs from a clean checkout.
4. Tag a release after CI passes.

**Acceptance criteria**

- `git clone` of the release tag followed by `pip install -r requirements-dev.txt` and `python -c "import app.main"` succeeds.
- CI checks out the repository and runs tests without relying on untracked files.

---

#### P0-02 — Missing runtime dependencies (`bcrypt`, `python-jose`)

**Evidence**

- `app/security.py` contains `import bcrypt` and `from jose import JWTError, jwt`.
- Neither `bcrypt` nor `python-jose` is declared in `requirements.txt` or `requirements-dev.txt`.
- `.venv` contains `bcrypt` and `jose`, indicating they were installed out-of-band.

**Impact:** Clean installs, Docker builds, and CI fail at import time. Dependency audits cannot see or pin these packages.

**Fix**

1. Add pinned versions to `requirements.txt`, for example:
   - `bcrypt==<verified version>`
   - `python-jose[cryptography]==<verified version>` or migrate to `PyJWT`.
2. Prefer `PyJWT` if no JOSE-specific features are required; `python-jose` has a history of JOSE-related CVEs.
3. Rebuild a clean virtual environment and run the full test suite.
4. Run `pip-audit -r requirements.txt`.

**Acceptance criteria**

- `python -m venv .venv-clean && pip install -r requirements-dev.txt` succeeds.
- `pytest -q` passes in the clean environment.
- `pip-audit -r requirements.txt` reports no unaddressed critical/high findings.

---

#### P0-03 — Alembic cannot provision the full schema

**Evidence**

- `migrations/versions/fe5a4dfc46ef_initial_schema.py` creates:
  `bot_logs`, `bot_settings`, `equity_snapshots`, `job_runs`, `scan_results`, `signals`, `trades`.
- The `users` table is **not created by any migration**.
- `app/db.py::init_db()` calls `Base.metadata.create_all(bind=engine)` and then performs ad-hoc SQLite `ALTER TABLE` statements for:
  `last_login_at`, `telegram_chat_id`, `telegram_verified`, `telegram_registered_at`.
- The app therefore depends on `create_all()` to create `users`, bypassing Alembic.

**Impact**

- A fresh `alembic upgrade head` produces an incomplete database.
- `alembic check` is expected to report model/schema drift.
- Two schema-management mechanisms coexist, making production upgrades unpredictable.

**Fix**

1. Autogenerate a migration for the `users` table and any other missing model columns.
2. Verify the generated migration on an empty database.
3. Decide on one authoritative path:
   - **Production:** run `alembic upgrade head` only.
   - **Development/test:** optionally keep `create_all()` behind an explicit flag.
4. Remove the ad-hoc `ALTER TABLE` block from `init_db()` once migrations cover it.
5. Add a test that upgrades an empty database and compares it with metadata.

**Acceptance criteria**

- On an empty SQLite database: `alembic upgrade head` creates all 8 tables, including `users`.
- `alembic check` exits cleanly.
- Application startup does not need `create_all()` to create missing tables.
- Migration test runs in CI.

---

#### P0-04 — No exchange-side stop protection in live mode

**Evidence**

- `app/brokers/mexc.py` manages stops through bot-side logic.
- No reduce-only stop order or OCO order is placed on the exchange at entry.

**Impact:** If the process, host, or network fails, an open leveraged position remains unprotected. Bot-managed stops are not a substitute for exchange-side risk controls.

**Fix**

1. Immediately after a successful entry, place a **reduce-only stop-market or stop-limit order** on MEXC.
2. Place the take-profit order as reduce-only as well, or use an OCO equivalent if supported.
3. Keep bot-side monitoring as a backup and for trailing logic.
4. Add startup reconciliation:
   - fetch exchange positions and open orders,
   - compare with local `Trade` rows,
   - alert and halt on mismatch.
5. Handle partial fills, rejected stops, precision, min notional, and rate limits.
6. Add idempotent client order IDs to prevent duplicate orders on retry.

**Acceptance criteria**

- Opening a live position creates a visible protective stop order on the exchange.
- Killing the bot process leaves the stop order active.
- Restarting the bot reconciles positions and orders without duplicating them.
- A simulated exchange rejection triggers an alert and a safe failure path.

---

#### P0-05 — Weak JWT secret handling

**Evidence**

- `app/config.py` documents `JWT_SECRET` as optional and says it falls back to `DASHBOARD_PASSWORD`.
- Both values default to empty strings.

**Impact**

- Token signing may reuse the login password.
- Changing the dashboard password invalidates tokens unexpectedly.
- An empty or weak secret undermines token integrity.
- Secrets are not separated by purpose.

**Fix**

1. Require a dedicated `JWT_SECRET` whenever authentication is enabled.
2. Fail fast at startup in production if the secret is missing, short, or equal to the dashboard password.
3. Document secret generation, for example a 32+ byte random value.
4. Rotate the secret and invalidate existing tokens as part of the rollout.

**Acceptance criteria**

- Production startup fails with a clear error when `JWT_SECRET` is missing.
- Tokens are signed only with the dedicated secret.
- Tests cover the fail-fast behavior.

---

#### P0-06 — Uncommitted production code

**Evidence:** ~24 modified files plus untracked modules, docs, and archives.

**Impact:** The running system may not match any commit; rollbacks and clean deployments are unreliable.

**Fix**

1. Review and commit all intended changes in logical commits.
2. Separate unrelated artifacts and documentation.
3. Tag the release used for deployment.
4. Record the deployed commit in the release notes.

**Acceptance criteria**

- `git status` is clean on the deployment branch.
- The deployed image/commit is identifiable and reproducible.

---

### P1 — Reliability, security, and maintainability

#### P1-01 — In-memory auth, rate-limit, and Telegram state

**Evidence:** `app/security.py` stores sessions in `_ACTIVE_SESSIONS`; rate limiting is in-process; Telegram verification state is held by the auth router.

**Impact:** Restarts log users out; multiple workers break sessions and limits; state grows without a hard bound.

**Fix:** Move to Redis or the database; add TTL cleanup; or explicitly enforce a single process and document the limitation.

**Acceptance criteria:** Sessions survive restart (if persistent store chosen); rate limits are correct with more than one worker; expired entries are pruned.

---

#### P1-02 — In-process scheduler with multi-worker risk

**Evidence:** APScheduler is started in the FastAPI lifespan.

**Impact:** Multiple Uvicorn workers duplicate scans, backups, and Telegram polling.

**Fix:** Enforce a single scheduler owner via a database/Redis lock, or run the scheduler in a dedicated process. Document the worker constraint.

**Acceptance criteria:** Starting two workers does not duplicate jobs; only one instance owns the schedule.

---

#### P1-03 — SQLite concurrency limits

**Evidence:** Default database is SQLite with WAL and `busy_timeout=5000`. Web, scheduler, and Telegram all write. Backup service supports SQLite only.

**Impact:** Writer contention, “database is locked” errors, and no horizontal scaling. Backups do not cover PostgreSQL.

**Fix:** Add a supported PostgreSQL path for production; make backups dialect-aware; load-test concurrent writes; document SQLite as single-user/small-deployment only.

**Acceptance criteria:** Production deployment on PostgreSQL passes smoke tests; backup/restore is tested for the chosen database.

---

#### P1-04 — Repository bloat and secret-leak risk

**Evidence**

- Tracked archives: `bbbbbbbbbbb.zip`, `dd.zip`, `mmmm.zip`, `money_making_machine.zip`, `nbnb.zip`, `web/web.zip`.
- Untracked archives: `app.zip`, `ddd.zip`, `web/dfdf.zip`.
- Stale duplicate application copy in `dd/`.
- Binary/scratch files: `SMC(luxalgo)`, `SMS(GAINALGO.pin`.
- Root scripts: `check_full.py`, `check_redirect.py`, `create_favicon.py`.

**Impact:** Repository bloat, confusing duplicates, and possible secrets or databases inside archives.

**Fix**

1. Inspect archives for `.env`, databases, and credentials.
2. Remove artifacts from the working tree and Git index.
3. Add patterns to `.gitignore`.
4. Run `gitleaks` or `trufflehog` over the full history.
5. If secrets are found, rotate them and rewrite history only with a backup and team coordination.

**Acceptance criteria:** No archives or scratch binaries are tracked; secret scan is clean; repository size is reduced.

---

#### P1-05 — Dual UI and overlapping APIs

**Evidence:** Jinja2/HTMX UI at `/`, React SPA at `/ui`, and four JSON API families (`/api`, `/api/v1`, `/api/advanced`, `/api/ui`).

**Impact:** Duplicated auth, settings, and dashboard logic; inconsistent behavior; larger maintenance and attack surface.

**Fix:** Choose one primary UI. Mark the other deprecated. Consolidate APIs behind one documented contract with a deprecation schedule.

**Acceptance criteria:** One UI is documented as primary; duplicated endpoints have owners and removal dates; auth flows are consistent.

---

#### P1-06 — Hardcoded production domain

**Evidence:** `web/vite.config.ts` and `.env.example` reference `ids.diredawa.et/trading`.

**Impact:** Build-time coupling to one deployment; infrastructure disclosure; broken builds for other users.

**Fix:** Use environment variables and relative base paths. Remove the domain from source and documentation examples.

**Acceptance criteria:** `npm run build` works with a configurable `VITE_BASE_PATH`/API URL; no production hostnames remain in source.

---

#### P1-07 — Docker image weaknesses

**Evidence**

- `Dockerfile` runs as root (no `USER`).
- No multi-stage frontend build.
- `COPY . .` includes archives and scratch files.
- Production Compose mounts only `./data`; a fresh clone has no `web/dist`, so the React UI may be missing or stale.

**Impact:** Larger attack surface, non-reproducible frontend assets, and unnecessary image bloat.

**Fix**

1. Add a Node build stage and copy only `web/dist` into the runtime image.
2. Create and use a non-root user.
3. Tighten `.dockerignore`.
4. Add an image scan (Trivy/Grype) to CI.
5. Verify the image contains the built UI.

**Acceptance criteria:** `docker run ... whoami` is non-root; the image serves `/ui` without a host-mounted `dist`; image scan has no unaddressed critical findings.

---

#### P1-08 — Thin tests and lint gates

**Evidence**

- One 416-line smoke module with a shared global `TestClient` and environment mutation.
- No unit tests for strategy, risk sizing, paper broker, or migrations.
- Ruff selects only `F`.
- No type checker or coverage threshold.

**Impact:** Regressions in trading logic or auth can pass CI; style and security issues are not caught.

**Fix**

1. Add strategy golden-file tests across trending, ranging, and choppy regimes.
2. Add risk boundary tests and broker contract tests.
3. Add migration-from-empty and migration-from-old-schema tests.
4. Enable Ruff `E`, `B`, `I`, `UP`, `S`; add `mypy` or `pyright`.
5. Set a coverage threshold for critical modules.

**Acceptance criteria:** CI fails on strategy/risk regressions; lint and type checks are enforced; coverage is measured.

---

#### P1-09 — Unbounded operational tables

**Evidence:** `BotLog`, `ScanResult`, `JobRun`, and `EquitySnapshot` accumulate over time.

**Impact:** Database bloat, slower dashboards, and backup growth.

**Fix:** Add retention policies and scheduled pruning; index dashboard queries; expose table sizes in diagnostics.

**Acceptance criteria:** Configurable retention exists for each table; pruning is tested; database size stabilizes.

---

#### P1-10 — Observability gaps

**Evidence:** `/metrics` is unauthenticated; logs are stored in the database; no structured logging or alerting on failed jobs, broker errors, or position drift.

**Impact:** Slow incident detection and weak forensic capability.

**Fix:** Add JSON logs, job-failure alerts, broker-error alerts, position/order drift alerts, and protect metrics at the network or auth layer.

**Acceptance criteria:** A failed job or position mismatch produces an alert; logs are searchable; metrics access is controlled.

---

#### P1-11 — Auth hardening to verify

**Evidence / items to verify**

- 30-day session TTL.
- No visible session rotation or persistent revocation list.
- Cookie `SameSite`/`Secure` settings.
- CSRF protection for cookie-authenticated form posts.
- JWT storage location in the React app (localStorage vs httpOnly cookie).
- Rate-limiter keying behind proxies.

**Impact:** Potential session theft, CSRF, or XSS token exposure.

**Fix:** Verify each item; add CSRF tokens for cookie-auth mutations; prefer httpOnly secure cookies; add session rotation and logout-all; test behind Caddy/nginx.

**Acceptance criteria:** Security checklist is completed and covered by tests; no tokens in `localStorage` unless explicitly justified.

---

#### P1-12 — Trading realism and exchange integration

**Items to verify**

- Funding fees.
- Partial fills.
- Min notional and precision.
- Rate limits.
- Idempotent client order IDs.
- Startup reconciliation.
- Portfolio correlation and aggregate heat.
- Exchange-side take-profit handling.

**Impact:** Backtest/live divergence and unintended exposure.

**Fix:** Add exchange constraint validation, funding accounting, reconciliation, and portfolio-level risk caps.

**Acceptance criteria:** Live and paper behavior are documented; reconciliation is tested; portfolio heat is capped.

---

#### P1-13 — Documentation drift and encoding corruption

**Evidence**

- 1,000+ line README plus multiple overlapping reports.
- Mojibake such as `�+'` in `readme.md` and `app/trading_config.py`.

**Impact:** Conflicting instructions and corrupted text; onboarding friction.

**Fix:** Consolidate into one authoritative system guide plus a short README; move historical reports to an archive; normalize files to UTF-8.

**Acceptance criteria:** One source of truth for setup and operations; no mojibake; docs build/lint cleanly.

---

#### P1-14 — Dependency sustainability

**Evidence:** Exact pins but no hash-locked Python lockfile; `python-jose` maintenance/CVE risk; undeclared `bcrypt`.

**Impact:** Non-reproducible installs and security exposure.

**Fix:** Adopt `uv`/`pip-tools` with hashes; add Dependabot/Renovate; evaluate `PyJWT`; run `pip-audit` in CI.

**Acceptance criteria:** Lockfile-based installs; automated update PRs; no known critical vulnerabilities.

---

### P2 — Design and polish

| ID | Issue | Recommendation |
|---|---|---|
| P2-01 | Three configuration layers (code, env, DB) | Document precedence in one place and surface effective values in the UI. |
| P2-02 | Settings validation duplicated between HTML form and JSON API | Extract shared validation into one service. |
| P2-03 | `/v1/models` compatibility shim may confuse clients | Keep, but document clearly and exclude from product messaging. |
| P2-04 | Daily validation gate can silently block scans | Add a visible banner/alert and a bypass with audit logging. |
| P2-05 | Module-level `settings = get_settings()` in `security.py` | Inject settings or resolve lazily to improve testability. |
| P2-06 | No documented restore drill | Add a quarterly backup-restore exercise and runbook. |
| P2-07 | Proxy/rate-limit behavior unverified | Test behind Caddy and nginx; verify client IP handling. |

---

## 7. Phased remediation plan

### Phase 0 — Stop the bleeding (target: same day)

- [ ] Commit all intended work, including `app/trading_config.py`.
- [ ] Add `bcrypt` and `python-jose` (or `PyJWT`) to `requirements.txt`.
- [ ] Rebuild a clean virtual environment and run the test suite.
- [ ] Autogenerate the missing `users` migration; verify `alembic upgrade head` and `alembic check` on an empty DB.
- [ ] Remove archives, `dd/`, scratch binaries, and root scratch scripts from Git.
- [ ] Add `.gitignore` entries for archives, databases, and generated files.
- [ ] Run a secret scan and rotate any exposed credentials.
- [ ] Require a dedicated `JWT_SECRET` in production.
- [ ] Get CI green on a clean checkout.
- [ ] Tag the release commit.

### Phase 1 — Protect live capital (target: 1–3 days)

- [ ] Place reduce-only exchange stop orders immediately after entry.
- [ ] Add reduce-only take-profit orders or OCO where supported.
- [ ] Add startup reconciliation between local trades and exchange positions/orders.
- [ ] Add idempotent client order IDs and retry-safe order handling.
- [ ] Validate precision, min notional, and rate limits before ordering.
- [ ] Add a documented “kill process” test proving stops remain active.
- [ ] Enforce a single scheduler owner.
- [ ] Test backup restore end-to-end.
- [ ] Build a non-root, multi-stage Docker image and verify `/ui` works without host mounts.

### Phase 2 — Harden and simplify (target: 2–4 weeks)

- [ ] Add PostgreSQL support and dialect-aware backups.
- [ ] Move sessions/rate limits/Telegram state to Redis or the database.
- [ ] Consolidate the UI and deprecate overlapping APIs.
- [ ] Replace hardcoded domains with environment-driven configuration.
- [ ] Add retention/pruning for logs, scans, jobs, and equity snapshots.
- [ ] Add strategy golden tests, risk boundary tests, broker contract tests, and migration tests.
- [ ] Enable Ruff `E/B/I/UP/S`, add type checking and coverage thresholds.
- [ ] Add structured logging, alerting, and protected metrics.
- [ ] Complete the auth security checklist (CSRF, cookie flags, token storage, rotation).
- [ ] Consolidate documentation and normalize encoding to UTF-8.

### Phase 3 — Strategy and scale (target: ongoing)

- [ ] Add portfolio heat, correlation caps, and funding-cost awareness.
- [ ] Add walk-forward and out-of-sample backtesting.
- [ ] Model partial fills, funding, and exchange limits in the backtester.
- [ ] Add audit logs and per-user isolation if pursuing the SaaS roadmap.
- [ ] Introduce a job queue/worker model for horizontal scaling.
- [ ] Schedule dependency updates and quarterly disaster-recovery drills.

---

## 8. Verification runbook

Run these from the repository root on a clean checkout. Adjust paths for your shell.

### 8.1 Clean Python install

```powershell
python -m venv .venv-clean
.\.venv-clean\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
python -c "import app.main; print('import ok')"
pytest -q
```

### 8.2 Migration provisioning

```powershell
$env:DATABASE_URL = "sqlite:///./data/verify_migrations.db"
alembic upgrade head
alembic check
```

Expected: all eight tables exist, including `users`; `alembic check` reports no new operations.

### 8.3 Lint, audit, and tests

```powershell
ruff check app tests scripts migrations
pip-audit -r requirements.txt
pytest -q
```

### 8.4 Frontend build

```powershell
cd web
npm ci
npm run build
```

### 8.5 Docker verification

```powershell
docker compose -f docker-compose.prod.yml build
docker run --rm money-machine whoami
docker compose -f docker-compose.prod.yml up -d
curl http://localhost:8000/health
```

Expected: non-root user, healthy response, `/ui` served from the image.

### 8.6 Secret scan

```powershell
gitleaks detect --source . --verbose
```

### 8.7 Repository hygiene check

```powershell
git ls-files | Select-String -Pattern '\.zip$|\.7z$|\.rar$|\.db$|\.sqlite'
git status --short
```

Expected: no archives or databases tracked; clean working tree after the release commit.

---

## 9. Definition of done

The system update is complete when:

1. A fresh clone installs, imports, migrates, and passes tests without manual steps.
2. `alembic upgrade head` provisions the complete schema and `alembic check` is clean.
3. CI is green on the release commit.
4. No archives, databases, scratch binaries, or duplicate application copies are tracked.
5. A secret scan is clean, or exposed credentials have been rotated.
6. Live entries create exchange-side protective orders.
7. Startup reconciliation prevents orphaned or duplicated positions.
8. Authentication uses a dedicated secret and passes the security checklist.
9. The Docker image is non-root, contains a freshly built frontend, and passes a health check.
10. Retention, alerting, and backup restore have been verified.

---

## 10. Risks and cautions during remediation

- **Do not discard uncommitted work.** The dirty tree likely contains the user’s active changes. Commit or stash deliberately.
- **Do not rewrite Git history** until archives and secrets are inspected, and only with a backup and coordination.
- **Do not test live order changes with real funds.** Use MEXC testnet or the smallest possible size, and verify protective orders manually.
- **Do not run multiple workers** until scheduler ownership and shared auth state are implemented.
- **Do not treat a green smoke test as proof of trading correctness.** Add strategy and risk unit tests before trusting results.
- **Back up the database** before running migrations or pruning jobs.

---

## 11. Appendix — Areas reviewed

| Area | Files |
|---|---|
| Entry and app factory | `run.py`, `app/main.py`, `app/spa.py`, `app/web.py` |
| Configuration | `pyproject.toml`, `requirements*.txt`, `.env.example`, `app/config.py`, `app/trading_config.py` |
| Database | `app/db.py`, `app/models.py`, `alembic.ini`, `migrations/env.py`, `migrations/versions/*` |
| Security | `app/security.py`, `app/dependencies.py`, `app/routers/auth.py` |
| APIs | `app/routers/api.py`, `versioned_api.py`, `ui_api.py`, `advanced_dashboard.py`, `dashboard.py`, `live.py`, `compat.py`, `app/schemas.py` |
| Trading | `app/services/engine.py`, `risk.py`, `market.py`, `analytics.py`, `settings.py`, `daily_backtest.py` |
| Strategy | `app/strategy/confluence.py`, `backtest.py`, `structure.py`, `indicators.py`, `types.py` |
| Brokers | `app/brokers/base.py`, `paper.py`, `mexc.py` |
| Operations | `app/services/jobs.py`, `backup.py`, `notify.py`, `telegram_bot.py`, `tickers.py`, `app/real_time_hub.py` |
| Frontend | `web/package.json`, `vite.config.ts`, `src/App.tsx`, `src/lib/*`, `src/context/auth.tsx`, pages |
| Deployment | `Dockerfile`, `docker-compose.yml`, `docker-compose.prod.yml`, `deploy/*`, `nginx-reverse-proxy.conf` |
| Tests and CI | `tests/test_smoke.py`, `.github/workflows/ci.yml`, `scripts/*` |
| Documentation | `readme.md`, `docs/*`, root analysis reports |

### Items not runtime-verified during the audit

- Actual CI status on GitHub.
- Live MEXC order behavior, precision, and rate limits.
- Cookie flags, CSRF behavior, and frontend token storage.
- Backup restore on a production-sized database.
- Performance under concurrent writers and multiple workers.

These should be verified during Phase 1 and Phase 2 rather than assumed.
