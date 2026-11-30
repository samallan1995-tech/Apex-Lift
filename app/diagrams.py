"""Animated diagrams drawn frame-by-frame (no AI cost): stat, bars, steps, compare, brain."""
import math
import re
import subprocess

from PIL import Image, ImageDraw, ImageFont

BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BG, INK, SOFT = (250, 244, 232), (28, 36, 64), (110, 118, 140)
ACCENTS = [(250, 190, 50), (38, 166, 154), (239, 108, 90), (250, 190, 50), (92, 107, 192)]  # mustard, teal, coral


def _ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _font(path, size):
    return ImageFont.truetype(path, max(int(size), 10))


def _fit(draw, texts, path, size, width):
    """Largest font (up to size) where every word of every text fits in width."""
    size = int(size)
    while size > 14:
        f = _font(path, size)
        if all(draw.textlength(w, font=f) <= width for t in texts for w in str(t).split()):
            return f
        size -= 2
    return _font(path, size)


def _wrap(draw, text, font, width):
    words, lines, cur = str(text).split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if draw.textlength(test, font=font) <= width or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _title(d, W, H, text, u):
    if text:
        f = _font(BOLD, u * 0.075)
        for n, line in enumerate(_wrap(d, text, f, W * 0.86)[:2]):
            d.text((W / 2, H * 0.08 + n * u * 0.09), line, font=f, fill=INK, anchor="ma")


def _stat(d, W, H, s, t, u):
    raw = str(s.get("value", ""))
    m = re.search(r"[\d.,]+", raw)
    p = _ease(t / 1.2)
    shown = raw
    if m:
        num = float(m.group().replace(",", ""))
        dec = len(m.group().split(".")[1]) if "." in m.group() else 0
        cur = num * p
        txt = f"{cur:,.{dec}f}" if "," in m.group() else f"{cur:.{dec}f}"
        shown = raw[:m.start()] + txt + raw[m.end():]
    size = u * 0.28
    while size > 40 and d.textlength(raw.replace(",", ",") + "0", font=_font(BOLD, size)) > W * 0.84:
        size -= 6
    f = _font(BOLD, size)
    d.text((W / 2, H * 0.40), shown, font=f, fill=(250, 199, 40), anchor="mm", stroke_width=max(int(u * 0.008), 4),
           stroke_fill=INK)
    fl = _font(REG, u * 0.06)
    a = int(255 * _ease((t - 0.6) / 0.6))
    for n, line in enumerate(_wrap(d, s.get("label", ""), fl, W * 0.8)[:3]):
        d.text((W / 2, H * 0.58 + n * u * 0.075), line, font=fl, fill=INK + (a,), anchor="mm")


def _bars(d, W, H, s, t, u):
    items = (s.get("items") or [])[:5]
    if not items:
        return
    top = max(float(i.get("value", 0) or 0) for i in items) or 1
    x0, x1 = W * 0.08, W * 0.92
    y0, y1 = H * 0.24, H * 0.74
    gap = (y1 - y0) / len(items)
    label_w = W * (0.30 if W > 1.4 * H else 0.36)
    fl = _fit(d, [i.get("label", "") for i in items], BOLD, min(u * 0.05, gap * 0.38), label_w - u * 0.04)
    fv = _font(BOLD, min(u * 0.05, gap * 0.38))
    for n, it in enumerate(items):
        p = _ease((t - 0.25 * n) / 0.9)
        y = y0 + n * gap + gap * 0.15
        h = gap * 0.6
        lines = _wrap(d, it.get("label", ""), fl, label_w - u * 0.04)[:2]
        for k, line in enumerate(lines):
            d.text((x0, y + h / 2 + (k - (len(lines) - 1) / 2) * fl.size * 1.1), line, font=fl, fill=INK, anchor="lm")
        bx = x0 + label_w
        full = (x1 - bx - u * 0.12) * float(it.get("value", 0) or 0) / top
        d.rounded_rectangle((bx, y, bx + max(full * p, 4), y + h), radius=h / 4, fill=ACCENTS[n % 5], outline=INK,
                            width=4)
        if p > 0.95:
            d.text((bx + full * p + u * 0.015, y + h / 2), str(it.get("display", it.get("value", ""))),
                   font=fv, fill=INK, anchor="lm")


