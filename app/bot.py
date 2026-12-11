"""The conveyor belt: Telegram bot + weekly schedule + video pipeline, in one small program."""
import glob
import http.server
import json
import subprocess
import os
import secrets
import shutil
import queue
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

from . import ai, prompts, publish, sources, video

DATA = os.getenv("DATA_DIR", "/data")
STATE_FILE = os.path.join(DATA, "state.json")
TG = f"https://api.telegram.org/bot{os.environ.get('TELEGRAM_BOT_TOKEN', '')}"
TZ = ZoneInfo("Europe/London")
LONG_MIN = int(os.getenv("LONG_MINUTES", "8"))
jobs = queue.Queue()
lock = threading.Lock()


# ---------- tiny saved state ----------
def load():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except FileNotFoundError:
        return {"owner": None, "ideas": {}, "shorts": {}, "made": [], "last_research": ""}


def save(st):
    with lock:
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(st, f, indent=1)
        os.replace(tmp, STATE_FILE)


state = None


# ---------- Telegram helpers ----------
def tg(method, files=None, **params):
    if "reply_markup" in params:
        params["reply_markup"] = json.dumps(params["reply_markup"])
    r = requests.post(f"{TG}/{method}", data=params, files=files, timeout=120)
    return r.json()


def say(text, buttons=None):
    if not state.get("owner"):
        return
    kw = {"chat_id": state["owner"], "text": text[:4000], "disable_web_page_preview": "true"}
    if buttons:
        kw["reply_markup"] = {"inline_keyboard": buttons}
    tg("sendMessage", **kw)


# ---------- the weekly idea hunt ----------
def research():
    say("🔎 Looking for this week's ideas…")
    seen = state["made"][-30:] + state.get("suggested", [])[-40:]
    avoid = "Already made or suggested recently - don't repeat these or their subjects: " + "; ".join(seen) if seen else ""
    out = ai.ask(prompts.RESEARCH.format(brief=prompts.CHANNEL_BRIEF, avoid=avoid),
                 "Find this week's ideas.", search=True)
    banned = ("elect", "vote", "voter", "party", "parties", "politic", "government", "minister", "president",
              "labour", "tory", "reform uk", "vox", "trump", "immigra", "migrant", "religio", "war ", "left-wing",
              "right-wing", "far-right", "far right", "woke", "gender")
    ideas = [i for i in out["ideas"] if not any(b in (i.get("title", "") + " " + i.get("hook", "")).lower()
                                                  for b in banned)]
    for idea in ideas[:8]:
        iid = uuid.uuid4().hex[:8]
        state["ideas"][iid] = idea
        state.setdefault("suggested", []).append(idea["title"])
        say(f"💡 [{idea.get('type', 'idea')}] {idea['title']}\n\nHook: {idea.get('hook', '')}\nWhy now: {idea.get('why_now', '')}"
            f"\nInterest: {idea.get('interest', '?')}",
            [[{"text": "📱 Animated Short", "callback_data": f"mk:{iid}"},
              {"text": "🎬 Long video", "callback_data": f"ml:{iid}"}]])
    state["last_research"] = datetime.now(TZ).date().isoformat()
    save(state)
    say("Tap 📱 or 🎬 on the ones you like. Or send /make <topic> for a Short, /long <topic> for a long video.")


# ---------- making one video ----------
MASCOT_DIR = os.path.join(DATA, "mascots")


def mascot_ref(name=prompts.LEAD, force=False):
    """A mascot's master picture. Made once, then every scene copies them from it so they never change."""
    name = name if name in prompts.CREW else prompts.LEAD
    os.makedirs(MASCOT_DIR, exist_ok=True)
    path = os.path.join(MASCOT_DIR, f"{name}-v2.png")  # v2 = colour style; old host is redrawn once
    if force or not os.path.exists(path):
        desc, topics = prompts.CREW[name]
        with open(path, "wb") as f:
            f.write(ai.image(prompts.MASCOT_SHEET.format(mascot=f"{name}, {desc}"), "1:1"))
        with open(path, "rb") as f:
            tg("sendPhoto", chat_id=state["owner"], files={"photo": f},
               caption=f"🎨 Meet your host. He'll look like this in every video, with a new expression each scene.\n"
                       "Don't like him? Send /mascot for a fresh design.")
    with open(path, "rb") as f:
        return f.read()


def picture(sc, aspect, host=prompts.LEAD):
    prompt = f"{sc['image_prompt']}. {prompts.IMAGE_STYLE}"
    if sc.get("mascot"):
        return ai.image_ref(f"Keep this exact character ({host}) identical: same face, shape, colours and details. "
                            f"New scene: {prompt}", mascot_ref(host), aspect)
    return ai.image(prompt, aspect)


def clip_price():  # US$ per second of AI video
    return float(os.getenv("VIDEO_PRICE", "0.07"))


