"""Checks every source: must be a study, NHS, university or official body - and the link must really exist."""
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import requests

TRUSTED_ENDINGS = (
    "nhs.uk", "ac.uk", ".edu", "gov.uk", ".gov", "nih.gov", "who.int", "nice.org.uk", "cochrane.org",
    "doi.org", "nature.com", "science.org", "sciencedirect.com", "cell.com", "thelancet.com", "bmj.com",
    "jamanetwork.com", "nejm.org", "springer.com", "link.springer.com", "wiley.com", "onlinelibrary.wiley.com",
    "tandfonline.com", "sagepub.com", "frontiersin.org", "plos.org", "journals.plos.org", "pnas.org", "apa.org",
    "psycnet.apa.org", "academic.oup.com", "cambridge.org", "royalsocietypublishing.org", "elifesciences.org",
    "mdpi.com", "karger.com", "ox.ac.uk", "cam.ac.uk", "ucl.ac.uk", "kcl.ac.uk",
    "ons.gov.uk", "rcpsych.ac.uk", "bps.org.uk", "mpg.de", "nasa.gov", "esa.int", "noaa.gov", "nber.org",
    "bankofengland.co.uk", "fca.org.uk", "moneyhelper.org.uk", "ifs.org.uk", "oecd.org", "imf.org",
    "worldbank.org", "federalreserve.gov", "ecb.europa.eu", "bis.org", "stlouisfed.org", "nationalarchives.gov.uk",
)
UA = {"User-Agent": "Mozilla/5.0 (compatible; ResilientMindFactCheck/1.0)"}
_cache = {}


def trusted(url):
    host = (urlparse(url).hostname or "").lower()
    return any(host == e.lstrip(".") or host.endswith("." + e.lstrip(".")) for e in TRUSTED_ENDINGS)


def alive(url):
    """True if the page exists. Publishers that block robots (401/403/429) count as existing; 404 does not."""
    if url in _cache:
        return _cache[url]
    ok = False
    try:
        r = requests.get(url, headers=UA, timeout=15, allow_redirects=True, stream=True)
        ok = r.status_code < 400 or r.status_code in (401, 403, 429)
        r.close()
    except Exception:
        ok = False
    _cache[url] = ok
    return ok


def check_scenes(scenes, allow=()):
    """Keep only good sources on each scene. Returns indexes of scenes that cited sources but lost all of them."""
    urls = {s.get("url", "") for sc in scenes for s in (sc.get("sources") or []) if isinstance(s, dict)}
    with ThreadPoolExecutor(8) as ex:
        results = dict(zip(urls, ex.map(lambda u: bool(u) and (trusted(u) or u in allow) and alive(u), urls)))
    broken = []
    for i, sc in enumerate(scenes):
        had = [s for s in (sc.get("sources") or []) if isinstance(s, dict) and s.get("url")]
        good = [s for s in had if results.get(s["url"])]
        sc["sources"] = good
        if had and not good:
            broken.append(i)
    return broken


def source_list(*scene_lists):
    seen, lines = set(), []
    for scenes in scene_lists:
        for sc in scenes:
            for s in sc.get("sources") or []:
                if s["url"] not in seen:
                    seen.add(s["url"])
                    lines.append(f"• {s.get('title') or urlparse(s['url']).hostname}: {s['url']}")
    return lines


# ---------- reading the source pages themselves ----------
_pages = {}


def page_text(url, limit=20000):
    """Plain text of a source page (empty if it can't be read, e.g. blocked or a PDF)."""
    import html
    import re
    if url in _pages:
        return _pages[url]
    text = ""
    try:
        r = requests.get(url, headers=UA, timeout=20, allow_redirects=True)
        if r.ok and "html" in r.headers.get("content-type", "html"):
            t = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header)[^>]*>.*?</\1>", " ", r.text)
            t = html.unescape(re.sub(r"(?s)<[^>]+>", " ", t))
            text = re.sub(r"\s+", " ", t).strip()[:limit]
    except Exception:
        text = ""
    _pages[url] = text
    return text


def _norm(s):
    import re
    return re.sub(r"[^a-z0-9% ]+", " ", str(s).lower()).split()


def quote_found(quote, text):
    """True if the quoted sentence really is on the page (allows tiny differences in punctuation/spacing)."""
    q, t = _norm(quote), _norm(text)
    if len(q) < 4:
        return False
    if " ".join(q) in " ".join(t):
        return True
    grams = {tuple(q[i:i + 4]) for i in range(len(q) - 3)}
    page = {tuple(t[i:i + 4]) for i in range(len(t) - 3)}
    return len(grams & page) / len(grams) >= 0.85
