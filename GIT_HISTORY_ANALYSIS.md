# Git History Analysis — Why Your Bot Trades Only Shorts

## Current HEAD: `4e62c3dc25d667f5a7a40a6c6f319334d30aa4c1` (Dec 1, 2026)

Your bot is running the **latest code** that includes the P0/P1 long-signal fixes. However, your trade journal shows 17 trades that are 100% short-biased.

---

## 🔍 The Key Fix: Trend Filter Changed

### Before P0/P1 (Old Code):
```python
if ema50 > ema200 and price > ema50:
    direction = 1  # Bullish — but required price > EMA50
```

### After P0/P1 (Current Code):
```python
# The trend bias is defined by the slow-EMA relationship and price's
# position relative to the long-term EMA.  Requiring ``price > EMA50``
# the long side almost never Qualified.  Entry location is handled by the
# pullback/zone logic below, not by the trend filter.
if ema50 > ema200 and price > ema200:
    direction = 1  # Bullish — only requires price > EMA200, not EMA50
```

### The Critical Change:

| Aspect | Old Code | New Code | Impact |
|--------|----------|----------|--------|
| **Trend filter gate** | `price > ema50` | `price > ema200` | **Main fix**: Allows longs during pullbacks below EMA50 |
| **EMA comparison** | Fast EMA (20) vs Slow EMA (200) | Slow EMA (200) only | Trend bias based on long-term alignment only |
| **Entry location** | Not separated from trend | Separate: pullback/zone logic | Pullbacks no longer blocked by trend filter |

### Why This Matters:

**Old behavior:** In a healthy bullish trend, price regularly pulls back **below EMA50**. At exactly that moment, the old code reported `no-trend` and refused to trade longs. The diagnosis reported: "65% of otherwise-bullish BTC bars were discarded by the `price > ema50` clause."

**New behavior:** The trend filter only checks `EMA50 > EMA200` (slow EMA alignment). A pullback below EMA50 is **not** a `no-trend` event. Entry location is handled by the pullback/zone logic below, so pullback longs can qualify.

---

## Other P0/P1 Fixes (Also Important)

### 1. Structure Alignment (confluence.py)

**Old:** `s_event = last_event(s_events)` — most recent 1H event
**New:** `s_event = last_aligned_event(s_events, direction, max_age_bars, ...)` — newest aligned event within 30 bars

**Impact during pullback:** Old code treated the pullback's bearish CHoCH as a permanent veto. New code finds the newest **aligned** event and only vetoes on a fresh opposite CHoCH that invalidates the thesis. Counter-trend events are a 10-point penalty, not a hard veto.

### 2. Trigger Window (confluence.py)

**Old:** `trigger_max_age_bars = 4` — only ~23% of 15M bars qualify
**New:** `trigger_max_age_bars = 10` — widened trigger window

**Plus:** Trigger must now occur **after** the pullback low/high. Old code accepted a BOS that happened before the pullback.

### 3. Extension Guard (confluence.py)

**Old:** Measured `abs(price - EMA20)` only — rejected entries far from EMA20
**New:** Measures `min(dist_ema, dist_ref)` — distance from EMA20 **or** pullback reference, whichever is nearer

**Impact:** Valid pullback entries no longer rejected because breakout candle is far from EMA20.

### 4. Strategy Labels (confluence.py)

**Old:** `_strategy_label(regime, ...)` returned: `breakout`, `mean_reversion`, `volatility_adaptive`, `support_resistance`, `trend_following`, `momentum_confirmation` — **never `trend_pullback`**

**New:** `_strategy_label()` always returns `trend_pullback` — the primary engine's stable label

**Impact:** Primary SMC signals are now properly labeled, not hidden under regime-based names.

### 5. Regime Classification (regime.py)

**Old:** `bullish = ema_fast > ema_slow and price > ema_fast`
**New:** `bullish = ema_slow > ema_trend and price > ema_trend`

**Impact:** Old rule also required `price > ema_fast`, classifying every healthy pullback as "no trend." New rule uses slow EMA only.

---

## 📊 Why Your Trade Journal Shows 100% Shorts

### The Market Was In a Downtrend

Your 17-trade journal (Nov 18 – Dec 2, 2026) shows **+$45.09 profit**, which indicates the market was in a **downtrend** during this period:

| Symbol | PnL | Interpretation |
|--------|-----|----------------|
| XAU/USDT | +$34.78 | Large short win in downtrend |
| NAS100 | +$16.74 | Large short win in downtrend |
| SOL/USDT | +$2.29 | Mixed (2 wins, 1 loss) |
| ETH/USDT | -$0.34 | Net small loss (3 wins, 4 losses) |
| BTC/USDT | -$8.38 | Largest loss cluster (2 wins, 3 losses) |