def make_images(scenes, workdir, aspect, tag, host=prompts.LEAD, lengths=None):
    mascot_ref(host)  # make sure the host exists before the parallel picture-making starts

    def one(i):
        sc = scenes[i]
        dg = sc.get("diagram") if isinstance(sc.get("diagram"), dict) else None
        if sc.get("visual") == "diagram" and dg and dg.get("type") == "brain":  # AI-drawn brain + clean labels
            names = ", ".join(r.get("name", "") for r in (dg.get("regions") or [])[:3])
            pic = ai.image(f"A friendly cartoon human brain seen from the side, filling the "
                           f"{'top half' if aspect == '9:16' else 'left two-thirds'} of the frame, with the {names} "
                           f"area glowing bright yellow. {prompts.IMAGE_STYLE}", aspect)
            from . import diagrams
            p = os.path.join(workdir, f"{tag}{i:03d}.jpg")
            with open(p, "wb") as f:
                f.write(diagrams.brain_overlay(pic, dg, vertical=aspect == "9:16"))
            return p
        if sc.get("visual") == "diagram" and isinstance(sc.get("diagram"), dict):
            p = os.path.join(workdir, f"{tag}{i:03d}.diagram.json")  # drawn later, to the exact scene length
            with open(p, "w") as f:
                json.dump(sc["diagram"], f)
            return p
        p = os.path.join(workdir, f"{tag}{i:03d}.jpg")
        with open(p, "wb") as f:
            f.write(picture(sc, aspect, host))
        return p
    with ThreadPoolExecutor(4) as ex:
        paths = list(ex.map(one, range(len(scenes))))
    if lengths and shorts_mode() and tag == "short":  # every picture becomes a moving clip, as long as its line is spoken
        def animate(i):
            if not paths[i].endswith(".jpg"):
                return
            sc = scenes[i]
            secs = max(3, min(10, int(lengths[i] + 1.5)))
            with open(paths[i], "rb") as f:
                mp4 = ai.video_clip(f"{sc.get('motion') or 'Lively natural motion'}. Smooth, expressive 2D cartoon "
                                    f"animation in the exact style of the image, no text appears.", f.read(),
                                    seconds=secs, aspect=aspect)
            if mp4:
                clip = paths[i][:-4] + ".mp4"
                with open(clip, "wb") as f:
                    f.write(mp4)
                ok = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                     clip], capture_output=True, text=True)
                if ok.returncode == 0 and ok.stdout.strip():  # only use clips that actually play
                    paths[i] = clip
        with ThreadPoolExecutor(4) as ex:
            list(ex.map(animate, range(len(scenes))))
        still = sum(p.endswith(".jpg") for p in paths)
        if still:
            say(f"⚠️ {still} scene(s) couldn't be animated, so they use a moving still instead.")
        return paths
    n_clips = int(os.getenv("VIDEO_CLIPS", "0"))
    if n_clips and tag == "long":  # optional real movement at the key moments
        picks = [i for i, sc in enumerate(scenes) if (sc.get("onscreen") or sc.get("mascot"))
                 and paths[i].endswith(".jpg")][:n_clips]
        for i in picks:
            with open(paths[i], "rb") as f:
                mp4 = ai.video_clip(scenes[i]["image_prompt"] + ". Gentle natural motion.", f.read(), aspect=aspect)
            if mp4:
                clip = paths[i][:-4] + ".mp4"
                with open(clip, "wb") as f:
                    f.write(mp4)
                paths[i] = clip
    return paths


def verify_sources(scenes, label, allow=()):
    """Drop fake/dead/untrusted links, try once to repair, and list anything still unsourced for you to check."""
    broken = sources.check_scenes(scenes, allow)
    if broken:
        fix = ai.ask(prompts.REPAIR.format(scenes=json.dumps(
            [{"index": i, "narration": scenes[i]["narration"], "diagram": scenes[i].get("diagram")} for i in broken],
            indent=1), trusted=prompts.TRUSTED), "Fix them.", search=True)
        for f in fix.get("scenes", []):
            i = f.get("index")
            if isinstance(i, int) and 0 <= i < len(scenes):
                scenes[i]["narration"] = f.get("narration") or scenes[i]["narration"]
                scenes[i]["sources"] = f.get("sources") or []
        broken = sources.check_scenes(scenes, allow)  # anything still citing only bad links after the repair
    unsourced_diagrams = [i for i, sc in enumerate(scenes) if sc.get("visual") == "diagram" and not sc.get("sources")
                          and (sc.get("diagram") or {}).get("type") != "steps"]  # how-to steps are advice, not data
    for i in unsourced_diagrams:  # never show a number we can't back up: swap the diagram for a picture
        scenes[i]["visual"], scenes[i]["diagram"] = "image", None
        scenes[i]["image_prompt"] = scenes[i].get("image_prompt") or scenes[i]["narration"]
    out = []
    for i in sorted(set(broken) | set(unsourced_diagrams)):
        out.append(f"• {label}, scene {i + 1}: \"{scenes[i]['narration'][:110]}\"")
    return out


def chapters(scenes, words, total):
    """YouTube chapters (0:00 Intro …) from the script's chapter titles and the voice timings."""
    marks = [(t, sc.get("chapter")) for (t, _), sc in zip(video.scene_times(scenes, words, total), scenes)
             if sc.get("chapter")]
    if not marks or len(marks) < 3:
        return ""
    marks[0] = (0.0, marks[0][1])
    keep = [marks[0]]
    for m in marks[1:]:
        if m[0] - keep[-1][0] >= 10:  # YouTube needs 3+ chapters, each at least 10 seconds long
            keep.append(m)
    if len(keep) < 3:
        return ""
    return "\n".join(f"{int(t // 60)}:{int(t % 60):02d} {name}" for t, name in keep)


def expand_shots(scenes):
    """Long videos: one picture per sentence, so the picture changes every few seconds on each key moment."""
    import re
    out = []
    for sc in scenes:
        prompts_ = [p for p in (sc.get("image_prompts") or []) if p]
        if sc.get("visual") == "diagram" or len(prompts_) < 2:
            out.append(sc)
            continue
        sents = [x for x in re.split(r"(?<=[.!?])\s+", sc["narration"].strip()) if x]
        n = min(len(prompts_), len(sents))
        if n < 2:
            out.append(sc)
            continue
        per = len(sents) / n  # spread the sentences over the pictures
        for k in range(n):
            part = " ".join(sents[round(k * per):round((k + 1) * per)])
            sub = dict(sc, narration=part, image_prompt=prompts_[k], image_prompts=None)
            if k:
                sub.update(chapter="", onscreen="")
            out.append(sub)
    return out


