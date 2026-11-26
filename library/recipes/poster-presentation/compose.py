"""SDS 321 final video: poster on the left (Ken Burns to each section), webcam on the right, research cards, number
badges, Huddle cutaway, lower-third and captions cued to the words, as in docs/SDS321_Video_Script_and_Editor_Brief.md.

  python3 work/build/compose.py [--poster PNG] [--music FILE] [--out out/SDS321_final.mp4] [--preview SECONDS]

Frames are drawn here (numpy/PIL) and piped to ffmpeg; voice (and music, when given) are mixed in the same encode."""
from __future__ import annotations

import argparse, json, math, re, subprocess, sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FPS, W, H = 30, 1920, 1080
BG = (0xFF, 0xF3, 0xE8)
ORANGE = (0xBF, 0x57, 0x00)
AREA = (20, 20, 1560, 1040)                      # poster area x, y, w, h (3:2)
CAM = (1600, 340, 300, 400)                      # webcam box in the right column
SLOT = (1590, 20, 320, 300)                      # context slot above the webcam
BOLD = "/usr/share/fonts/opentype/inter/Inter-Bold.otf"
XBOLD = "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf"
SEMI = "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf"
B = Path("work/build")


def font(path, size): return ImageFont.truetype(path, size)


def ease(x): x = min(max(x, 0.0), 1.0); return x * x * (3 - 2 * x)


def rgba(im: Image.Image) -> np.ndarray: return np.asarray(im.convert("RGBA"), dtype=np.uint8)


def paste(frame: np.ndarray, src: np.ndarray, x: int, y: int, alpha: float = 1.0):
    """Alpha-composite an RGBA array onto the RGB frame at (x, y), clipped to the frame."""
    if alpha <= 0.003: return
    h, w = src.shape[:2]
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
    if x1 <= x0 or y1 <= y0: return
    s = src[y0 - y:y1 - y, x0 - x:x1 - x]
    a = (s[..., 3:4].astype(np.float32) / 255.0) * alpha
    reg = frame[y0:y1, x0:x1].astype(np.float32)
    frame[y0:y1, x0:x1] = (reg * (1 - a) + s[..., :3].astype(np.float32) * a).astype(np.uint8)


def rounded_mask(w, h, r) -> np.ndarray:
    m = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * 4 - 1, h * 4 - 1], r * 4, fill=255)
    return np.asarray(m.resize((w, h), Image.LANCZOS))


def framed(img: Image.Image, w, h, r=16, border=4, shadow=False) -> np.ndarray:
    """An image in a rounded #BF5700 frame (optionally with a soft drop shadow), as RGBA."""
    img = img.convert("RGB").resize((w - 2 * border, h - 2 * border), Image.LANCZOS)
    pad = 26 if shadow else 0
    out = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    if shadow:
        sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([pad, pad + 8, pad + w, pad + h + 8], r, fill=(0, 0, 0, 90))
        out = Image.alpha_composite(out, sh.filter(ImageFilter.GaussianBlur(12)))
    box = Image.new("RGBA", (w, h), ORANGE + (255,))
    inner = img.convert("RGBA"); inner.putalpha(Image.fromarray(rounded_mask(w - 2 * border, h - 2 * border, max(r - border, 2))))
    box.alpha_composite(inner, (border, border))
    box.putalpha(Image.fromarray(rounded_mask(w, h, r)))
    out.alpha_composite(box, (pad, pad))
    return rgba(out)


