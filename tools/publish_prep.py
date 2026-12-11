"""Publish prep for the clip-publisher skill. It NEVER posts or logs in anywhere (the user posts by hand): it only prepares
what is posted (publish.json per clip), applies the TikTok playbook rules, and keeps the ledger of
what was already posted so nothing is posted twice.

  plan    For every clip folder in an output folder that is not posted yet: read post.txt, build a
          TikTok-native caption (no URLs, 3-5 hashtags, no #fyp/#shorts), find the thumbnail files and
          write <clip>/publish.json. Respects the daily cap (settings publish.max_per_day, default 2).
          Claude (the skill) then fills the two AI fields: location_query and tags_extra.
  done    Mark a clip as posted (after the USER posted it by hand) so it is not prepared again.
  status  What is posted, what is pending, today's count versus the daily cap.

Usage:
  python tools/publish_prep.py plan   --folder output/2026-11-19/gta-vi [--limit 2] [--refresh]
  python tools/publish_prep.py done   --clip output/2026-11-19/gta-vi/01_x --url https://www.tiktok.com/@u/video/123
  python tools/publish_prep.py status --folder output/2026-11-19/gta-vi
"""
from __future__ import annotations

import argparse
import re
from datetime import datetime, timezone
from pathlib import Path

from common import DATA, ROOT, emit, now_iso, read_json, settings, write_json

LEDGER = DATA / "published.json"
BANNED = {"#fyp", "#foryou", "#foryoupage", "#fy", "#shorts", "#short", "#viral", "#trending", "#reels"}
MOMENT_WORDS = ("funny", "fail", "clutch", "chase", "rage", "reaction", "epic", "wtf", "moments")
BROAD = ("#gaming", "#gamingclips", "#gamer")
MAX_TAGS = 5


