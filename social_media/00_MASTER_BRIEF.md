# Master Brief - Money Machine Social Media

## 1. What this system is

**Money Machine** is a fully automated multi-timeframe trading system with:

- A React dashboard for monitoring and control
- A Telegram bot for remote commands and alerts
- A rule-based confluence engine using 4H, 1H, and 15M analysis
- A risk engine with position sizing, stops, targets, daily loss limits, and cooldowns
- Backtesting with fees and slippage
- Paper trading by default
- A deliberate live-trading arming process
- A kill switch that closes open positions and pauses the engine
- A SQLite journal for trades, signals, scans, jobs, and equity snapshots

It is built as one Python process: FastAPI serves the API and dashboard, APScheduler runs the scan loop, aiogram handles Telegram, and ccxt connects to MEXC for market data and, only when enabled, live orders.

## 2. One-line description

> A fully automated multi-timeframe trading system with a live dashboard, Telegram control, backtesting, and hard risk guardrails.

## 3. What it is not

Say this clearly when needed:

- It is **not a signal group**.
- It is **not financial advice**.
- It is **not a guarantee of profit**.
- It is **not an AI that predicts the market**.
- It is **not a set-and-forget money printer**.

The strategy is rule-based. AI is used as an **AI-assisted development tool** to help design, build, and document the system. That distinction keeps the content honest and reduces platform risk.

## 4. Audience

**Primary audience**

- Traders who are tired of juggling multiple charts and missing setups
- People who want to understand how automation and risk controls fit together
- Small-account operators who care about process and survival

**Secondary audience**

- Python and FastAPI developers
- React dashboard developers
- People building Telegram bots
- Build-in-public followers
- Automation and fintech enthusiasts

## 5. Content pillars

Use these four pillars to keep the channel consistent:

1. **The build** - architecture, Python, FastAPI, React, SQLite, Telegram, ccxt.
2. **The strategy** - 4H trend, 1H structure, 15M trigger, confluence scoring.
3. **The guardrails** - risk per trade, daily loss stop, cooldowns, paper mode, kill switch.
4. **The proof** - dashboard walkthroughs, Telegram demos, backtests, paper-trading updates.

## 6. Core proof points

Use these facts in scripts and captions:

| Feature | Detail |
|---|---|
| Timeframes | 4H trend filter, 1H market structure, 15M execution trigger |
| Trend filter | EMA 20/50/200 alignment and price location |
| Structure | BOS, CHoCH, order blocks, fair value gaps |
| Trigger | Fresh 15M break, pullback into a zone or EMA20, volume confirmation, ATR extension check |
| Score | 0-100 confluence score, default minimum 70 |
| Risk per trade | 0.5% of equity by default |
| Stop | Beyond structure plus a 0.35 ATR buffer |
| Target | 2R by default |
| Position limits | One position per market, max 2 open positions by default |
| Daily loss stop | 2% of equity by default |
| Losing streak | 3 consecutive losses trigger a 6-hour cooldown |
| Leverage | Treated as a notional cap, not a risk multiplier |
| Paper mode | Default mode |
| Live mode | Requires the environment switch plus arming; starts paused |
| Kill switch | Closes every open position and pauses the engine |
| Dashboard | Overview, Command Center, Trades, Signals, Live Prices, Backtest, Settings, Diagnostics |
| Telegram | Status, positions, signals, price, pause, resume, risk, report, mode, kill switch |
| Backtesting | 5-180 days, fees and slippage, conservative stop-first assumption |
| Daily validation | Backtests every configured pair over 90 days before new signals are allowed |

## 7. Signature line

### Full version - use in long videos and Facebook

> I develop fully automated systems - including a full dashboard and Telegram bots - using AI-assisted development. This is my Money Machine, and it's one of the most useful systems I've built.

### Short version - use in Shorts, TikTok, and Reels

> I build fully automated systems with a full dashboard and Telegram bots, using AI. This is my Money Machine - a very useful system.

### Ultra-short version - use in 15-30 second clips

> Fully automated systems. Full dashboard. Telegram bot. Built with AI. This is my Money Machine.

### Owner's original line - reference only

> I am developed fully automated systems including full dashboard and telegram bots using AI my money machine or very usefull systems.

The polished versions keep the same meaning and are easier to speak. Use the original only if you want a deliberately casual, personal style.

## 8. Tone

- Confident, not cocky
- Technical, but explained in plain language
- Honest about risk and limitations
- Calm and controlled, not hype-driven
- Builder energy: "Here is what I built and how it works"

Avoid:

- "This will make you rich"
- "Guaranteed passive income"
- "The AI predicts the next move"
- "Risk-free"
- "Set it and forget it"
- Fake profit screenshots
- Hidden losses

## 9. Visual identity

- **Background:** near-black navy, `#05070d`
- **Primary accent:** emerald, `#34d399`
- **Secondary accent:** cyan, `#22d3ee`
- **Warning accent:** amber or red for risk and kill switch
- **Text:** white and cool gray
- **Fonts:** Inter for UI, JetBrains Mono for numbers and commands
- **Style:** clean dashboard, subtle grid, glass panels, sharp data labels
- **Motion:** slow push-ins, cursor highlights, zoom-to-detail, hard cuts on beats

## 10. Recurring visual motifs

- The dashboard overview with the equity curve
- The risk guardrails panel
- The Telegram phone with a command on screen
- The confluence score breakdown
- The kill-switch confirmation
- The paper-mode badge
- The daily validation gate

## 11. CTA bank

Use one CTA per video. Do not stack five.

- "Follow for the full build series."
- "Comment SYSTEM if you want the architecture breakdown."
- "Save this before you build your own bot."
- "Watch the full walkthrough on YouTube."
- "Part 2 shows the Telegram control plane."
- "Link in bio for the full system breakdown."
- "Subscribe for the paper-trading update."

## 12. Claims policy

**Allowed**

- "Fully automated system"
- "Rule-based strategy"
- "AI-assisted development"
- "Paper mode by default"
- "Risk controls and kill switch"
- "Backtesting with fees and slippage"
- "Dashboard and Telegram control"

**Not allowed**

- "Guaranteed profit"
- "Risk-free"
- "Passive income"
- "AI predicts the market"
- "Never loses"
- "100% win rate"
- "Set it and forget it"
- "Make money while you sleep" without a risk disclaimer

## 13. Required disclaimer

Use this in the video or caption:

> This is not financial advice. Trading involves risk, including the risk of loss. Past performance and backtests do not guarantee future results. The system is shown in paper mode unless stated otherwise. Always do your own research and never risk money you cannot afford to lose.

## 14. Privacy checklist

Before publishing, hide or remove:

- API keys and secrets
- Exchange account numbers
- Real balances and positions if you do not want them public
- Phone numbers
- Telegram chat IDs
- Email addresses
- Browser tabs with personal information
- Desktop notifications
- Any file path containing a real name

## 15. Brand sentence for the bio

> I build fully automated systems with full dashboards and Telegram bots, using AI. This is my Money Machine.
