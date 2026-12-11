"""Thumbnail maker for finished clips (free, local: OpenCV + Pillow).

One design, four files per clip, all safe for the TikTok profile grid:
  thumb_16x9.jpg   1920x1080 master (YouTube / landscape previews). Everything important sits in
                   the CENTER 4:3 so the crop below never cuts the subject or the text.
  thumb_4x3.jpg    1440x1080 = exact center crop of the master (the 4:3 profile crop).
  cover_9x16.jpg   1080x1920 real TikTok cover for a vertical video (a 16:9 image used as the
                   cover of a 9:16 video would keep only its middle ~31%).
  cover_3x4.jpg    1080x1440 = exact center crop of the 9:16 cover (what the profile grid shows).

The tool picks the sharpest frame with a clear face (or takes --at SECONDS), builds the layout
(face/subject panel + big outlined hook text + accent colour taken against the frame's colours),
and writes the files next to the clip. The agent should LOOK at the result and re-run with
--at / --text / --tag until it is good.

Usage:
  python tools/thumbnail.py make --clip output/<date>/<game>/01_x/clip.mp4 [--text "WRONG STREAMER"]
         [--tag "GTA 6"] [--at 12.5] [--layout split|blur|full] [--hero-box 0.25,0.1,1,0.95] [--out DIR]
  python tools/thumbnail.py folder --output output/<date>/<game>      (all clips; text from metadata)
"""
from __future__ import annotations

import argparse
import colorsys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from common import emit, log, read_json, write_json

