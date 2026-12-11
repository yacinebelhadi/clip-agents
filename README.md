# Clipping: complete guide

Everything about the autonomous gaming-clips system in one file: setup, run modes, every option, configuration, tools, outputs, history ledgers and troubleshooting. (`README.md` is the short version.)

**Rules of the project** (from `CLAUDE.md`)
- 100% free: no paid APIs or providers.
- **Never post, upload or log in anywhere.** The output is the local `output/` folder; you post by hand.
- Only official APIs, yt-dlp, streamlink and public pages.
- Python is always run through `bin/py` (or `bin\py.bat`), which finds the right virtual environment. Tools print JSON on stdout.

---

## 1. What it does
`/clip-run <game>` is a fully autonomous pipeline:

| Step | Agent | Result |
|---|---|---|
| 1 | `streamer-scout` | `01_sources.json`: streamers/streams to clip (live + VODs) |
| 1 | `trend-analyst` | `02_trends.md`: what is trending (hooks, titles, tags, patches) |
| 2 | `moment-hunter` | `03_moments.json`: best moments with exact in/out points |
| 3 | `script-writer` | `04_scripts.json`: hook text, titles, descriptions, hashtags |
| 4 | `clip-editor` | `05_renders.json` and 9:16 renders (facecam layout, captions, zoom punches) |
| 5 | `qa-publisher` | `output/<date>/<game>/` with clips, `post.txt`, `REPORT.md` |
| 5b | `clips-thumbnail-creator` | thumbnails and covers in every clip folder |
| 6 | orchestrator | history record, source cleanup, lessons learned |

Orchestrator: `.claude/skills/clip-run/SKILL.md`. During a run it never asks questions.

## 2. Requirements
- Windows 10/11 (PowerShell and Git Bash).
- An NVIDIA GPU is optional but used when present (NVENC encoding, Whisper on CUDA). Without one everything falls back to CPU.
- A Claude account (Claude Code CLI) for the agents.
- Optional: Ollama (local AI pre-screen for the `gpu` modes).
- Disk: live recording needs about 1-2 GB per hour at 1080p; a run's renders are a few hundred MB.

## 3. Setup on a new PC
1. Copy or `git clone` the folder.
2. Double-click `SETUP.bat` (10-30 min). It installs, skipping what exists: Git, FFmpeg, Node.js, Python 3.11 (winget), a Python venv with `requirements.txt`, the Claude Code CLI, the 5 engines in `vendor/`, OpenMontage in `vendor/OpenMontage` (skipped if this folder already sits inside OpenMontage), and the Whisper model (about 145 MB, resumable). It ends with a health check: **READY TO RUN**.
3. Run `claude` once in a terminal and log in.
4. GPU Whisper gets its CUDA runtime from the pip wheels `nvidia-cublas-cu12` and `nvidia-cudnn-cu12`; the tools add them to the DLL path automatically.
5. Optional local AI: install Ollama, then `ollama pull qwen3:8b` (`gemma3:12b` and `gemma4:12b` also work).

Health check any time: `DOCTOR.bat` or `bin/py tools/doctor.py` (`--quick` for the short check, `--get-model small` to download a bigger Whisper model).

## 4. Running
```
RUN_CLIPS.bat                                  asks which game
RUN_CLIPS.bat "VALORANT"
RUN_CLIPS.bat "Fortnite" clips=8 live=off
RUN_CLIPS.bat "GTA VI" clips=4 mode=gpu+cpu
```
Inside Claude Code (opened in this folder): `/clip-run GTA VI clips=3 live=on mode=subscription`

| Argument | Meaning |
|---|---|
| `clips=N` | number of finished clips (default `clips_per_run`) |
| `live=off` / `live=on` | disable/enable recording of live streams |
| `mode=subscription\|gpu\|gpu+cpu\|auto` | compute mode for this run |

A run takes 30-180 minutes (`max_wall_time_minutes`). The log goes to `data/logs/run_<date>.log`; working files are in `runs/<RUN_ID>/` (`run_log.md` and the numbered JSON files).

## 5. Run modes
The mode decides who does the thinking and how hard your PC works. It is shown in the launch banner, in every log line (`[mode: ...]`), in `REPORT.md` and in the Claude Code status line.

