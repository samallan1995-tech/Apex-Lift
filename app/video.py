"""Glue voice + pictures + captions into a finished video, and make the thumbnail."""
import os
import subprocess
import textwrap

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FPS = 30


def _run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"ffmpeg failed: {p.stderr[-1500:]}")


def scene_times(scenes, words, total):
    """Work out when each scene starts/ends from the voice's word timings."""
    times, idx = [], 0
    for sc in scenes:
        n = len(sc["narration"].split())
        start = words[idx][1] if idx < len(words) else total
        idx += n
        times.append(start)
    times[0] = 0.0
    ends = times[1:] + [total]
    return [(s, max(e - s, 0.5)) for s, e in zip(times, ends)]


def _ass_time(t):
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def captions(words, path, vertical, callouts=()):
    """Big, bold, centred captions a few words at a time (the TikTok/Shorts look)."""
    w, h = (1080, 1920) if vertical else (1920, 1080)
    size, chunk, margin = (84, 4, 640) if vertical else (66, 6, 70)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Sans,{size},&H00141414,&H00141414,&H0028C7FA,&H0028C7FA,1,0,0,0,100,100,0,0,3,14,0,2,80,80,{margin},1
Style: Pop,DejaVu Sans,{int(size * 1.25)},&H00FFFFFF,&H00FFFFFF,&H00141414,&H00141414,1,0,0,0,100,100,0,0,3,16,0,8,80,80,{150 if vertical else 60},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines, groups, cur = [], [], []
    for wd in words:  # phrase-aware: never run a caption across the end of a sentence or clause
        cur.append(wd)
        if len(cur) >= chunk or wd[0][-1:] in ".?!" or (len(cur) >= 2 and wd[0][-1:] in ",;:") or (len(cur) >= chunk - 1 and wd[0][-1:] in "-–"):
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    for n, grp in enumerate(groups):
        text = " ".join(x[0] for x in grp).replace("{", "(").replace("}", ")")
        nxt = groups[n + 1][0][1] if n + 1 < len(groups) else grp[-1][2] + 0.3
        end = min(nxt, grp[-1][2] + 0.6)
        lines.append(f"Dialogue: 0,{_ass_time(grp[0][1])},{_ass_time(max(end, grp[0][1] + 0.3))},Cap,,0,0,0,,{text}")
    for start, end, text in callouts:  # big yellow pop-up fact at the top, with a quick pop-in
        text = text.replace("{", "(").replace("}", ")").upper()
        lines.append(f"Dialogue: 1,{_ass_time(start + 0.2)},{_ass_time(max(end - 0.1, start + 1))},Pop,,0,0,0,,"
                     f"{{\\fscx60\\fscy60\\t(0,180,\\fscx100\\fscy100)}}{text}")
    with open(path, "w") as f:
        f.write(head + "\n".join(lines) + "\n")


FADE = 0.5  # seconds of cross-fade between pictures
MUSIC_DIR = os.path.join(os.getenv("DATA_DIR", "/data"), "music")


def _motion(i, frames, w, h):
    """Slow, smooth camera moves (eased, no wobble), rotated so no two pictures in a row move the same way."""
    zr = 0.07  # gentle: 7% over the whole shot
    ease = f"(0.5-0.5*cos(PI*on/{frames}))"  # starts and ends softly
    kind = i % 4
    if kind == 0:   # slow push in
        z, x, y = f"1+{zr}*{ease}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif kind == 1:  # drift left to right
        z, x, y = f"{1 + zr}", f"(iw-iw/zoom)*{ease}", "ih/2-(ih/zoom/2)"
    elif kind == 2:  # slow pull out
        z, x, y = f"{1 + zr}-{zr}*{ease}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    else:            # drift right to left
        z, x, y = f"{1 + zr}", f"(iw-iw/zoom)*(1-{ease})", "ih/2-(ih/zoom/2)"
    up = 3  # work on a 3x bigger copy so the moves land between pixels (no stepping or shake)
    return (f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"scale={w * up}:{h * up}:flags=bicubic,zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={FPS},"
            f"format=yuv420p")