def build(scenes, workdir, tag, vertical, host=prompts.LEAD):
    if not vertical:
        scenes = expand_shots(scenes)
    text = " ".join(s["narration"].strip() for s in scenes)
    mp3, words = ai.voice(text)
    audio = os.path.join(workdir, f"{tag}.mp3")
    with open(audio, "wb") as f:
        f.write(mp3)
    total = float(words[-1][2]) if words else 0
    lengths = [d for _, d in video.scene_times(scenes, words, total)]
    imgs = make_images(scenes, workdir, "9:16" if vertical else "16:9", tag, host, lengths)
    out = os.path.join(workdir, f"{tag}.mp4")
    video.assemble(imgs, audio, words, scenes, out, workdir, vertical)
    total = float(words[-1][2]) if words else 0
    build.last = (words, total)
    return out


def verify_claims(scenes, label):
    """Open every cited page and make the AI prove each claim with an exact quote from it (no web search,
    no memory). The code then checks that quote really is on the page. Fixes or flags anything unproven."""
    report = {"verified": 0, "reworded": [], "flagged": [], "unreadable": []}

    def check(i):
        sc = scenes[i]
        texts = [(x, sources.page_text(x["url"])) for x in [y for y in (sc.get("sources") or []) if not y.get("hook")][:2]]
        if not texts:
            return i, "hook", []
        ctx = " … ".join(scenes[j]["narration"] for j in (i - 1, i + 1) if 0 <= j < len(scenes))
        readable = [(x, t) for x, t in texts if len(t) > 300]
        if not readable:
            return i, None, texts
        pages = "\n\n".join(f"[{x.get('title', '')}] {x['url']}\n{t}" for x, t in readable)
        try:
            r = ai.ask(prompts.CLAIMCHECK.format(context=ctx, narration=sc["narration"], diagram=json.dumps(sc.get("diagram")),
                                                 pages=pages), "Check it.", search=False)
        except Exception as e:
            r = {"supported": "error", "problem": str(e)[:100]}
        return i, r, readable

    todo = [i for i, sc in enumerate(scenes) if sc.get("sources")]
    with ThreadPoolExecutor(4) as ex:
        results = list(ex.map(check, todo))
    for i, r, texts in results:
        sc, where = scenes[i], f"{label}, scene {i + 1}"
        if r == "hook":  # the news story itself, linked in the description
            continue
        if r is None:
            report["unreadable"].append(f"• {where}: couldn't open the source page – check it yourself")
            continue
        proven = str(r.get("supported")) == "yes" and any(sources.quote_found(r.get("quote", ""), t) for _, t in texts)
        if proven and r.get("diagram_ok", True) is not False:
            report["verified"] += 1
            continue
        if sc.get("visual") == "diagram" and r.get("diagram_ok") is False:  # never show an unproven number
            sc["visual"], sc["diagram"] = "image", None
            sc["image_prompt"] = sc.get("image_prompt") or sc["narration"]
        better = (r.get("safer_wording") or "").strip()
        if better and better != sc["narration"]:
            report["reworded"].append(f"• {where}: \"{sc['narration'][:80]}…\" → \"{better[:120]}\"")
            sc["narration"] = better
        else:
            report["flagged"].append(f"• {where}: {r.get('problem') or 'claim not found in its source'} – "
                                     f"\"{sc['narration'][:90]}\"")
    return report


JOB = {"format": None}  # the format of the job being worked on right now


def shorts_mode():
    return (JOB["format"] or os.getenv("FORMAT", "shorts")).lower().startswith("short")


def words_in(s):
    return sum(len(sc.get("narration", "").split()) for sc in s.get("scenes", []))


def attach_sources(scenes, pack):
    """Turn each scene's fact ids into the real source links from the research pack."""
    facts = {f.get("id"): f for f in pack.get("facts", [])}
    hook = pack.get("hook") or {}
    for sc in scenes:
        out = []
        for fid in sc.get("facts") or []:
            src = (hook.get("source") if fid == "H" else (facts.get(fid) or {}).get("source")) or {}
            if src.get("url") and src["url"] not in [x["url"] for x in out]:
                out.append({"title": src.get("title", ""), "url": src["url"], **({"hook": True} if fid == "H" else {})})
        sc["sources"] = out


def scan_unsourced(scenes, label):
    """Find lines that state facts but cite nothing, so you can check them."""
    bare = [i for i, sc in enumerate(scenes) if not sc.get("sources") and not sc.get("diagram")]
    if not bare:
        return []
    try:
        r = ai.ask(prompts.CLAIMSCAN.format(lines="\n".join(f"{i}: {scenes[i]['narration']}" for i in bare)),
                   "Check them.", search=False)
        hits = [int(i) for i in r.get("claims", []) if int(i) in bare]
    except Exception:
        hits = []
    return [f"• {label}, scene {i + 1}: no source for this claim – \"{scenes[i]['narration'][:100]}\"" for i in hits]