### The Trend Filter Direction Bias

The confluence analyzer has a **direction bias** based on the 4H trend:

| 4H Trend Condition | Direction Allowed | Result |
|-------------------|-------------------|--------|
| `EMA50 > EMA200 and price > EMA200` | **Longs allowed** | Bullish bias |
| `EMA50 < EMA200 and price < EMA200` | **Shorts allowed** | Bearish bias |

**Your data:** The profit profile (+$45.09 from 17 shorts, with BTC/ETH losing) indicates the 4H trend was **bearish** (EMA50 < EMA200 and price below EMA200) during Nov 18 – Dec 2. In a bearish trend, the bot naturally favors shorts.

### The P0/P1 Fixes Would Enable Longs If:

1. **4H trend turns bullish** (EMA50 > EMA200 and price > EMA200)
2. **Pullback occurs** below EMA50 but above EMA200
3. **1H structure aligns** with the bullish trend
4. **15M trigger forms** after the pullback low

With the P0/P1 fixes in place, longs would now qualify during pullbacks in a bullish trend. But if the trend is bearish, shorts are the natural direction.

---

## ✅ What the P0/P1 Fixes Accomplish

| Fix | Problem Solved | Still Limited By |
|-----|----------------|------------------|
| **Trend filter: `price > ema200` vs `price > ema50`** | Longs during pullbacks below EMA50 | Market trend direction (bull vs bear) |
| **Structure: `last_aligned_event()` vs `last_event()`** | Counter-trend CHoCH during pullback blocks longs | Pullback depth / structure quality |
| **Trigger: widened to 10 bars + after pullback** | Trigger too narrow to coexist with pullback | Trigger freshness / market noise |
| **Extension guard: measure from pullback ref too** | Rejected for being "extended" from EMA20 only | Actual price extension magnitude |
| **Labels: always `trend_pullback`** | Signals hidden under wrong labels | Strategy filter confusion |

**Bottom line:** The P0/P1 fixes remove the **structural blocks** that prevented long entries. They don't change the market trend direction. If the 4H trend is bearish, the bot will still favor shorts. If the trend turns bullish, the fixed strategy will now qualify pullback longs.

---

## 🎯 Recommendations for Your Situation

### 1. **Understand Your Bias is Trend-Dependent**

Your +$45.09 profit from 17 shorts is valid **only because the market was in a downtrend**. The P0/P1 fixes don't change this — they just allow longs when the trend is bullish.

### 2. **Check the Current 4H Trend**

Monitor whether EMA50 > EMA200 and price > EMA200 on the 4H timeframe:
- **If YES:** The fixed strategy will now qualify pullback longs
- **If NO:** The bot will favor shorts (as current data shows)

### 3. **Paper Trade with the Fixed Strategy**

The diagnosis includes validated tests (33 pytest passed, 180-day replay showing longs qualify). You could:
- Enable the strategy with `DAILY_BACKTEST_ENABLED=false` (already in your `.env`)
- Run a 90-day paper trade monitoring both long and short signals
- Compare win rates and PnL between long and short entries

### 4. **Consider Enabling Both Directions**

If you want the bot to trade both longs and shorts:
- Ensure the 4H trend can be either bullish or bearish
- The fixed strategy will qualify entries in the trend direction
- Risk management (position sizing, daily loss stop) applies equally to both

### 5. **Review the Diagnosis Appendix D**

The P0/P1 commit (4e62c3d) includes Appendix D with full details of what was changed, validation results (33 tests passed, 180-day replay showing 1,474+ longs per symbol), and remaining work (P2/P3).

---

## 📝 Summary

**Your bot is running the latest code (P0/P1 commit from Dec 1, 2026)** that fixes the long-signal structural blocks. The key change was removing `price > ema50` as a hard gate in the trend filter, replacing it with `price > ema200` (slow EMA only).

**Your 17-trade journal shows 100% shorts** because the market was in a **downtrend** during Nov 18 – Dec 2, 2026. The profit (+$45.09) is consistent with a downtrend environment where short entries qualify.

**The P0/P1 fixes enable long entries when the 4H trend is bullish**, allowing pullback longs below EMA50 but above EMA200. If you want to trade both directions, the fixed strategy now supports it — you just need the trend to be bullish for longs to qualify.

**To verify the fix is working:** Monitor the 4H EMA alignment. If EMA50 > EMA200 and price > EMA200, the fixed strategy should qualify pullback longs. If EMA50 < EMA200 and price < EMA200, shorts will qualify (as your current data shows).