def ambient_bed(path, seconds=32):
    """Make a soft, copyright-free ambient pad (4 gentle chords) the factory can loop under any video."""
    import math
    import struct
    import wave
    rate = 22050
    chords = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (130.81, 164.81, 196.0), (196.0, 246.94, 293.66)]
    seg = seconds / len(chords)
    frames = bytearray()
    for chord in chords:
        n = int(seg * rate)
        for k in range(n):
            t = k / rate
            env = math.sin(math.pi * t / seg) ** 2  # swells in and out, so chord changes never click
            v = sum(math.sin(2 * math.pi * f * t) + 0.25 * math.sin(4 * math.pi * f * t) for f in chord)
            frames += struct.pack("<h", int(v / 4.5 * env * 32767 * 0.6))
    raw = path + ".raw.wav"
    with wave.open(raw, "wb") as wv:
        wv.setnchannels(1)
        wv.setsampwidth(2)
        wv.setframerate(rate)
        wv.writeframes(bytes(frames))
    _run(["ffmpeg", "-y", "-i", raw, "-af", "lowpass=f=1800,aecho=0.8:0.7:60|180:0.35|0.25", path])
    os.remove(raw)
    return path


def whoosh_track(path, total, at_times):
    """A soft 'whoosh' at every picture change, built from filtered noise (no copyright)."""
    import array
    import math
    import random
    import wave
    rate = 22050
    n = int(0.55 * rate)
    rnd = random.Random(7)
    w, lp = [], 0.0
    for k in range(n):
        x = k / n
        env = math.sin(math.pi * x) ** 2
        alpha = 0.04 + 0.5 * x  # filter opens up = rising swoosh
        lp += alpha * (rnd.uniform(-1, 1) - lp)
        w.append(lp * env)
    peak = max(abs(v) for v in w) or 1
    w = [v / peak for v in w]
    buf = array.array("h", bytes(2 * int((total + 1) * rate)))
    for t in at_times:
        start = int(max(t - 0.3, 0) * rate)
        for k, v in enumerate(w):
            if start + k < len(buf):
                buf[start + k] = max(-32767, min(32767, buf[start + k] + int(v * 9000)))
    with wave.open(path, "wb") as wv:
        wv.setnchannels(1)
        wv.setsampwidth(2)
        wv.setframerate(rate)
        wv.writeframes(buf.tobytes())
    return path


def pick_music():
    os.makedirs(MUSIC_DIR, exist_ok=True)
    own = [os.path.join(MUSIC_DIR, f) for f in sorted(os.listdir(MUSIC_DIR))
           if f.lower().endswith((".mp3", ".m4a", ".wav", ".ogg")) and not f.startswith("_")]
    if own:
        import random
        return random.choice(own)
    bed = os.path.join(MUSIC_DIR, "_ambient.wav")
    return bed if os.path.exists(bed) else ambient_bed(bed)


def mix_audio(voice, out, total, cuts=(), workdir="/tmp"):
    """Voice on top, music quietly underneath (dipping while the narrator talks), soft whooshes on cuts."""
    music = pick_music()
    vol = os.getenv("MUSIC_VOLUME", "0.3")
    sfx = whoosh_track(os.path.join(workdir, os.path.basename(out) + ".sfx.wav"), total, cuts)
    _run(["ffmpeg", "-y", "-i", voice, "-stream_loop", "-1", "-i", music, "-i", sfx, "-filter_complex",
          f"[1:a]volume={vol},afade=t=in:d=2,afade=t=out:st={max(total - 3, 0)}:d=3,atrim=0:{total}[m];"
          "[m][0:a]sidechaincompress=threshold=0.05:ratio=6:attack=20:release=400[duck];"
          f"[2:a]volume={os.getenv('SFX_VOLUME', '0.25')},atrim=0:{total}[fx];"
          "[0:a][duck][fx]amix=inputs=3:duration=first:normalize=0[a]",
          "-map", "[a]", "-c:a", "aac", "-b:a", "160k", out])
    return out


TRANSITIONS = ["smoothleft", "dissolve", "smoothup", "circleopen", "smoothright", "fade", "zoomin", "smoothdown"]


