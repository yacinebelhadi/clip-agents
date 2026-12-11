"""Creator-insight helpers for the two insight skills. Public data only: no login, no posting, no private endpoints, free.

  gaps   Measure topic ideas against YouTube (public search via yt-dlp) and rank them by a "gap score":
         high demand (views on recent long videos about the topic) and low supply (few recent Shorts about it).
         This is a free stand-in for TikTok's Creator Search Insights, which lives inside the TikTok app
         (login required), so it cannot be pulled from here.
  find   Find non-live YouTube videos on a topic from the SAVED streamers (data/streamers/index.json + the
         watchlists in config/games.json) for the tiktok-creator-insight skill.
  slug   Print the folder slug for a topic.

Usage:
  python tools/insight.py gaps --topic "gta 6 police chase" --topic "gta rp bank heist" [--topics-file f.json] [--limit 10] [--days 30]
  python tools/insight.py find --topic "bank heist" [--game "GTA V"] [--max-videos 6] [--per-channel 30]
                               [--min-minutes 4] [--max-hours 5] [--max-channels 30] [--anywhere]
Both print JSON and save it under data/insights/.
"""
from __future__ import annotations

import argparse
import math
import re
import statistics
from urllib.parse import quote_plus

from common import DATA, emit, games_config, log, read_json, slug, today, write_json
from scout import ytdlp_flat

STOP = set("the a an and or of to in on for with is it this that my i you me we at by from be are was vs "
           "le la les un une des du de et en au aux sur dans pour avec est ce cet cette qui que".split())
SP_RECENT = {7: "EgQIAxAB", 30: "EgQIBBAB"}  # YouTube search filters: this week / this month (videos)


def _yt(query: str, limit: int, days: int) -> list[dict]:
    sp = SP_RECENT[7 if days <= 7 else 30]
    url = f"https://www.youtube.com/results?search_query={quote_plus(query)}&sp={sp}"
    rows = []
    for e in ytdlp_flat(url, limit):
        u = e.get("url") or f"https://www.youtube.com/watch?v={e.get('id')}"
        dur = e.get("duration")
        rows.append({"id": e.get("id"), "title": e.get("title") or "", "views": e.get("view_count") or 0,
                     "duration": dur, "channel": e.get("channel") or e.get("uploader"), "url": u,
                     "is_short": "/shorts/" in u or (dur is not None and dur <= 60)})
    return rows


def _median(xs: list[int]) -> int:
    return int(statistics.median(xs)) if xs else 0


def measure(topic: str, days: int) -> dict:
    long_v = [r for r in _yt(topic, 20, days) if not r["is_short"]]
    shorts = [r for r in _yt(f"{topic} shorts", 20, days) if r["is_short"]]
    demand = _median([r["views"] for r in long_v])
    supply = len(shorts)
    short_views = _median([r["views"] for r in shorts])
    # 0-10: more demand is better, a crowded Shorts space is worse (heuristic, not TikTok data)
    gap = round(10 * min(math.log10(1 + demand) / 6.0, 1.0) * (1 - 0.7 * min(supply / 20.0, 1.0)), 1)
    return {"topic": topic, "gap_score": gap, "demand_median_views": demand, "long_videos_seen": len(long_v),
            "shorts_supply": supply, "shorts_median_views": short_views,
            "top_long": [(r["views"], r["title"], r["url"]) for r in sorted(long_v, key=lambda r: -r["views"])[:3]],
            "top_shorts": [(r["views"], r["title"]) for r in sorted(shorts, key=lambda r: -r["views"])[:3]]}


def cmd_gaps(a):
    topics = list(a.topic or [])
    if a.topics_file:
        data = read_json(__import__("pathlib").Path(a.topics_file), []) or []
        topics += [t if isinstance(t, str) else t.get("topic", "") for t in data]
    topics = [t.strip() for t in dict.fromkeys(topics) if t and t.strip()]
    if not topics:
        emit({"error": "give at least one --topic"}); return
    rows = []
    for t in topics:
        log(f"measuring: {t}")
        try:
            rows.append(measure(t, a.days))
        except Exception as e:  # noqa: BLE001
            rows.append({"topic": t, "error": str(e)[:200], "gap_score": 0})
    rows.sort(key=lambda r: r.get("gap_score", 0), reverse=True)
    rows = rows[:a.limit]
    path = write_json(DATA / "insights" / f"gaps_{today()}_{slug(topics[0])}.json",
                      {"date": today(), "window_days": a.days, "method": "youtube-public-search heuristic", "topics": rows})
    emit({"saved_to": str(path), "topics": rows})


