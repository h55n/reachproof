"""Render the vertical launch video: 1080x1920, captions only, no voice.

Frames are drawn with PIL and encoded with ffmpeg. Every number and every line of
code shown here comes from the frozen run in results/ and the httpie path in
data/httpie/audit.json.
"""
from __future__ import annotations
import os
import subprocess
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FPS = 30
BG = (10, 12, 15)
INK = (232, 235, 239)
DIM = (140, 150, 162)
GREEN = (74, 222, 128)
GREEN_DIM = (20, 48, 31)
BLUE = (125, 211, 252)
RED = (248, 113, 113)

SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SANSB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONOB = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"

def f(path, size):
    return ImageFont.truetype(path, size)

H1 = f(SANSB, 78)
H2 = f(SANSB, 62)
BODY = f(SANS, 46)
BODYB = f(SANSB, 46)
MONOF = f(MONO, 38)
MONOBF = f(MONOB, 38)
SMALL = f(MONO, 32)
TINY = f(MONO, 29)


def canvas():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    # faint grid, phone-legible but not busy
    for x in range(0, W, 60):
        d.line([(x, 0), (x, H)], fill=(14, 17, 21))
    for y in range(0, H, 60):
        d.line([(0, y), (W, y)], fill=(14, 17, 21))
    return img, d


