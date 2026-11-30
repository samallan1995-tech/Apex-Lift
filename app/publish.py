"""Uploading: long videos to YouTube (private, you press Publish), Shorts via Upload-Post."""
import os
import requests

UP = "https://api.upload-post.com/api/upload"


def _up_headers():
    return {"Authorization": f"Apikey {os.environ['UPLOAD_POST_API_KEY']}"}


def youtube_long(path, title, description, tags, thumb):
    """Long video to YouTube as PRIVATE (you press Publish), via Upload-Post - no Google setup needed."""
    fields = [("user", os.environ["UPLOAD_POST_USER"]), ("platform[]", "youtube"),
              ("title", title[:100]), ("description", description[:4900]),
              ("privacyStatus", "private"), ("categoryId", "27"), ("selfDeclaredMadeForKids", "false")]
    fields += [("tags[]", t) for t in tags[:15]]
    with open(path, "rb") as v, open(thumb, "rb") as t:
        r = requests.post(UP, headers=_up_headers(), data=fields, timeout=3600,
                          files={"video": ("video.mp4", v, "video/mp4"),
                                 "thumbnail": ("thumb.jpg", t, "image/jpeg")})
    r.raise_for_status()
    return r.text[:500]


def post_short(path, title):
    platforms = [p.strip() for p in os.getenv("SHORT_PLATFORMS", "tiktok,youtube").split(",") if p.strip()]
    fields = [("title", title), ("user", os.environ["UPLOAD_POST_USER"])] + [("platform[]", p) for p in platforms]
    with open(path, "rb") as f:
        r = requests.post(UP, headers=_up_headers(),
                          data=fields, files={"video": ("short.mp4", f, "video/mp4")}, timeout=900)
    r.raise_for_status()
    return r.text[:500]