# --------------------------------------------------------------------------- find
def _saved_youtube_channels(game: str | None) -> list[dict]:
    chans: dict[str, dict] = {}
    idx = read_json(DATA / "streamers" / "index.json", {}) or {}
    for v in idx.values():
        if v.get("platform") == "youtube" and v.get("channel"):
            chans[v["channel"]] = {"channel": v["channel"], "name": v.get("name") or v["channel"],
                                   "peak": v.get("peak_viewers") or 0,
                                   "games": [g.lower() for g in (v.get("games") or {})]}
    for gname, g in games_config().items():
        if game and game.lower() not in (gname.lower(), *(x.lower() for x in g.get("aliases", []))):
            continue
        for w in g.get("watchlist", []):
            if w.get("platform") == "youtube" and w.get("channel"):
                chans.setdefault(w["channel"], {"channel": w["channel"], "name": w.get("note") or w["channel"]})
    out = list(chans.values())
    # saved streamers of this game first, then the biggest ones
    gl = (game or "").lower()
    out.sort(key=lambda c: (not any(gl and gl in g for g in c.get("games", [])), -c.get("peak", 0)))
    return out


GENERIC = {"gta", "gta6", "gta5", "game", "games", "gameplay", "video", "videos", "new", "best", "update", "updates",
           "trailer", "trailers", "full", "all", "live", "stream", "part", "how", "first", "time"}


def _stem(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def _tokens(text: str) -> list[str]:
    return [_stem(w) for w in re.findall(r"\w+", text.lower()) if len(w) > 2 and w not in STOP]


def _score(topic_tokens: list[str], title: str) -> float:
    """Share of topic words found in the title. Words that identify the topic (not GENERIC ones such as 'gta' or
    'gameplay') are required: a title that only shares 'gta' with 'smartoutfit in gta 5' is not a match."""
    words = set(_tokens(title))
    flat = re.sub(r"\W+", "", title.lower())
    def hit(w: str) -> bool:
        return w in words or (len(w) > 4 and w in flat)
    specific = [w for w in topic_tokens if w not in GENERIC]
    if specific and not all(hit(w) for w in specific):
        return 0.0
    return sum(1 for w in topic_tokens if hit(w)) / max(len(topic_tokens), 1)


def cmd_find(a):
    toks = _tokens(a.topic)
    chans = _saved_youtube_channels(a.game)
    cands: dict[str, dict] = {}

    def add(e: dict, chan_name: str | None, saved: bool):
        vid = e.get("id")
        if not vid or vid in cands:
            return
        if e.get("live_status") in ("is_live", "is_upcoming"):
            return  # no live streams
        dur = e.get("duration") or 0
        if dur and (dur < a.min_minutes * 60 or dur > a.max_hours * 3600):
            return
        title = e.get("title") or ""
        sc = _score(toks, title)
        if sc <= 0:
            return
        cands[vid] = {"id": vid, "url": e.get("url") or f"https://www.youtube.com/watch?v={vid}", "title": title,
                      "channel": e.get("channel") or e.get("uploader") or chan_name, "views": e.get("view_count") or 0,
                      "duration": dur, "upload_date": e.get("upload_date"), "match": round(sc, 2), "saved_streamer": saved}

    from concurrent.futures import ThreadPoolExecutor
    pick = chans[:a.max_channels]

    def listing(c):
        return c, ytdlp_flat(c["channel"].rstrip("/") + "/videos", a.per_channel)

    with ThreadPoolExecutor(max_workers=6) as ex:
        for c, entries in ex.map(listing, pick):
            for e in entries:
                add(e, c["name"], True)
    if a.anywhere or not cands:
        # same topic searched on all of YouTube (still regular videos, not live); marked as not a saved streamer
        saved_urls = {c["channel"] for c in chans}
        for e in ytdlp_flat(f"https://www.youtube.com/results?search_query={quote_plus(a.topic)}&sp=EgIQAQ%253D%253D", 25):
            add(e, None, (e.get("channel_url") or "") in saved_urls)
    rows = sorted(cands.values(), key=lambda r: (not r["saved_streamer"], -r["match"], -r["views"]))
    if not a.anywhere:
        saved = [r for r in rows if r["saved_streamer"]]
        rows = saved or rows
    rows = rows[:a.max_videos]
    path = write_json(DATA / "insights" / f"find_{today()}_{slug(a.topic)}.json",
                      {"topic": a.topic, "date": today(), "saved_channels_checked": len(pick), "videos": rows})
    emit({"saved_to": str(path), "saved_channels_checked": len(pick), "videos": rows})


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("gaps"); s.add_argument("--topic", action="append"); s.add_argument("--topics-file")
    s.add_argument("--limit", type=int, default=10); s.add_argument("--days", type=int, default=30)
    s.set_defaults(fn=cmd_gaps)
    s = sub.add_parser("find"); s.add_argument("--topic", required=True); s.add_argument("--game")
    s.add_argument("--max-videos", type=int, default=6); s.add_argument("--per-channel", type=int, default=30)
    s.add_argument("--max-channels", type=int, default=30, help="saved channels to check (game's streamers first)")
    s.add_argument("--min-minutes", type=float, default=4); s.add_argument("--max-hours", type=float, default=5)
    s.add_argument("--anywhere", action="store_true", help="also search all of YouTube, not only saved streamers")
    s.set_defaults(fn=cmd_find)
    s = sub.add_parser("slug"); s.add_argument("text"); s.set_defaults(fn=lambda a: print(slug(a.text)))
    a = p.parse_args(); a.fn(a)


if __name__ == "__main__":
    main()