HERO_BOX: tuple | None = None   # (x0, y0, x1, y1) fractions of the sharp video band, set by --hero-box
FONT = next((p for p in ("C:/Windows/Fonts/impact.ttf", "C:/Windows/Fonts/ariblk.ttf", "C:/Windows/Fonts/arialbd.ttf",
                         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf") if Path(p).exists()), None)
PALETTE = {"yellow": (255, 213, 0), "cyan": (0, 229, 255), "pink": (255, 61, 129), "lime": (124, 255, 0)}


def font(size: int):
    return ImageFont.truetype(FONT, size) if FONT else ImageFont.load_default()


# ---------------------------------------------------------------- frame choice
def _faces(gray, min_px: int = 60):
    casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    return casc.detectMultiScale(cv2.equalizeHist(gray), 1.1, 6, minSize=(min_px, min_px))


def sample_frames(clip: Path, n: int = 14, at: float | None = None):
    cap = cv2.VideoCapture(str(clip))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    total = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 1
    dur = total / fps
    times = [at] if at is not None else [dur * (0.08 + 0.84 * i / (n - 1)) for i in range(n)]
    out = []
    for t in times:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, fr = cap.read()
        if ok:
            out.append((t, fr))
    cap.release()
    return out


def detect_layout(frame) -> str:
    h, w = frame.shape[:2]
    band = frame[int(h * 0.40):int(h * 0.62)]
    top, bot = frame[: int(h * 0.12)], frame[-int(h * 0.12):]
    # blur layout: dark/blurred bars above and below a sharp 16:9 band
    sharp = lambda im: cv2.Laplacian(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()  # noqa: E731
    return "blur" if sharp(band) > 6 * max(sharp(top), sharp(bot), 1) else "split"


def seam_row(frame) -> int:
    """Row where the webcam half ends and the gameplay half starts (split layout): the sharpest
    row-to-row jump between 25% and 70% of the height."""
    g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)
    jump = np.abs(g[1:] - g[:-1]).mean(axis=1)
    a, b = int(len(jump) * .25), int(len(jump) * .70)
    return a + int(np.argmax(jump[a:b])) + 1


def score_frame(frame, layout: str) -> tuple[float, tuple | None]:
    h, w = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    cam_h = seam_row(frame) - 8 if layout == "split" else 0
    region = gray[:cam_h] if layout == "split" else gray[int(h * .3):int(h * .7)]
    sharp = cv2.Laplacian(region, cv2.CV_64F).var()
    face = None
    if layout == "split":
        fs = _faces(region, max(60, int(0.12 * cam_h)))  # a real webcam face is >= 12% of the cam height
        if len(fs):
            face = tuple(int(v) for v in max(fs, key=lambda f: f[2] * f[3]))
            if face[1] < 0.35 * face[3]:  # little room above the brows = forehead cut off by the stream cam
                sat_pen = -18
    sat = float(cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)[..., 1].mean())
    return float(np.log1p(sharp)) * 10 + sat / 8 + (25 if face else 0) + locals().get("sat_pen", 0), face


def pick(clip: Path, at: float | None, layout: str | None):
    frames = sample_frames(clip, at=at)
    if not frames:
        raise SystemExit(f"cannot read frames from {clip}")
    layout = layout or detect_layout(frames[len(frames) // 2][1])
    best = max(((score_frame(f, layout), t, f) for t, f in frames), key=lambda x: x[0][0])
    (_, face), t, frame = best
    return layout, t, frame, face


# ---------------------------------------------------------------- drawing helpers
def to_pil(bgr) -> Image.Image:
    return Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))


def cover(im: Image.Image, w: int, h: int) -> Image.Image:
    s = max(w / im.width, h / im.height)
    im = im.resize((max(w, round(im.width * s)), max(h, round(im.height * s))), Image.LANCZOS)
    l, t = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((l, t, l + w, t + h))


def accent_for(frame) -> tuple:
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(np.float32)
    wgt = hsv[:, 1] * hsv[:, 2]
    mean_h = float(np.average(hsv[:, 0] / 179.0, weights=wgt + 1e-6))
    far = lambda rgb: abs(((colorsys.rgb_to_hsv(*[c / 255 for c in rgb])[0] - mean_h + .5) % 1) - .5)  # noqa: E731
    return max(PALETTE.values(), key=far)


def background(src: Image.Image, w: int, h: int, accent) -> Image.Image:
    bg = cover(src, w, h).filter(ImageFilter.GaussianBlur(22))
    bg = ImageEnhance.Brightness(ImageEnhance.Color(bg).enhance(1.5)).enhance(0.5)
    vig = Image.new("L", (w, h), 0)
    ImageDraw.Draw(vig).ellipse((-w * .2, -h * .2, w * 1.2, h * 1.2), fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(min(w, h) // 5))
    return Image.composite(bg, Image.new("RGB", (w, h), (0, 0, 0)), vig)


def panel(canvas: Image.Image, im: Image.Image, box: tuple, accent, radius: int = 36, border: int = 10):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((x0 + 12, y0 + 16, x1 + 12, y1 + 16), radius, fill=(0, 0, 0, 170))
    canvas.paste(Image.alpha_composite(canvas.convert("RGBA"), shadow.filter(ImageFilter.GaussianBlur(18))).convert("RGB"))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=255)
    canvas.paste(cover(im, w, h), (x0, y0), mask)
    ImageDraw.Draw(canvas).rounded_rectangle((x0, y0, x1, y1), radius, outline=accent, width=border)


def wrap(words, fnt, max_w):
    lines, cur = [], ""
    for wd in words:
        trial = (cur + " " + wd).strip()
        if cur and fnt.getlength(trial) > max_w:
            lines.append(cur); cur = wd
        else:
            cur = trial
    return lines + [cur] if cur else lines


def draw_text(canvas, text: str, box: tuple, accent, align: str = "left"):
    """Biggest Impact text that fits the box; last word in the accent colour; thick black outline."""
    x0, y0, x1, y1 = box
    words = text.upper().split()
    d = ImageDraw.Draw(canvas)
    for size in range(240, 40, -6):
        f = font(size)
        lines = wrap(words, f, x1 - x0)
        lh = int(size * 1.02)
        if lines and len(lines) * lh <= y1 - y0 and all(f.getlength(l) <= x1 - x0 for l in lines):
            break
    y = y0 + ((y1 - y0) - len(lines) * lh) // 2
    stroke = max(6, size // 14)
    for i, line in enumerate(lines):
        x = x0 if align == "left" else x0 + ((x1 - x0) - f.getlength(line)) // 2
        last = i == len(lines) - 1
        if last and " " in line:  # highlight only the last word of the last line
            head, tail = line.rsplit(" ", 1)
            d.text((x, y), head + " ", font=f, fill="white", stroke_width=stroke, stroke_fill="black")
            d.text((x + f.getlength(head + " "), y), tail, font=f, fill=accent, stroke_width=stroke, stroke_fill="black")
        else:
            d.text((x, y), line, font=f, fill=accent if last else "white", stroke_width=stroke, stroke_fill="black")
        y += lh


def pill(canvas, text: str, xy: tuple, accent, size: int = 44):
    d = ImageDraw.Draw(canvas)
    f = font(size)
    w = int(f.getlength(text.upper())) + 44
    d.rounded_rectangle((xy[0], xy[1], xy[0] + w, xy[1] + size + 26), 18, fill=accent)
    d.text((xy[0] + 22, xy[1] + 10), text.upper(), font=f, fill="black")


# ---------------------------------------------------------------- hero image
def hero_for(frame, layout: str, face, aspect: float) -> Image.Image:
    """The subject crop for a panel of width/height = aspect."""
    h, w = frame.shape[:2]
    if layout == "split":
        cam_h = seam_row(frame) - 8
        if face:
            fx, fy, fw, fh = face
            cw = min(w, fw * 3.0, cam_h * aspect)
            ch = cw / aspect
            cx, cy = fx + fw / 2, fy + fh * 0.40
            x0 = int(np.clip(cx - cw / 2, 0, w - cw)); y0 = int(np.clip(cy - ch / 2, 0, max(0, cam_h - ch)))
            return to_pil(frame[y0:int(y0 + ch), x0:int(x0 + cw)])
        return to_pil(frame[:cam_h])
    if layout == "blur":  # right ~2/3 of the sharp 16:9 band: the action, without the stream's chat/cam overlay
        band = hero_crop_band(frame)
        bh, bw = band.shape[:2]
        if HERO_BOX:
            x0, y0, x1, y1 = HERO_BOX
            return to_pil(band[int(y0 * bh):int(y1 * bh), int(x0 * bw):int(x1 * bw)])
        cw = int(bw * 0.66)
        ch = min(bh, int(cw / aspect))
        cw = int(ch * aspect)
        return to_pil(band[(bh - ch) // 2:(bh - ch) // 2 + ch, bw - cw:])
    return to_pil(frame)


def background_src(frame, layout: str) -> Image.Image:
    h, w = frame.shape[:2]
    return to_pil(frame[seam_row(frame) + 40:] if layout == "split" else hero_crop_band(frame))


def hero_crop_band(frame):
    h, w = frame.shape[:2]
    bh = int(w * 9 / 16)
    y0 = (h - bh) // 2
    return frame[y0:y0 + bh]


# ---------------------------------------------------------------- compose
def build_16x9(frame, layout, face, text, tag, accent) -> Image.Image:
    W, H = 1920, 1080
    canvas = background(background_src(frame, layout), W, H, accent)
    if layout == "split":
        pw, ph = 770, 960
        panel(canvas, hero_for(frame, layout, face, pw / ph), (880, (H - ph) // 2, 880 + pw, (H - ph) // 2 + ph), accent)
    else:
        pw, ph = 800, 450
        panel(canvas, hero_for(frame, layout, face, pw / ph), (860, (H - ph) // 2, 860 + pw, (H - ph) // 2 + ph), accent)
    draw_text(canvas, text, (275, 170, 850, 910), accent)
    if tag:
        pill(canvas, tag, (275, 70), accent)
    return canvas


def build_9x16(frame, layout, face, text, tag, accent) -> Image.Image:
    W, H = 1080, 1920
    canvas = background(background_src(frame, layout), W, H, accent)
    pw, ph = (960, 680) if layout == "split" else (960, 540)
    py = 345
    panel(canvas, hero_for(frame, layout, face, pw / ph), (60, py, 60 + pw, py + ph), accent)
    draw_text(canvas, text, (70, py + ph + 45, 1010, 1650), accent, align="center")
    if tag:
        pill(canvas, tag, (60, 250), accent, 40)
    return canvas


def center_crop(im: Image.Image, w: int, h: int) -> Image.Image:
    l, t = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((l, t, l + w, t + h))


def make(clip: Path, text: str | None, tag: str | None, at: float | None, layout: str | None, out: Path | None) -> dict:
    meta = read_json(clip.parent / "metadata.json", {}) or {}
    if not text:
        hook = (meta.get("script", {}) or {}).get("hook", "")
        text = " ".join(hook.split()[-4:]) or clip.parent.name.split("_", 1)[-1].replace("-", " ")
    layout, t, frame, face = pick(clip, at, layout or ((meta.get("render") or {}).get("layout") if (meta.get("render") or {}).get("layout") in ("split", "blur") else None))
    accent = accent_for(frame)
    out = out or clip.parent
    out.mkdir(parents=True, exist_ok=True)
    wide = build_16x9(frame, layout, face, text, tag, accent)
    tall = build_9x16(frame, layout, face, text, tag, accent)
    files = {"thumb_16x9.jpg": wide, "thumb_4x3.jpg": center_crop(wide, 1440, 1080),
             "cover_9x16.jpg": tall, "cover_3x4.jpg": center_crop(tall, 1080, 1440)}
    for name, im in files.items():
        im.save(out / name, quality=93, subsampling=0)
    info = {"clip": str(clip), "frame_at": round(t, 2), "layout": layout, "face_found": bool(face), "text": text,
            "files": {k: str(out / k) for k in files}}
    write_json(out / "thumbnail.json", info)
    return info


def cmd_make(a):
    global HERO_BOX
    if a.hero_box:
        HERO_BOX = tuple(float(v) for v in a.hero_box.split(","))
    emit(make(Path(a.clip), a.text, a.tag, a.at, a.layout, Path(a.out) if a.out else None))


def cmd_folder(a):
    res = []
    for clip in sorted(Path(a.output).glob("*/clip.mp4")):
        log(f"thumbnail: {clip.parent.name}")
        res.append(make(clip, None, a.tag, None, None, None))
    emit({"made": len(res), "clips": [{"clip": r["clip"], "text": r["text"], "layout": r["layout"]} for r in res]})


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("make"); s.add_argument("--clip", required=True); s.add_argument("--text"); s.add_argument("--tag")
    s.add_argument("--at", type=float); s.add_argument("--layout", choices=["split", "blur", "full"]); s.add_argument("--out")
    s.add_argument("--hero-box", help="blur layout: x0,y0,x1,y1 as fractions of the video band, e.g. 0.25,0.1,1,0.95")
    s.set_defaults(fn=cmd_make)
    s = sub.add_parser("folder"); s.add_argument("--output", required=True); s.add_argument("--tag")
    s.set_defaults(fn=cmd_folder)
    a = p.parse_args(); a.fn(a)


if __name__ == "__main__":
    main()
