"""Compute profile: decides HOW a run uses this PC, and says so every time.

Modes (config/settings.json "mode", or mode=... on the command line):
  subscription  Claude (your subscription) does all the thinking. Local work runs on the
                GPU (NVENC encode, CUDA Whisper); the CPU is kept light (2 threads, low
                priority) so you can keep working on the PC.
  gpu           Like subscription, plus a local AI (Ollama, on the GPU) pre-screens the
                bulk of the candidate moments so Claude only judges the best ones.
                CPU still kept light.
  gpu+cpu       High load: everything in gpu mode, plus all CPU threads, normal
                priority and parallel renders. Use for big runs.
  auto          Pick by run size (settings "auto_mode": gpu_from_clips / gpu_cpu_from_clips).

No GPU (or no NVENC) on this PC -> the GPU parts fall back to CPU, and the banner says so.

Usage:
  python tools/runmode.py show    [--clips N] [--mode M]   print the banner + JSON
  python tools/runmode.py resolve [--clips N] [--mode M]   save data/mode.json (status line, tools)
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from common import DATA, emit, exe, read_json, settings, write_json

MODES = ("subscription", "gpu", "gpu+cpu")
MODE_FILE = DATA / "mode.json"

DESCRIBE = {
    "subscription": "Claude subscription thinks | GPU does video + Whisper | CPU kept light",
    "gpu": "Claude for final picks/hooks | local AI on GPU pre-screens | CPU kept light",
    "gpu+cpu": "HIGH LOAD: Claude + local AI on GPU | all CPU threads | parallel renders",
}


def pick_mode(clips: int | None = None, mode: str | None = None) -> str:
    st = settings()
    m = (mode or os.environ.get("CLIP_MODE") or st.get("mode") or "auto").lower().replace(" ", "")
    if m in ("cpu+gpu", "gpucpu", "high"):
        m = "gpu+cpu"
    if m in MODES:
        return m
    n = clips if clips is not None else int(st.get("clips_per_run", 6))
    am = st.get("auto_mode", {})
    if n >= int(am.get("gpu_cpu_from_clips", 13)):
        return "gpu+cpu"
    if n >= int(am.get("gpu_from_clips", 7)):
        return "gpu"
    return "subscription"


def cuda_dll_dirs() -> None:
    """Make the free nvidia-cublas/cudnn pip wheels' DLLs loadable on Windows."""
    try:
        import nvidia
    except ImportError:
        return
    for root in nvidia.__path__:
        for b in Path(root).glob("*/bin"):
            os.environ["PATH"] = str(b) + os.pathsep + os.environ.get("PATH", "")
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(str(b))


@lru_cache(maxsize=1)
def cuda_ok() -> bool:
    """A CUDA GPU AND the cuBLAS/cuDNN libraries Whisper needs (pip: nvidia-cublas-cu12 nvidia-cudnn-cu12)."""
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() == 0:
            return False
        if sys.platform == "win32":
            import ctypes
            cuda_dll_dirs()
            ctypes.WinDLL("cublas64_12.dll")
            ctypes.WinDLL("cudnn64_9.dll")
        return True
    except Exception:  # noqa: BLE001
        return False


@lru_cache(maxsize=1)
def nvenc_ok() -> bool:
    """Real test encode: the encoder can be listed but still fail (old driver, no NVIDIA GPU)."""
    try:
        r = subprocess.run([exe("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "color=black:s=256x256:d=0.2",
                            "-c:v", "h264_nvenc", "-f", "null", "-"], capture_output=True, timeout=30)
        return r.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def current() -> dict:
    """The active profile: the one saved for this run, else resolved from settings."""
    saved = read_json(MODE_FILE, None)
    if saved and saved.get("mode") in MODES and not os.environ.get("CLIP_MODE"):
        return saved
    return build(pick_mode())


def build(mode: str) -> dict:
    heavy = mode == "gpu+cpu"
    cores = os.cpu_count() or 4
    gpu = bool(settings().get("use_gpu", True)) and cuda_ok()
    return {
        "mode": mode,
        "describe": DESCRIBE[mode],
        "local_ai": mode in ("gpu", "gpu+cpu"),
        "local_ai_model": settings().get("local_ai_model", "qwen3:8b"),
        "cpu_threads": cores if heavy else 2,
        "low_priority": not heavy,
        "parallel_renders": 2 if heavy else 1,
        "whisper_device": "cuda" if gpu else "cpu",
        "video_encoder": "h264_nvenc" if settings().get("use_gpu", True) and nvenc_ok() else "libx264",
        "gpu_available": gpu,
    }


def banner(p: dict) -> str:
    warn = "" if p["gpu_available"] else ("\n   [!] Whisper on CPU: no CUDA GPU or missing CUDA libs "
                                          "(fix: bin/py -m pip install nvidia-cublas-cu12 nvidia-cudnn-cu12)")
    return (f"\n  ==================== MODE: {p['mode'].upper()} ====================\n"
            f"   {p['describe']}\n"
            f"   encoder={p['video_encoder']}  whisper={p['whisper_device']}  "
            f"cpu_threads={p['cpu_threads']}  low_priority={p['low_priority']}  "
            f"local_ai={'%s' % p['local_ai_model'] if p['local_ai'] else 'off'}"
            f"{warn}\n  ======================================================\n")


def apply_priority() -> None:
    """Lower this process (children inherit it on Windows) so the PC stays responsive."""
    if not current()["low_priority"]:
        return
    try:
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
        else:
            os.nice(10)
    except Exception:  # noqa: BLE001
        pass


# ---- ffmpeg helpers used by render.py / fetch.py -------------------------------------------
def video_args(crf: int, preset: str = "veryfast") -> list[str]:
    p = current()
    if p["video_encoder"] == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", str(crf),
                "-b:v", "0", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-threads", str(p["cpu_threads"])]


def thread_args() -> list[str]:
    """Caps ffmpeg's decode/filter threads (filters like subtitles always run on the CPU)."""
    n = str(current()["cpu_threads"])
    return ["-threads", n, "-filter_threads", n, "-filter_complex_threads", n]


def tag() -> str:
    return f"[mode: {current()['mode']}]"


def _args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["show", "resolve"])
    p.add_argument("--clips", type=int)
    p.add_argument("--mode")
    p.add_argument("--argv", nargs="*", default=[], help="raw run arguments, e.g. GTA clips=8 mode=gpu")
    a = p.parse_args()
    for tok in a.argv:  # RUN_CLIPS.bat passes its arguments through as-is
        k, _, v = tok.partition("=")
        if k.lower() == "mode" and v:
            a.mode = v
        elif k.lower() == "clips" and v.isdigit():
            a.clips = int(v)
    return a


def main():
    a = _args()
    prof = build(pick_mode(a.clips, a.mode))
    if a.cmd == "resolve":
        write_json(MODE_FILE, prof)
    print(banner(prof), file=sys.stderr)
    emit(prof)


if __name__ == "__main__":
    main()