def write_script(topic, jid=None, notes=None, fmt=None):
    """Stage 1: research a fact pack, write, lengthen, polish, prove every fact, then send it for your OK."""
    jid = jid or uuid.uuid4().hex[:8]
    workdir = os.path.join(DATA, "jobs", jid)
    os.makedirs(workdir, exist_ok=True)
    if notes:
        with open(os.path.join(workdir, "script.json")) as f:
            fmt = json.load(f).get("format")
    JOB["format"] = fmt or ("short" if shorts_mode() else "long")
    shorts = shorts_mode()
    mins = int(os.getenv("LONG_MINUTES", "8"))
    target, need = (140, 115) if shorts else (mins * 150, int(mins * 150 * 0.85))
    rules = dict(minutes=mins, words=target, min_words=need, brief=prompts.CHANNEL_BRIEF, scenes=mins * 5)
    tmpl = prompts.WRITE_SHORT if shorts else prompts.WRITE
    if shorts:
        rules.pop("minutes"), rules.pop("scenes")
    if notes:
        with open(os.path.join(workdir, "script.json")) as f:
            saved = json.load(f)
        pack, old = saved["pack"], saved["script"]
        say("✏️ Rewriting with your notes…")
        s = ai.write(tmpl.format(pack=json.dumps(pack, indent=1), **rules),
                     "Here is the current script:\n" + json.dumps(old) + "\n\nRewrite it following the channel "
                     "owner's notes, keeping everything else that works:\n" + notes)
    else:
        say(f"🔍 Researching: {topic}\nYou'll get the script to approve in about 10 minutes.")
        pack = ai.ask(prompts.PACK.format(topic=topic, trusted=prompts.TRUSTED), "Research it.", search=True)
        pack["facts"] = [f for f in pack.get("facts", []) if sources.trusted((f.get("source") or {}).get("url", ""))]
        if pack.get("hook"):
            pack["facts"].append({"id": "H", "fact": pack["hook"].get("text", ""), "source": pack["hook"].get("source")})
        s = ai.write(tmpl.format(pack=json.dumps(pack, indent=1), **rules))
    pj = json.dumps(pack, indent=1)
    for _ in range(2):  # AI writers write short: send it back until it's long enough
        if words_in(s) >= need:
            break
        s = ai.write(prompts.EXPAND.format(have=words_in(s), need=need, target=target, pack=pj, script=json.dumps(s)))
    if not shorts:
        polished = ai.write(prompts.POLISH.format(need=need, pack=pj, script=json.dumps(s)))
        if words_in(polished) >= min(words_in(s), need) * 0.95 and polished.get("scenes"):
            s = polished
    else:
        s.setdefault("short", {"title": (s.get("titles") or [topic])[0], "scenes": []})
        s.setdefault("thumbnail_text", ""), s.setdefault("thumbnail_prompt", "")
    for sc in s["scenes"] + s["short"]["scenes"]:
        sc.setdefault("onscreen", "")
        sc["mascot"] = bool(sc.get("mascot"))
    attach_sources(s["scenes"], pack)
    attach_sources(s["short"]["scenes"], pack)
    label = "Short" if shorts else "long video"
    hooks = {x["url"] for sc in s["scenes"] + s["short"]["scenes"] for x in sc["sources"] if x.get("hook")}
    warnings = verify_sources(s["scenes"], label, hooks) + verify_sources(s["short"]["scenes"], "Short", hooks)
    proof = [verify_claims(s["scenes"], label), verify_claims(s["short"]["scenes"], "Short")]
    for w in scan_unsourced(s["scenes"], label) + scan_unsourced(s["short"]["scenes"], "Short"):
        if not any(w.split(" – ")[0].split(":")[0] in x for x in warnings):
            warnings.append(w)
    with open(os.path.join(workdir, "script.json"), "w") as f:
        json.dump({"topic": topic, "format": JOB["format"], "pack": pack, "script": s, "warnings": warnings, "proof": proof,
                   "words": words_in(s)}, f, indent=1)
    state.setdefault("drafts", {})[jid] = topic
    save(state)
    if os.getenv("SCRIPT_APPROVAL", "1") == "0":
        return jobs.put(("make", jid))
    send_for_approval(jid, s, warnings, proof)


def send_for_approval(jid, s, warnings, proof):
    lines = [f"TITLE IDEAS: " + " | ".join(s["titles"]), "", "=== ANIMATED SHORT ===" if shorts_mode()
             else "=== LONG VIDEO ==="]
    for n, sc in enumerate(s["scenes"], 1):
        kind = "DIAGRAM" if sc.get("visual") == "diagram" else ("HOST" if sc.get("mascot") else "picture")
        lines.append(f"[{n}] ({kind}) {sc['narration']}")
        if sc.get("motion"):
            lines.append(f"      moves: {sc['motion']}")
        for x in sc.get("sources") or []:
            lines.append(f"      source: {x.get('title', '')} {x['url']}")
    if s["short"]["scenes"]:
        lines += ["", "=== SHORT: " + s["short"]["title"] + " ==="]
        lines += [f"[{n}] {sc['narration']}" for n, sc in enumerate(s["short"]["scenes"], 1)]
    path = os.path.join(DATA, "jobs", jid, "script.txt")
    with open(path, "w") as f:
        f.write("\n".join(lines))
    verified = sum(p["verified"] for p in proof)
    reworded = [x for p in proof for x in p["reworded"]]
    flagged = warnings + [x for p in proof for x in p["flagged"]]
    unreadable = [x for p in proof for x in p["unreadable"]]
    with open(path, "rb") as f:
        tg("sendDocument", chat_id=state["owner"], files={"document": ("script.txt", f, "text/plain")},
           caption=f"📝 Script ready: {s['titles'][0]}\nOpen it, read it, then choose below.")
    words = words_in(s)
    secs = words / 2.5
    fmt = (f"📱 Animated Short, about {secs:.0f} seconds (≈ £{secs * clip_price() * 0.8:.2f} of AI video)"
           if shorts_mode() else f"📏 About {words} words ≈ {words / 150:.1f} minutes.")
    msg = (f"✍️ Written by: {ai.writer_note or 'Grok'}\n{fmt}\n"
           f"🔎 Fact proof: {verified} claims matched word-for-word to their source pages.")
    if reworded:
        msg += f"\n\n✏️ Reworded to match the sources ({len(reworded)}):\n" + "\n".join(reworded[:5])
    if flagged:
        msg += f"\n\n⚠️ Still unproven – read these closely ({len(flagged)}):\n" + "\n".join(flagged[:6])
    if unreadable:
        msg += f"\n\n🔒 Source pages I couldn't open ({len(unreadable)}):\n" + "\n".join(unreadable[:4])
    say(msg, [[{"text": "✅ Make the video", "callback_data": f"ap:{jid}"}],
              [{"text": "✏️ Change something", "callback_data": f"ch:{jid}"},
               {"text": "🗑 Drop it", "callback_data": f"dr:{jid}"}]])


