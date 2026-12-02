# dd (old) vs Current App — Profitability Comparison

**Date:** 2026-12-02
**Question:** Which codebase is more profitable — the `dd/` folder or the current updated `app/`?
**Answer:** **The `dd/` (old) version is more profitable overall**, but the gap between the two strategies is small. The much bigger profitability problem is the **live configuration** (1d/1h/5m timeframes + trailing stops), not the choice between dd and current code.

---

## 1. What `dd/` actually is

- `dd/` is an **untracked copy** of the app from before the December strategy changes. It has **no database and no recorded trades** of its own.
- File hashes match git history:
  - `confluence.py` is unchanged from commit `cdec0fa` (2026-11-19) through `ae68e09` (2026-11-29) — the old SMC strategy.
  - `backtest.py` predates the adaptive layer.
  - `engine.py` predates trailing-stop management.
- So `dd/` = the strategy that was running during the **only profitable journal period** (the 4 take-profit wins closed 2026-11-21).

## 2. Test setup (identical data for both)

- Data fetched once from MEXC and cached in `data/bt_cache/`:
  - 15m: 90 days (8,639 candles)
  - 1h: 100 days (2,399 candles)
  - 4h: 140 days (839 candles)
  - Window: 2026-09-03 → 2026-12-02
- Symbols: BTC, ETH, SOL, NAS100, XAU
- Settings: $1,000 per symbol, risk 0.5%, leverage 3, min score 70, fee 0.05%, slippage 0.02%, no session filter, no alternative strategies.
- dd backtest is hardcoded to **4h trend / 1h structure / 15m entry**, so the current app was also run at 4h/1h/15m for a fair comparison.
- Current app was tested twice: **trailing ON** (as configured live) and **trailing OFF** (to isolate the trailing-stop effect).

> Note: dd has no recorded trades. Its profitability was measured by replaying its strategy on the same candles as the current code.

## 3. Results

### Return by symbol (90 days, 4h/1h/15m)

| Symbol | dd (old) | Current + trailing (live) | Current, no trailing |
|---|---:|---:|---:|
| BTC | **−5.83%** (PF 0.81) | −13.08% (PF 0.70) | −13.84% (PF 0.67) |
| ETH | −3.31% (PF 0.91) | +1.05% (PF 1.02) | **+7.45%** (PF 1.19) |
| SOL | +4.43% (PF 1.17) | +6.71% (PF 1.18) | **+7.46%** (PF 1.21) |
| NAS100 | **−8.11%** (PF 0.69) | −16.67% (PF 0.55) | −16.44% (PF 0.56) |
| XAU | −19.28% (PF 0.48) | −19.50% (PF 0.57) | **−17.98%** (PF 0.59) |

### Aggregate

| Version | Net PnL (5 × $1,000) | Avg return | Trades | Win rate |
|---|---:|---:|---:|---:|
| **dd (old)** | **−$321.13** | **−6.42%** | 474 | 37.6% |
| Current, no trailing | −$333.61 | −6.67% | 660 | 38.3% |
| Current + trailing (live) | −$414.79 | −8.30% | 792 | 45.7% |

**Verdict: dd > current without trailing > current with trailing (live).**

Key observations:

1. **dd is the most profitable version overall** — less negative and steadier.
2. **The current version trades 40–67% more** (792 vs 474 trades) but with lower profit factor on BTC, NAS100 and XAU.
3. **Trailing stops are a net drag** in aggregate: −6.67% → −8.30%. The effect is drastic on ETH: **+7.45% → +1.05%** vs. trailing off.
4. **No version is truly profitable** over this 90-day window. "More profitable" here means "loses less".
5. **dd wins on BTC, NAS100, XAU; the current version wins on ETH, SOL** — the result depends heavily on symbol.
6. **NAS100 and XAU lose money in every version** (−8% to −20%). The journal's two best trades (NAS100 +$16.74, XAU +$34.78) were favorable shorts during a pullback on symbols that are net-negative over the full window — not a repeatable edge.

## 4. The live setup is worse than either tested version

The live `bot_settings` row is configured as **1d trend / 1h structure / 5m entry** (DB row id=1). The project's own Appendix E replay (90 days, main strategy only, same risk settings) recorded:

