"""Bleep profanity in a rendered clip with a low-volume 1 kHz tone (video stream is copied).

Usage:
  python tools/bleep.py --input clip_prebleep.mp4 --language fr --list
        -> transcribe (word timestamps) and print profanity hits, change nothing
  python tools/bleep.py --input clip_prebleep.mp4 --language fr --out clip.mp4 [--window 12.3-12.8 ...]
        -> bleep every hit (0.35 s lead, 0.1 s tail) plus the manual windows (used as given)
  --no-auto   bleep only the --window ranges (after checking the --list output by hand)

The word list is render.py's _PROF (same words that are masked in captions) plus a few extras.
Whisper can miss or invent words: always re-run --list on the output and check the result.
"""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

import numpy as np

import runmode
from common import emit, exe, ffprobe_duration, run, settings
from render import mask_profanity

EXTRA = {"CON", "CONS", "CONNE", "CONNES", "BAISE", "BAISER", "BAISÉ", "BITE", "BITES", "COUILLE", "COUILLES",
         "SALAUD", "CHIENNE", "ENCULÉ", "ENCULÉS"}


def is_profane(word: str) -> bool:
    for part in word.upper().replace("-", " ").split():
        part = part.strip(",.?!\"'«»…:;")
        if not part:
            continue
        bare = part[2:] if len(part) > 2 and part[1] in "'’" else part
        if bare in EXTRA or mask_profanity(part) != part:
            return True
    return False


def hits(media: Path, model: str, lang: str) -> list[dict]:
    """Two passes (with and without voice-activity filter); each one catches words the other drops."""
    from moments import whisper
    pcm = subprocess.run([exe("ffmpeg"), "-v", "error", "-nostdin", "-threads", "2", "-i", str(media), "-ac", "1",
                          "-ar", "16000", "-f", "f32le", "-"], check=True, capture_output=True).stdout
    audio = np.frombuffer(pcm, dtype=np.float32)
    found = []
    for name, opts in (("vad", {"vad_filter": True}), ("novad", {"vad_filter": False,
                                                                  "condition_on_previous_text": False})):
        segs, _ = whisper(model).transcribe(audio, language=None if lang == "auto" else lang,
                                            word_timestamps=True, beam_size=5, **opts)
        for s in segs:
            for w in s.words or []:
                if is_profane(w.word.strip()):
                    found.append({"pass": name, "word": w.word.strip(), "start": round(w.start, 2),
                                  "end": round(w.end, 2), "p": round(w.probability, 2)})
    return sorted(found, key=lambda h: h["start"])


def merge(windows: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[list[float]] = []
    for s, e in sorted(windows):
        if out and s <= out[-1][1] + 0.05:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return [(round(s, 2), round(e, 2)) for s, e in out]


def apply(src: Path, dst: Path, windows: list[tuple[float, float]], volume: float):
    if src.resolve() == dst.resolve():
        raise SystemExit("--out must differ from --input")
    dur = ffprobe_duration(src)
    on = "+".join(f"between(t,{s},{e})" for s, e in windows)
    graph = (f"[0:a]aresample=48000,asetnsamples=n=480,volume=0:enable='{on}'[m];"
             f"sine=f=1000:r=48000:d={dur:.3f},asetnsamples=n=480,volume={volume},volume=0:enable='not({on})',"
             f"aformat=channel_layouts=stereo[t];[m][t]amix=inputs=2:duration=first:normalize=0[a]")
    run([exe("ffmpeg"), "-v", "error", "-y", *runmode.thread_args(), "-i", str(src), "-filter_complex", graph,
         "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
         str(dst)])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--input", required=True)
    p.add_argument("--language", default="auto")
    p.add_argument("--out")
    p.add_argument("--list", action="store_true")
    p.add_argument("--window", action="append", default=[], help="extra range in seconds, e.g. 12.3-12.8")
    p.add_argument("--no-auto", action="store_true")
    p.add_argument("--margin", type=float, default=0.1, help="padding after each hit")
    p.add_argument("--lead", type=float, default=0.35, help="padding before each hit (whisper starts run late)")
    p.add_argument("--volume", type=float, default=0.6, help="gain on ffmpeg's sine source (peak 1/8)")
    p.add_argument("--model", default=None)
    a = p.parse_args()
    runmode.apply_priority()
    src = Path(a.input)
    model = a.model or ("medium" if a.language == "fr" else settings().get("whisper_model", "base"))
    found = [] if (a.no_auto and not a.list) else hits(src, model, a.language)
    if a.list or not a.out:
        emit({"input": str(src), "hits": found})
        return
    wins = [] if a.no_auto else [(max(0, h["start"] - a.lead), h["end"] + a.margin) for h in found]
    wins += [tuple(float(x) for x in w.split("-")) for w in a.window]
    wins = merge(wins)
    if not wins:
        emit({"input": str(src), "hits": found, "windows": [], "note": "nothing to bleep, no file written"})
        return
    apply(src, Path(a.out), wins, a.volume)
    emit({"out": a.out, "windows": wins, "hits": found})


if __name__ == "__main__":
    main()
