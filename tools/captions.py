"""Designed caption styles (ASS) used by render.py. Fonts are free (SIL OFL) and live in assets/fonts/.

Styles (spec "style", default = settings "caption_style"):
  editorial  condensed heavy sans; the spoken word turns into a larger italic serif in the accent colour
  poster     chunky display face; words appear one by one, rising out of a blur as they are spoken
  kinetic    black italic condensed; the spoken word tilts, snaps level and gets an accent outline
  classic    the old look (handled by render.py)
The spec's "highlight" overrides a style's accent colour.
"""
from __future__ import annotations

from pathlib import Path

from render import H, W, ass_color, esc, mask_profanity, ts

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
BOLD, BLACK, SERIF, POSTER = "Barlow Condensed ExtraBold", "Barlow Condensed Black", "Instrument Serif", "Dela Gothic One"

STYLES = {
    # cap/hook = (font, size, italic); accent_font = (font, size, italic) for the emphasised word
    "editorial": {"accent": "#FF9F6B", "words": 3, "cap": (BOLD, 104, 0), "hot": (SERIF, 132, 1),
                  "hook": (BOLD, 112, 0), "hook_hot": (SERIF, 150, 1), "outline": 3, "shadow": 5},
    "poster": {"accent": "#C6FF3D", "words": 2, "cap": (POSTER, 70, 0), "hot": (POSTER, 76, 0),
               "hook": (POSTER, 72, 0), "hook_hot": (POSTER, 88, 0), "outline": 5, "shadow": 6},
    "kinetic": {"accent": "#38E1FF", "words": 3, "cap": (BLACK, 108, 1), "hot": (BLACK, 126, 1),
                "hook": (BLACK, 116, 1), "hook_hot": (BLACK, 146, 1), "outline": 4, "shadow": 6},
}


def _font(f: tuple) -> str:
    name, size, italic = f
    return f"\\fn{name}\\fs{size}\\i{italic}"


def _word(w: str, face: tuple, strip: bool = True) -> str:
    """Serif accent reads best in lower case, the sans/display faces in upper case. Hooks keep punctuation."""
    if strip:
        w = w.strip(",.?!\"")
    masked = mask_profanity(w.upper())
    if masked != w.upper():
        return esc(masked)
    return esc(w.lower() if face[0] == SERIF else w.upper())


def _hook(spec: dict, st: dict, accent: str, duration: float) -> list[str]:
    hook = (spec.get("hook") or "").strip()
    if not hook:
        return []
    end = ts(min(float(spec.get("hook_seconds", 3.0)), duration))
    hm = int(spec.get("hook_margin_v", 170))
    words = hook.split()
    hot_from = len(words) - 1
    if len(words) > 1 and not any(c.isalnum() for c in words[-1]):
        hot_from = len(words) - 2  # keep a lone "?" with the word before it
    anim = spec.get("hook_anim", "stagger")
    parts = []
    for i, w in enumerate(words):
        face = st["hook_hot"] if i >= hot_from else st["hook"]
        colour = accent if i >= hot_from else "&H00FFFFFF"
        move = ""
        if anim == "stagger":
            d = i * 110
            move = f"\\alpha&HFF&\\blur12\\t({d},{d + 170},\\alpha&H00&\\blur0.6)"
        parts.append(f"{{{_font(face)}\\c{colour}&{move}}}{_word(w, face, strip=False)}")
    lead = {
        "slide": f"{{\\an8\\move(-600,{hm},{W // 2},{hm},0,260)\\fad(0,220)}}",
        "bounce": "{\\fad(80,220)\\fscx70\\fscy70\\t(0,180,\\fscx108\\fscy108)\\t(180,300,\\fscx100\\fscy100)}",
        "pop": "{\\fad(120,220)\\fscx92\\fscy92\\t(0,160,\\fscx100\\fscy100)}",
    }.get(anim, "{\\fad(0,220)}")
    return [f"Dialogue: 3,{ts(0)},{end},Hook,,0,0,0,,{lead}{' '.join(parts)}"]


def _groups(words: list[dict], n: int) -> list[list[dict]]:
    out: list[list[dict]] = []
    for w in words:
        if (out and len(out[-1]) < n and w["start"] - out[-1][-1]["end"] <= 1.2
                and not out[-1][-1]["word"].rstrip().endswith((".", "?", "!", "…"))):
            out[-1].append(w)
        else:
            out.append([w])
    return out


