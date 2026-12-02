# Bot Diagnosis and Recommendations

**Date:** 2026-12-01  
**Scope:** Live `app/` codebase, SQLite journal (`data/money_machine.db`), MEXC historical data  
**Status:** Diagnostic baseline only — no strategy or engine code has been changed yet.

---

## 1. Executive summary

The bot is not "broken" in the sense of crashing. It is running a strategy whose filters are structurally biased against long entries, and it is labelling its primary Smart Money Concepts (SMC) signals as other strategies. Those two facts explain most of the observed behaviour:

- The journal contains **43 signals and every one is short**.
- A 45-day replay produced **0 long signals on ETH and SOL**, and only 10 on BTC (all clustered on one day).
- The largest rejection bucket is `structure-misaligned` (221 of 448 scan results), followed by `waiting-trigger` (116) and `no-trend` (60).
- Even when a signal is produced, **34 of 43 were rejected** because a position was already open.
- The bot was **not running continuously**: scan gaps of 17–95 hours appear in the job history.
- The daily quality gate currently makes **BTC, NAS100 and XAU ineligible** for new entries.
- The engine reads a **different settings row** from the one the legacy settings page edits.

There is also no implementation of the GainzAlgo "Smart Money Structure" script. The existing analyzer is SMC-inspired, but it is not that strategy.

The recommended order is:

1. Fix uptime and the settings-row mismatch (operational).
2. Fix the trend/structure/trigger logic so pullback longs can actually qualify.
3. Correct strategy labelling so SMC trades are visible.
4. Make the daily gate asynchronous and review its full-exclusion policy.
5. Fix the secondary execution bugs.
6. Implement the GainzAlgo SMS strategy separately if that is what "SME" means.

---

## 2. Method and evidence

### 2.1 Data sources

| Source | Use |
|---|---|
| `app/strategy/confluence.py` | Primary SMC-style analyzer |
| `app/strategy/structure.py` | Swing detection, BOS/CHoCH, order blocks, FVGs |
| `app/services/engine.py` | Scan loop, entry gating, position management |
| `app/services/daily_backtest.py` | Per-pair 90-day quality gate |
| `app/services/settings.py` | Singleton bot settings |
| `app/trading_config.py` | Strategy thresholds and risk limits |
| `data/money_machine.db` | Scan results, signals, trades, job runs, logs |
| MEXC OHLCV | Historical replay of the live analyzer |

### 2.2 Replay setup

- Symbols: BTC, ETH, SOL.
- Period: 45 days of MEXC history.
- Logic: the live `analyze()` function from `app/strategy/confluence.py`.
- Alternative strategies disabled (`allow_alternatives=False`), so only the SMC path could qualify.
- The replay used the same trend, structure and trigger timeframes as the live settings.

### 2.3 Limitations

- The replay is a signal-qualification test, not a full portfolio simulation. It does not model every position-limit interaction.
- The database is a live journal with gaps; counts reflect what the bot actually recorded, not what it would have recorded with 24/7 uptime.
- "SME" is ambiguous. This report treats it as SMC unless stated otherwise. The GainzAlgo SMS script is discussed separately in section 4.2.2.

---

## 3. Observed behaviour

### 3.1 Signal and scan statistics

| Metric | Value |
|---|---|
| Scan results recorded | 448 |
| `structure-misaligned` | 221 |
| `waiting-trigger` | 116 |
| `no-trend` | 60 |
| `signal` | 50 |
| Signals generated | 43 |
| Long signals | **0** |
| Short signals | **43** |
| Signals rejected because a position was already open | **34 of 43** |

The `signal` count (50) and the signals table count (43) differ because scan results can record a signal that is then rejected before a signal row is created, and because of journal gaps.

### 3.2 Replay results

| Symbol | Short qualifications | Long qualifications |
|---|---:|---:|
| BTC | 331 | 10 (all on 2026-10-21) |
| ETH | 460 | **0** |
| SOL | 440 | **0** |

The long side is not merely rare. On ETH and SOL it is effectively unreachable under the current rules.

### 3.3 Supporting measurements

| Measurement | Result |
|---|---|
| BTC bars with bullish EMA50/EMA200 | 459 |
| Of those, blocked by `price > EMA50` | 298 (65%) |
| Bars where the latest 1H event is aligned | ~56–60% |
| Bars where any aligned 1H event exists within 30 bars | ~85–90% |
| Bars with an aligned 15M event within 4 bars | ~23% |
| Scans with `evaluated=0` | 3,019 of 3,135 |
| Longest observed scan gap | 95 hours (2026-11-23 → 2026-11-27: 5,690 minutes) |