| Mode | Thinking | Local AI (Ollama) | CPU | Renders | `auto` picks it for |
|---|---|---|---|---|---|
| `subscription` | Claude does everything | off | light: 2 threads, low priority | 1 at a time | up to 6 clips |
| `gpu` | Claude makes final picks; local AI pre-screens candidates | on (GPU) | light | 1 at a time | 7-12 clips |
| `gpu+cpu` | same as `gpu` | on | all threads | 2 editors in parallel | 13+ clips |
| `auto` | chooses one of the above by clip count | | | | |

All modes encode on the GPU (`h264_nvenc`, verified with a real test encode, `libx264` fallback) and run Whisper on CUDA (float16, CPU int8 fallback). Use `subscription` or `gpu` to keep the CPU free for your own work.

```
bin\py.bat tools\runmode.py show --clips 8                  preview the mode a run would use
bin\py.bat tools\runmode.py resolve --clips 8 --mode gpu    resolve and save it
```
The resolved mode is saved to `data/mode.json` (git-ignored); every tool reads it.

## 6. Configuration: `config/settings.json`
| Key | Current | Meaning |
|---|---|---|
| `clips_per_run` | 6 | finished clips per run |
| `mode` | auto | `auto`, `subscription`, `gpu`, `gpu+cpu` |
| `auto_mode.gpu_from_clips` | 7 | clip count where `auto` switches to `gpu` |
| `auto_mode.gpu_cpu_from_clips` | 13 | clip count where `auto` switches to `gpu+cpu` |
| `use_gpu` | true | `false` forces CPU encoding and CPU Whisper |
| `local_ai_model` | qwen3:8b | Ollama model for the pre-screen; change to `gemma3:12b` or `gemma4:12b` here |
| `max_streamers_per_run` | 4 | streamers clipped per run |
| `vods_per_streamer` | 1 | VODs per streamer |
| `max_vod_hours` | 3 | hours of a VOD to scan |
| `fill_from_same_source` | true | if too few good moments come from different sources, cut more DIFFERENT moments from the same live or VOD to reach `clips_per_run` |
| `max_clips_per_source` | 6 | cap per source during that fill (normally 4 per streamer) |
| `min_gap_between_same_source_clips_s` | 120 | minimum distance between two clips of the same source |
| `use_live_recording` | true | record live streams with streamlink |
| `live_record_minutes` | 45 | minutes recorded per live stream |
| `max_parallel_live_recordings` | 3 | simultaneous live recordings |
| `candidates_per_source` | 12 | candidate moments kept per source |
| `min_moment_score` | 4 | minimum score (0-10) for a moment |
| `clip_seconds` | 30 / 45 / 100 | min / ideal / max clip length. The TikTok playbook recommends 15-45 s for small accounts, so consider lowering these |
| `whisper_model` | base | `small` = better captions, slower |
| `caption_language` | auto | caption language |
| `default_layout` | split | `split`, `blur`, `crop`, `facetrack`, `letterbox` |
| `source_platforms` | twitch, youtube, kick | where to look for streamers |
| `target_platforms` | tiktok, youtube_shorts, instagram_reels | which `post.txt` blocks are written |
| `credit_streamer` | true | credit the streamer in every post text |
| `skip_already_processed` | true | skip VOD ranges already scanned |
| `cleanup_sources_after_run` | true | delete a run's big source files when done |
| `caption_style` | editorial | subtitle design: `editorial`, `poster`, `kinetic` or `classic` (fonts in `assets/fonts/`) |
| `delete_run_folder_after_run` | true | delete the whole `runs/<id>` folder once the clips are in `output/` |
| `max_wall_time_minutes` | 180 | run time budget |
| `free_only` | true | never use paid services |
| `publish.max_per_day` | 2 | daily cap used by `clip-publisher` |

### Games and watchlists: `config/games.json`
Each game has `aliases`, a `twitch` category, a `kick_category`, a `youtube_query` and a `watchlist` of channels. Add a game by copying an entry. Add favourite channels by hand:
```
bin\py.bat tools\scout.py watch --game "VALORANT" --add twitch:tenz kick:somechannel
```

