# Money Machine - Social Media Video Script Pack

This folder contains **documents and scripts only**. You record the screen, voice, and final video manually.

The pack is built around the real system in this repository: the multi-timeframe confluence engine, risk controls, React dashboard, Telegram bot, backtesting, paper/live safeguards, and kill switch.

## Start here

1. Read `00_MASTER_BRIEF.md` - positioning, audience, proof points, signature line, and claims policy.
2. Read `01_VOICEOVER_AND_RECORDING_GUIDE.md` - voice direction, recording settings, screen-recording setup, and subtitle style.
3. Pick a script from `scripts/`.
4. Open the matching clean voiceover from `voiceovers/` for your teleprompter or TTS tool.
5. Use `assets/shot_list.md` while recording the screen.
6. Use `captions/` for the title, description, caption, and hashtags.
7. Use `assets/thumbnail_briefs.md` and `assets/ai_video_prompts.md` for visuals.
8. Use `assets/system_description.md` for video descriptions, your website, or a press kit.
9. Use `assets/platform_specs.md` for export settings and safe zones.
10. Use `assets/hooks_and_ctas.md` for future videos and A/B tests.
11. Check `assets/compliance.md` before publishing.

## Recommended first release

| Order | Asset | Script | Why |
|---|---|---|---|
| 1 | YouTube long-form | `scripts/01_youtube_long.md` | Full system walkthrough and credibility |
| 2 | YouTube Short | `scripts/02_youtube_shorts.md` | Reuses the best moments from the long video |
| 3 | TikTok | `scripts/03_tiktok.md` | Fast hook and mobile-first pacing |
| 4 | Instagram Reels | `scripts/04_instagram_reels.md` | Visual, design-led tour |
| 5 | Facebook Reels | `scripts/05_facebook_reels.md` | More explanatory, safety-focused audience |
| 6 | Telegram demo | `scripts/06_telegram_bot_demo.md` | Shows the control plane in action |
| 7 | Dashboard demo | `scripts/07_dashboard_demo.md` | Shows the product surface |
| 8 | Safety and risk | `scripts/08_safety_and_risk.md` | Builds trust and reduces platform risk |

## File map

```text
social_media/
  README.md
  00_MASTER_BRIEF.md
  01_VOICEOVER_AND_RECORDING_GUIDE.md
  scripts/
    01_youtube_long.md
    02_youtube_shorts.md
    03_tiktok.md
    04_instagram_reels.md
    05_facebook_reels.md
    06_telegram_bot_demo.md
    07_dashboard_demo.md
    08_safety_and_risk.md
  voiceovers/
    01_youtube_long.txt
    02_youtube_shorts.txt
    03_tiktok.txt
    04_instagram_reels.txt
    05_facebook_reels.txt
    06_telegram_bot_demo.txt
    07_dashboard_demo.txt
    08_safety_and_risk.txt
  captions/
    youtube.md
    tiktok.md
    instagram.md
    facebook.md
  assets/
    shot_list.md
    thumbnail_briefs.md
    ai_video_prompts.md
    hashtags.md
    compliance.md
    posting_calendar.md
    system_description.md
    platform_specs.md
    hooks_and_ctas.md
```

## The signature line

Use this line in every video, or a shortened version for very short clips.

**Full version**

> I develop fully automated systems - including a full dashboard and Telegram bots - using AI-assisted development. This is my Money Machine, and it's one of the most useful systems I've built.

**Short version**

> I build fully automated systems with a full dashboard and Telegram bots, using AI. This is my Money Machine - a very useful system.

**Ultra-short version**

> Fully automated systems. Full dashboard. Telegram bot. Built with AI. This is my Money Machine.

The original owner sentence is preserved in `00_MASTER_BRIEF.md` for reference. The versions above are lightly polished for grammar and delivery.

## Important wording

- The trading strategy is **rule-based**. AI is presented as an **AI-assisted development tool**, not as a live market predictor.
- Do not claim guaranteed profit, passive income, or risk-free trading.
- Show **paper mode** unless you are deliberately demonstrating a funded live account with all private data hidden.
- Always include the disclaimer in the video or caption.
- Do not show API keys, account numbers, balances, phone numbers, chat IDs, or personal information.

## Manual production workflow

1. **Prepare the app**: run the backend and frontend, switch to paper mode, and use clean demo data.
2. **Record the screen**: 1920x1080 or 1080x1920, 60 fps, cursor visible, notifications off.
3. **Record the voiceover**: quiet room, microphone 15-20 cm away, 48 kHz, peak around -12 dB.
4. **Edit**: cut to the voiceover, add on-screen text, zoom into the UI, and keep the disclaimer visible.
5. **Add captions**: use the files in `captions/` and burn in subtitles for silent viewing.
6. **Check compliance**: confirm no private data, no profit promises, and the disclaimer is present.
7. **Publish and repurpose**: use `assets/posting_calendar.md` to turn one long video into a week of shorts.

## Notes for each platform

- **YouTube long-form**: 7-9 minutes, 16:9, chapters, full setup walkthrough, disclaimer in the description.
- **YouTube Shorts**: 45-60 seconds, 9:16, one idea, loop-friendly ending.
- **TikTok**: 30-45 seconds, 9:16, fast hook, large captions, native text style.
- **Instagram Reels**: 30-45 seconds, 9:16, design-led, clean text, save-worthy.
- **Facebook Reels**: 45-60 seconds, 9:16, more explanation, safety and control angle.