def wrap(d, text, font, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if d.textlength(trial, font=font) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def block(d, text, font, x, y, width, fill, alpha=255, lh=1.28):
    col = tuple(int(c * alpha / 255) for c in fill)
    for line in wrap(d, text, font, width):
        d.text((x, y), line, font=font, fill=col)
        y += int(font.size * lh)
    return y


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def fade(y0, t0, dur, t):
    return int(255 * ease((t - t0) / dur)) if t >= t0 else 0


def frame(t):
    img, d = canvas()

    # --- beat 1: the problem (0.0 - 3.2)
    if t < 3.4:
        a = fade(0, 0.0, 0.5, t)
        d.text((80, 640), "EVERY SCANNER SAYS", font=SMALL, fill=tuple(int(c * a / 255) for c in DIM))
        y = block(d, "a vulnerable package is in your tree.", H1, 80, 700, W - 160, INK, a)
        a2 = fade(0, 1.2, 0.5, t)
        block(d, "So you open a ticket. Or you ignore it.", BODY, 80, y + 90, W - 160, DIM, a2)

    # --- beat 2: the question (3.4 - 7.2)
    elif t < 7.4:
        a = fade(0, 3.4, 0.5, t)
        d.text((80, 640), "NONE OF THEM SAY", font=SMALL, fill=tuple(int(c * a / 255) for c in DIM))
        y = block(d, "whether the vulnerable function is reachable.", H1, 80, 700, W - 160, INK, a)
        a2 = fade(0, 4.8, 0.5, t)
        block(d, "That is a path question.", BODY, 80, y + 90, W - 160, GREEN, a2)

    # --- beat 3: the finding (7.4 - 10.0)
    elif t < 10.0:
        a = fade(0, 7.4, 0.4, t)
        d.text((80, 760), "httpie 0.9.9", font=MONOBF, fill=tuple(int(c * a / 255) for c in INK))
        d.text((80, 820), "ships requests, which bundles urllib3 1.19.1", font=MONOF,
               fill=tuple(int(c * a / 255) for c in DIM))
        a2 = fade(0, 8.3, 0.4, t)
        d.text((80, 940), "GHSA-pq67-6m6q-mj2v", font=MONOF, fill=tuple(int(c * a2 / 255) for c in RED))

    # --- beat 4: the path, hop by hop (10.0 - 19.0)
    else:
        hops = [
            ("httpie/client.py:38", "HTTPieHTTPAdapter.init_poolmanager", "CALLS  line 40", 0.0),
            ("requests/adapters.py:141", "HTTPAdapter.init_poolmanager", "CONSTRUCTS  line 158", 1.5),
            ("requests/packages/urllib3/poolmanager.py:83", "PoolManager", None, 3.0),
        ]
        y = 560
        for i, (path, sym, edge, delay) in enumerate(hops):
            a = fade(0, 10.0 + delay, 0.45, t)
            if a <= 0:
                continue
            last = i == len(hops) - 1
            accent = GREEN if last else BLUE
            # node dot + spine
            d.ellipse([80, y + 8, 100, y + 28], outline=tuple(int(c * a / 255) for c in accent), width=4)
            if i:
                d.line([(90, y - 70), (90, y + 8)], fill=tuple(int(c * a / 255) for c in (60, 84, 108)), width=3)
            d.text((124, y), sym, font=MONOBF if last else MONOF,
                   fill=tuple(int(c * a / 255) for c in (INK if last else INK)))
            d.text((124, y + 48), path, font=TINY, fill=tuple(int(c * a / 255) for c in accent))
            if edge:
                d.text((124, y + 86), edge, font=TINY, fill=tuple(int(c * a / 255) for c in DIM))
                y += 150
            else:
                y += 120

        a = fade(0, 13.6, 0.5, t)
        if a > 0:
            d.rounded_rectangle([80, 1180, 430, 1256], radius=12,
                                fill=tuple(int(c * a / 255) for c in GREEN_DIM),
                                outline=tuple(int(c * a / 255) for c in GREEN), width=3)
            d.text((110, 1200), "REACHABLE", font=MONOBF, fill=tuple(int(c * a / 255) for c in GREEN))
            block(d, "Two hops from the app's own code.", BODY, 462, 1200, W - 560, INK, a)

        a = fade(0, 15.0, 0.5, t)
        if a > 0:
            rows = [
                ("manifest scanner", "not in the tree", DIM),
                ("text search", "no match", DIM),
                ("reachproof", "2 hops, path quoted", GREEN),
            ]
            yy = 1350
            for who, say, col in rows:
                d.text((80, yy), who, font=SMALL, fill=tuple(int(c * a / 255) for c in (col if col is GREEN else DIM)))
                d.text((420, yy), say, font=SMALL, fill=tuple(int(c * a / 255) for c in col))
                yy += 56

    # --- beat 5: the corpus + where to go (19.0 - 22.5)
    a = fade(0, 19.0, 0.6, t)
    if a > 0:
        if t >= 19.0:
            img2, d2 = canvas()
            img, d = img2, d2
        d.text((80, 700), "327 findings", font=H2, fill=tuple(int(c * a / 255) for c in INK))
        d.text((80, 790), "101 dismissed with proof", font=H2, fill=tuple(int(c * a / 255) for c in INK))
        d.text((80, 880), "5 provable paths", font=H2, fill=tuple(int(c * a / 255) for c in GREEN))
        d.text((80, 1030), "Four real apps. HydraDB graph.", font=BODY, fill=tuple(int(c * a / 255) for c in DIM))
        d.text((80, 1090), "No account, no API key.", font=BODY, fill=tuple(int(c * a / 255) for c in DIM))
        a2 = fade(0, 20.4, 0.5, t)
        d.text((80, 1260), "h55n.github.io/reachproof", font=MONOBF,
               fill=tuple(int(c * a2 / 255) for c in BLUE))

    # quiet progress bar, phone-safe margins
    p = int((W - 160) * min(1.0, t / 22.5))
    d.rectangle([80, H - 150, 80 + p, H - 144], fill=(40, 52, 64))
    return img


def main():
    dur = 22.5
    n = int(dur * FPS)
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.join(here, "reachproof-launch.mp4")
    p = subprocess.Popen(
        ["/opt/instinct/media/bin/ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium",
         "-movflags", "+faststart", out],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for i in range(n):
        p.stdin.write(frame(i / FPS).tobytes())
    p.stdin.close()
    p.wait()
    print(out, os.path.getsize(out))


if __name__ == "__main__":
    main()
