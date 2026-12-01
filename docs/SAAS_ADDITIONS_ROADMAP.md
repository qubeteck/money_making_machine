# Money Machine — SaaS Upgrade Roadmap

**Document status:** Analysis and prioritized plan  
**Last reviewed:** 2026-11-21  
**Scope:** What to add to turn the current single-tenant trading bot into a profitable SaaS product.

> **Honest warning:** The current strategy's own published 90-day BTC backtest was
> negative (89 trades, 34.8% win rate, −9.96% return, 0.69 profit factor). Do not
> sell this as a proven money-making system. The safest SaaS business here is
> **selling software, signals, analytics, and automation tools** — not promising
> returns and not managing other people's money without legal advice.

---

## 1. Current system audit

### 1.1 What already exists (and is genuinely useful)

| Layer | What is implemented | Where |
|---|---|---|
| Trading engine | Scan loop, position management, paper fills, MEXC live adapter | `app/services/engine.py`, `app/brokers/` |
| Strategy | 4H trend + 1H structure + 15M trigger, 100-point confluence | `app/strategy/` |
| Risk | Per-trade risk, daily loss stop, max positions, loss-streak cooldown, leverage cap | `app/services/risk.py` |
| Journal | Signals, trades, equity snapshots, scan results, logs, job runs | `app/models.py` |
| Dashboards | React SPA at `/ui`, legacy Jinja/HTMX at `/` and `/advanced` | `web/src/`, `app/templates/` |
| Real-time | SSE command center, WebSocket ticker | `app/routers/advanced_dashboard.py`, `app/routers/live.py` |
| Auth | Password/email, Telegram code, Telegram widget, Google OAuth, sessions, JWT | `app/routers/auth.py` |
| Telegram | Commands, alerts, daily report, docs menu | `app/services/telegram_bot.py` |
| Backtesting | Approximate replay of the live rules | `app/strategy/backtest.py` |
| Daily gate | 90-day validation for every configured pair before new trades | `app/services/daily_backtest.py` |
| Operations | APScheduler, job retries, SQLite backups, Prometheus metrics, rate limiting | `app/main.py`, `app/services/` |

This is a strong **single-user trading application**. It is not yet a SaaS product.

### 1.2 The uncomfortable findings

1. **The engine is single-tenant.** `TradingEngine` always calls
   `get_bot_settings(db)`, which reads the global settings row. Per-user
   `BotSetting` rows exist, but they do not drive a per-user engine.
2. **The journal is global.** `Signal`, `Trade`, `ScanResult`, `EquitySnapshot`,
   `BotLog`, and `JobRun` have no `tenant_id` / `user_id`. Every authenticated
   user would see the same trades, equity curve, and signals.
3. **`pricing_tier` is a dead column.** It exists in `BotSetting` and is returned
   by the UI API, but nothing enforces it. There is no plan, subscription,
   payment, invoice, or entitlement model.
4. **No billing stack.** `requirements.txt` has no Stripe/payment provider, no
   Redis, no PostgreSQL driver, no email provider, no background task queue.
5. **Sessions are in memory.** A restart signs every browser session out, and
   multiple workers are unsupported.
6. **SQLite + one scheduler = one process.** This is fine for one bot, not for
   many paying tenants.
7. **Live trading safety is incomplete.** Stops are software-managed; there is
   no exchange-side stop, no startup reconciliation, and no watchdog. Selling
   live trading on this foundation is a trust and liability problem.
8. **No public proof.** There is no public, verifiable track-record page. For a
   trading SaaS, trust is the conversion engine.
9. **No lifecycle.** No email verification flow, password reset, onboarding
   sequence, trial, dunning, cancellation survey, or win-back.
10. **No admin backoffice.** No user list, plan override, refund tool,
    impersonation, feature flags, or audit log.
11. **The AI endpoint is a placeholder.** `POST /api/v1/signals/ai` returns 501.
    Do not make AI the headline until it is real.
12. **Legal pages are missing.** Terms, risk disclosure, privacy, refund policy,
    and cookie notice are required before charging customers.

---

## 2. The SaaS gap

A trading SaaS makes money from four things, in this order:

1. **Trust** — a verified track record and honest labeling of paper vs live.
2. **Distribution** — a landing page, content, referrals, and a free tier.
3. **Recurring billing** — plans, entitlements, trials, and churn control.
4. **Retention** — alerts, reports, journaling, and a reason to log in weekly.

Features are only valuable if they increase one of those four. Adding another
indicator does not increase any of them.

### Gap summary

| Capability | Current state | SaaS requirement |
|---|---|---|
| Tenancy | Global engine and journal | `tenant_id` on all data; per-tenant settings and delivery |
| Billing | None | Stripe subscriptions, webhooks, invoices, trials, dunning |
| Plans | Dead `pricing_tier` column | `Plan` + `Entitlement` + `Subscription` + enforcement |
| Auth | Sessions in memory | Persistent sessions, email verification, password reset, 2FA |
| Roles | `is_superuser` only | Owner / admin / analyst / viewer, team seats |
| API access | One global token | Per-tenant API keys, quotas, usage metering |
| Proof | Private dashboard | Public verified track record and trade explorer |
| Delivery | One Telegram chat list | Per-user Telegram/email/push/webhooks/Discord |
| Safety | Software stops | Exchange-side SL/TP, reconciliation, watchdog |
| Admin | None | User management, refunds, impersonation, feature flags |
| Legal | None | Terms, risk disclosure, privacy, refund policy |

---

## 3. The most necessary additions, ranked

Priority is based on **revenue impact ÷ implementation risk**. P0 items are
required before charging anyone. P1 items create expansion revenue. P2 items are
differentiation and scale.

### P0 — Foundation before charging

#### 1. Tenant isolation (the #1 architectural must-have)

Add a `Tenant` model and a `tenant_id` foreign key to every data table:
`BotSetting`, `Signal`, `Trade`, `ScanResult`, `EquitySnapshot`, `BotLog`,
`JobRun`, `User`. Scope every query by tenant.

**Two valid architectures:**

- **Signal SaaS (recommended first):** one shared strategy engine produces
  signals; each tenant receives and sees only their own feed, alerts, and
  analytics. Cheap to run, easy to scale, no per-user exchange keys.
- **Bot-per-tenant (later):** each tenant has their own symbols, risk settings,
  broker keys, and scheduler job. Higher ARPU, much higher operational cost and
  risk.

Start with the signal SaaS. Add bot-per-tenant only for a premium tier.

**Why it is profitable:** it is the difference between "a bot you host" and "a
product thousands of people can buy." Without it, you cannot sell seats, plans,
or API access.

**Effort:** 2–4 weeks. **Risk:** high if skipped, medium to implement.

#### 2. Subscription billing and entitlements

Add:

- `Plan` (name, price, interval, features, limits)
- `Subscription` (tenant, plan, status, trial end, current period, provider IDs)
- `Entitlement` (feature key, limit, value)
- `UsageEvent` (tenant, metric, quantity, timestamp)
- Stripe Checkout for signup, Stripe Customer Portal for self-service, and a
  webhook handler for `checkout.session.completed`,
  `customer.subscription.updated/deleted`, `invoice.paid`,
  `invoice.payment_failed`.

Gate features with a dependency such as `require_entitlement("api_access")` and
`check_quota("api_calls", 1000)`.

**Why it is profitable:** recurring revenue is the entire SaaS model. Billing is
not a "nice feature"; it is the product's cash register. Stripe also handles
taxes, invoices, dunning, and card retries.

**Effort:** 1–2 weeks for a solid v1. **Risk:** medium (webhooks and edge cases).

#### 3. Persistent auth, roles, and account lifecycle

Move sessions from the in-memory dict to the database or Redis. Add:

- email verification and password reset;
- 2FA (TOTP) for paid accounts;
- roles: owner, admin, analyst, viewer;
- team invitations and seats;
- login history and session revocation.

**Why it is profitable:** it reduces support load, enables team plans (higher
ARPU), and prevents account-sharing abuse.

**Effort:** 1–2 weeks.

#### 4. Public verified track record

Create a public, read-only page that shows:

- equity curve and drawdown;
- win rate, profit factor, average R, expectancy;
- trade count and date range;
- long vs short breakdown;
- **paper vs live labels** on every number;
- a trade explorer with entry, exit, stop, target, and result;
- a clear disclaimer.