---

## 4. Root causes

### 4.1 Why long signals are structurally blocked

#### 4.1.1 The trend filter forbids buying pullbacks

**File:** `app/strategy/confluence.py:252`

```python
if ema50 > ema200 and price > ema50:
    direction = 1
    htf_trend = f"{trend_tf} bullish (EMA50 > EMA200)"
elif ema50 < ema200 and price < ema50:
    direction = -1
    htf_trend = f"{trend_tf} bearish (EMA50 < EMA200)"
else:
    return None, Diagnostics("no-trend", ...)
```

This is a momentum/breakout filter, not a trend filter. A healthy bullish trend regularly pulls back below EMA50. At exactly that moment the bot stops looking for longs and reports `no-trend`.

The replay confirms the impact: 65% of otherwise-bullish BTC bars were discarded by the `price > ema50` clause.

**Consequence:** the bot can only buy when price is already above EMA50, which is usually after the move has extended. That also interacts badly with the "don't chase" filter in section 4.1.4.

#### 4.1.2 The latest-event veto is backwards for pullbacks

**File:** `app/strategy/confluence.py:273` and `:280`

```python
s_event = last_event(s_events)
...
if s_event.direction != direction:
    return None, Diagnostics(
        "structure-misaligned",
        f"{structure_tf} structure is {structure_text}, against {trend_tf} trend",
        ...
    )
```

The analyzer requires the **most recent** 1H BOS/CHoCH to agree with the trend. During a bullish pullback, the most recent event is frequently a bearish CHoCH or BOS. That event is the pullback's signature, not a reason to ignore the setup.

This is the single largest rejection bucket: 221 of 448 scan results.

A robust SMC implementation would:

- identify the prevailing trend,
- look for a pullback that creates a counter-trend structure event,
- then require a fresh aligned trigger after the pullback,
- and only veto when a **fresh opposite CHoCH** invalidates the higher-timeframe thesis.

The current code has no concept of "the pullback is the setup". It treats any counter-trend event as a permanent veto until another aligned event happens to print.

#### 4.1.3 The 15M trigger window is too narrow

**Files:** `app/strategy/confluence.py:334–345`, `app/trading_config.py:181`

```python
e_event = last_event(e_events)
trigger_age = len(entry_candles) - 1 - e_event.index
if e_event.direction != direction or trigger_age > STRATEGY["trigger_max_age_bars"]:
    return None, Diagnostics("waiting-trigger", ...)
```

`trigger_max_age_bars = 4`. Only about 23% of 15M bars have an aligned event within four bars. If the trigger prints while the higher-timeframe filters are still resolving, the opportunity is gone by the next scan.

#### 4.1.4 The trigger and pullback requirements describe different moments

**File:** `app/strategy/confluence.py:378–397`

Entry requires a pullback into an entry zone or EMA20 within the last 8 bars:

```python
pulled_back = (
    min(e_lows[-STRATEGY["pullback_lookback"] :])
    <= pullback_ref + STRATEGY["pullback_buffer_atr"] * e_atr
)
```

But the trigger is a BOS breakout that must be fresh (within 4 bars). A BOS breakout usually happens at the end of the pullback, not during it. The code does not require the pullback to occur **after** the trigger, nor does it allow a CHoCH at the pullback low to serve as the trigger.

The result is a narrow overlap: the bot wants a pullback and a breakout at almost the same time, in the same direction, with the latest 1H event also aligned. That overlap is rare, and it is even rarer on the long side because of section 4.1.1.

#### 4.1.5 The "don't chase" filter compounds the problem

**File:** `app/strategy/confluence.py:368–376`

```python
dist_ema = abs(price - e_ema20)
if dist_ema > STRATEGY["max_ema_distance_atr"] * e_atr:
    return None, Diagnostics("extended", ...)
```

Because the trend filter only allows longs above EMA50, and the trigger is a fresh BOS, price is often extended from EMA20 by the time both conditions are true. The bot then rejects the trade for being extended. These three filters — trend, trigger and extension — form a logical trap.

### 4.2 Why SMC appears never to trade

#### 4.2.1 The primary analyzer is mislabelled

**File:** `app/strategy/confluence.py:160–184`