def make_video(jid):
    """Stage 2: turn an approved script into the video, Short and thumbnail."""
    workdir = os.path.join(DATA, "jobs", jid)
    with open(os.path.join(workdir, "script.json")) as f:
        saved = json.load(f)
    s, topic = saved["script"], saved["topic"]
    JOB["format"] = saved.get("format")
    issues = ""
    say(f"🏭 Making the video: {s['titles'][0]}\nThis takes 15–40 minutes.")
    host = next((n for n in prompts.CREW if n.lower() in str(s.get("host", "")).lower()), prompts.LEAD)
    if shorts_mode():
        return make_short_only(jid, workdir, s, topic, host)
    long_mp4 = build(s["scenes"], workdir, "long", vertical=False, host=host)
    chap = chapters(s["scenes"], *build.last)
    src = sources.source_list(s["scenes"], s["short"]["scenes"])
    s["description"] = (s["description"].split("\n\nSources:")[0].strip()
                        + (f"\n\n{chap}" if chap else "")
                        + ("\n\nSources:\n" + "\n".join(src) if src else "")
                        + "\n\nEducational content, not medical advice. If you're struggling, talk to your GP "
                          "or call NHS 111. Nothing in this video is financial advice.")
    thumb_src = os.path.join(workdir, "thumb_src.jpg")
    with open(thumb_src, "wb") as f:
        f.write(picture({"image_prompt": "YouTube thumbnail composition: the host big and close-up in the RIGHT half "
                                         "of the frame, head and shoulders filling it, with a huge exaggerated "
                                         "expression (shock, awe or delight), plus ONE bold, instantly readable "
                                         "object or scene that sells the idea. Left half simple and uncluttered. "
                                         "Bright saturated colours, strong lighting, high contrast. "
                                         + s["thumbnail_prompt"], "mascot": True}, "16:9", host))
    thumb = video.thumbnail(thumb_src, s["thumbnail_text"], os.path.join(workdir, "thumb.jpg"))
    short_mp4 = build(s["short"]["scenes"], workdir, "short", vertical=True, host=host)

    for junk in glob.glob(os.path.join(workdir, "*_clip*.mp4")) + glob.glob(os.path.join(workdir, "long0*.jpg")) \
            + glob.glob(os.path.join(workdir, "short0*.jpg")):
        os.remove(junk)  # keep the disk tidy: only finished files stay
    state["made"].append(topic)
    state.get("drafts", {}).pop(jid, None)
    save(state)

    uploaded = False
    if os.getenv("UPLOAD_POST_API_KEY") and os.getenv("LONG_UPLOAD", "auto") == "auto":
        try:
            publish.youtube_long(long_mp4, s["titles"][0], s["description"], s.get("tags", []), thumb)
            uploaded = True
        except Exception as e:
            say(f"⚠️ Auto-upload didn't work ({str(e)[:200]}), so here's everything to upload yourself.")

    with open(thumb, "rb") as f:
        tg("sendDocument", chat_id=state["owner"], files={"document": ("thumbnail.jpg", f, "image/jpeg")},
           caption=f"🖼 Thumbnail (host: {host})\n\nTitle options:\n" + "\n".join(f"{n + 1}. {t}" for n, t in enumerate(s["titles"])))
    if uploaded:
        say("🎬 Long video sent to YouTube as PRIVATE (can take a few minutes to appear).\n\n"
            "👉 YouTube Studio app → Content → open it → watch → change the title if you prefer another → "
            "Altered content: Yes → Visibility: Public.")
    else:
        say(f"🎬 Long video ready. Download it (link works for 14 days):\n{link(jid, 'long.mp4')}")
        say(s["titles"][0])
        say(s["description"] + "\n\n" + " ".join("#" + t.replace(" ", "") for t in s.get("tags", [])[:5]))
        say("👉 To upload: YouTube Studio app → ➕ → Upload video → pick the download → copy the title and "
            "description from the 2 messages above → Thumbnail: pick thumbnail.jpg → Altered content: Yes → Publish.")
    say(f"📚 {len(src)} sources listed in the description.")
    if ai.voice_note:
        say("🎙 " + ai.voice_note)
        ai.voice_note = None

    caption = s["short"]["title"] + " " + " ".join("#" + t.replace(" ", "") for t in s.get("tags", [])[:4])
    buttons = None
    if os.getenv("UPLOAD_POST_API_KEY") and os.getenv("SHORT_PLATFORMS"):
        state["shorts"][jid] = {"path": short_mp4, "title": s["short"]["title"]}
        save(state)
        buttons = {"inline_keyboard": [[{"text": "🚀 Auto-post", "callback_data": f"ps:{jid}"},
                                        {"text": "🗑 Skip", "callback_data": f"sk:{jid}"}]]}
    with open(short_mp4, "rb") as f:
        kw = {"chat_id": state["owner"], "supports_streaming": "true",
              "caption": "📱 Your Short – save it and post it to TikTok and YouTube Shorts yourself. Caption below 👇"}
        if buttons:
            kw["reply_markup"] = buttons
        tg("sendVideo", files={"video": ("short.mp4", f, "video/mp4")}, **kw)
    say(caption)