def assemble(images, audio, words, scenes, out, workdir, vertical=False):
    """images[i] is the picture for scenes[i]. Each picture moves, pictures cross-fade, music underneath."""
    w, h = (1080, 1920) if vertical else (1920, 1080)
    tag = os.path.basename(out)[:-4]
    total = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", audio]).strip())
    times = scene_times(scenes, words, total)
    clips, durs = [], []
    for i, (img, (_, dur)) in enumerate(zip(images, times)):
        length = dur + (FADE if i < len(images) - 1 else 0)  # extra overlap eaten by the cross-fade
        frames = max(int(round(length * FPS)), 2)
        clip = os.path.join(workdir, f"{tag}_clip{i:03d}.mp4")
        if img.endswith(".json"):  # animated diagram, drawn to the exact scene length
            import json
            from . import diagrams
            with open(img) as f:
                diagrams.render(json.load(f), clip, w, h, frames, FPS)
        elif img.endswith(".mp4"):  # a real AI video clip: fit it to the frame and the scene's length
            _run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", img, "-an", "-vf",
                  f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={FPS},format=yuv420p",
                  "-frames:v", str(frames), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", clip])
        else:
            _run(["ffmpeg", "-y", "-loop", "1", "-i", img, "-vf", _motion(i, frames, w, h), "-frames:v", str(frames),
                  "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", clip])
        clips.append(clip)
        durs.append(dur)
    ass = os.path.join(workdir, f"{tag}_captions.ass")
    starts = [t for t, _ in times]
    callouts = [(st, st + d, sc.get("onscreen", "")) for (st, d), sc in zip(times, scenes)
                if sc.get("onscreen") and sc.get("visual") != "diagram"]
    captions(words, ass, vertical, callouts)
    mixed = mix_audio(audio, os.path.join(workdir, f"{tag}_mix.m4a"), total, cuts=starts[1:], workdir=workdir)

    inputs, chain, last, offset = [], [], "0:v", 0.0
    for c in clips:
        inputs += ["-i", c]
    for k in range(1, len(clips)):
        offset += durs[k - 1]
        label = f"x{k}"
        trans = TRANSITIONS[k % len(TRANSITIONS)]
        if k < len(scenes) and scenes[k].get("chapter"):  # a new section gets a bolder move
            trans = "slideleft"
        chain.append(f"[{last}][{k}:v]xfade=transition={trans}:duration={FADE}:offset={offset:.3f}[{label}]")
        last = label
    chain.append(f"[{last}]subtitles={ass},format=yuv420p[v]")
    _run(["ffmpeg", "-y", *inputs, "-i", mixed, "-filter_complex", ";".join(chain),
          "-map", "[v]", "-map", f"{len(clips)}:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
          "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.1", "-r", str(FPS),  # plays on TikTok/phones
          "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000", "-shortest", "-movflags", "+faststart", out])
    return out


def thumbnail(img_path, text, out):
    """1280x720 click-worthy thumbnail: picture stays bright, dark fade on the left only, 2-3 huge words there."""
    im = Image.open(img_path).convert("RGB")
    scale = max(1280 / im.width, 720 / im.height)
    im = im.resize((int(im.width * scale) + 1, int(im.height * scale) + 1))
    left, top = (im.width - 1280) // 2, (im.height - 720) // 2
    im = ImageEnhance.Contrast(im.crop((left, top, left + 1280, top + 720))).enhance(1.15)
    im = ImageEnhance.Color(im).enhance(1.25)
    shade = Image.new("L", (1280, 720))
    sd = ImageDraw.Draw(shade)
    for x in range(1280):  # dark on the left, clear by the middle
        sd.line([(x, 0), (x, 720)], fill=int(max(0, 200 * (1 - x / 680))))
    im = Image.composite(Image.new("RGB", (1280, 720), (10, 14, 30)), im, shade)
    draw = ImageDraw.Draw(im)
    words = text.upper().split()[:4]
    lines = [" ".join(words[i:i + 2]) for i in range(0, len(words), 2)]
    size = 170
    while size > 70 and max(draw.textlength(l, font=ImageFont.truetype(FONT, size)) for l in lines) > 600:
        size -= 8
    font = ImageFont.truetype(FONT, size)
    y = 360 - (len(lines) * size * 1.05) / 2
    for n, line in enumerate(lines):
        draw.text((50 + 8, y + 8), line, font=font, fill=(0, 0, 0))
        draw.text((50, y), line, font=font, fill=(255, 214, 0) if n == 0 else (255, 255, 255),
                  stroke_width=9, stroke_fill=(0, 0, 0))
        y += size * 1.05
    im.save(out, "JPEG", quality=92)
    return out