### Optional API keys (`.env`, never commit)
Without keys the scout uses web research and the watchlist. With keys it also gets live viewer counts and top clips.
```
TWITCH_CLIENT_ID=...    TWITCH_CLIENT_SECRET=...     https://dev.twitch.tv/console/apps
KICK_CLIENT_ID=...      KICK_CLIENT_SECRET=...       https://kick.com/settings/developer
```

### Other config
- `.claude/settings.json`: permissions so runs need no clicks. `config/permissions.suggested.json` is a template.
- `config/tiktok_playbook.md`: TikTok rules and the 0-views checklist (section 10).

## 7. Output
```
output/2026-11-20/gta-vi/
├─ REPORT.md                  clips, scores, suggested posting order, mode used
└─ 01_<streamer>_<moment>/
   ├─ clip.mp4                1080x1920, captions, hook, zoom punches, -14 LUFS
   ├─ post.txt                titles, descriptions, hashtags per platform
   ├─ metadata.json           source link, timestamps, streamer credit
   ├─ thumb_16x9.jpg          1920x1080 master
   ├─ thumb_4x3.jpg           exact centre crop of the master (1440x1080)
   ├─ cover_9x16.jpg          1080x1920, the real TikTok cover
   ├─ cover_3x4.jpg           centre crop for the profile grid (1080x1440)
   └─ publish.json            (after clip-publisher) caption, tags, location
```
Finished clips are never deleted by the cleanup.

## 8b. 🔎 Topic-gap clips (separate skills, they do not touch /clip-run)
```
/search-creator-insight "GTA RP" limit=10                          suggests topic gaps and trends (public sources, no login); you choose how many
/tiktok-creator-insight "bank heist negotiation" "police chase" clips_per_video=3 videos=2
```
`tiktok-creator-insight` finds regular (non-live) YouTube videos from your **saved streamers** about each topic, picks the matching moments, edits them with animated text (hook animation, key-phrase overlays, word captions) and writes `output/insight/<date>/<topic>/`. Both skills never post, upload or log in.

## 8. Never the same clip twice
- `data/clip_history.json`: every packaged clip (source URL, exact timestamps, streamer, hook, output path). The moment-hunter checks it before keeping a moment.
- `data/processed.json`: which hours of each VOD were already scanned; a partly scanned stream stays available for its remaining hours.
- `data/published.json`: clips you said you posted (see clip-publisher).
```
bin\py.bat tools\history.py list [--channel NAME] [--url URL]
bin\py.bat tools\history.py add --output output\<date>\<game> --run <RUN_ID>
bin\py.bat tools\history.py cleanup --run runs\<RUN_ID>
```
`cleanup` empties `sources/`, `sections/` and `qa/` of a run to free disk space.

