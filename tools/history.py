"""Clip history: every finished clip is remembered forever, so no run clips the same moment twice.

The history lives in data/clip_history.json (kept, never cleaned). Each entry stores the source
URL, the exact source timestamps, streamer, hook, a transcript snippet and where the finished
clip.mp4 sits in output/.

  add      Record every packaged clip of an output folder (reads each */metadata.json).
  check    Does a candidate moment overlap a clip we already made from the same source?
  list     Show the history (optionally for one source URL or channel).
  cleanup  Delete a run's big working files (sources/, sections/, qa/) once it is packaged.
           Keeps the run's JSON files, specs, renders and log.
  purge    Delete a FINISHED run folder completely (only output/ and data/ remain). Refuses unless the run's
           clips are recorded in the history and present in output/ (--force overrides, --dry-run previews).

Usage:
  python tools/history.py add     --output output/2026-11-19/gta-vi --run 2026-11-19_gta-vi_2109
  python tools/history.py check   --url <source url> --start 8170 --end 8280 [--pad 20]
  python tools/history.py list    [--url <source url>] [--channel Jynxzi]
  python tools/history.py cleanup --run runs/2026-11-19_gta-vi_2109
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from common import DATA, ROOT, emit, log, now_iso, read_json, write_json

HISTORY = DATA / "clip_history.json"


def _load() -> list[dict]:
    return (read_json(HISTORY, {}) or {}).get("clips", [])


def _save(clips: list[dict]) -> None:
    write_json(HISTORY, {"updated": now_iso(), "count": len(clips), "clips": clips})


def _key(c: dict) -> tuple:
    return (c["source_url"], round(c["start"], 1), round(c["end"], 1))


def cmd_add(a):
    out = Path(a.output)
    clips = _load()
    have = {_key(c) for c in clips}
    added = []
    for meta in sorted(out.glob("*/metadata.json")):
        m = read_json(meta, {}) or {}
        mo, sc = m.get("moment", {}), m.get("script", {})
        url = m.get("source_url") or mo.get("source_url")
        ts = m.get("timestamps") or mo
        if not url or ts.get("start") is None:
            log(f"skip {meta}: no source_url/timestamps")
            continue
        e = {
            "source_url": url, "source_kind": mo.get("source_kind"), "platform": mo.get("platform"),
            "channel": mo.get("channel"), "start": float(ts["start"]), "end": float(ts["end"]),
            "peak_at": ts.get("peak_at"), "type": mo.get("type"), "score": m.get("score", mo.get("score")),
            "hook": sc.get("hook"), "summary": (mo.get("summary") or "")[:200],
            "transcript_head": (mo.get("transcript") or "")[:200],
            "clip": str((meta.parent / "clip.mp4").resolve().relative_to(ROOT)).replace("\\", "/"),
            "run": a.run, "added": now_iso(),
        }
        if mo.get("source_kind") == "live":
            e["note"] = "times are relative to our live recording, not to the later VOD"
            e["local_video"] = mo.get("local_video")
        if _key(e) in have:
            continue
        clips.append(e); have.add(_key(e)); added.append(f"{e['channel']} {e['start']:.0f}-{e['end']:.0f}")
    _save(clips)
    emit({"added": len(added), "clips": added, "total": len(clips), "history": str(HISTORY)})


def overlaps(url: str, start: float, end: float, pad: float = 20) -> list[dict]:
    return [c for c in _load() if c["source_url"] == url and start < c["end"] + pad and end > c["start"] - pad]


def cmd_check(a):
    hits = overlaps(a.url, a.start, a.end, a.pad)
    emit({"url": a.url, "start": a.start, "end": a.end, "already_clipped": bool(hits),
          "overlaps": [{k: c.get(k) for k in ("start", "end", "hook", "clip", "run", "note")} for c in hits]})


def cmd_list(a):
    clips = [c for c in _load() if (not a.url or c["source_url"] == a.url)
             and (not a.channel or (c.get("channel") or "").lower() == a.channel.lower())]
    emit({"count": len(clips), "clips": [{k: c.get(k) for k in ("channel", "source_url", "start", "end", "hook",
                                                                "clip", "run")} for c in clips]})


def cmd_cleanup(a):
    run = Path(a.run).resolve()
    runs_root = (ROOT / "runs").resolve()
    if runs_root not in run.parents:
        emit({"error": f"refusing: {run} is not inside {runs_root}"})
        return
    freed, removed = 0, []
    for sub in ("sources", "sections", "qa"):
        d = run / sub
        if not d.is_dir():
            continue
        freed += sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
        shutil.rmtree(d)
        d.mkdir()
        removed.append(sub)
    emit({"run": str(run), "emptied": removed, "freed_mb": round(freed / 1e6, 1)})


def cmd_purge(a):
    """Delete a finished run completely; only output/ and data/ remain."""
    run = Path(a.run).resolve()
    runs_root = (ROOT / "runs").resolve()
    if run.parent != runs_root or not run.is_dir():
        emit({"error": f"refusing: {run} is not a run folder directly inside {runs_root}"})
        return
    mine = [c for c in _load() if c.get("run") == run.name]
    missing = [c["clip"] for c in mine if not (ROOT / c["clip"]).is_file()]
    if (not mine or missing) and not a.force:
        emit({"error": "not purged: this run has no packaged clips in the history, or some are missing from output/",
              "run": run.name, "recorded": len(mine), "missing": missing, "hint": "finish the run, or use --force"})
        return
    size = sum(f.stat().st_size for f in run.rglob("*") if f.is_file())
    if a.dry_run:
        emit({"run": run.name, "would_free_mb": round(size / 1e6, 1), "clips_safe_in_output": len(mine)})
        return
    shutil.rmtree(run)
    emit({"run": run.name, "deleted": True, "freed_mb": round(size / 1e6, 1), "clips_safe_in_output": len(mine)})


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("add"); s.add_argument("--output", required=True); s.add_argument("--run", default="")
    s.set_defaults(fn=cmd_add)
    s = sub.add_parser("check"); s.add_argument("--url", required=True)
    s.add_argument("--start", type=float, required=True); s.add_argument("--end", type=float, required=True)
    s.add_argument("--pad", type=float, default=20); s.set_defaults(fn=cmd_check)
    s = sub.add_parser("list"); s.add_argument("--url"); s.add_argument("--channel"); s.set_defaults(fn=cmd_list)
    s = sub.add_parser("cleanup"); s.add_argument("--run", required=True); s.set_defaults(fn=cmd_cleanup)
    s = sub.add_parser("purge"); s.add_argument("--run", required=True); s.add_argument("--force", action="store_true")
    s.add_argument("--dry-run", action="store_true"); s.set_defaults(fn=cmd_purge)
    a = p.parse_args(); a.fn(a)


if __name__ == "__main__":
    main()