| Timeframes | Symbol | Trades | Return | PF | Max DD |
|---|---|---:|---:|---:|---:|
| 4h / 1h / 15m | ETH | 171 | +0.95% | 1.02 | 7.94% |
| 4h / 1h / 15m | SOL | 142 | +4.77% | 1.14 | 7.00% |
| 1d / 1h / 5m | ETH | 390 | **−47.56%** | 0.52 | 49.39% |
| 1d / 1h / 5m | SOL | 327 | **−38.02%** | 0.57 | 38.44% |

So the currently deployed timeframe trio is **the single largest loss amplifier** — far more damaging than the difference between dd and current strategy code.

## 5. What the journal shows (matches the backtests)

| Exit reason | Trades | Total PnL | Avg PnL |
|---|---:|---:|---:|
| take-profit | 4 | **+$74.00** | +$18.50 |
| trailing-stop | 4 | +$2.35 | +$0.59 |
| manual-close | 1 | −$0.75 | −$0.75 |
| kill-switch | 2 | −$4.67 | −$2.34 |
| stop-loss | 4 | −$25.83 | −$6.46 |

Daily breakdown:

| Date | PnL | Context |
|---|---:|---|
| 2026-11-19 | −$8.89 | one ETH stop-loss |
| 2026-11-21 | **+$74.00** | 4 take-profits, all opened under the old strategy |
| 2026-11-28 | −$11.75 | 1 stop-loss + 2 kill-switch during the P0 deployment window |
| 2026-12-01 | −$0.74 | trailing-stop / manual close |
| 2026-12-02 | −$7.53 | 2 small trailing wins (+$2.34), 2 stop-losses (−$9.86) |
| **Total** | **+$45.09** | but **−$28.91 excluding the four old-strategy take-profits** |

Interpretation:

- **Before the updates**, winners ran to the 2R take-profit: average win **+$18.50**.
- **After the adaptive/trailing update**, winners are cut by trailing stops: average win **+$0.59 to +$1.17**, while losers still take full stops averaging **−$6.46**. The win/loss size ratio collapsed.
- The Nov 28 losses were **operational** (kill-switch during deployment/restart), not strategy losses.
- Backtest confirmation: enabling trailing stops cut ETH from **+7.45% to +1.05%** on identical signals.

## 6. Additional bug found: alternatives enabled despite the docs

- Appendix E states: *"Adaptive breakout/mean-reversion alternatives are disabled for live scans."*
- But `app/services/engine.py` (line 319) passes `allow_alternatives=True` with the comment *"Trade the primary trend-pullback engine only."*
- In paper mode this enables UNVALIDATED breakout/mean-reversion entries during live scans. Either set it to `False` or expose it as an explicit setting.

## 7. Recommendations (in order of expected impact)

1. **Revert live timeframes to 4h / 1h / 15m.** The repo's own replay shows a ~40–50 point swing on ETH/SOL vs 1d/1h/5m.
2. **Disable trailing stops** (`trailing_stop_enabled=False`) or raise `trailing_trigger_r` from 1.0 to ≥1.5 and widen `trailing_atr_mult` from 1.5 to ~2.5–3.0.
3. **Drop or paper-only NAS100 and XAU** until a dedicated trend filter proves an edge. They lose 8–20% in all three engines tested.
4. **Fix the `allow_alternatives` mismatch** so live scans only trade the validated trend-pullback engine.
5. **Keep paper mode** until a 30+ day forward test of 4h/1h/15m + trailing off is positive.

## 8. Caveats

- 90-day single-window test, one market regime, no walk-forward optimization; per-symbol independent $1,000 (not compounded).
- Fees/slippage modeled (0.05% + 0.02%) but not funding, liquidation, or exchange-side stop placement.
- The 1d/1h/5m figures are quoted from the project's Appendix E (2026-12-01) and were not re-run against the post-P0/P1 code in this comparison; the 4h/1h/15m figures were re-run on HEAD.
- `dd/` is untracked and has no trade database; its results come from replaying its strategy on identical MEXC candles.

## 9. Reproducible artifacts

- Candle cache: `data/bt_cache/*.json`
- Results: `data/bt_cache/result_dd.json`, `result_app_trailing_on.json`, `result_app_trailing_off.json`
- Scripts: `prefetch_bt.py`, `dd/run_bt_dd.py`, `run_bt_app.py`, `compare_bt.py`
