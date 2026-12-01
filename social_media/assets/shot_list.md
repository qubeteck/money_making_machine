# Manual Shot List

Use this while recording the screen. Record clean, slow actions; cut the video to the voiceover later.

## 1. Preparation

- [ ] Backend running
- [ ] Frontend running
- [ ] Paper mode active
- [ ] Clean demo data or a clearly labeled test account
- [ ] Browser zoom 100-125%
- [ ] Notifications off
- [ ] Personal tabs closed
- [ ] API keys and balances hidden
- [ ] Screen recorder set to 1920x1080 or 1080x1920, 60 fps
- [ ] Cursor visible and highlighted
- [ ] Microphone tested
- [ ] Script and voiceover ready on a second screen

## 2. Horizontal shots - 1920x1080

| ID | Page / route | Action | Duration | Use in |
|---|---|---|---|---|
| H01 | `/trading/` | Hold on Overview. Move cursor slowly across equity, PnL, win rate, risk panel. | 8-10s | YouTube long, Facebook |
| H02 | `/trading/` | Scroll to open positions and risk guardrails. | 5s | YouTube long, safety |
| H03 | `/trading/command-center` | Hold on live operations. Let the SSE badge show live. | 8s | YouTube long, dashboard demo |
| H04 | `/trading/command-center` | Hover over market scans, positions, signals, jobs. | 6s | YouTube long |
| H05 | `/trading/trades` | Apply a status filter. Hover over P&L and R multiple. | 6s | YouTube long |
| H06 | `/trading/signals` | Open a signal row. Highlight score breakdown and status. | 6s | YouTube long, strategy |
| H07 | `/trading/live` | Show WebSocket status and ticker table. | 5s | YouTube long |
| H08 | `/trading/backtest` | Choose a symbol and period. Run a backtest. Show results. | 10s | YouTube long, validation |
| H09 | `/trading/settings` | Highlight risk, max positions, daily loss, mode, emergency stop. | 8s | Safety, YouTube long |
| H10 | `/trading/diagnostics` | Hold on system health and runtime status. | 5s | YouTube long |
| H11 | Kill switch | Click kill switch, show confirmation dialog, cancel or confirm in paper mode. | 5s | Safety, short |
| H12 | Paper badge | Zoom into the `PAPER` badge. | 3s | Every video |
| H13 | Telegram | Show `/status`, `/positions`, `/signals`, `/kill`. | 15-20s | Telegram demo |
| H14 | Code editor | Show generic Python or React code with no secrets. | 5s | YouTube long |
| H15 | Terminal | Show the app starting, scheduler running, no secrets. | 5s | YouTube long |

## 3. Vertical shots - 1080x1920

Record these separately or crop from the horizontal footage.

| ID | Page / route | Action | Duration | Use in |
|---|---|---|---|---|
| V01 | `/trading/` | Overview, zoomed to the top cards and equity curve. | 6s | Shorts, TikTok, Reels |
| V02 | `/trading/` | Risk guardrails panel, zoomed. | 5s | Safety, TikTok |
| V03 | `/trading/command-center` | Live operations panel. | 5s | Dashboard demo |
| V04 | `/trading/signals` | Score breakdown. | 5s | Strategy short |
| V05 | `/trading/settings` | Risk settings and mode. | 5s | Safety short |
| V06 | Telegram | Command and reply, zoomed. | 8-12s | Telegram demo |
| V07 | Kill switch | Confirmation dialog. | 4s | Safety short |
| V08 | Paper badge | Close-up. | 3s | Every vertical video |

## 4. Telegram recording

- Use a test Telegram account or a dedicated demo chat.
- Blur the phone number, chat ID, and any personal messages.
- Type commands slowly enough to read.
- Wait for the reply before moving on.
- Show the whitelist note if possible.
- Do not show real balances unless you intend to publish them.

Recommended sequence:

1. `/status`
2. `/positions`
3. `/signals`
4. `/price BTC`
5. `/pause`
6. `/resume`
7. `/risk 0.5`
8. `/report`
9. `/mode paper`
10. `/mode live` (show that it starts paused)
11. `/kill` (show confirmation)

## 5. B-roll

- Keyboard typing, shallow depth of field
- Phone on a desk with a notification
- Monitor glow in a dark room
- Cursor moving across the dashboard
- Code scrolling, no secrets
- Server or laptop status lights
- Notebook with a risk checklist

## 6. What to hide

- API keys and secrets
- Exchange account numbers
- Real balances and positions (unless intentional)
- Phone numbers
- Telegram chat IDs
- Email addresses
- Browser tabs with personal information
- Desktop notifications
- File paths containing a real name

## 7. Recording order

1. Paper badge and kill switch (short, easy)
2. Overview
3. Command Center
4. Trades and Signals
5. Live Prices
6. Backtest
7. Settings
8. Diagnostics
9. Telegram
10. B-roll

## 8. File naming

```text
MM_YYYY-MM-DD_H01_overview.mp4
MM_YYYY-MM-DD_V06_telegram_status.mp4
MM_YYYY-MM-DD_A01_voiceover_youtube.wav
```

Keep the original recordings. Export edited versions separately.