## 9. Separate skills
**`/clips-thumbnail-creator <output folder>`**: one design in four sizes (see Output). The 16:9 master keeps everything important inside its centre 4:3 so it survives the profile crop. A 16:9 image used as a 9:16 cover would keep only its middle 31%, so the 9:16 cover is the one to use. The agent looks at every result and fixes weak ones (own 2-4 word text, another frame with `--at`).
```
bin\py.bat tools\thumbnail.py make   --clip <dir> [--text "..." --tag "#GTA6" --at 12.5 --layout split|blur --hero-box x,y,w,h --out dir]
bin\py.bat tools\thumbnail.py folder --folder output\<date>\<game>
```
**`/clip-publisher <output folder> [--limit N]`**: PREPARES posts, never posts. It writes `publish.json`, builds a TikTok-native caption (no URLs, 3-5 hashtags, no #fyp/#shorts), has the AI add up to 2 tags and an honest location suggestion, and prints a posting sheet with the manual steps for the TikTok app. Daily cap: `publish.max_per_day`.
```
bin\py.bat tools\publish_prep.py plan   --folder output\<date>\<game> [--limit 2] [--refresh]
bin\py.bat tools\publish_prep.py done   --clip <clip dir> --url <video url>      after YOU posted it
bin\py.bat tools\publish_prep.py status --folder output\<date>\<game>
```

## 10. TikTok notes (`config/tiktok_playbook.md`)
- Exactly 0 views after 48 h usually means the video was not distributed (visibility, policy flag, account state), not that it was weak. Check in TikTok Studio: visibility = Everyone, Account check, inbox system notifications, account age and warm-up.
- Captions: one hook in your own words, 3-5 hashtags, no URLs, credit as text. Clips of 15-45 s, payoff in the first 1-2 s, 1-2 posts a day.
- Reposted or lightly edited footage of other creators can be ineligible for the For You feed and for Creator Rewards. Add your own value (cuts, context, commentary).
- Creator Rewards depends on the account's region and eligibility; check TikTok's in-app eligibility page rather than third-party articles.

## 11. The tools (`tools/`)
| Tool | Purpose |
|---|---|
| `common.py` | shared helpers (paths, settings, JSON, mode) |
| `doctor.py` | health check and model download |
| `scout.py` | streamer discovery, live check, watchlist |
| `trends.py` | collect trending data for a game |
| `fetch.py` | download audio/sections (`--start`, `--duration`, `--scanned`); full-audio download then local cut; `seen` lists unscanned ranges |
| `moments.py` | loudness + Whisper scan and candidate moments (local AI in `gpu` modes) |
| `local_llm.py` | Ollama client for the pre-screen |
| `engines.py` | facecam detection, face tracking |
| `render.py` | renders a clip from a spec (layouts, captions, zoom, audio) |
| `runmode.py` | resolve/show the run mode |
| `history.py` | clip history and cleanup |
| `thumbnail.py` | thumbnails and covers |
| `publish_prep.py` | post preparation and ledger |
| `insight.py` | topic-gap measuring (`gaps`) and saved-streamer video search (`find`) for the insight skills |

Each tool has `--help`.

## 12. Folder structure
```
clipping/
├─ SETUP.bat / setup.ps1   one-time setup
├─ RUN_CLIPS.bat           one-click run
├─ DOCTOR.bat              health check
├─ CLAUDE.md               rules for Claude here
├─ README.md / README_FULL.md
├─ requirements.txt
├─ bin/py, bin/py.bat      python launcher
├─ config/                 settings.json, games.json, tiktok_playbook.md, permissions.suggested.json
├─ tools/                  python tools (section 11)
├─ .claude/agents/         streamer-scout, trend-analyst, moment-hunter, script-writer, clip-editor, qa-publisher, clips-thumbnail-creator
├─ .claude/skills/         clip-run, clip-publisher, clips-thumbnail-creator + 5 engine skills
├─ data/                   streamers, trends, ledgers, logs/lessons.md, mode.json
├─ runs/                   per-run working files (git-ignored)
├─ output/                 finished clips (git-ignored)
├─ models/, vendor/        downloaded by SETUP (git-ignored)
└─ workspace/              your own projects (git-ignored)
```
`data/logs/lessons.md` collects what each run learned; every run reads it first.

## 13. Engines (`vendor/` and `.claude/skills/`)
AI-Youtube-Shorts-Generator (face-following crop and facecam detection; runs), ViralCutter (viral-moment rules), Reelsaw (layout rules), OpenShorts (webcam-inset rules, optional Docker), AutoClip (cover and title ideas, optional, needs Ollama), OpenMontage (clip-factory skills).

## 14. Troubleshooting
| Problem | Fix |
|---|---|
| `READY TO RUN` not shown | run `DOCTOR.bat`; it prints the fix per problem |
| `cublas64_12.dll` not found | `pip install nvidia-cublas-cu12 nvidia-cudnn-cu12` in the venv; tools fall back to CPU automatically |
| NVENC not available | falls back to `libx264`; update the NVIDIA driver |
| Local AI skipped | start Ollama and `ollama pull <local_ai_model>` |
| VOD download gives HTTP 401 or broken fragments | the stream ended less than ~24 h ago: wait, or record it live |
| Live recording is low quality | 720p30 is more reliable than 1080p60 |
| Captions mis-hear words | set `whisper_model` to `small` |
| Webcam overlay hides the action | check frames before choosing a moment; use `blur` or `split` layout |
| Thumbnail face crop cut off | re-run `thumbnail.py make` with `--at <seconds>` |
| 0 views on TikTok | section 10 and `config/tiktok_playbook.md` |
| Disk full | `history.py cleanup --run runs\<RUN_ID>`; delete old `runs/*/renders` |

## 15. Respect creators
Credit the streamer (added to every post text). Some streamers do not allow re-uploads, so check before posting.
