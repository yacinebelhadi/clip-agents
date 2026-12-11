---
name: tiktok-creator-insight
description: Separate, user-invoked skill that makes clips for TikTok topic gaps you give it. It finds regular (non-live) YouTube videos from the SAVED streamers about each topic, picks the best matching moments, edits them with animated text (hook, key-phrase overlays, word captions) and writes the clips. Several topics at once, N clips per video. Independent of /clip-run; no login, no posting.
argument-hint: "<topic 1>" ["<topic 2>" ...] [clips_per_video=3] [videos=2] [game="GTA V"] [anywhere=on] [mode=subscription|gpu|gpu+cpu]
---

# TikTok creator insight: clips for topic gaps

Arguments: `$ARGUMENTS`. Every quoted text is a **topic** (typically a gap from `/search-creator-insight`). Options:
- `clips_per_video=N` (default 3): clips to cut from each source video.
- `videos=M` (default 2): source videos per topic. Clips per topic = `videos x clips_per_video` at most.
- `game="..."`: prefer the saved streamers of that game (see `config/games.json`); default = all saved streamers.
- `anywhere=on`: if the saved streamers have nothing on a topic, also search all of YouTube (regular videos, not live). Off by default.
- `mode=`: same meaning as in `/clip-run`.

Run autonomously: **never ask questions**. This skill is separate from `/clip-run`: its own run folder `runs/insight_<YYYY-MM-DD>_<HHMM>/`, its own output `output/insight/<DATE>/<topic-slug>/`, and nothing in `/clip-run` is changed. It shares only the clip history (so a moment is never clipped twice, by either skill), `config/tiktok_playbook.md` and the tools. Do not run it at the same time as `/clip-run` (both write `data/mode.json`).

**Hard rules:** 100% free. **No login, no posting, no uploads, no live recording**: only regular YouTube videos from the saved streamers (the "saved streamers" are `data/streamers/index.json` plus the watchlists in `config/games.json`). Credit the streamer in every caption.

## Procedure
1. **Setup.** `RUN_ID=insight_<date>_<HHMM>`, `RUN_DIR=runs/<RUN_ID>` with `sources candidates sections frames specs renders`. Resolve the mode like `/clip-run` step 0 (`bin/py tools/runmode.py resolve --clips <total clips> [--mode ...]`), print the banner, prefix every log line with `[mode: <mode>]`, and pass `MODE` to every subagent. Run `bin/py tools/doctor.py --quick`. Read `data/logs/lessons.md` and `config/tiktok_playbook.md`.
2. **Find the videos, per topic:** `bin/py tools/insight.py find --topic "<topic>" [--game "<game>"] --max-videos <videos x 2> [--anywhere]`. It lists non-live videos from saved streamers whose titles match the topic, best first. Keep the top `videos` per topic after checking `bin/py tools/history.py list` so you do not re-use sources that were fully clipped; skip videos shorter than 4 minutes. If a topic has no video, say so in the report and go on. Write `RUN_DIR/01_sources.json` as `{"topics": {"<topic>": [{"url","title","channel","platform":"youtube","duration","scan_from":0,"scan_to":<min(duration, max_vod_hours*3600)>}]}}`.
3. **Find the moments** with `moment-hunter`. Pass `RUN_DIR`, `MODE`, the topic list, `CLIPS_PER_VIDEO`, `INSIGHT=true`, and these overrides of its usual rules:
   - Sources are regular YouTube videos (no live recording): `fetch.py audio` / `section` on the URL, scan windows only.
   - The scoring axis "Trend fit" becomes **Topic fit**: the moment must clearly show the topic (check transcript and frames). Drop moments that only match by chance.
   - Keep up to `clips_per_video` moments **per video**, at least 120 s apart, with different payoffs. If a video yields fewer good moments, take the extras from the other videos of the same topic, then (if `fill_from_same_source`) deeper from the same video.
   - Quality floor unchanged: `min_moment_score`, safety (no slurs, hate, sexual, graphic), standalone test, history check. Never pad.
   - Write `RUN_DIR/03_moments.json` with a `topic` field on every moment.
4. **Write.** `script-writer` with the moments and the topic: a hook that names the topic angle (6 words or less), TikTok title/caption in the playbook style (3-5 hashtags with the topic tag first, no #fyp/#shorts, no URLs, streamer credited as text). Writes `RUN_DIR/04_scripts.json`.
5. **Edit with animated text.** `clip-editor` (one editor; two in `gpu+cpu`). Besides the normal editor job (layout, captions, punches) it **must use the text animation features of `tools/render.py`** on every clip:
   - `hook_anim`: `slide` or `bounce` for the hook (vary it between clips).
   - `overlays`: 1-3 animated key phrases per clip placed on the beats (a topic label at the start, the punchline or a number at the payoff). `anim` = `slam` for the punchline, `rise` for labels, `pop` for small tags, `fade` for subtle notes. Keep them 1.5-2.5 s long, never over the facecam or the action, and never more than one on screen at a time.
   - Word-by-word captions stay on (language of the video, profanity masked; mute strong audio profanity with a low bleep tone, not silence).
   - Clips 15-45 s ideal, never over 60 s (playbook). Output `RUN_DIR/05_renders.json`.
6. **QA and package.** `qa-publisher` with `OUTPUT_DIR=output/insight/<DATE>/<topic-slug>` for each topic (one folder per topic, one subfolder per clip), `RUN_ID`, and the instruction **not to run history cleanup**. Same checks as `/clip-run`, plus: the clip must really match its topic. A `REPORT.md` per topic folder and one `output/insight/<DATE>/REPORT.md` for the whole run (topics, videos used, clips per video, rejected clips with reasons).
7. **Thumbnails.** `clips-thumbnail-creator` on each topic folder (tag = the topic hashtag).
8. **Top-up and finish.** If the packaged count for a topic is below `videos x clips_per_video`, run one top-up pass (more moments from the same videos, then the next-best videos). Then, if `delete_run_folder_after_run` is true, `bin/py tools/history.py purge --run RUN_DIR` (otherwise `cleanup`). Print the mode banner, per topic the number of clips, the folder, the video titles used, the top clip hooks, and what failed. Append lessons to `data/logs/lessons.md`.

## Output
```
output/insight/2026-11-22/
├─ REPORT.md
└─ bank-heist-negotiation/
   ├─ REPORT.md
   └─ 01_<streamer>_<moment>/    clip.mp4, cover.jpg, post.txt, metadata.json, thumb_* and cover_* images
```

## Notes
- To get topics first, run `/search-creator-insight "<game>" limit=10`.
- To post, use `/clip-publisher output/insight/<DATE>/<topic-slug>` (it only prepares the text; you post by hand).
