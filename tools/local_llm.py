"""Local AI (Ollama, free, runs on your GPU): takes bulk work off the Claude subscription.

Used only in mode "gpu" / "gpu+cpu" (see tools/runmode.py). In "subscription" mode it
does nothing and passes candidates through unchanged.

  prescreen  Score every candidate moment of a candidates file 0-10 with the local model
             and keep the best --keep, so the moment-hunter (Claude) reads far less text.
  status     Is Ollama running, and is the model installed?

Usage:
  python tools/local_llm.py prescreen --cands RUN_DIR/candidates/x.json --keep 6 [--game "GTA VI"]
  python tools/local_llm.py status
"""
from __future__ import annotations

import argparse
import json
import re
import urllib.request
from pathlib import Path

import runmode
from common import emit, log, read_json, write_json

OLLAMA = "http://127.0.0.1:11434"

PROMPT = """You rate livestream moments for viral gaming short clips ({game}).
Transcript of a ~1 minute window around a loud moment:
\"\"\"{text}\"\"\"
Hype words heard: {hype}. Loudness score: {energy}.
Rate 0-10 how good a standalone 15-60s vertical clip this would be: strong hook in the
first seconds, clear payoff (clutch, fail, rage, laugh, reveal), understandable without
context. Give 0 if it is unsafe (slurs, doxxing, sexual or graphic content).
Answer ONLY JSON: {{"score": <0-10>, "type": "<clutch|fail|rage|funny|reveal|other>", "why": "<max 12 words>"}}"""


def _post(path: str, body: dict, timeout: int = 180) -> dict:
    req = urllib.request.Request(OLLAMA + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (localhost only)
        return json.loads(r.read())


def available(model: str) -> tuple[bool, str]:
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=5) as r:  # noqa: S310
            names = [m["name"] for m in json.loads(r.read()).get("models", [])]
    except Exception as e:  # noqa: BLE001
        return False, f"Ollama not running ({e}). Start the Ollama app."
    if model not in names and f"{model}:latest" not in names:
        return False, f"model {model} not installed: ollama pull {model}"
    return True, "ok"


def rate(model: str, game: str, c: dict) -> dict:
    prompt = PROMPT.format(game=game, text=c.get("text", "")[:2500], hype=", ".join(c.get("hype_words", [])) or "none",
                           energy=c.get("energy"))
    r = _post("/api/generate", {"model": model, "prompt": prompt, "stream": False, "format": "json",
                                "think": False, "options": {"temperature": 0.2, "num_ctx": 4096},
                                "keep_alive": "2m"})
    txt = r.get("response", "")
    try:
        d = json.loads(txt)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", txt, re.S)
        d = json.loads(m.group(0)) if m else {}
    return {"score": float(d.get("score", 0)), "type": d.get("type", "other"), "why": str(d.get("why", ""))[:120]}


def cmd_prescreen(a):
    prof = runmode.current()
    path = Path(a.cands)
    data = read_json(path, {})
    cands = data.get("candidates", [])
    if not prof["local_ai"]:
        emit({"mode": prof["mode"], "skipped": "local AI is off in this mode", "kept": len(cands)})
        return
    ok, why = available(prof["local_ai_model"])
    if not ok:
        log(f"local AI unavailable -> keeping loudness order: {why}")
        emit({"mode": prof["mode"], "skipped": why, "kept": len(cands)})
        return
    log(f"{runmode.tag()} local AI {prof['local_ai_model']} pre-screening {len(cands)} candidates")
    for c in cands:
        try:
            c["local_ai"] = rate(prof["local_ai_model"], a.game, c)
        except Exception as e:  # noqa: BLE001
            c["local_ai"] = {"score": c.get("score", 0) / 2, "type": "other", "why": f"rating failed: {e}"[:120]}
    cands.sort(key=lambda c: (c["local_ai"]["score"], c.get("score", 0)), reverse=True)
    kept, dropped = cands[: a.keep], cands[a.keep:]
    data["candidates"] = kept
    data["prescreen"] = {"mode": prof["mode"], "model": prof["local_ai_model"], "kept": len(kept),
                         "dropped": [{"peak": c["peak"], **c["local_ai"]} for c in dropped]}
    write_json(path, data)
    _post("/api/generate", {"model": prof["local_ai_model"], "keep_alive": 0}, timeout=30)  # free VRAM for Whisper
    emit({"mode": prof["mode"], "saved_to": str(path), "kept": len(kept), "dropped": len(dropped),
          "candidates": [{"peak": c["peak"], "window_start": c["window_start"], "window_end": c["window_end"],
                          **c["local_ai"], "text": c["text"][:160]} for c in kept]})


def cmd_status(a):
    prof = runmode.current()
    ok, why = available(prof["local_ai_model"])
    emit({"mode": prof["mode"], "local_ai_used": prof["local_ai"], "model": prof["local_ai_model"],
          "ollama_ok": ok, "detail": why})


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("prescreen"); s.add_argument("--cands", required=True)
    s.add_argument("--keep", type=int, default=6); s.add_argument("--game", default="a video game")
    s.set_defaults(fn=cmd_prescreen)
    s = sub.add_parser("status"); s.set_defaults(fn=cmd_status)
    a = p.parse_args(); a.fn(a)


if __name__ == "__main__":
    main()