def card_rgba(path: Path, width=700) -> np.ndarray:
    im = Image.open(path).convert("RGBA")
    h = round(width * im.height / im.width)
    im = im.resize((width, h), Image.LANCZOS)
    pad = 28
    out = Image.new("RGBA", (width + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([pad, pad + 10, pad + width, pad + h + 10], 18, fill=(0, 0, 0, 95))
    out = Image.alpha_composite(out, sh.filter(ImageFilter.GaussianBlur(13)))
    m = Image.fromarray(rounded_mask(width, h, 18)); im.putalpha(Image.fromarray(np.minimum(np.asarray(im.getchannel("A")), np.asarray(m))))
    out.alpha_composite(im, (pad, pad))
    return rgba(out)


def pill(text, size, fg=(255, 255, 255), bg=ORANGE, padx=18, pady=9, fnt=BOLD) -> np.ndarray:
    f = font(fnt, size)
    l, t, r, b = f.getbbox(text)
    w, h = r - l + 2 * padx, (b - t) + 2 * pady
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], h // 2 if size < 30 else 14, fill=bg + (255,))
    d.text((padx - l, pady - t), text, font=f, fill=fg)
    return rgba(im)


def caption_rgba(text, size=40, maxw=1300, stroke=3) -> np.ndarray:
    """White words with a dark outline, centred, up to 2 lines. Each word is drawn on its own with a real gap: the
    outline otherwise eats the spaces and the words run together."""
    f = font(BOLD, size)
    gap = f.getlength(" ") + 2 * stroke + 2
    words, lines, cur, curw = text.split(), [], [], 0.0
    for w in words:
        ww = f.getlength(w)
        if cur and curw + gap + ww > maxw: lines.append(cur); cur, curw = [], 0.0
        curw += (gap if cur else 0) + ww; cur.append(w)
    lines.append(cur)
    widths = [sum(f.getlength(w) for w in l) + gap * (len(l) - 1) for l in lines]
    lh = int(size * 1.25)
    wmax = int(max(widths)) + 4 * stroke
    im = Image.new("RGBA", (wmax, lh * len(lines) + 4 * stroke), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, (l, lw) in enumerate(zip(lines, widths)):
        x = (wmax - lw) / 2
        for w in l:
            d.text((x, 2 * stroke + i * lh), w, font=f, fill="white", stroke_width=stroke, stroke_fill=(15, 15, 15))
            x += f.getlength(w) + gap
    return rgba(im)


# ---------------------------------------------------------------------------------------------------------------------
def norm(t): return re.sub(r"[^a-z0-9$%,]", "", t.lower()).strip(",")


class Timeline:
    def __init__(self, tl):
        self.words, self.duration, self.takes = tl["words"], tl["duration"], tl["takes"]

    def at(self, take: int, phrase: str, nth: int = 0) -> float:
        """Start time of the first word of `phrase` (said in `take`)."""
        want = [norm(x) for x in phrase.split()]
        ws = [w for w in self.words if w["take"] == take]
        hits = [i for i in range(len(ws) - len(want) + 1) if all(norm(ws[i + j]["text"]) == want[j] for j in range(len(want)))]
        if len(hits) <= nth: raise SystemExit(f"cue not found in take {take + 1}: {phrase!r}")
        return ws[hits[nth]]["start"]


def view_for(sec, side=None):
    """View rect (x, y, w): the poster window shown in the area, fitting section `sec` (zoom <= 2.2x). With a card on
    `side` ('left'/'right'), the section is placed in the other half, so the card never covers it."""
    x, y, w, h = sec
    if side == "right": T = (0.03, 0.06, 0.49, 0.77)       # section in the left half, card top-right
    elif side == "left": T = (0.48, 0.06, 0.49, 0.77)
    else: T = (0.08, 0.05, 0.84, 0.78)                     # bottom stays clear for the captions
    vw = min(1.0, max(w / T[2], h / T[3], 1 / 2.2))
    vx = x - T[0] * vw - (T[2] * vw - w) / 2
    vy = y - T[1] * vw - (T[3] * vw - h) / 2
    return (min(max(vx, 0.0), 1 - vw), min(max(vy, 0.0), 1 - vw), vw)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--poster", default=str(B / "poster_placeholder.png"))
    ap.add_argument("--music", default=None)
    ap.add_argument("--out", default="out/SDS321_final.mp4")
    ap.add_argument("--preview", type=float, default=None, help="render only this many seconds")
    ap.add_argument("--stills", default=None, help="comma-separated times: write PNG frames instead of a video")
    a = ap.parse_args()

    T = Timeline(json.load(open(B / "timeline.json")))
    sections = {k: v for k, v in json.load(open(B / "sections.json")).items() if not k.startswith("_")}
    dur = T.duration
    cards_dir = Path("broll/cards")

    # ---- cues (times in output seconds) -----------------------------------------------------------------------------
    t1, t2, t3, t4, t5 = (t["start"] for t in T.takes)
    huddle = T.at(0, "Huddle")
    cards = []                                   # [start, hold, rgba, name]

    def card(name, start, hold, img=None):
        im = img if img is not None else card_rgba(cards_dir / name)
        if cards and start < cards[-1][0] + cards[-1][1] + 0.35:           # one at a time
            start = cards[-1][0] + cards[-1][1] + 0.35
        cards.append([start, hold, im, name])
        return start

    huddle_img = Image.open("broll/huddle/huddle_box.jpg")
    tag_end = huddle + 2.5
    card("huddle_box (photo)", tag_end + 0.1, 3.0, framed(huddle_img, 560, 420, r=18, border=5, shadow=True))
    card("02_huddle_to_markets.png", T.at(0, "how markets price risk"), 3.5)
    card("01_sp500_history.png", T.at(0, "especially the stock market"), 3.0)
    card("03_var_definition.png", T.at(1, "worst year out of"), 3.5)
    card("04_clt_formula.png", T.at(2, "close to normal"), 3.5)
    c5 = card("05_monte_carlo_paths.png", T.at(2, "100,000 years"), 4.0)
    # 06_how_many_runs: the "number of runs" line wasn't said, so it's skipped (as the brief says)
    c7 = card("07_crash_months.png", T.at(3, "seven times in fifty years"), 4.0)
    c8 = card("08_covariance.png", T.at(3, "covariance term"), 3.5)
    c9 = card("09_time_horizon.png", T.at(4, "ten years"), 3.5)
    last_card_end = max(c[0] + c[1] for c in cards)
    assert last_card_end + 0.3 <= dur - 3.0, "a card would be on screen in the last 3 s"

    # poster moves: (time, section or None for the full poster); a card colliding with a zoom goes first
    # Each card sits in the top corner opposite the zoomed section, and while it's up the section moves into the other
    # half, so a card and a zoom can start on the same words without the card covering it (the brief's collision rule
    # would otherwise leave Figure 4 under 2 s on screen).
    zooms = [(0.0, None), (T.takes[0]["pause_after"] + 0.4, "intro"), (T.at(1, "chance"), "keyresults"),
             (T.at(2, "Central Limit Theorem"), "proof24"), (T.at(2, "100,000 years"), "fig2"),
             (T.at(3, "10% drop"), "fig1"), (T.at(3, "covariance"), "proof5"),
             (T.at(4, "ten years"), "fig4"), (T.at(4, "learned"), "conclusion"), (dur - 2.0, None)]
    zooms.sort()

    views = []                                   # (time, view, section rect or None, card side)
    for i, (t, sec) in enumerate(zooms):
        tend = zooms[i + 1][0] if i + 1 < len(zooms) else dur
        if sec is None:
            views.append((t, (0.0, 0.0, 1.0), None, "right")); continue
        r = sections[sec]
        side = "right" if r[0] + r[2] / 2 < 0.5 else "left"
        up = lambda u: any(c[0] - 0.3 <= u <= c[0] + c[1] + 0.3 for c in cards)
        views.append((t, view_for(r, side if up(t) else None), r, side))
        for c in cards:                          # shift aside when a card arrives, back to centre when it leaves
            c0, c1 = c[0] - 0.3, c[0] + c[1] + 0.3
            if t < c0 < tend - 0.8 and not up(c0 - 0.05):
                views.append((c0, view_for(r, side), r, side))
            if t < c1 < tend - 1.2 and not up(c1 + 0.05):
                views.append((c1, view_for(r, None), r, side))
    views.sort(key=lambda v: v[0])

    badges = []                                  # [start, rgba]
    def badge(text, start, same_as=None):
        if same_as and any(c[3] == same_as and c[0] <= start <= c[0] + c[1] + 0.3 for c in cards): return   # that card shows it
        badges.append([start, pill(text, 34, padx=22, pady=14, fnt=XBOLD)])
    badge("25% (CLT)", T.at(2, "25%"))
    badge("23% (simulation)", T.at(2, "23%"))
    badge("$2,436 loss in a 1-in-20 year", T.at(2, "$2,400"))
    badge("7 crashes vs 0.5 expected", T.at(3, "seven times"), same_as="07_crash_months.png")
    badge("≈ $3,000", T.at(3, "$3,000"))
    badge("< 2% over 10 years", T.at(4, "2%"), same_as="09_time_horizon.png")

    # captions: phrases of up to ~9 words, broken at punctuation and between takes
    chunks, cur = [], []
    for i, w in enumerate(T.words):
        cur.append(w)
        nxt = T.words[i + 1] if i + 1 < len(T.words) else None
        end_here = (nxt is None or nxt["take"] != w["take"] or (w["text"][-1] in ".?!:" and len(cur) >= 3)
                    or (w["text"][-1] == "," and len(cur) >= 5) or len(cur) >= 9)
        if end_here: chunks.append(cur); cur = []
    caps = []
    for j, c in enumerate(chunks):
        start = c[0]["start"]
        end = min(chunks[j + 1][0]["start"] if j + 1 < len(chunks) else dur, c[-1]["end"] + 0.6)
        caps.append((start, max(end, start + 0.6), caption_rgba(" ".join(w["text"] for w in c))))

    # static pieces
    poster = cv2.cvtColor(cv2.imread(a.poster, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
    ph, pw = poster.shape[:2]
    lower = pill("Ayan Bhardwaj · SDS 321 Final Project", 34, padx=24, pady=14)
    tag = pill("Huddle: a prediction market app I built", 30, padx=22, pady=12)
    name = pill("Ayan Bhardwaj", 22, padx=20, pady=9)
    slot_img = framed(huddle_img, SLOT[2], 240, r=16, border=4)
    cam_mask = rounded_mask(CAM[2], CAM[3], 16).astype(np.float32)[..., None] / 255.0
    cam_border = Image.new("RGBA", (CAM[2] + 8, CAM[3] + 8), (0, 0, 0, 0))
    ImageDraw.Draw(cam_border).rounded_rectangle([0, 0, CAM[2] + 7, CAM[3] + 7], 20, fill=ORANGE + (255,))
    cam_border = rgba(cam_border)
    base = np.zeros((H, W, 3), np.uint8); base[:] = BG
    paste(base, cam_border, CAM[0] - 4, CAM[1] - 4)
    paste(base, name, CAM[0] + CAM[2] // 2 - name.shape[1] // 2, CAM[1] + CAM[3] + 16)

    def view_at(t):
        """The poster window at time t: each move eases over 0.8 s from where the last one ended."""
        cur = views[0][1]
        for i, (tv, v, *_r) in enumerate(views):
            if t < tv: break
            k = ease((t - tv) / 0.8)
            prev = cur
            cur = tuple(p + (q - p) * k for p, q in zip(prev, v)) if k < 1 else v
        return cur

    def active_view(t):
        cur = views[0]
        for v in views:
            if t >= v[0]: cur = v
        return cur

    cache = {"key": None, "img": None}
    def poster_layer(v):
        key = tuple(round(x, 5) for x in v)
        if cache["key"] != key:
            vx, vy, vw = v
            x0, y0 = vx * pw, vy * ph
            M = np.array([[AREA[2] / (vw * pw), 0, -x0 * AREA[2] / (vw * pw)], [0, AREA[3] / (vw * ph), -y0 * AREA[3] / (vw * ph)]], np.float32)
            interp = cv2.INTER_AREA if vw * pw > AREA[2] else cv2.INTER_LANCZOS4      # zooms enlarge a 2000-px poster
            cache["img"] = cv2.warpAffine(poster, M, (AREA[2], AREA[3]), flags=interp, borderMode=cv2.BORDER_REPLICATE)
            cache["key"] = key
        return cache["img"]

    def on_screen(r, v):
        vx, vy, vw = v
        return (AREA[0] + (r[0] - vx) / vw * AREA[2], AREA[1] + (r[1] - vy) / vw * AREA[3],
                r[2] / vw * AREA[2], r[3] / vw * AREA[3])

    area_mask = rounded_mask(AREA[2], AREA[3], 14).astype(np.float32)[..., None] / 255.0

    n_frames = int(round((a.preview or dur) * FPS))
    times = [float(x) for x in a.stills.split(",")] if a.stills else None
    face = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(B / "face.mp4"), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                            stdout=subprocess.PIPE)
    fsize = CAM[2] * CAM[3] * 3
    enc = None
    if not times:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               "-i", str(B / "voice.wav")]
        amap = "1:a"
        if a.music:
            T.music_db = music_gain(a.music, dur)            # about -31 LUFS in the pauses, -6 dB more under the voice
            print(f"music gain {T.music_db:+.1f} dB", file=sys.stderr)
            cmd += ["-i", a.music, "-filter_complex", music_graph(T, dur)]
            amap = "[mix]"
        cmd += ["-map", "0:v", "-map", amap, "-t", f"{n_frames / FPS:.3f}", "-c:v", "libx264", "-preset", "slow", "-b:v", "10M",
                "-maxrate", "12M", "-bufsize", "20M", "-pix_fmt", "yuv420p", "-profile:v", "high", "-r", str(FPS),
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", a.out]
        enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    report = {"cards": [(c[3], round(c[0], 2), c[1]) for c in cards], "badges": [round(b[0], 2) for b in badges],
              "views": [(round(v[0], 2), v[2] is not None and [k for k, r in sections.items() if r == v[2]][0], v[3]) for v in views]}
    print(json.dumps(report), file=sys.stderr)
    want = set(int(round(t * FPS)) for t in times) if times else None
    last = max(want) if want else n_frames - 1
    for n in range(last + 1):
        t = n / FPS
        raw = face.stdout.read(fsize)
        camf = np.frombuffer(raw, np.uint8).reshape(CAM[3], CAM[2], 3) if len(raw) == fsize else None
        if want is not None and n not in want: continue
        fr = base.copy()
        v = view_at(t)
        pl = poster_layer(v)
        reg = fr[AREA[1]:AREA[1] + AREA[3], AREA[0]:AREA[0] + AREA[2]].astype(np.float32)
        fr[AREA[1]:AREA[1] + AREA[3], AREA[0]:AREA[0] + AREA[2]] = (reg * (1 - area_mask) + pl.astype(np.float32) * area_mask).astype(np.uint8)
        # outline around the zoomed section, once the move has settled
        tv, vv, sec, side = active_view(t)
        if sec is not None and t >= tv + 0.8:
            al = ease((t - tv - 0.8) / 0.4)
            x, y, w, h = on_screen(sec, vv)
            ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(ov).rounded_rectangle([x - 8, y - 8, x + w + 8, y + h + 8], 14, outline=ORANGE + (int(255 * al),), width=4)
            o = np.asarray(ov); ys, xs = np.nonzero(o[..., 3])
            if len(ys):
                y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
                paste(fr, o[y0:y1, x0:x1], x0, y0)
        # lower-third 0:01-0:04
        if 1.0 <= t <= 4.0:
            al = ease((t - 1.0) / 0.3) * ease((4.0 - t) / 0.3)
            paste(fr, lower, AREA[0] + 28, AREA[1] + AREA[3] - 230 + int((1 - ease((t - 1.0) / 0.3)) * 20), al)
        # Huddle tag over the poster, and pictures in the context slot above the webcam
        if huddle <= t <= tag_end:
            al = ease((t - huddle) / 0.3) * ease((tag_end - t) / 0.3)
            paste(fr, tag, AREA[0] + 28, AREA[1] + AREA[3] - 230, al)          # lower-left, clear of the poster's title
        if huddle <= t <= huddle + 3.6:
            al = ease((t - huddle) / 0.3) * ease((huddle + 3.6 - t) / 0.3)
            paste(fr, slot_img, SLOT[0], SLOT[1] + (SLOT[3] - slot_img.shape[0]) // 2, al)
        # research cards: top corner opposite the section being shown
        for c in cards:
            s0, hold, im = c[0], c[1], c[2]
            if not (s0 <= t <= s0 + hold + 0.3): continue
            k_in = ease((t - s0) / 0.3); k_out = 1 - ease((t - s0 - hold) / 0.3) if t > s0 + hold else 1.0
            sc = 0.94 + 0.06 * k_in
            img = im if sc >= 0.999 else cv2.resize(im, (int(im.shape[1] * sc), int(im.shape[0] * sc)), interpolation=cv2.INTER_AREA)
            side_now = active_view(s0)[3]
            x = AREA[0] + AREA[2] - img.shape[1] - 4 if side_now == "right" else AREA[0] + 4
            paste(fr, img, x, AREA[1] + 2 - int((1 - k_in) * 18), k_in * k_out)
        # number badges: lower corner on the card side, above the captions
        for b0, im in badges:
            if not (b0 <= t <= b0 + 1.8): continue
            k_in = ease((t - b0) / 0.25); k_out = 1 - ease((t - b0 - 1.5) / 0.3) if t > b0 + 1.5 else 1.0
            sc = 0.85 + 0.15 * k_in
            img = cv2.resize(im, (int(im.shape[1] * sc), int(im.shape[0] * sc)), interpolation=cv2.INTER_AREA) if sc < 0.999 else im
            side_now = active_view(t)[3]
            x = AREA[0] + AREA[2] - img.shape[1] - 30 if side_now == "right" else AREA[0] + 30
            paste(fr, img, x, AREA[1] + AREA[3] - 250 + (im.shape[0] - img.shape[0]) // 2, k_in * k_out)
        # captions: bottom-centre of the poster area
        for c0, c1, im in caps:
            if c0 <= t < c1:
                paste(fr, im, AREA[0] + AREA[2] // 2 - im.shape[1] // 2, AREA[1] + AREA[3] - im.shape[0] - 18)
                break
        # webcam
        if camf is not None:
            reg = fr[CAM[1]:CAM[1] + CAM[3], CAM[0]:CAM[0] + CAM[2]].astype(np.float32)
            fr[CAM[1]:CAM[1] + CAM[3], CAM[0]:CAM[0] + CAM[2]] = (reg * (1 - cam_mask) + camf.astype(np.float32) * cam_mask).astype(np.uint8)
        if times:
            Image.fromarray(fr).save(B / f"still_{n / FPS:06.2f}.png")
        else:
            enc.stdin.write(fr.tobytes())
        if n % 300 == 0: print(f"  frame {n}/{last + 1}", file=sys.stderr, flush=True)
    face.stdout.close(); face.kill()
    if enc:
        enc.stdin.close(); enc.wait()
        if enc.returncode: raise SystemExit("encode failed")


def music_gain(path, dur, target=-31.0):
    """dB that brings the opening `dur` seconds of the track to `target` LUFS."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-t", f"{dur:.2f}", "-i", path, "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    i = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r)[-1])
    return target - i


def music_graph(T, dur):
    """Music faint under the voice (about -30 LUFS, 20+ dB below it), a further -5 dB while speaking, 1.5 s fade in,
    2.5 s fade out. Speaking spans come from the word times."""
    spans, cur = [], None
    for w in T.words:
        if cur and w["start"] - cur[1] < 0.6: cur[1] = w["end"]
        else:
            if cur: spans.append(cur)
            cur = [w["start"], w["end"]]
    spans.append(cur)
    on = "+".join(f"between(t,{a - 0.15:.2f},{b + 0.25:.2f})" for a, b in spans)
    return (f"[2:a]atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
            f"volume={T.music_db:.2f}dB,volume='if(gt({on},0),0.5,1)':eval=frame,"
            f"afade=t=in:d=1.5,afade=t=out:st={dur - 2.5:.3f}:d=2.5[mus];"
            f"[1:a][mus]amix=inputs=2:duration=first:normalize=0[mix]")


if __name__ == "__main__":
    main()