def _key(folder: Path) -> str:
    try:
        return str(folder.resolve().relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(folder.resolve())


def parse_tiktok(post_txt: Path) -> dict:
    """Pull the TikTok block out of post.txt: title, description, hashtags."""
    txt = post_txt.read_text(encoding="utf-8")
    m = re.search(r"=====\s*TIKTOK\s*=====(.*?)(?:=====|\Z)", txt, re.S | re.I)
    block = m.group(1) if m else txt
    title = (re.search(r"^Title:\s*(.+)$", block, re.M) or [None, ""])[1].strip()
    desc = (re.search(r"Description:\s*\n(.*?)\n\s*\n", block + "\n\n", re.S) or [None, ""])[1].strip()
    tags = re.findall(r"#\w+", (re.search(r"^Hashtags:\s*(.+)$", block, re.M) or [None, ""])[1])
    hook = (re.search(r"^HOOK \(on screen\):\s*(.+)$", txt, re.M) or [None, ""])[1].strip()
    pinned = (re.search(r"^Pinned comment:\s*(.+)$", block, re.M) or [None, ""])[1].strip()
    credit = (re.search(r"🎥\s*([^:\n]+?)\s+on\s+\w+", desc) or [None, ""])[1].strip()
    return {"title": title, "description": desc, "tags": tags, "hook": hook, "pinned": pinned, "credit": credit}


def pick_tags(tags: list[str], channel: str, extra: list[str] | None = None) -> list[str]:
    """3-5 tags: 1 game, 1 streamer, 1 moment type, 1 broad, then the rest by priority."""
    seen, clean = set(), []
    for t in (extra or []) + tags:
        k = t.lower()
        if k in BANNED or k in seen:
            continue
        seen.add(k); clean.append(t)
    game = clean[0] if clean else None
    # drop spelled-out duplicates of the game tag (#GTAVI, #GrandTheftAutoVI when #GTA6 is the game tag)
    if game and "gta" in game.lower():
        clean = [t for t in clean if t == game or not re.search(r"gtavi|grandtheftauto", t.lower())]
    ch = re.sub(r"\W", "", channel or "").lower()
    out: list[str] = []

    def take(pred):
        for t in clean:
            if t not in out and pred(t):
                out.append(t); return

    take(lambda t: t == game)
    take(lambda t: ch and ch in t.lower() and not t.lower().startswith("#gta"))
    take(lambda t: any(w in t.lower() for w in MOMENT_WORDS))
    take(lambda t: t.lower() in BROAD)
    for t in clean:
        if len(out) >= MAX_TAGS:
            break
        if t not in out:
            out.append(t)
    return out[:MAX_TAGS]


def build_caption(info: dict, tags: list[str], channel: str) -> str:
    hook_line = re.sub(r"https?://\S+", "", info["title"]).strip()
    credit = info["credit"] or channel
    parts = [hook_line]
    if info["pinned"]:
        parts.append(re.sub(r"https?://\S+", "", info["pinned"]).strip())
    if credit:
        parts.append(f"🎥 {credit}")
    parts.append(" ".join(tags))
    return "\n\n".join(p for p in parts if p)[:2200]


def _ledger() -> dict:
    return read_json(LEDGER, {}) or {}


def posted_today(led: dict) -> int:
    today = datetime.now(timezone.utc).date().isoformat()
    return sum(1 for v in led.values() if str(v.get("at", ""))[:10] == today)


def cmd_plan(a):
    folder = Path(a.folder)
    led = _ledger()
    cap = int(settings().get("publish", {}).get("max_per_day", 2))
    room = max(0, cap - posted_today(led))
    limit = min(a.limit if a.limit else cap, room)
    plans, skipped = [], []
    for clip_dir in sorted(p for p in folder.iterdir() if (p / "clip.mp4").exists()):
        key = _key(clip_dir)
        if key in led:
            skipped.append({"clip": clip_dir.name, "why": "already posted", "url": led[key].get("url")})
            continue
        if len(plans) >= limit:
            skipped.append({"clip": clip_dir.name, "why": f"daily cap ({cap}/day) - run again tomorrow"})
            continue
        meta = read_json(clip_dir / "metadata.json", {}) or {}
        channel = (meta.get("moment") or {}).get("channel", "")
        info = parse_tiktok(clip_dir / "post.txt") if (clip_dir / "post.txt").exists() else {}
        if not info.get("title"):
            skipped.append({"clip": clip_dir.name, "why": "post.txt has no TikTok title"})
            continue
        pj = clip_dir / "publish.json"
        old = read_json(pj, {}) if (pj.exists() and not a.refresh) else {}
        tags = pick_tags(info["tags"], channel, old.get("tags_extra"))
        covers = {k: str(clip_dir / f) for k, f in (("cover_9x16", "cover_9x16.jpg"), ("cover_3x4", "cover_3x4.jpg"),
                                                    ("thumb_16x9", "thumb_16x9.jpg"), ("thumb_4x3", "thumb_4x3.jpg"))
                  if (clip_dir / f).exists()}
        plan = {
            "clip_dir": str(clip_dir), "key": key, "video": str(clip_dir / "clip.mp4"), "platform": "tiktok",
            "streamer": channel, "caption": build_caption(info, tags, channel), "hashtags": tags,
            "cover": covers.get("cover_9x16"), "covers": covers,
            "location_query": old.get("location_query"), "location_reason": old.get("location_reason"),
            "tags_extra": old.get("tags_extra", []),
            "visibility": "public", "allow_comments": True, "allow_duet": True, "allow_stitch": True,
            "ai_generated_label": False, "copyright_check": True,
            "warnings": [],
        }
        if not covers.get("cover_9x16"):
            plan["warnings"].append("no cover_9x16.jpg - run clips-thumbnail-creator first")
        if len(tags) < 3:
            plan["warnings"].append("fewer than 3 hashtags")
        write_json(pj, plan)
        plans.append({k: plan[k] for k in ("key", "streamer", "caption", "hashtags", "cover", "location_query", "warnings")})
    emit({"cap_per_day": cap, "posted_today": posted_today(led), "to_post_now": plans, "not_now": skipped})


def cmd_done(a):
    led = _ledger()
    key = _key(Path(a.clip))
    led[key] = {"at": now_iso(), "url": a.url, "platform": "tiktok"}
    write_json(LEDGER, led)
    emit({"marked": key, "posted_today": posted_today(led)})


def cmd_status(a):
    led = _ledger()
    rows = []
    for clip_dir in sorted(p for p in Path(a.folder).iterdir() if (p / "clip.mp4").exists()):
        k = _key(clip_dir)
        rows.append({"clip": clip_dir.name, "posted": k in led, "url": (led.get(k) or {}).get("url"),
                     "has_cover": (clip_dir / "cover_9x16.jpg").exists(), "has_publish_json": (clip_dir / "publish.json").exists()})
    emit({"posted_today": posted_today(led), "cap_per_day": int(settings().get("publish", {}).get("max_per_day", 2)), "clips": rows})


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("plan"); s.add_argument("--folder", required=True); s.add_argument("--limit", type=int)
    s.add_argument("--refresh", action="store_true"); s.set_defaults(fn=cmd_plan)
    s = sub.add_parser("done"); s.add_argument("--clip", required=True); s.add_argument("--url", default="")
    s.set_defaults(fn=cmd_done)
    s = sub.add_parser("status"); s.add_argument("--folder", required=True); s.set_defaults(fn=cmd_status)
    a = p.parse_args(); a.fn(a)


if __name__ == "__main__":
    main()