def make_short_only(jid, workdir, s, topic, host):
    """Shorts-first: one fully animated vertical video, sent straight to you with its caption."""
    mp4 = build(s["scenes"], workdir, "short", vertical=True, host=host)
    for junk in glob.glob(os.path.join(workdir, "*_clip*.mp4")) + glob.glob(os.path.join(workdir, "short0*.*")):
        os.remove(junk)
    state["made"].append(topic)
    state.get("drafts", {}).pop(jid, None)
    save(state)
    src = sources.source_list(s["scenes"], [])
    tags = " ".join("#" + t.replace(" ", "") for t in s.get("tags", [])[:5])
    size = os.path.getsize(mp4)
    if size < 49_000_000:
        with open(mp4, "rb") as f:
            tg("sendVideo", files={"video": ("short.mp4", f, "video/mp4")}, chat_id=state["owner"],
               supports_streaming="true", caption="📱 Your Short is ready – save it and post to TikTok + YouTube Shorts.")
    else:
        say(f"📱 Your Short is ready: {link(jid, 'short.mp4')}")
    say("Title options:\n" + "\n".join(f"{n + 1}. {t}" for n, t in enumerate(s.get("titles", []))))
    say(f"{s['titles'][0]}\n\n{s.get('description', '')}\n\n{tags}")
    if src:
        say("📚 Sources (paste into the YouTube description):\n" + "\n".join(src))
    if ai.voice_note:
        say("🎙 " + ai.voice_note)
        ai.voice_note = None


# ---------- download links for big files (Telegram bots can't send files over 50MB) ----------
_ip = None


def link(jid, name):
    global _ip
    if not _ip:
        _ip = os.getenv("PUBLIC_IP") or requests.get("https://api.ipify.org", timeout=30).text.strip()
    return f"http://{_ip}:8080/{state['dl_token']}/{jid}/{name}"


def file_server():
    token = state["dl_token"]
    root = os.path.join(DATA, "jobs")

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=root, **k)

        def translate_path(self, path):
            if not path.startswith(f"/{token}/") or ".." in path:
                return "/nonexistent"
            return super().translate_path(path[len(token) + 1:])

        def list_directory(self, path):
            self.send_error(404)

        def log_message(self, *a):
            pass

    http.server.ThreadingHTTPServer(("", 8080), H).serve_forever()


def cleanup():
    cutoff = time.time() - 14 * 86400
    for d in glob.glob(os.path.join(DATA, "jobs", "*")):
        if os.path.getmtime(d) < cutoff:
            shutil.rmtree(d, ignore_errors=True)


def worker():
    while True:
        job = jobs.get()
        state["busy"] = True
        kind, arg = (job[0], job[1:]) if isinstance(job, tuple) else ("script", (job,))
        try:
            if kind == "script":
                write_script(*arg)
            elif kind == "revise":
                jid, notes = arg
                write_script(state["drafts"].get(jid, ""), jid=jid, notes=notes)
            elif kind == "make":
                make_video(*arg)
        except Exception as e:
            traceback.print_exc()
            say(f"❌ Something broke ({kind}):\n{str(e)[:1500]}")
        finally:
            state["busy"] = False


# ---------- handling your taps and messages ----------
def handle_message(msg):
    chat, text = msg["chat"]["id"], (msg.get("text") or "").strip()
    if not state["owner"]:
        if text == f"/start {os.environ.get('SETUP_PIN', '')}".strip() and os.environ.get("SETUP_PIN"):
            state["owner"] = chat
            save(state)
            say("👋 Connected! You're the boss of this factory.\n\nNow send your keys one at a time, like:\n"
                "/set XAI_API_KEY xai-abc123\n\n" + key_status() + "\n\nThen send /ideas.")
        else:
            tg("sendMessage", chat_id=chat, text="Send: /start YOUR_PIN")
        return
    if chat != state["owner"]:
        return
    doc = msg.get("document") or {}
    if doc.get("file_name", "").startswith("factory-update") and doc["file_name"].endswith(".tar.xz"):
        return safe(apply_update, doc)
    track = msg.get("audio") or (msg.get("document") if (msg.get("document") or {}).get("mime_type", "").startswith("audio") else None)
    if track:
        return safe(save_music, track)
    if state.get("awaiting_notes") and text and not text.startswith("/"):
        jid = state.pop("awaiting_notes")
        save(state)
        jobs.put(("revise", jid, text))
        return say("Got it – rewriting. I'll send the new version for your OK.")
    if text.startswith("/mascot"):
        arg = prompts.LEAD
        if False:
            arg = prompts.LEAD
        say(f"🎨 Drawing a fresh {arg}…")
        return threading.Thread(target=safe, args=(mascot_ref, arg, True), daemon=True).start()
    if text.startswith("/crew"):
        def crew():
            for n in prompts.CREW:
                mascot_ref(n)
                with open(os.path.join(MASCOT_DIR, f"{n}.png"), "rb") as f:
                    tg("sendPhoto", chat_id=state["owner"], files={"photo": f}, caption=f"{n}: {prompts.CREW[n][1]}")
        return threading.Thread(target=safe, args=(crew,), daemon=True).start()
    if text.startswith("/brand"):
        return threading.Thread(target=safe, args=(brand_kit,), daemon=True).start()
    if text.startswith("/music"):
        os.makedirs(video.MUSIC_DIR, exist_ok=True)
        own = [f for f in sorted(os.listdir(video.MUSIC_DIR)) if not f.startswith("_")]
        return say("🎵 Your tracks:\n" + "\n".join(own) if own else
                   "🎵 Using the built-in ambient music. Send me MP3s (e.g. from the YouTube Audio Library) "
                   "and I'll pick one at random for each video. /clearmusic removes them.")
    if text.startswith("/clearmusic"):
        for f in os.listdir(video.MUSIC_DIR):
            if not f.startswith("_"):
                os.remove(os.path.join(video.MUSIC_DIR, f))
        return say("🎵 Removed your tracks – back to the built-in ambient music.")
    if text.startswith("/set "):
        parts = text.split(maxsplit=2)
        tg("deleteMessage", chat_id=chat, message_id=msg["message_id"])  # don't leave keys in the chat
        if len(parts) == 3 and parts[1].upper() in KEYS:
            state.setdefault("env", {})[parts[1].upper()] = parts[2].strip()
            os.environ[parts[1].upper()] = parts[2].strip()
            save(state)
            if parts[1].upper() == "HOST_LOOK":  # new look: update now and redraw the host
                prompts.HOST_LOOK = parts[2].strip()
                prompts.CREW = {prompts.HOST_NAME: (prompts.HOST_LOOK, "every topic")}
                prompts.CAST = f"  - {prompts.HOST_NAME}: {prompts.HOST_LOOK}."
                threading.Thread(target=safe, args=(mascot_ref, prompts.LEAD, True), daemon=True).start()
            say(f"🔑 Saved {parts[1].upper()} (your message was deleted for safety).\n\n" + key_status())
        else:
            say("Use: /set NAME value\n\n" + key_status())
        return
    if text.startswith("/keys"):
        return say(key_status())
    if text.startswith("/ideas"):
        threading.Thread(target=safe, args=(research,), daemon=True).start()
    elif text.startswith("/make "):
        jobs.put(("script", text[6:].strip(), None, None, "short"))
        say(f"Queued as an animated Short. Videos waiting: {jobs.qsize()}")
    elif text.startswith("/long "):
        jobs.put(("script", text[6:].strip(), None, None, "long"))
        say(f"Queued as a long video. Videos waiting: {jobs.qsize()}")
    else:
        say("Commands:\n/ideas – find new ideas now (also runs every Monday 7am)\n"
            "/make <topic> – animated Short on your own topic\n/long <topic> – long video on your own topic\n/brand – profile picture + banner with your host\n"
            "/crew – see your host\n/mascot – redesign your host\n/music – background music (send MP3s to add)\n"
            "/set NAME value – save a key\n/keys – see which keys are saved")


