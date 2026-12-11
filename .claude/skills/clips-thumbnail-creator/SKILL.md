---
name: clips-thumbnail-creator
description: Creates the thumbnail / cover for finished clips - a creative 16:9 master that also crops cleanly to 4:3, plus the 9:16 cover and 3:4 profile-grid crop that TikTok actually uses. Use after a clip run (or any time) on an output folder, or when the user asks for thumbnails/covers for TikTok clips.
argument-hint: <output folder, e.g. output/2026-11-19/gta-vi> [tag="GTA 6"]
---

# Clips thumbnail creator

Builds the images that make a clip get tapped on the **TikTok profile grid** and in feeds. Free and local (OpenCV + Pillow, `tools/thumbnail.py`). Delegates to the `clips-thumbnail-creator` agent. Read `config/tiktok_playbook.md` (section "Cover and profile grid") first.

## What gets made, per clip folder
| File | Size | Use |
|---|---|---|
| `thumb_16x9.jpg` | 1920x1080 | master / YouTube / landscape previews |
| `thumb_4x3.jpg` | 1440x1080 | **exact center crop** of the 16:9 (the 4:3 profile crop) |
| `cover_9x16.jpg` | 1080x1920 | **the real TikTok cover** for a vertical video |
| `cover_3x4.jpg` | 1080x1440 | exact center crop of the 9:16 (what the profile grid shows) |
| `thumbnail.json` | | chosen frame, layout, text |

Why four: a 16:9 image set as the cover of a 9:16 video keeps only its middle ~31%, so the 16:9 file is not what TikTok shows. Everything important (face, text) is built inside the center 4:3 / 3:4, so no crop ever cuts it.

## Design rules (what makes it work at thumbnail size)
- **One subject** (a clear face or the key action) + **2–4 words** of text, never the whole hook. The text adds curiosity the video then pays off ("WRONG STREAMER", "CAME HOME TO THIS"). Never spoil the payoff, never lie about the clip.
- Big outlined Impact text, last word in the accent colour; the accent is picked to contrast with the frame's colours.
- Face with a visible expression, looking at the camera or reacting. Not mid-blink, not a forehead cut off by the stream's webcam, not looking away.
- No streamer chat, stream overlays, donation alerts or HUD text in the panel (they make it look like a re-upload and are unreadable small).
- Source under 720p: keep the panel smaller and the text bigger; don't pretend it's sharp.
- Check it at **small size** (the profile grid cell is about 120–180 px wide): is the text still readable and the subject still clear?

## Procedure
1. `bin/py tools/thumbnail.py folder --output <folder> --tag "<GAME TAG>"` makes a first pass for every clip (text defaults to the last words of the hook).
2. **Look at every result** (Read the `thumb_4x3.jpg` and `cover_3x4.jpg`). For each clip that fails the rules, re-run one clip:
   `bin/py tools/thumbnail.py make --clip <clip.mp4> --text "TWO TO FOUR WORDS" --tag "GTA 6" [--at <seconds>] [--hero-box x0,y0,x1,y1]`
   - `--at` picks the exact moment (use the peak expression or reaction; find it by extracting frames with `bin/py tools/render.py frames`).
   - `--hero-box` (blur layout only) crops the gameplay area of the picture panel, in fractions of the video band, to keep the action and drop chat/overlays.
   - Write your own `--text` for every clip: curiosity, ≤ 4 words, ALL CAPS, different on every clip.
3. Re-check; at most 3 tries per clip. Keep the best.
4. Add the thumbnail paths to each `metadata.json` under `"thumbnail"` (the tool already writes `thumbnail.json`).
5. Report a table: clip, text, frame time, any weakness (e.g. "480p source, small panel").

## Limits
- TikTok's official posting API cannot take a custom cover image (only a frame timestamp); custom covers are applied in the TikTok app / TikTok Studio. The `clip-publisher` skill does that step.
- Never use another person's face/brand as a fake "official" look; no fake logos or UI.
