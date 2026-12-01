# Voiceover and Recording Guide

## 1. Voice direction

Use a calm, confident, slightly technical voice. You are explaining a system you built, not selling a dream.

- **Pace:** 140-160 words per minute
- **Energy:** medium, controlled
- **Tone:** curious, precise, honest
- **Pauses:** half a beat after the hook, after the signature line, and before the disclaimer
- **Emphasis:** numbers, risk terms, and the words "dashboard", "Telegram", "risk", and "paper mode"

Avoid:

- Reading like an advertisement
- Speeding up through the risk section
- Sounding apologetic about the system
- Sounding like a financial guru

## 2. Microphone setup

- Quiet room, soft furnishings, door and window closed
- Microphone 15-20 cm from the mouth, slightly off-axis
- Pop filter or foam cover
- 48 kHz, 24-bit WAV
- Peak level around -12 dB, noise floor below -50 dB
- Record 2-3 takes of the hook and the signature line
- Keep a clean room tone for 5 seconds at the start

## 3. TTS settings

If you use a text-to-speech tool:

- **Voice:** warm male or female, mid-range, not overly energetic
- **Stability:** 45-55%
- **Similarity:** 70-80%
- **Style:** 10-20%
- **Speed:** 0.95-1.0x
- **Pauses:** use punctuation, not long silence tags

Generate one file per video from the matching `voiceovers/*.txt` file. Do not add music under the first two seconds of the hook.

## 4. Pronunciation guide

| Term | Say |
|---|---|
| MEXC | "M-E-X-C" |
| USDT | "U-S-D-T" |
| ccxt | "C-C-X-T" |
| FastAPI | "Fast A-P-I" |
| aiogram | "A-I-O-Gram" |
| BOS | "B-O-S" or "break of structure" |
| CHoCH | "change of character" |
| FVG | "fair value gap" |
| 2R | "two R" |
| ATR | "A-T-R" |
| PnL | "P and L" |
| SQLite | "S-Q-Lite" |

### TTS substitutions

Some symbols can confuse a text-to-speech engine. If the output sounds wrong, use these substitutions in your TTS tool:

| Written | Say / substitute |
|---|---|
| `P&L` | "P and L" |
| `2R` | "two R" |
| `0.5%` | "zero point five percent" |
| `/status` | "status command" |
| `/positions` | "positions command" |
| `/kill` | "kill command" |
| `4H` | "four hour" |
| `1H` | "one hour" |
| `15M` | "fifteen minute" |
| `EMA20` | "E-M-A twenty" |
| `ATR` | "A-T-R" |
| `ccxt` | "C-C-X-T" |

## 5. Screen recording setup

- **Resolution:** 1920x1080 for YouTube, 1080x1920 for vertical
- **Frame rate:** 60 fps for smooth cursor movement
- **Browser zoom:** 100-125%, whichever keeps text readable
- **Theme:** dark dashboard
- **Cursor:** visible, with a subtle highlight if your recorder supports it
- **Notifications:** off
- **Tabs:** close personal tabs
- **Data:** paper mode, clean demo data
- **Audio:** record voice on a separate track if possible
- **Format:** MP4, H.264, high bitrate; keep the original for editing

### OBS starting point

- Base canvas: 1920x1080 or 1080x1920
- Output: 60 fps
- Encoder: hardware if available
- Rate control: CQP 18-23
- Audio: 48 kHz
- Mic filter: noise suppression, light compressor, limiter at -1 dB

## 6. Vertical safe zones

For TikTok, Reels, and Shorts:

- Keep important UI and text inside the central 80% of the frame
- Leave the top 10% and bottom 15% clear for platform UI
- Put captions around 60-75% down the frame
- Use large text: at least 48 px at 1080x1920
- Keep one idea per screen
- Avoid tiny dashboard text; zoom into the relevant panel

## 7. Editing style

- Hard cuts on sentence boundaries
- Slow push-in on dashboard panels
- Cursor highlight or circle for clicks
- Zoom to 120-150% when showing a specific number or command
- Use a subtle whoosh or click only when it supports the action
- Keep the paper-mode badge visible when showing trades
- Add the disclaimer as a lower third for 3-5 seconds
- End on the signature line and a clean CTA

## 8. Subtitle style

- 2-4 words per line for vertical video
- High contrast: white text with a dark semi-transparent background
- Avoid covering the dashboard numbers
- Use all caps only for short emphasis words
- Keep the same font family as the brand: Inter or similar

## 9. Music

Use royalty-free music only. A low-volume cinematic pulse or minimal tech bed works well.

- Keep music at -22 to -28 LUFS under the voice
- Duck the music by 6-10 dB when the voice is speaking
- No music under the first two seconds of the hook
- No music under the disclaimer

## 10. Manual recording checklist

### Before recording

- [ ] Backend is running
- [ ] Frontend is running
- [ ] Paper mode is active
- [ ] Demo data is loaded
- [ ] Browser zoom is set
- [ ] Notifications are off
- [ ] Personal tabs are closed
- [ ] API keys and balances are hidden
- [ ] Screen recorder is set to 60 fps
- [ ] Microphone is tested
- [ ] Script and voiceover are open on a second screen or teleprompter

### During recording

- [ ] Read the hook first, then pause
- [ ] Move the cursor deliberately
- [ ] Wait one second after each click
- [ ] Hold each dashboard panel for at least two seconds
- [ ] Show the paper-mode badge
- [ ] Show the risk panel
- [ ] Show the kill-switch confirmation
- [ ] Record the disclaimer separately if easier

### After recording

- [ ] Check audio levels
- [ ] Check for private data
- [ ] Check that the disclaimer is present
- [ ] Check that no profit is promised
- [ ] Export at the correct aspect ratio
- [ ] Add captions
- [ ] Add the platform-specific caption and hashtags
- [ ] Schedule the post

## 11. Manual screenshot list

Capture these at 1920x1080 and, where possible, at 1080x1920:

1. Login screen
2. Overview with equity curve and risk guardrails
3. Command Center with live stream and market scans
4. Trades journal with filters
5. Signals with confluence breakdown
6. Live Prices with WebSocket status
7. Backtest form and results
8. Settings with risk and execution mode
9. Diagnostics with system health
10. Telegram chat with `/status`, `/positions`, `/signals`, `/kill`
11. Kill-switch confirmation
12. Paper-mode badge close-up

## 12. Disclosure

Include this in the caption or video:

> This is not financial advice. Trading involves risk, including the risk of loss. Past performance and backtests do not guarantee future results. The system is shown in paper mode unless stated otherwise.

If you use an AI voice or AI-generated b-roll, disclose it according to the platform's rules.