def _steps(d, W, H, s, t, u):
    items = (s.get("items") or [])[:5]
    y0, y1 = H * 0.24, H * 0.76
    gap = (y1 - y0) / max(len(items), 1)
    fs = _font(BOLD, min(u * 0.05, gap * 0.34))
    for n, it in enumerate(items):
        p = _ease((t - 0.5 * n) / 0.5)
        if p <= 0:
            continue
        y = y0 + n * gap + gap / 2
        x = W * 0.1 - (1 - p) * u * 0.2
        r = min(gap * 0.32, u * 0.05)
        d.ellipse((x - r, y - r, x + r, y + r), fill=ACCENTS[n % 5])
        d.text((x, y), str(n + 1), font=_font(BOLD, r * 1.1), fill=(255, 255, 255) if n % 5 in (1, 2, 4) else INK, anchor="mm")
        lines = _wrap(d, it, fs, W * 0.74)[:2]
        for k, line in enumerate(lines):
            d.text((x + r * 1.8, y + (k - (len(lines) - 1) / 2) * fs.size * 1.15), line, font=fs,
                   fill=INK + (int(255 * p),), anchor="lm")


def _compare(d, W, H, s, t, u):
    vertical = H > W
    cols = [(s.get("left_title", "Myth"), s.get("left", ""), (226, 75, 74)),
            (s.get("right_title", "Fact"), s.get("right", ""), (20, 20, 20))]
    for n, (head, body, col) in enumerate(cols):
        p = _ease((t - 0.7 * n) / 0.6)
        fb0 = _font(REG, u * 0.045)
        bw = (W * 0.84) if vertical else (W * 0.43)
        nlines = len(_wrap(d, body, fb0, bw * 0.86)[:5])
        bh = u * 0.14 + nlines * fb0.size * 1.25 + u * 0.05
        if vertical:
            top = H * 0.22 + n * (bh + u * 0.05)
            box = (W * 0.08, top, W * 0.92, top + bh)
        else:
            top = H * 0.5 - bh / 2
            box = (W * (0.06 + 0.45 * n), top, W * (0.06 + 0.45 * n) + bw, top + bh)
        off = (1 - p) * u * 0.15
        bx = (box[0], box[1] + off, box[2], box[3] + off)
        if p <= 0:
            continue
        d.rounded_rectangle(bx, radius=u * 0.03, fill=(255, 255, 255), outline=col, width=max(int(u * 0.008), 3))
        fh, fb = _font(BOLD, u * 0.06), fb0
        d.text(((bx[0] + bx[2]) / 2, bx[1] + u * 0.04), str(head).upper(), font=fh, fill=col, anchor="ma")
        for k, line in enumerate(_wrap(d, body, fb, (bx[2] - bx[0]) * 0.86)[:5]):
            d.text(((bx[0] + bx[2]) / 2, bx[1] + u * 0.14 + k * fb.size * 1.25), line, font=fb, fill=INK, anchor="ma")


# rough spots on a side-view brain (facing left), in brain-box units 0..1
REGIONS = {"prefrontal": (0.18, 0.40), "frontal": (0.30, 0.25), "motor": (0.45, 0.15), "parietal": (0.62, 0.20),
           "occipital": (0.86, 0.42), "temporal": (0.45, 0.62), "cerebellum": (0.78, 0.78),
           "brainstem": (0.62, 0.92), "amygdala": (0.40, 0.58), "hippocampus": (0.50, 0.58),
           "hypothalamus": (0.42, 0.52), "thalamus": (0.50, 0.45), "broca": (0.28, 0.52), "wernicke": (0.62, 0.50),
           "visual": (0.86, 0.42), "reward": (0.36, 0.50), "striatum": (0.42, 0.42), "insula": (0.38, 0.48)}


def _region(name):
    n = name.lower()
    for k, pos in REGIONS.items():
        if k in n:
            return pos
    return REGIONS["frontal"]