def _captions(words: list[dict], spec: dict, name: str, st: dict, accent: str) -> list[str]:
    lines = []
    groups = _groups(words, max(1, int(spec.get("words_per_line", st["words"]))))
    for gi, g in enumerate(groups):
        g_end = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else g[-1]["end"] + 0.3
        g_end = min(g_end, g[-1]["end"] + 0.6)
        for wi, w in enumerate(g):
            start = w["start"]
            end = g[wi + 1]["start"] if wi + 1 < len(g) else g_end
            if end <= start:
                continue
            parts = []
            for wj, other in enumerate(g):
                hot = wj == wi
                face = st["hot"] if hot else st["cap"]
                if "*" in _word(other["word"], face):
                    face = st["cap"]  # masked words look odd in the large accent face
                tag = _font(face) + "\\c&H00FFFFFF&\\3c&H00101010&" + f"\\bord{st['outline']}\\frz0\\alpha&H00&\\blur0.6\\fscx100\\fscy100"
                if name == "editorial" and hot:
                    tag += f"\\c{accent}&\\fscx82\\fscy82\\blur5\\t(0,130,\\fscx100\\fscy100\\blur0.6)"
                elif name == "poster":
                    if wj > wi:
                        tag += "\\alpha&HFF&"  # keeps its space, so the line never jumps
                    elif hot:
                        tag += f"\\c{accent}&\\alpha&HFF&\\blur14\\fscy40\\t(0,150,\\alpha&H00&\\blur0.6\\fscy100)"
                elif name == "kinetic" and hot:
                    tag += f"\\3c{accent}&\\bord7\\frz7\\fscx86\\fscy86\\t(0,140,\\frz0\\fscx100\\fscy100)"
                parts.append(f"{{{tag}}}{_word(other['word'], face)}")
            enter = "{\\fad(70,0)}" if wi == 0 else ""
            lines.append(f"Dialogue: 0,{ts(start)},{ts(end)},Cap,,0,0,0,,{enter}{' '.join(parts)}")
    return lines


def build(words: list[dict], spec: dict, duration: float, name: str) -> str:
    st = STYLES[name]
    accent = ass_color(spec.get("highlight") or st["accent"])
    margin_v = int(H * (1 - spec.get("caption_y", 0.62)))
    hm = int(spec.get("hook_margin_v", 170))
    o, s = st["outline"], st["shadow"]
    cap_font, cap_size = st["cap"][0], st["cap"][1]
    ovl_font = POSTER if name == "poster" else BLACK
    head = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0",
        "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        f"Style: Cap,{cap_font},{cap_size},&H00FFFFFF,&H00FFFFFF,&H00101010,&H78000000,0,0,0,0,100,100,0,0,1,{o},{s},2,80,80,{margin_v},1",
        f"Style: Hook,{st['hook'][0]},{st['hook'][1]},&H00FFFFFF,&H00FFFFFF,&H00101010,&H64000000,0,0,0,0,100,100,0,0,1,{o + 2},{s + 2},8,70,70,{hm},1",
        f"Style: Ovl,{ovl_font},104,&H00FFFFFF,&H00FFFFFF,&H00101010,&H78000000,0,{0 if name == 'poster' else 1},0,0,100,100,1,0,1,6,6,5,60,60,0,1",
        f"Style: Card,{BOLD},56,&H00FFFFFF,&H00FFFFFF,&H00000000,&HB4000000,0,0,0,0,100,100,0,0,3,18,0,8,80,80,300,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    ev = _hook(spec, st, accent, duration)

    for item in spec.get("overlays") or []:
        if not item.get("text"):
            continue
        a, b = float(item.get("start", 0.0)), min(float(item.get("end", 2.5)), duration)
        if b <= a:
            continue
        y = int(H * float(item.get("y", 0.30)))
        colour = ass_color(item["color"]) if item.get("color") else accent
        base = f"\\an5\\fs{int(item.get('size', 92 if name == 'poster' else 136))}\\c{colour}&"
        x = W // 2
        move = {
            "rise": f"\\move({x},{y + 90},{x},{y},0,260)\\fad(160,200)\\blur8\\t(0,220,\\blur0.6)",
            "pop": f"\\pos({x},{y})\\fad(100,180)\\fscx70\\fscy70\\t(0,150,\\fscx110\\fscy110)\\t(150,260,\\fscx100\\fscy100)",
            "fade": f"\\pos({x},{y})\\fad(250,250)",
        }.get(item.get("anim", "slam"),
              f"\\pos({x},{y})\\fscx190\\fscy190\\frz-6\\alpha&HFF&\\t(0,150,\\fscx100\\fscy100\\frz-3\\alpha&H00&)\\fad(0,160)")
        ev.append(f"Dialogue: 2,{ts(a)},{ts(b)},Ovl,,0,0,0,,{{{base}{move}}}{esc(str(item['text']).upper())}")

    card = spec.get("context_card")
    if card and card.get("text"):
        a, b = float(card.get("start", 0.0)), min(float(card.get("end", 3.0)), duration)
        ev.append(f"Dialogue: 1,{ts(a)},{ts(b)},Card,,0,0,{int(card.get('margin_v', 300))},,{{\\fad(150,200)}}{esc(card['text'])}")

    if spec.get("captions", True) and words:
        ev += _captions(words, spec, name, st, accent)
    return "\n".join(head + ev) + "\n"