Use the existing `performance()`, `equity_history()`, and `Trade` data. Do not
invent numbers. If the strategy is currently negative, show it honestly and
frame the product as research/automation, not a profit promise.

**Why it is profitable:** it is the single highest-conversion asset for a
trading product. Buyers subscribe to evidence, not to feature lists.

**Effort:** 3–5 days. **Risk:** low.

#### 5. Live-trading safety before any paid live tier

Before you let a customer connect real money:

- place exchange-side stop-loss and take-profit orders on entry;
- reconcile local positions against the exchange on startup;
- add a heartbeat/watchdog that flattens positions if the process dies;
- add per-tenant API error circuit breakers and order idempotency keys;
- add a per-tenant kill switch and daily order cap.

**Why it is necessary:** one process crash with an open leveraged position can
erase a customer's account and your reputation. This is not optional for a
paid live product.

**Effort:** 2–4 weeks. **Risk:** high.

### P1 — Revenue engines

#### 6. Multi-channel signal delivery

Per-tenant delivery preferences:

- Telegram (already partially built);
- email digests and instant alerts;
- web push / PWA notifications;
- Discord and Slack webhooks;
- generic webhooks with HMAC signatures;
- SMS/WhatsApp for a premium tier.

Add quiet hours, symbol filters, minimum score, and "alert only on entry/exit"
preferences. Delivery latency becomes a plan differentiator: free = delayed 15
minutes, paid = real-time.

**Why it is profitable:** delivery is the daily habit. It drives retention and
justifies a higher tier with almost zero marginal cost.

**Effort:** 2–3 weeks.

#### 7. Developer API with keys, quotas, and docs

- Per-tenant API keys with scopes (`read:signals`, `read:trades`, `read:analytics`).
- Usage metering and monthly quotas.
- Rate limits per key, not just per IP.
- OpenAPI docs and copy-paste examples.
- Webhook subscriptions for `signal.created`, `trade.opened`, `trade.closed`.

**Why it is profitable:** API access is a high-margin add-on and attracts
algorithmic traders and integrators who pay more and churn less.

**Effort:** 2–3 weeks.

#### 8. Backtest and research studio

Turn the existing backtester into a paid research tool:

- multi-symbol portfolio backtests;
- walk-forward and out-of-sample splits;
- parameter sweeps with heatmaps;
- funding and slippage assumptions;
- saved runs and shareable reports;
- CSV/JSON export.

**Why it is profitable:** high perceived value, near-zero marginal cost, and it
attracts serious traders who are willing to pay for research.

**Effort:** 3–4 weeks.

#### 9. Portfolio and risk analytics

- exposure by symbol and side;
- correlation matrix;
- realized/unrealized PnL attribution;
- drawdown alerts and daily risk reports;
- trade journal with notes, tags, and screenshots;
- CSV export for accounting/taxes.

**Why it is profitable:** it increases switching costs and makes the product
useful even when the strategy is quiet.

**Effort:** 2–3 weeks.

#### 10. Admin backoffice

- user and tenant list with search;
- plan changes, trials, refunds, and coupons;
- impersonation with audit trail;
- feature flags and manual entitlements;
- support inbox and internal notes;
- revenue, churn, and usage dashboards.

**Why it is necessary:** you cannot run a paid product from SQLite queries and
Telegram commands. Support speed directly affects churn.

**Effort:** 2–3 weeks.

### P2 — Differentiation and scale

#### 11. Copy trading / auto-execution

Per-tenant MEXC sub-account keys, encrypted at rest, with per-tenant risk limits,
position caps, and a kill switch. This is the highest-ARPU feature and the
highest-liability feature. Do it only after P0 safety and legal review.

#### 12. Strategy marketplace / creator program

Let other strategy authors publish signals and share revenue. You become the
platform, not just the bot. This is how trading SaaS companies scale beyond the
founder's own strategy.

#### 13. Affiliate and referral program

Recurring commission for creators and affiliates. Track referrals, issue
coupons, and pay out monthly. This is often the cheapest acquisition channel.

#### 14. Mobile app / PWA