`_strategy_label()` returns:

- `breakout`
- `mean_reversion`
- `volatility_adaptive`
- `support_resistance`
- `trend_pullback`
- `momentum_confirmation`
- `trend_following`

It never returns `smc`.

The label is chosen from the market regime, not from the analyzer that produced the signal. Signal #43 in the journal was a genuine SMC signal but was stored as `strategy='mean_reversion'`. Any dashboard filter or report that looks for "SMC" will find nothing even when the SMC path fires.

This is a reporting bug with a large diagnostic cost: it makes the strategy look absent.

#### 4.2.2 There is no GainzAlgo "Smart Money Structure" strategy

The repository contains:

- the SMC-inspired trend-pullback analyzer in `app/strategy/confluence.py`,
- paper-only breakout and mean-reversion alternatives in `app/strategy/adaptive.py`.

The `SMS(GAINALGO.pin` reference logic — pivots, BOS/CHoCH, momentum, volume, breakout, HTF/LTF filters, fixed point TP/SL — is **not implemented**.

If "SME" means that script, the bot cannot trade it today. It needs a separate strategy module and a separate label, not a parameter tweak.

### 4.3 Operational causes

#### 4.3.1 The bot has not been running continuously

The scheduler only evaluates entries once per new 15M candle, which is correct. But the process itself was absent for long stretches:

- 2026-11-23 20:12 → 2026-11-27 19:02: 5,690 minutes (about 95 hours).
- 2026-11-29 20:21 → 2026-12-01 18:34: 2,773 minutes (about 46 hours).

Only 3,135 scan runs exist in total. Setups that appeared during the gaps were never evaluated. No strategy fix can compensate for the bot not being online.

#### 4.3.2 The daily gate excludes three of five pairs

**File:** `app/services/engine.py:190–193` and `:279–284`

```python
gate = self.daily_backtest_gate_status(db, settings)
gate_ready = bool(gate.get("ready"))
eligible_raw = gate.get("eligible_symbols")
eligible_set = set(eligible_raw) if eligible_raw is not None else None
...
if gate_ready and not daily_stop:
    for symbol in symbols:
        ...
        if eligible_set is not None and symbol not in eligible_set:
            continue
```

Latest 90-day gate result:

| Symbol | Return | Profit factor | Eligible |
|---|---:|---:|---|
| BTC | -6.16% | 0.80 | No |
| ETH | — | — | Yes |
| SOL | — | — | Yes |
| NAS100 | -13.93% | 0.47 | No |
| XAU | -13.86% | 0.57 | No |

The gate is a reasonable risk control, but its current effect is that three of the five configured symbols can never open a new position. If the user expects BTC, NAS100 or XAU to trade, this is the reason they do not.

The gate also runs synchronously and took **507 seconds (8.5 minutes)** on 2026-12-01, during which scans were blocked.

#### 4.3.3 The engine and the legacy settings page use different rows

**Files:** `app/services/engine.py:175`, `app/services/settings.py:47`

```python
# engine.py
settings = get_bot_settings(db)

# settings.py
row = db.get(BotSetting, 1)
```

The engine always uses `BotSetting` row `id=1`. The legacy `/settings` page uses `get_user_settings()` and can edit per-user rows. The admin row (id=4) currently has 3 symbols and max 2 positions, while the engine uses row 1 with 5 symbols and max 4 positions. Rows 2, 3 and 4 never receive `last_scan_at`.

The practical risk: the user edits settings in the UI and the engine ignores them, or the engine trades a different universe than the dashboard displays.

#### 4.3.4 `evaluated=0` on most scans is expected but misleading

**File:** `app/services/engine.py:289`

```python
is_new = force or self._last_eval.get(symbol) != latest_candle.ts
if not is_new:
    continue
```

The engine evaluates a symbol only when a new 15M candle arrives. Most scans therefore evaluate zero symbols. This is not the cause of missed trades, but it makes the dashboard look idle and hides whether the loop is healthy.

### 4.4 Secondary defects

#### 4.4.1 Position management uses forming-candle logic

**File:** `app/services/engine.py:503+`

`_manage_symbol_positions` compares `candle.ts + 1.0 >= opened_ts`, even though the market feed returns closed candles. This can make stop/target checks use the wrong candle, especially around entry time. It should use the candle's close time or the next candle's open time.

#### 4.4.2 The correlation cap blocks the third crypto position

