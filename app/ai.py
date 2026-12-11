"""Calls to Grok (text + images) and ElevenLabs (voice)."""
import base64
import json
import os
import re

import requests

XAI = "https://api.x.ai/v1"
TEXT_MODEL = os.getenv("XAI_TEXT_MODEL", "grok-4.3")
IMAGE_MODEL = os.getenv("XAI_IMAGE_MODEL", "grok-imagine-image")
DAN = "BHr135B5EUBtaWheVj8S"  # "Dan - warm & Engaging British Male" (ElevenLabs Voice Library)
FALLBACK_VOICE = "JBFqnCBsd6RMkjVDRZzb"  # 'George', built-in warm British male
VOICE_MODEL = os.getenv("ELEVENLABS_MODEL", "eleven_flash_v2_5")     # half-price credits


def _xai_headers():
    return {"Authorization": f"Bearer {os.environ['XAI_API_KEY']}", "Content-Type": "application/json"}


def _json(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M)
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1])


def ask(system, user, search=False):
    """Ask Grok for a JSON answer. search=True lets it look things up live on the web and X."""
    if search:
        body = {"model": TEXT_MODEL,
                "input": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "tools": [{"type": "web_search"}, {"type": "x_search"}]}
        r = requests.post(f"{XAI}/responses", headers=_xai_headers(), json=body, timeout=900)
        if r.ok:
            data = r.json()
            text = data.get("output_text") or "".join(
                c.get("text", "") for o in data.get("output", []) if o.get("type") == "message"
                for c in o.get("content", []))
            return _json(text)
        print(f"[ai] live search unavailable ({r.status_code}: {r.text[:200]}), answering without it")
    body = {"model": TEXT_MODEL, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    r = requests.post(f"{XAI}/chat/completions", headers=_xai_headers(), json=body, timeout=900)
    r.raise_for_status()
    return _json(r.json()["choices"][0]["message"]["content"])


def image(prompt, aspect="16:9"):
    """Return JPEG/PNG bytes for one Grok Imagine picture."""
    body = {"model": IMAGE_MODEL, "prompt": prompt, "n": 1, "response_format": "b64_json",
            "aspect_ratio": aspect}
    r = requests.post(f"{XAI}/images/generations", headers=_xai_headers(), json=body, timeout=300)
    if r.status_code == 400:  # older models don't take aspect_ratio; we crop to fit anyway
        body.pop("aspect_ratio")
        r = requests.post(f"{XAI}/images/generations", headers=_xai_headers(), json=body, timeout=300)
    r.raise_for_status()
    d = r.json()["data"][0]
    if d.get("b64_json"):
        return base64.b64decode(d["b64_json"])
    return requests.get(d["url"], timeout=120).content


def _tts(voice_id, text):
    return requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps",
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"], "Content-Type": "application/json"},
        json={"text": text, "model_id": VOICE_MODEL,
              "voice_settings": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.15}},
        timeout=900)


def _add_library_voice(voice_id):
    """Library voices sometimes need adding to your account before the API can use them. Do it automatically."""
    h = {"xi-api-key": os.environ["ELEVENLABS_API_KEY"]}
    try:
        r = requests.get("https://api.elevenlabs.io/v1/shared-voices", headers=h, timeout=60,
                         params={"search": "Dan warm Engaging British", "page_size": 50})
        for v in r.json().get("voices", []):
            if v.get("voice_id") == voice_id:
                a = requests.post(f"https://api.elevenlabs.io/v1/voices/add/{v['public_owner_id']}/{voice_id}",
                                  headers=h, json={"new_name": "Dan - warm & Engaging British Male"}, timeout=60)
                if a.ok:
                    return a.json().get("voice_id", voice_id)
                print(f"[ai] couldn't add library voice: {a.status_code} {a.text[:200]}")
    except Exception as e:
        print(f"[ai] library voice lookup failed: {e}")
    return None


voice_note = None  # set when we had to fall back, so the bot can tell you


def voice(text):
    """Return (mp3 bytes, [(word, start_sec, end_sec), ...]) from ElevenLabs, using Dan."""
    global voice_note
    vid = os.getenv("ELEVENLABS_VOICE_ID") or DAN
    r = _tts(vid, text)
    if r.status_code in (400, 401, 402, 403, 404, 422) and vid == DAN:
        added = _add_library_voice(DAN)
        if added:
            os.environ["ELEVENLABS_VOICE_ID"] = added
            r = _tts(added, text)
        if not r.ok:
            voice_note = (f"Dan's voice didn't work ({r.status_code}: {r.text[:150]}), so this video used George. "
                          "Dan needs the paid Starter plan - check it's active.")
            r = _tts(FALLBACK_VOICE, text)
    r.raise_for_status()
    data = r.json()
    a = data["alignment"]
    return base64.b64decode(data["audio_base64"]), words_from_chars(
        a["characters"], a["character_start_times_seconds"], a["character_end_times_seconds"])