def _brain(d, W, H, s, t, u):
    vertical = H > W * 0.8
    bw = W * (0.62 if vertical else 0.42)
    bh = bw * 0.72
    bx = W * (0.19 if vertical else 0.08)
    by = H * (0.17 if vertical else 0.22)
    pink, line = (255, 236, 214), (28, 36, 64)
    d.ellipse((bx, by, bx + bw, by + bh * 0.85), fill=pink, outline=line, width=4)
    d.ellipse((bx + bw * 0.62, by + bh * 0.62, bx + bw * 0.95, by + bh * 0.92), fill=(240, 240, 240), outline=line, width=4)
    d.rounded_rectangle((bx + bw * 0.56, by + bh * 0.75, bx + bw * 0.66, by + bh * 1.05), radius=12, fill=(240, 240, 240),
                        outline=line, width=4)
    for k in range(5):  # a few folds
        cx = bx + bw * (0.2 + 0.15 * k)
        d.arc((cx - bw * 0.08, by + bh * 0.1, cx + bw * 0.08, by + bh * 0.5), 200, 340, fill=line, width=3)
    regions = (s.get("regions") or [])[:3]
    lx = bx + bw + u * 0.06 if not vertical else W * 0.1
    fn = _fit(d, [r.get("name", "") for r in regions], BOLD, u * 0.045, (W - lx - u * 0.04) / 2)
    fd = _font(REG, u * 0.036)
    for n, rg in enumerate(regions):
        p = _ease((t - 0.6 * n) / 0.5)
        if p <= 0:
            continue
        rx, ry = _region(rg.get("name", ""))
        px, py = bx + rx * bw, by + ry * bh
        pulse = 1 + 0.15 * math.sin(t * 5 + n)
        r = u * 0.035 * pulse * p
        col = (250, 199, 40)
        d.ellipse((px - r, py - r, px + r, py + r), fill=col, outline=INK, width=3)
        ly = (by + n * u * 0.14) if not vertical else (by + bh * 1.08 + u * 0.03 + n * u * 0.1)
        if not vertical:
            d.line((px, py, lx - u * 0.02, ly + fn.size / 2), fill=INK, width=3)
        d.text((lx, ly), str(rg.get("name", "")), font=fn, fill=INK + (int(255 * p),))
        d.text((lx, ly + fn.size * 1.2), str(rg.get("note", ""))[:48], font=fd, fill=INK + (int(255 * p),))


KINDS = {"stat": _stat, "bars": _bars, "steps": _steps, "compare": _compare, "brain": _brain}


def frame(spec, W, H, t):
    if H > W * 1.2:  # tall Short: draw in the top part so the subtitles never cover the diagram
        im = Image.new("RGB", (W, H), BG)
        im.paste(frame(spec, W, int(H * 0.56), t), (0, int(H * 0.03)))
        return im
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im, "RGBA")
    u = min(W, H) if H > W else H
    kind = KINDS.get(str(spec.get("type", "")).lower(), _steps)
    if kind is not _stat:
        _title(d, W, H, spec.get("title", ""), u)
    kind(d, W, H, spec, t, u)
    return im


def render(spec, out, W, H, frames, fps=30):
    """Write an mp4 of the animated diagram. Animation plays in ~3s, then holds still."""
    p = subprocess.Popen(["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
                          "-i", "-", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-pix_fmt", "yuv420p", out],
                         stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    last, still_after = None, 3.6 if spec.get("type") != "brain" else 1e9  # brain keeps pulsing
    for i in range(frames):
        t = i / fps
        if last is None or t < still_after:
            last = frame(spec, W, H, t).tobytes()
        p.stdin.write(last)
    p.stdin.close()
    err = p.stderr.read().decode()[-800:]
    if p.wait():
        raise RuntimeError(f"diagram render failed: {err}")
    return out


def brain_overlay(img_bytes, spec, vertical=False):
    """Put the title and region labels (yellow tags) on an AI-drawn brain picture."""
    import io
    im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    W, H = (1080, 1920) if vertical else (1920, 1080)
    sc = max(W / im.width, H / im.height)
    im = im.resize((int(im.width * sc) + 1, int(im.height * sc) + 1))
    im = im.crop(((im.width - W) // 2, (im.height - H) // 2, (im.width - W) // 2 + W, (im.height - H) // 2 + H))
    d = ImageDraw.Draw(im)
    u = min(W, H)
    _title(d, W, H, spec.get("title", ""), u)
    regs = (spec.get("regions") or [])[:3]
    fn, fd = _font(BOLD, u * 0.05), _font(REG, u * 0.038)
    y = H * (0.62 if vertical else 0.30)
    for r in regs:
        name, note = str(r.get("name", "")), str(r.get("note", ""))[:40]
        tw = max(d.textlength(name, font=fn), d.textlength(note, font=fd)) + u * 0.06
        x = (W - tw) / 2 if vertical else W * 0.94 - tw
        bh = fn.size * 1.3 + fd.size * 1.4 + u * 0.03
        d.rounded_rectangle((x, y, x + tw, y + bh), radius=u * 0.02, fill=(250, 199, 40), outline=INK, width=4)
        d.text((x + u * 0.03, y + u * 0.015), name, font=fn, fill=INK)
        d.text((x + u * 0.03, y + u * 0.015 + fn.size * 1.3), note, font=fd, fill=INK)
        y += bh + u * 0.03
    out = io.BytesIO()
    im.save(out, "JPEG", quality=92)
    return out.getvalue()