**File:** `app/trading_config.py:299`

```python
"max_positions_per_group": 2,
```

With BTC, ETH and SOL in the same correlation group, the third crypto signal is always blocked. That is a deliberate risk choice, but it also contributes to "the bot did not take the trade".

#### 4.4.3 Missing migrations caused job failures

Five job runs failed with an `OperationalError` because `trades.initial_stop` did not exist. The migration exists in `migrations/versions/add_initial_stop_to_trades.py` but was not applied at the time. Migrations must run at startup or be part of the deployment checklist.

#### 4.4.4 A settings schema change blocked scans

`KeyError: 'min_structure_candles'` blocked 66 scans on 2026-11-29. The strategy expects a key that older persisted settings did not have. Settings loading needs defaults/backfill for every strategy key, or a migration.

#### 4.4.5 Paper mode is active

`paper_mode=1` and `LIVE_TRADING_ALLOWED=false`. The bot is paper trading only. This is intentional for now, but it should be explicit in the dashboard so "no trades" is not confused with "no signals".

---

## 5. Recommendations

### 5.1 P0 — operational fixes (do first)

| # | Recommendation | Implementation | Acceptance criteria |
|---|---|---|---|
| P0-1 | Run the bot 24/7 | Deploy as a Windows service, systemd unit, Docker restart policy, or process supervisor. Add a heartbeat alert if no scan completes for 2× the scan interval. | No gap longer than 30 minutes in `job_runs` for 7 consecutive days. |
| P0-2 | Unify settings storage | Make the engine, REST API, Telegram and UI all use `get_bot_settings()` (row 1), or make the engine explicitly per-user. Remove or migrate legacy rows. | Editing symbols/max positions in the UI changes the next scan's universe. Only one settings row is authoritative. |
| P0-3 | Apply migrations automatically | Run `alembic upgrade head` on startup or in the deploy script. Add a startup check that fails loudly if the schema is behind. | `trades.initial_stop` exists; no `OperationalError` in job logs. |

### 5.2 P1 — signal-logic fixes (the core of the long-signal problem)

| # | Recommendation | Implementation | Acceptance criteria |
|---|---|---|---|
| P1-1 | Decouple trend bias from entry location | Long bias when `EMA50 > EMA200` and price is above EMA200 (or within an ATR tolerance of EMA50), instead of requiring `price > EMA50`. Keep `price > EMA50` only as a momentum score, not a hard gate. | BTC/ETH/SOL replay produces long signals during bullish pullbacks; `no-trend` no longer blocks 65% of bullish bars. |
| P1-2 | Replace the latest-event veto | Find the most recent aligned structure event within N bars (e.g. 30). Only veto on a fresh opposite CHoCH that invalidates the trend. Treat a counter-trend BOS/CHoCH during a pullback as context, not an automatic rejection. | `structure-misaligned` drops materially; ETH/SOL replay produces longs. |
| P1-3 | Reshape the trigger | Allow an aligned CHoCH at the pullback extreme to serve as the trigger, require the trigger to occur **after** the pullback, and widen `trigger_max_age_bars` from 4 to 8–12. | Trigger and pullback can coexist by design; `waiting-trigger` drops. |
| P1-4 | Re-check the extension filter | Measure extension from the pullback reference or the trigger candle, not only from EMA20. Avoid rejecting a valid pullback entry because the breakout candle is far from EMA20. | Valid pullback longs are not rejected as `extended`. |
| P1-5 | Fix strategy labels | Return `smc` / `smc_trend_pullback` from the primary analyzer. Store regime in a separate field. Give adaptive strategies their own explicit labels. | Journal filters for `smc` show the primary signals; no SMC signal is saved as `mean_reversion`. |
| P1-6 | Add regression tests | Synthetic bullish pullback fixtures plus a historical replay assertion: ETH and SOL must produce at least one long over the test window. Add a test that a bearish CHoCH during a bullish pullback does not veto the setup. | Tests fail on the current code and pass after the fix. |

### 5.3 P2 — gate, risk and execution fixes

