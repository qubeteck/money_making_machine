# Platform Export Specs

## YouTube long-form

| Setting | Value |
|---|---|
| Aspect ratio | 16:9 |
| Resolution | 1920x1080 |
| Frame rate | 30 or 60 fps |
| Length | 7-9 minutes |
| Format | MP4, H.264 |
| Audio | AAC, 48 kHz, stereo |
| Thumbnail | 1280x720 |
| Captions | SRT or burned-in |
| Safe zone | Keep text away from the bottom 10% |

## YouTube Shorts

| Setting | Value |
|---|---|
| Aspect ratio | 9:16 |
| Resolution | 1080x1920 |
| Frame rate | 30 or 60 fps |
| Length | 45-60 seconds |
| Format | MP4, H.264 |
| Audio | AAC, 48 kHz |
| Safe zone | Top 10% and bottom 15% clear |
| Captions | Burned-in, large |

## TikTok

| Setting | Value |
|---|---|
| Aspect ratio | 9:16 |
| Resolution | 1080x1920 |
| Frame rate | 30 or 60 fps |
| Length | 30-45 seconds |
| Format | MP4, H.264 |
| Audio | AAC, 48 kHz |
| Safe zone | Top 10%, bottom 20%, right 10% clear |
| Captions | Native-style, high contrast |

## Instagram Reels

| Setting | Value |
|---|---|
| Aspect ratio | 9:16 |
| Resolution | 1080x1920 |
| Frame rate | 30 or 60 fps |
| Length | 30-45 seconds |
| Format | MP4, H.264 |
| Audio | AAC, 48 kHz |
| Safe zone | Top 14%, bottom 20% clear |
| Cover | 1080x1920, readable at small size |
| Captions | Burned-in or auto-captions |

## Facebook Reels

| Setting | Value |
|---|---|
| Aspect ratio | 9:16 |
| Resolution | 1080x1920 |
| Frame rate | 30 or 60 fps |
| Length | 45-60 seconds |
| Format | MP4, H.264 |
| Audio | AAC, 48 kHz |
| Safe zone | Top 14%, bottom 20% clear |
| Captions | Burned-in, large |

## Export settings

- **Video codec:** H.264
- **Audio codec:** AAC
- **Audio sample rate:** 48 kHz
- **Audio bitrate:** 192-320 kbps
- **Video bitrate:** 10-20 Mbps for 1080p
- **Color:** Rec. 709
- **Frame rate:** match the source; do not mix 30 and 60 fps in one timeline

## Caption file format

- SRT for YouTube
- Burned-in captions for TikTok, Reels, and Shorts
- Keep 2-4 words per line on vertical video
- Avoid covering the dashboard numbers
- Use a dark background behind white text

## File naming

```text
MM_YYYY-MM-DD_platform_asset_version.mp4
MM_YYYY-MM-DD_platform_asset_thumbnail.png
MM_YYYY-MM-DD_platform_asset_captions.srt
```

Example:

```text
MM_2026-11-29_youtube_long_v1.mp4
MM_2026-11-29_tiktok_telegram_v1.mp4
MM_2026-11-29_instagram_dashboard_v1.mp4
```

## Quality checklist

- [ ] Correct aspect ratio
- [ ] Correct length
- [ ] Audio peaks below -1 dB
- [ ] Voice is clear over the music
- [ ] Captions are readable
- [ ] Paper-mode badge is visible
- [ ] Disclaimer is present
- [ ] No private data
- [ ] No profit guarantees
- [ ] Thumbnail and title match
