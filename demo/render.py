"""Render the demo as a synthetic screencast: real command output, typed, with burned-in captions."""
from __future__ import annotations
import os, sys
from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720
FPS = 12
BG = (13, 17, 23)
FG = (201, 209, 217)
DIM = (139, 148, 158)
GREEN = (63, 185, 80)
BLUE = (88, 166, 255)
YELLOW = (210, 168, 255)
CAPBG = (0, 0, 0)
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONOB = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

def font(path, size):
    return ImageFont.truetype(path, size)

F = {"mono": font(MONO, 19), "monob": font(MONOB, 19), "big": font(MONOB, 34),
     "cap": font(SANS, 24), "capb": font(MONOB, 24), "small": font(SANS, 18)}

def base(caption: str, beat: str) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 46], fill=(22, 27, 34))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([18 + i * 26, 16, 34 + i * 26, 32], fill=c)
    d.text((120, 13), "reachproof  -  zsh", font=F["small"], fill=DIM)
    d.text((W - 20, 13), beat, font=F["small"], fill=DIM, anchor="ra")
    if caption:
        d.rectangle([0, H - 84, W, H], fill=CAPBG)
        d.text((40, H - 62), caption, font=F["cap"], fill=(240, 240, 240))
    return img

def draw_lines(img: Image.Image, lines: list[tuple[str, tuple]], start_y: int = 74, size: int = 19) -> None:
    d = ImageDraw.Draw(img)
    f = F["mono"] if size == 19 else font(MONO, size)
    y = start_y
    for text, colour in lines:
        d.text((34, y), text, font=f, fill=colour)
        y += int(size * 1.42)

def wrap(text: str, font, width: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if font.getlength(trial) <= width:
            cur = trial
        else:
            lines.append(cur); cur = w
    if cur:
        lines.append(cur)
    return lines

def card(title: str, lines: list[str], caption: str, beat: str) -> Image.Image:
    img = base(caption, beat)
    d = ImageDraw.Draw(img)
    y = 130
    for line in wrap(title, F["big"], W - 120):
        d.text((60, y), line, font=F["big"], fill=(240, 240, 240))
        y += 46
    y += 40
    for line in lines:
        colour = YELLOW if line.startswith("*") else FG
        d.text((60, y), line.lstrip("*"), font=F["monob"] if line.startswith("*") else F["mono"], fill=colour)
        y += 34
    return img

def frame(img: Image.Image, idx: int) -> None:
    img.save(f"/tmp/frames/f{idx:05d}.png")

def main() -> None:
    os.makedirs("/tmp/frames", exist_ok=True)
    for f in os.listdir("/tmp/frames"):
        os.remove(os.path.join("/tmp/frames", f))
    idx = 0
    plan = []

    # beat 1: problem card, 0-20s
    plan.append(("card", 15, {
        "title": "A scanner finds the package. It cannot tell you about the path.",
        "lines": ["every SCA tool:  bleach 2.0.0 is vulnerable in your tree",
                  "*the question nobody answers: can your code reach the function?",
                  "",
                  "that is a path question over packages, files, functions and calls",
                  "a vector index cannot answer a path question by construction"],
        "caption": "reachability, not presence"}))
    # beat 2: flasky path, 20-60s
    plan.append(("term", 35, {
        "cmd": "./reachproof audit --app flasky --advisory GHSA-8rfp-98v4-mmr6",
        "file": "demo/flasky.txt",
        "caption": "flasky: PUT /posts/{id} -> SQLAlchemy set listener -> bleach.clean"}))
    # beat 3: httpie vendored urllib3, 60-110s
    plan.append(("term", 45, {
        "cmd": "./reachproof audit --app httpie --advisory GHSA-pq67-6m6q-mj2v",
        "file": "demo/httpie.txt",
        "caption": "httpie: urllib3 is not a dependency, it is vendored inside requests"}))
    # beat 4: table + dismissals, 110-150s
    plan.append(("term", 22, {
        "cmd": "./reachproof dismissals --app flasky --list | head -9",
        "file": "demo/dismissals.txt",
        "caption": "327 findings, 101 dismissed with a proof attached"}))
    plan.append(("term", 20, {
        "cmd": "cat results/table.md",
        "file": "demo/table.md",
        "size": 15,
        "caption": "retrieval dismisses 166; 30 of 54 hand-checked were wrong"}))
    # beat 5: GTM, 150-170s
    plan.append(("card", 15, {
        "title": "Who pays",
        "lines": ["Head of AppSec who already buys a scanner and cannot justify",
                  "the findings they ignore.",
                  "",
                  "*we do not replace the scanner. we close its findings with evidence.",
                  "free CLI, GitHub App, $12 per repo per month, self-hosted for regulated"],
        "caption": "closure, not findings"}))
    # beat 6: close, 170-180s
    plan.append(("card", 18, {
        "title": "make eval",
        "lines": ["rebuilds every number from public data",
                  "*HydraDB is the graph database. SelfGraph builds the graph.",
                  "no account, no API key, no cloud"],
        "caption": "reproducible in one command"}))

    for kind, seconds, spec in plan:
        n = seconds * FPS
        if kind == "card":
            img = card(spec["title"], spec["lines"], spec["caption"], "")
            for _ in range(n):
                frame(img, idx); idx += 1
        else:
            text = open(spec["file"]).read().rstrip("\n").splitlines()
            prompt = [("$ " + spec["cmd"], GREEN)]
            typed = len(spec["cmd"]) + 2
            type_frames = min(n // 3, typed * 1)
            hold = n - type_frames
            for i in range(type_frames):
                shown = spec["cmd"][: max(1, int((i + 1) / type_frames * len(spec["cmd"])))]
                img = base(spec["caption"], "")
                draw_lines(img, [("$ " + shown, GREEN)], size=spec.get("size", 19))
                frame(img, idx); idx += 1
            pace = max(1, FPS // 5)          # five output lines a second, then hold
            for i in range(hold):
                shown_n = min(len(text), 1 + i // pace)
                lines = prompt + [(t, YELLOW if "-->'" in t or "-->" in t else FG) for t in text[:shown_n]]
                img = base(spec["caption"], "")
                draw_lines(img, lines, size=spec.get("size", 19))
                frame(img, idx); idx += 1
    print("frames", idx, "seconds", idx / FPS)

if __name__ == "__main__":
    main()