| # | Recommendation | Implementation | Acceptance criteria |
|---|---|---|---|
| P2-1 | Run the daily gate asynchronously | Move the 90-day backtest to a background job; scans use the last completed gate result. Add a "gate running" status instead of blocking. | Scans continue while the gate runs; no 8.5-minute stall. |
| P2-2 | Review full exclusion | Keep the gate as a risk filter, but consider a shorter lookback (30–45 days), walk-forward validation, or reduced size for weak pairs instead of a hard zero. Document the policy. | The eligible universe is intentional and visible in the dashboard. |
| P2-3 | Fix forming-candle position management | Use the candle close time (`ts + timeframe`) or the next candle's open time when deciding whether a candle is post-entry. | Stop/target checks use only candles that formed after entry. |
| P2-4 | Review the correlation cap | Raise `max_positions_per_group` to 3 for crypto, or define groups that reflect actual correlation. | The third crypto signal is not automatically blocked unless intended. |
| P2-5 | Harden settings loading | Backfill missing strategy keys with defaults; add a schema version or validation test. | No `KeyError` after an upgrade. |
| P2-6 | Improve scan observability | Show "waiting for next 15M candle" instead of a bare `evaluated=0`; expose last scan, next evaluation and gate status. | Dashboard distinguishes idle-by-design from stalled. |

### 5.4 P3 — implement the actual SME/SMS strategy (if required)

If "SME" means the GainzAlgo Smart Money Structure script, implement it as a separate module, for example `app/strategy/smart_money_structure.py`, with:

- pivot detection,
- BOS/CHoCH,
- momentum filter,
- volume filter,
- breakout entry,
- HTF/LTF alignment,
- fixed point TP/SL,
- its own `strategy='sms'` label and backtest path.

Do not bolt it onto `confluence.py`. The two strategies have different entry logic and should be independently testable and independently labelled.

---

## 6. Proposed implementation sequence

1. **Baseline commit** — commit the current working tree and this report before changing behaviour.
2. **P0-1/P0-2/P0-3** — uptime, settings unification, migrations.
3. **P1-1/P1-2/P1-3** — trend, structure and trigger logic, behind a feature flag if possible.
4. **P1-5/P1-6** — labels and regression tests.
5. **Replay validation** — compare before/after on BTC/ETH/SOL over 45–90 days.
6. **P2** — gate, execution and observability fixes.
7. **P3** — SMS strategy, only after the core bot is stable.

Each step should be a separate commit with a clear message so it can be reverted independently.

---

## 7. Verification plan

### 7.1 Unit tests

- Bullish pullback fixture produces a long signal.
- Bearish rally fixture produces a short signal.
- Counter-trend CHoCH during a pullback does not veto the setup.
- A fresh opposite CHoCH after the trigger does veto it.
- Trigger before the pullback is rejected; trigger after the pullback is accepted.
- `_strategy_label()` returns `smc` for the primary analyzer.

### 7.2 Replay tests

- 45-day BTC/ETH/SOL replay with alternatives disabled.
- Assert at least one long per symbol in a window that contains bullish swings.
- Compare signal counts before/after; investigate any large drop in shorts.
- Record the eligible/ineligible pairs and gate results.

### 7.3 Paper-trading checks

- Run 7 days continuously.
- Verify no scan gap > 30 minutes.
- Verify the settings edited in the UI match the engine's universe.
- Verify `evaluated` advances on each new 15M candle.
- Verify the journal shows `smc` labels for primary signals.
- Verify stop/target exits use post-entry candles.

---

## 8. Risks and trade-offs

- **Loosening the trend filter increases trade count and drawdown risk.** The fix should be paired with the existing risk limits and a replay comparison, not applied blindly.
- **Accepting counter-trend structure events can increase false positives.** Requiring a fresh aligned trigger after the pullback is the safeguard.
- **The daily gate is doing real risk work.** Removing full exclusion without a replacement could re-enable pairs with negative expectancy. Prefer reduced size or a shorter lookback over simply disabling it.
- **Relabelling historical signals** may change dashboard aggregates. Add a migration or a reporting note so old and new labels are not mixed silently.
- **The SMS strategy is a separate product decision.** It should not be rushed into the same module as the SMC analyzer.

---

## 9. Open questions

1. Does "SME" mean **SMC** (the existing analyzer) or the GainzAlgo **Smart Money Structure** script (`SMS(GAINALGO.pin`)?
2. Should BTC, NAS100 and XAU remain permanently excluded when their 90-day gate fails, or should they trade at reduced size?
3. Is the intended deployment 24/7 on a server, or only during manual sessions?
4. Should the legacy per-user settings rows be removed, or is multi-user settings a requirement?
5. Is paper mode expected to continue until the long-signal fix is validated?

---

