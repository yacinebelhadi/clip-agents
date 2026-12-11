---
name: search-creator-insight
description: Separate, user-invoked research skill that suggests TikTok topic gaps and trends (what people search for that few creators cover), like TikTok's Creator Search Insights, using only public, free sources. No login, no account changes, no posting. You choose how many topics to show. The result feeds /tiktok-creator-insight.
argument-hint: <game or niche, e.g. "GTA RP"> [limit=10] [window=30]
---

# Search creator insight (topic gaps and trends)

Arguments: `$ARGUMENTS`. First words = the game or niche. `limit=N` = **how many topics to show** (default 10, hard max 30). `window=7|30` = days of YouTube data to measure (default 30).

**Rules:** free only. **No login, no account changes, no posting, no private endpoints.** Only public pages, `WebSearch`/`WebFetch`, `yt-dlp` public search and our own tools. It does not touch `/clip-run` or its files; it writes only to `data/insights/`.

## What this is, honestly
TikTok's own **Creator Search Insights** (content gaps, trending searches) lives in the TikTok app / TikTok One and needs a login, so it cannot be pulled from here. This skill builds the closest free equivalent from public signals and says so in the report:
- **Demand:** how many views recent long videos on the topic get (YouTube public search).
- **Supply:** how many recent Shorts already cover it (few = a gap).
- **Trend signals:** TikTok's public Creative Center pages (trending hashtags and topics, no login) when they load, news and patches, and what the saved streamers are posting now.

The **gap score** (0-10) is our heuristic, not a TikTok number. Treat it as a ranking hint.

## Procedure
1. **Context.** Read `config/tiktok_playbook.md` and `data/logs/lessons.md`. If the game is in `config/games.json`, run `bin/py tools/trends.py collect --game "<game>"` and read the result in `data/trends/`.
2. **Gather public trend signals** (in parallel where possible):
   - `WebFetch` the public TikTok Creative Center trend pages (for example `https://ads.tiktok.com/business/creativecenter/inspiration/popular/hashtag/pc/en`). If the page is empty or needs a login, **do not work around it**: log "Creative Center not available without login" and continue.
   - `WebSearch` for the niche: current memes, patches, drama, releases, "what to clip" and TikTok trend articles from the last 2 weeks.
   - What the saved streamers posted recently: `bin/py tools/insight.py find --topic "<niche keywords>" --game "<game>" --max-videos 10 --per-channel 15` shows which topics they cover now.
3. **Candidate topics.** Write about **3x `limit`** concrete, clippable topics (a topic = a moment type or storyline someone could search, e.g. "bank heist negotiation RP", "first time seeing the ending", "police chase escape"), not generic words. Save them as a JSON list of strings in `data/insights/seeds_<date>_<slug>.json`.
4. **Measure the gaps:** `bin/py tools/insight.py gaps --topics-file data/insights/seeds_<...>.json --limit <limit> --days <window>`. It ranks the topics by gap score and saves `data/insights/gaps_<date>_<slug>.json`.
5. **Write the report** `data/insights/<date>_<slug>_topics.md` with exactly `limit` topics (fewer if the data is thin, and say so), best first. Per topic: the topic, gap score, demand (median views), Shorts supply, **why it is a gap or a trend** (one line with the source), a suggested clip angle (hook idea, 15-45 s per the playbook), 3-5 hashtags, and whether the saved streamers have footage (from `insight.py find`). End with an **evidence level** paragraph: what is measured (YouTube numbers), what is inferred, and what could not be reached (TikTok in-app data, Creative Center).
6. **Print** the table to the user and the exact next command, for example:
   `/tiktok-creator-insight "<topic 1>" "<topic 2>" clips_per_video=3 videos=2`

## Files
- `tools/insight.py`: `gaps` (measure and rank), `find` (saved-streamer videos by topic).
- `data/insights/`: seeds, gap measurements and the topic reports.