def words_from_chars(chars, starts, ends):
    words, cur, s = [], "", None
    for ch, st, en in zip(chars, starts, ends):
        if ch.isspace():
            if cur:
                words.append((cur, s, last))
            cur, s = "", None
            continue
        if not cur:
            s = st
        cur += ch
        last = en
    if cur:
        words.append((cur, s, last))
    return words


def image_ref(prompt, refs, aspect="16:9"):
    """Picture that keeps mascot(s) looking identical, using their reference pictures (one or a list).
    Tries xAI's edit endpoint two ways; if neither works, falls back to a normal picture."""
    refs = refs if isinstance(refs, list) else [refs]
    urls = [{"url": "data:image/png;base64," + base64.b64encode(r).decode()} for r in refs]
    attempts = [
        dict(files=[("image", (f"ref{i}.png", r, "image/png")) for i, r in enumerate(refs)],
             data={"model": IMAGE_MODEL, "prompt": prompt, "response_format": "b64_json", "aspect_ratio": aspect},
             headers={"Authorization": f"Bearer {os.environ['XAI_API_KEY']}"}),
        dict(json={"model": IMAGE_MODEL, "prompt": prompt, "response_format": "b64_json", "aspect_ratio": aspect,
                   **({"image": urls[0]} if len(urls) == 1 else {"images": urls})}, headers=_xai_headers()),
    ]
    for kw in attempts:
        try:
            r = requests.post(f"{XAI}/images/edits", timeout=300, **kw)
            if r.ok:
                d = r.json()["data"][0]
                return base64.b64decode(d["b64_json"]) if d.get("b64_json") else requests.get(d["url"], timeout=120).content
            print(f"[ai] image edit attempt failed {r.status_code}: {r.text[:200]}")
        except Exception as e:
            print(f"[ai] image edit attempt error: {e}")
    return image(prompt, aspect)


def video_clip(prompt, image_bytes, seconds=6, aspect="16:9"):
    """Optional: turn a scene's picture into a short moving clip with Grok Imagine video. Returns mp4 bytes or None."""
    import time as _t
    body = {"model": os.getenv("XAI_VIDEO_MODEL", "grok-imagine-video"), "prompt": prompt, "duration": seconds,
            "aspect_ratio": aspect, "resolution": os.getenv("VIDEO_RESOLUTION", "720p"),
            "image": {"url": "data:image/jpeg;base64," + base64.b64encode(image_bytes).decode()}}
    try:
        r = requests.post(f"{XAI}/videos/generations", headers=_xai_headers(), json=body, timeout=120)
        if not r.ok:
            print(f"[ai] video clip refused {r.status_code}: {r.text[:200]}")
            return None
        rid = r.json().get("request_id") or r.json().get("id")
        for _ in range(60):  # up to ~10 minutes
            _t.sleep(10)
            s = requests.get(f"{XAI}/videos/{rid}", headers=_xai_headers(), timeout=60).json()
            url = (s.get("video") or {}).get("url") or s.get("url")
            if url:
                return requests.get(url, timeout=300).content
            if str(s.get("status", "")).lower() in ("failed", "error", "expired"):
                return None
    except Exception as e:
        print(f"[ai] video clip error: {e}")
    return None


writer_note = ""


def write(prompt, user="Write it."):
    """The writing/editing steps. Uses Claude if ANTHROPIC_API_KEY is set (much better writing), else Grok.
    Claude hands its answer back through a 'tool', so it always arrives as valid, complete JSON."""
    global writer_note
    key = os.getenv("ANTHROPIC_API_KEY")
    writer_note = "Grok (no Claude key set)"
    if key:
        tool = {"name": "submit", "description": "Hand in the finished result as the JSON object the instructions ask for.",
                "input_schema": {"type": "object", "additionalProperties": True}}
        for attempt in range(2):
            try:
                r = requests.post("https://api.anthropic.com/v1/messages", timeout=900,
                                  headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                                           "content-type": "application/json"},
                                  json={"model": os.getenv("WRITER_MODEL", "claude-sonnet-5-5"), "max_tokens": 20000,
                                        "system": prompt + "\n\nHand in your answer with the submit tool.",
                                        "tools": [tool], "tool_choice": {"type": "tool", "name": "submit"},
                                        "messages": [{"role": "user", "content": user}]})
                if not r.ok:
                    print(f"[ai] Claude writer failed {r.status_code}: {r.text[:200]} - using Grok")
                    writer_note = f"Grok – your Claude key didn't work ({r.status_code}: {r.text[:120]})"
                    break
                data = r.json()
                out = next((b.get("input") for b in data.get("content", []) if b.get("type") == "tool_use"), None)
                if isinstance(out, dict) and out and data.get("stop_reason") != "max_tokens":
                    writer_note = "Claude"
                    return out
                writer_note = f"Grok – Claude's answer was cut short ({data.get('stop_reason')})"
            except Exception as e:
                print(f"[ai] Claude writer error {e}")
                writer_note = f"Grok – Claude error ({str(e)[:100]})"
    return ask(prompt, user, search=False)