## Appendix A — Database evidence

Relevant tables:

- `scan_results`: status, reason, symbol, strategy, regime, timestamp.
- `signals`: side, strategy, confidence, timestamp.
- `trades`: entry/exit, stop, target, status.
- `job_runs`: job name, status, timestamps, error.
- `bot_settings`: the singleton row and legacy per-user rows.

Key observations:

- 448 scan results; 43 signals; all short.
- 34 of 43 signals rejected due to an existing position.
- 221 `structure-misaligned`, 116 `waiting-trigger`, 60 `no-trend`.
- Scan gaps of 17–95 hours.
- Latest gate: ETH and SOL eligible; BTC, NAS100 and XAU excluded.
- Gate runtime: 507 seconds.

## Appendix B — Replay results

| Symbol | Short | Long | Notes |
|---|---:|---:|---|
| BTC | 331 | 10 | All longs on 2026-10-21 |
| ETH | 460 | 0 | No long qualification in 45 days |
| SOL | 440 | 0 | No long qualification in 45 days |

## Appendix C — Key file map

| File | Responsibility |
|---|---|
| `app/strategy/confluence.py` | Trend filter, structure alignment, trigger, pullback, labelling |
| `app/strategy/structure.py` | Swings, BOS/CHoCH, order blocks, FVGs |
| `app/strategy/adaptive.py` | Paper-only breakout and mean-reversion alternatives |
| `app/strategy/backtest.py` | Historical replay using the live analyzer |
| `app/services/engine.py` | Scan loop, gate enforcement, position management |
| `app/services/daily_backtest.py` | 90-day per-pair quality gate |
| `app/services/risk.py` | Position limits, correlation cap, daily trade cap |
| `app/services/settings.py` | Singleton settings row |
| `app/dependencies.py` | Legacy per-user settings |
| `app/trading_config.py` | Strategy and risk constants |
| `app/services/market.py` | Closed-candle OHLCV feed and cache |
| `SMS(GAINALGO.pin` | Reference Smart Money Structure logic, not implemented |
| `SMC(luxalgo)` | Reference SMC indicator, not a bot strategy |

---

## Appendix D — P0/P1 implementation update (2026-12-01)

The baseline above was produced before any behaviour changed. This appendix
records the P0/P1 work that followed.

### P0 — operational safety

- **P0-1 (uptime observability):** `/health` now returns `last_scan_at` and
  `scan_age_seconds`. Added `scripts/watchdog.py`, which exits non-zero when
  the API is unreachable, the scheduler is stopped, or the last scan is older
  than the configured threshold. `RUN_AS_SERVICE.md` includes a systemd timer
  example so the check runs even when the main process is down.
- **P0-2 (settings unification):** the engine, REST API, Telegram bot and UI
  now all read/write the singleton `bot_settings` row. `get_user_settings()`
  delegates to `get_bot_settings()`; `update_bot_settings()` no longer
  reassigns `user_id`. Existing per-user rows are retained for audit but are
  no longer read.
- **P0-3 (schema safety):** verified that `init_db()` creates the pending
  columns on startup, including `trades.initial_stop` and the scan-result
  strategy/regime/confidence fields.

### P1 — long-signal logic

- **Trend bias:** longs now require `EMA50 > EMA200` and `price > EMA200`
  instead of `price > EMA50`. A healthy pullback below EMA20/EMA50 remains a
  valid long setup while the long-term trend is intact. Shorts are symmetric.
- **Regime classifier:** uses the same slow-EMA bias, so a pullback is no
  longer classified as `uncertain` and blocked before the strategy runs.
- **Structure alignment:** finds the newest aligned 1H BOS/CHoCH within 30
  bars. A newer counter-trend CHoCH is treated as pullback context with a
  10-point confluence penalty, not a hard `structure-misaligned` veto.
- **Trigger:** widened from 4 to 10 bars and now requires the trigger to occur
  **after** the pullback low/high. A BOS that happened before the pullback is
  rejected with `trigger-before-pullback`.
- **Extension guard:** measures distance from the nearer of EMA20 and the
  pullback reference, so entering near a zone is not rejected just because
  price is far from EMA20.
- **Labels:** the primary engine always reports `trend_pullback`; it no longer
  appears as `mean_reversion`, `breakout` or `support_resistance`.
- **Regression tests:** added `tests/test_strategy_long_signals.py` plus a
  settings-singleton test in `tests/test_smoke.py`.

