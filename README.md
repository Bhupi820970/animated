# animated — Automated Faceless Animated YouTube Shorts

Fully automated daily **1080×1920 (9:16)** animated explainer Shorts pipeline powered by:

- **Gemini API** — Picks a brand-new world-knowledge topic every day (physics, space, electronics, psychology, history, nature, tech, math, medicine, etc.) without repeating topics stored in `history/topics.json`.
- **Manim CE** — Renders crisp, glowing vector animations synced to the exact millisecond of narration (no LaTeX required).
- **Edge-TTS** — Generates natural English voiceovers with word-boundary timestamps.
- **Procedural Audio Bed** — Copyright-free cinematic ambient score + subtle transition chimes generated locally with NumPy & FFmpeg.
- **Active-Word ASS Captions** — Bold vertical Shorts captions with highlighted active word in the safe zone.
- **GitHub Actions** — Runs automatically every day at `13:00 UTC` (or manually via `Actions → Daily Animated Short → Run workflow`).
- **YouTube Data API v3** — Automatically uploads the finished Short using your OAuth secrets.

> **Security:** Zero API keys, tokens, or secrets are stored in this repository. All credentials are read strictly from environment variables / GitHub Secrets.

## One-Time Setup (GitHub Secrets)

Go to **Repo Settings → Secrets and variables → Actions → New repository secret** and add:

| Secret Name | Purpose |
|---|---|
| `GEMINI_API_KEY` | Free Gemini API key for daily original scripts & visual plans |
| `YT_CLIENT_ID` | Google Cloud OAuth Desktop client ID (YouTube Data API v3 enabled) |
| `YT_CLIENT_SECRET` | Google Cloud OAuth Desktop client secret |
| `YT_REFRESH_TOKEN` | Generated once locally using `scripts/get_youtube_token.py` |

To generate `YT_REFRESH_TOKEN` once on your computer:
```bash
pip install google-auth-oauthlib
python scripts/get_youtube_token.py /path/to/client_secret.json
```
Copy the printed values into GitHub Secrets and delete the local `client_secret.json` file.

> **Note:** New unaudited Google Cloud API projects force uploaded YouTube videos to **Private** by default. You can flip them to Public in YouTube Studio or submit your project for YouTube API audit.

## Local Render Test

```bash
pip install -r requirements.txt
python -m src.pipeline --story sample_stories/sun_quantum_tunneling.json --quality high
```

Outputs:
- `output/short.mp4` (1080×1920 H.264 + AAC, ready for YouTube Shorts)
- `output/metadata.json` (title, description, tags, duration)

## Visual Modules

Every scene in a story maps to one of 9 animated Manim templates:
`hero_title`, `flow_diagram`, `compare_bars`, `energy_core`, `wave_field`, `orbit_system`, `stat_spotlight`, `timeline_steps`, `takeaway_card`.