Push notifications, biometric login, and a mobile-first trade feed. A PWA is
enough for v1; a native app can wait.

#### 15. Education and community

A short academy ("how the strategy works", "how to read the journal", "risk
management") and a private community. Education reduces refunds and increases
retention.

#### 16. White-label

Sell the platform to other signal providers under their brand. High contract
value, but requires tenant isolation and billing to be solid first.

---

## 4. Recommended pricing and packaging

These are starting points, not guarantees. Validate with real customers.

| Plan | Price (est.) | What they get | Purpose |
|---|---|---|---|
| Free | $0 | Delayed signals, 1 symbol, paper only, 7-day history | Acquisition and proof |
| Starter | $29–49/mo | Real-time signals, 3–5 symbols, Telegram + email, basic analytics | Main conversion tier |
| Pro | $99–149/mo | All symbols, API access, backtest studio, webhooks, priority alerts | Expansion revenue |
| Elite | $299–499/mo | Auto-execution / copy trading, custom risk, dedicated onboarding | High-touch, high-ARPU |
| Team | +$19–29/seat | Shared workspace, roles, team billing | Account expansion |

**Rules that matter:**

- Annual plans: two months free. Improves cash flow and reduces churn.
- 7–14 day trial on Pro, no trial on Elite (onboarding call instead).
- Usage add-ons: API overage, extra symbols, extra seats.
- Do not promise profits. Sell software, data, automation, and education.
- If you manage money or auto-trade for customers, get legal advice first;
  licensing rules vary by country.

**Unit economics to watch:**

- gross margin per subscriber (should be >80% for signal SaaS);
- monthly churn (target <5% for prosumer trading tools);
- trial-to-paid conversion (benchmark 10–25% with a warm audience);
- support cost per tenant;
- refund/chargeback rate (trading products are high-risk; keep it low).

---

## 5. Architecture changes required

### 5.1 Data model additions

```text
Tenant            id, name, slug, owner_user_id, created_at, status
Plan              id, code, name, price_cents, interval, features_json
Subscription      id, tenant_id, plan_id, status, trial_ends_at,
                  current_period_end, stripe_customer_id, stripe_sub_id
Entitlement       id, tenant_id, feature_key, limit_value, used_value
UsageEvent        id, tenant_id, metric, quantity, created_at
ApiKey            id, tenant_id, name, prefix, hashed_key, scopes, last_used_at
AuditLog          id, tenant_id, actor_user_id, action, target, metadata, created_at
NotificationPref  id, tenant_id, user_id, channel, enabled, filters_json
```

Add `tenant_id` to: `BotSetting`, `Signal`, `Trade`, `ScanResult`,
`EquitySnapshot`, `BotLog`, `JobRun`, `User`.

### 5.2 New services

```text
app/services/tenancy.py       resolve tenant, scope queries, create default tenant
app/services/billing.py       Stripe checkout/portal/webhook handling
app/services/entitlements.py  require_plan, check_quota, feature flags
app/services/usage.py         record and aggregate usage events
app/services/delivery.py      Telegram/email/webhook/push fan-out
app/services/track_record.py  public stats and trade explorer data
app/services/audit.py         append-only audit log
```

### 5.3 New routers and pages

```text
app/routers/billing.py        /billing/checkout, /billing/portal, /billing/webhook
app/routers/admin.py          /admin/users, /admin/plans, /admin/refunds
app/routers/public.py         /track-record, /pricing, /status
app/routers/developer.py      /api/v1/keys, /api/v1/usage, /api/v1/webhooks

web/src/pages/PricingPage.tsx
web/src/pages/BillingPage.tsx
web/src/pages/TrackRecordPage.tsx
web/src/pages/AdminPage.tsx
web/src/pages/ApiKeysPage.tsx
web/src/pages/OnboardingPage.tsx
```

### 5.4 Infrastructure

- **PostgreSQL** instead of SQLite for multi-tenant concurrency.
- **Redis** for sessions, rate limits, caching, and a job queue.
- **Separate worker** for scans/backtests so the web process stays responsive.
- **Object storage** for exported reports and backups.
- **Sentry** (or similar) for error tracking, plus an uptime monitor and public
  status page.
- **Email provider** (Resend/Postmark/SES) for verification, receipts, and
  lifecycle emails.

---

## 6. Phased roadmap

### Phase 0 — Validate and lay the foundation (weeks 1–4)

**Goal:** prove people will pay before building the full platform.

1. Ship a landing page with pricing, a waitlist, and a public track-record page.
2. Use Stripe Payment Links and manual provisioning for the first 10–20
   customers. Do not build full billing yet.
3. Add `Tenant`, `Plan`, `Subscription`, `Entitlement`, and `tenant_id` columns.
4. Add `require_entitlement()` and gate symbols, history depth, and API access.
5. Move sessions to the database and add email verification/password reset.
6. Write the legal pages: terms, risk disclosure, privacy, refund policy.

**Success test:** 10 paying customers or 50 qualified waitlist signups before
Phase 1. If nobody pays for a manual concierge version, more code will not fix it.

### Phase 1 — Productize delivery and billing (weeks 5–10)

1. Stripe Checkout + Customer Portal + webhooks.
2. Multi-channel delivery: Telegram, email, webhooks.
3. Public track record with live/paper labels and a trade explorer.
4. Admin backoffice v1: users, plans, refunds, impersonation.
5. Backtest studio v1: saved runs, multi-symbol, export.
6. Onboarding emails and in-app checklist.

### Phase 2 — Scale and differentiate (weeks 11–16)

1. Per-tenant API keys, quotas, and developer docs.
2. Portfolio/risk analytics and journaling.
3. Exchange-side stops, reconciliation, and watchdog for live tiers.
4. Copy trading / auto-execution for Elite (after legal review).
5. Affiliate program and strategy marketplace.
6. Mobile PWA with push notifications.

---

## 7. Quick wins this week (highest ROI, lowest effort)

1. **Public track-record page** using existing analytics. Label paper vs live.
2. **Pricing page + Stripe Payment Link + waitlist form.** Validate demand now.
3. **Plan enforcement in settings:** free tier = 1 symbol, paper only, 7-day
   history. Even a hard-coded check is better than a dead `pricing_tier` column.
4. **Email capture + 5-email onboarding sequence.**
5. **Public status page** backed by `/health` and uptime monitoring.
6. **Legal pages** (terms, risk disclosure, privacy, refund).
7. **Sentry + uptime alerting** so you learn about outages before customers do.

---

## 8. What not to do

- **Do not sell "guaranteed profit."** The current backtest is negative. Sell
  software, signals, analytics, and automation — not certainty.
- **Do not manage customer funds or auto-trade for them without legal review.**
  Licensing, fiduciary, and consumer-protection rules apply in many countries.
- **Do not add more indicators before proving the edge.** Regime filters,
  volatility targeting, and better exits are higher-value research than a new
  oscillator. See `docs/SYSTEMS_DOCUMENTATION.md` §9.
- **Do not launch live trading without exchange-side stops, reconciliation, and
  a watchdog.** One outage can wipe a customer account.
- **Do not build full billing before validating willingness to pay.** Payment
  Links + manual provisioning is enough for the first cohort.
- **Do not stay on SQLite and in-memory sessions** once you have multiple paying
  tenants.
- **Do not make the AI endpoint the headline.** It currently returns 501.
- **Do not ignore refunds and chargebacks.** Trading SaaS has high dispute risk;
  clear disclosures and honest marketing are cheaper than fighting chargebacks.

---

## 9. Metrics that decide whether the SaaS works

Track weekly:

- visitor → signup conversion;
- signup → trial → paid conversion;
- MRR, ARR, and net revenue retention;
- monthly churn and refund rate;
- activation (first signal viewed, first alert received);
- weekly active users and alert open rate;
- support tickets per 100 users;
- API usage and overage revenue;
- uptime and order error rate.

Kill or fix any feature that does not improve activation, retention, or ARPU.

---

## 10. Recommended sequence (one line)

**Public verified track record + pricing/waitlist → Stripe subscriptions + plan
gating → tenant isolation → multi-channel delivery → API + backtest studio →
exchange-side safety → copy trading + marketplace.**

The engine and dashboards are already the hard part. The missing part is trust,
packaging, and recurring billing. Build those before adding another strategy.
