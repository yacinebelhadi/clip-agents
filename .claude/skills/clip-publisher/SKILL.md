---
name: clip-publisher
description: Separate, user-invoked skill that PREPARES clips for manual posting on TikTok: reads each clip's post.txt, builds a TikTok-native caption (playbook rules), picks 3-5 hashtags and an AI-suggested location, checks the cover files, and prints a posting sheet with a daily cap. It NEVER posts, uploads or logs in; the user posts by hand in the TikTok app.
argument-hint: <output folder, e.g. output/2026-11-19/gta-vi> [--limit N]
---

# Clip publisher (prepare only)

Run on its own, after `/clip-run` (and ideally after `clips-thumbnail-creator`). It gets each clip ready so that **you post it by hand** in the TikTok app. The project rule stands: **never post, upload or log in anywhere**. This skill only writes local files and prints text.

Arguments: `$ARGUMENTS`. First word = the output folder. `--limit N` = how many clips to prepare for today (default and hard cap = `publish.max_per_day` in `config/settings.json`, default 2).

## Procedure
1. `bin/py tools/publish_prep.py plan --folder <folder> [--limit N]` writes `publish.json` into each clip folder and lists what is ready today, what waits (daily cap, already posted).
2. Read each `publish.json` with that clip's `metadata.json` and `post.txt`. **You (the AI) fill two fields** and save them back into `publish.json`:
   - `tags_extra`: 0–2 extra hashtags that fit this clip (the tool still caps the total at 5 and drops `#fyp`, `#shorts`, `#viral`).
   - `location_query`: a real-world place that honestly fits the content (playbook "Location"), e.g. "Miami, Florida" for GTA VI clips set in Leonida, or `null` if nothing honest fits, plus a one-line `location_reason`. Never a private person's address.
3. Re-run `plan` so `caption` and `hashtags` include your extras.
4. **Print a posting sheet**, one block per clip to post today: the clip path, the exact caption to paste, the cover file to pick (`cover_9x16.jpg`), the location to search for, and this manual checklist:
   - TikTok app → **+** → upload `clip.mp4` → paste the caption (check that all 3–5 hashtags stayed and there is no link) → **Edit cover → add the `cover_9x16.jpg` from the gallery** → **Add location** → Who can watch = **Everyone** → comments/duet/stitch on → AI-generated label **off** (game footage) → **Post**.
   - Keep 6+ hours between posts; reply to comments in the first hour; check Account check in TikTok Studio if views stay at 0.
5. When the user tells you a clip is posted, mark it so it never shows up again: `bin/py tools/publish_prep.py done --clip <clip_dir> --url <video url or "">`.
6. If a clip has no `cover_9x16.jpg`, say "run clips-thumbnail-creator first".

## Files
- `tools/publish_prep.py`: plan / done / status. Never posts.
- `<clip>/publish.json`: caption, hashtags, cover paths, location, flags.
- `data/published.json`: ledger of clips the user said they posted.
- `config/tiktok_playbook.md`: caption, hashtag, length, cadence, cover and location rules.