KEYS = ["XAI_API_KEY", "ELEVENLABS_API_KEY", "UPLOAD_POST_API_KEY", "UPLOAD_POST_USER", "ELEVENLABS_VOICE_ID",
        "LONG_MINUTES", "MUSIC_VOLUME", "VIDEO_CLIPS", "SCRIPT_APPROVAL", "HOST_LOOK", "FORMAT",
        "ANTHROPIC_API_KEY"]


def key_status():
    lines = [("✅ " if os.environ.get(k) else "⬜ ") + k for k in KEYS]
    return ("Keys:\n" + "\n".join(lines) + "\n\nOnly the first 2 are required. Upload-Post ones = auto-upload "
            "to YouTube (optional – without them you get files to upload yourself). LONG_MINUTES = video length (default 8). MUSIC_VOLUME = 0.1 quiet … 0.5 loud (default 0.3). "
            "VIDEO_CLIPS = moving AI clips per video, ~50p each (default 0).")


def handle_tap(cb):
    tg("answerCallbackQuery", callback_query_id=cb["id"])
    if cb["message"]["chat"]["id"] != state["owner"]:
        return
    kind, key = cb["data"].split(":", 1)
    if kind in ("mk", "ml") and key in state["ideas"]:
        idea = state["ideas"].pop(key)
        save(state)
        fmt = "short" if kind == "mk" else "long"
        jobs.put(("script", f"{idea['title']} (hook: {idea.get('hook', '')}; context: {idea.get('why_now', '')})",
                  None, None, fmt))
        say(f"👍 Queued ({'animated Short' if fmt == 'short' else 'long video'}): {idea['title']}")
    elif kind == "ap" and key in state.get("drafts", {}):
        jobs.put(("make", key))
        say("👍 Approved – making the video now.")
    elif kind == "ch" and key in state.get("drafts", {}):
        state["awaiting_notes"] = key
        save(state)
        say("✏️ What should I change? Reply with your notes, e.g. 'scene 4 joke isn't funny, make the intro "
            "punchier, drop the bit about dopamine'.")
    elif kind == "dr" and key in state.get("drafts", {}):
        state["drafts"].pop(key)
        save(state)
        say("🗑 Dropped. Pick another idea, or send /make <topic>.")
    elif kind == "ps" and key in state["shorts"]:
        sh = state["shorts"].pop(key)
        save(state)
        try:
            publish.post_short(sh["path"], sh["title"])
            say(f"🚀 Short posted: {sh['title']}")
        except Exception as e:
            say(f"❌ Short didn't post: {e}")
    elif kind == "sk":
        state["shorts"].pop(key, None)
        save(state)
        say("Skipped.")