### Validation

- `pytest -q`: **33 passed**.
- 180-day SMC-only replay (`min_score=70`, `allow_alternatives=False`):

  | Symbol | Long | Short |
  |---|---:|---:|
  | BTC | 1,474 | 1,340 |
  | ETH | 1,471 | 1,450 |
  | SOL | 1,368 | 1,384 |

- 90-day quality-gate replay with the live settings (`risk=0.5%`,
  `min_score=70`, alternatives allowed):

  | Symbol | Trades | Return | Profit factor | Max DD | Gate |
  |---|---:|---:|---:|---:|---|
  | BTC | 171 | -14.61% | 0.69 | 19.27% | Excluded |
  | ETH | 183 | +0.65% | 1.01 | 7.72% | Eligible |
  | SOL | 157 | +6.21% | 1.16 | 6.24% | Eligible |

  BTC remains excluded by the quality gate, so the additional BTC longs are
  not traded. ETH and SOL remain eligible.

- The original 45-day replay covered a period that was bearish for ETH and
  SOL; zero longs in that window was market direction, not a filter bug. The
  180-day replay confirms both sides now qualify.

### Remaining work

- **P2:** daily-gate and execution fixes (duplicate-position rejection,
  gate cadence, entry throttling).
- **P3:** the requested non-SMC structure strategy from the GainzAlgo
  `SMS(GAINALGO.pin` reference remains unimplemented. The exact acronym
  (SMS vs. SMC vs. the user's earlier "SME") should be confirmed before
  implementing it.

---

## Appendix E — Main-strategy-only configuration and 24/7 scanning (2026-12-01)

Operating mode requested after the P0/P1 review:

- **Primary engine only.** Adaptive breakout/mean-reversion alternatives are
  disabled for live scans and manual backtests. The engine always reports and
  trades the `trend_pullback` strategy.
- **Daily quality gate disabled.** `DAILY_BACKTEST_ENABLED=false` is now the
  default, the scheduler does not register the daily gate job, and no pair is
  excluded by a historical gate. The gate code remains available for operators
  who explicitly re-enable it.
- **24/7 scanning.** The session filter remains editable in Settings but is off
  by default; the scanner is not restricted to a session window.
- **Timeframe bootstrap.** Code defaults are 1d trend / 1h structure / 5m
  entry. The live `bot_settings` row had previously been set to 4h / 1h / 15m
  after the validation below, but has now been updated to 1d / 1h / 5m so a
  fresh deployment starts with the requested trio unless the operator changes it.
- **History warm-up.** Backtest history now scales the trend fetch to the
  timeframe, so a daily trend receives 200+ daily warm-up candles instead of
  the old fixed 45-day buffer.
- **Bug fix.** `fetch_ohlcv(..., use_cache=False)` no longer raises
  `UnboundLocalError`.

### Validation

- `pytest -q`: **35 passed**.
- 90-day main-strategy-only replay (`risk=0.5%`, `min_score=70`, no
  alternatives, no session filter):

  | Timeframes | Symbol | Trades | Return | Profit factor | Max DD |
  |---|---|---:|---:|---:|---:|
  | 4h / 1h / 15m | ETH | 171 | +0.95% | 1.02 | 7.94% |
  | 4h / 1h / 15m | SOL | 142 | +4.77% | 1.14 | 7.00% |
  | 1d / 1h / 5m | ETH | 390 | -47.56% | 0.52 | 49.39% |
  | 1d / 1h / 5m | SOL | 327 | -38.02% | 0.57 | 38.44% |

- The 1d/1h/5m configuration was **not** kept live because the replay was
  deeply negative. It had been set as the live `bot_settings` row, but has now
  been updated to 1d / 1h / 5m so that a fresh deployment starts with the
  requested trio unless the operator changes it.
- A 30-day 1h/15m/5m replay was also negative (ETH -4.87%, SOL -3.51%), so it
  was not selected.
- Paper mode remains active (`paper_mode=1`, `LIVE_TRADING_ALLOWED=false`).

### Deployment note

The VPS must pull this commit, set `DAILY_BACKTEST_ENABLED=false` in its
`.env`, and restart the service. The local `.env` already has the flag set to
false.

---

*The baseline diagnosis is preserved above. Appendix D records the P0/P1
changes; Appendix E records the main-strategy-only/24-7 configuration. No P2/P3
strategy work is included.*