def brand_kit():
    """Profile picture + channel banner featuring the mascot, ready to upload in YouTube/TikTok."""
    from PIL import Image, ImageDraw, ImageFont
    say("🎨 Making your profile picture and banner…")
    d = os.path.join(DATA, "brand")
    os.makedirs(d, exist_ok=True)
    pfp = os.path.join(d, "profile.png")
    with open(pfp, "wb") as f:
        f.write(ai.image_ref(f"Keep this exact character identical. {prompts.LEAD} from the chest up, big friendly "
                             "smile, one eyebrow raised, holding up a small glowing yellow brain, centred, filling "
                             "the frame. " + prompts.IMAGE_STYLE, mascot_ref(prompts.LEAD), "1:1"))
    im = Image.open(pfp).convert("RGB")
    side = min(im.size)
    im.crop(((im.width - side) // 2, (im.height - side) // 2, (im.width + side) // 2, (im.height + side) // 2)) \
        .resize((800, 800)).save(pfp)
    raw = os.path.join(d, "banner_src.jpg")
    with open(raw, "wb") as f:
        f.write(ai.image_ref(f"Keep this exact character identical. Wide scene: {prompts.LEAD} on the far left "
                             "leaning on a huge friendly cartoon brain on the far right, both grinning, a few small "
                             "doodled lightbulbs and question marks floating around, big empty white space in the "
                             "middle. " + prompts.IMAGE_STYLE, mascot_ref(prompts.LEAD), "16:9"))
    b = Image.open(raw).convert("RGB")
    sc = max(2560 / b.width, 1440 / b.height)
    b = b.resize((int(b.width * sc) + 1, int(b.height * sc) + 1))
    b = b.crop(((b.width - 2560) // 2, (b.height - 1440) // 2, (b.width - 2560) // 2 + 2560, (b.height - 1440) // 2 + 1440))
    dr = ImageDraw.Draw(b)
    big = ImageFont.truetype(video.FONT, 120)
    small = ImageFont.truetype(video.FONT, 54)
    for txt, font, y in (("THE RESILIENT MIND", big, 600), ("Your brain, explained. New videos Tue & Fri", small, 760)):
        wdt = dr.textlength(txt, font=font)
        dr.text(((2560 - wdt) / 2, y), txt, font=font, fill=(20, 20, 20), stroke_width=6, stroke_fill=(255, 221, 0))
    banner = os.path.join(d, "banner.jpg")
    b.save(banner, "JPEG", quality=92)
    for path, name, cap in ((pfp, "profile.png", "👤 Profile picture (800×800). YouTube Studio app → your picture → "
                                                  "Edit channel → profile picture. Same on TikTok."),
                            (banner, "banner.jpg", "🖼 Channel banner (2560×1440, text kept in YouTube's safe area). "
                                                   "Edit channel → Banner.")):
        with open(path, "rb") as f:
            tg("sendDocument", chat_id=state["owner"], files={"document": (name, f)}, caption=cap)


def apply_update(doc):
    """Install a new version sent by you as factory-update*.tar.xz, then restart (Docker brings the bot back)."""
    import io
    import tarfile
    if jobs.qsize() or state.get("busy"):
        return say("⏳ A video is being made – send the update again when it's finished.")
    info = requests.get(f"{TG}/getFile", params={"file_id": doc["file_id"]}, timeout=60).json()["result"]
    data = requests.get(f"https://api.telegram.org/file/bot{os.environ['TELEGRAM_BOT_TOKEN']}/{info['file_path']}",
                        timeout=300).content
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:xz") as t:
        names = t.getnames()
        if not names or any(not n.startswith("app") or ".." in n for n in names):
            return say("❌ That doesn't look like a factory update – nothing changed.")
        t.extractall("/srv", filter="data")
    save(state)
    try:  # tell Telegram this message is done, so it isn't handed to the bot again after the restart
        requests.get(f"{TG}/getUpdates", params={"offset": state.get("offset", 0), "timeout": 0}, timeout=20)
    except Exception:
        pass
    say(f"✅ Update installed ({len(names)} files). Restarting – back in about 20 seconds.")
    time.sleep(2)
    os._exit(0)


def save_music(track):
    if track.get("file_size", 0) > 20_000_000:
        return say("That file's over 20MB – Telegram won't let me download it. Try a shorter track.")
    info = requests.get(f"{TG}/getFile", params={"file_id": track["file_id"]}, timeout=60).json()["result"]
    data = requests.get(f"https://api.telegram.org/file/bot{os.environ['TELEGRAM_BOT_TOKEN']}/{info['file_path']}",
                        timeout=300).content
    name = "".join(c for c in (track.get("file_name") or track.get("title") or "track") if c.isalnum() or c in "._- ")
    if not name.lower().endswith((".mp3", ".m4a", ".wav", ".ogg")):
        name += os.path.splitext(info["file_path"])[1] or ".mp3"
    os.makedirs(video.MUSIC_DIR, exist_ok=True)
    with open(os.path.join(video.MUSIC_DIR, name), "wb") as f:
        f.write(data)
    say(f"🎵 Added '{name}'. I'll mix it quietly under future videos. /music to see all tracks.")


def safe(fn, *a):
    try:
        fn(*a)
    except Exception as e:
        traceback.print_exc()
        say(f"❌ {fn.__name__} failed: {str(e)[:1500]}")


def scheduler():
    while True:
        now = datetime.now(TZ)
        if (state.get("owner") and now.weekday() == 0 and now.hour >= int(os.getenv("RESEARCH_HOUR", "7"))
                and state.get("last_research") != now.date().isoformat()):
            safe(research)
        cleanup()
        time.sleep(300)


def main():
    global state
    os.makedirs(DATA, exist_ok=True)
    state = load()
    os.environ.update(state.get("env", {}))
    state["busy"] = False
    if not state.get("dl_token"):
        state["dl_token"] = secrets.token_urlsafe(16)
        save(state)
    os.makedirs(os.path.join(DATA, "jobs"), exist_ok=True)
    threading.Thread(target=file_server, daemon=True).start()
    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=scheduler, daemon=True).start()
    print("Factory running.")
    while True:
        try:
            offset = state.get("offset", 0)
            res = requests.get(f"{TG}/getUpdates", params={"timeout": 50, "offset": offset}, timeout=60).json()
            for u in res.get("result", []):
                state["offset"] = u["update_id"] + 1  # remembered on disk, so a restart never repeats a message
                save(state)
                if "message" in u:
                    handle_message(u["message"])
                elif "callback_query" in u:
                    handle_tap(u["callback_query"])
        except Exception:
            traceback.print_exc()
            time.sleep(5)


if __name__ == "__main__":
    main()
