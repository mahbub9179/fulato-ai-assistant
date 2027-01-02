"""The most viewed videos of a channel, from its public page. No key, no sign-in."""
from __future__ import annotations

import json
import re
import urllib.parse

import requests

HEAD = {"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US,en;q=0.9", "Cookie": "SOCS=CAI"}
HOME = "https://www.youtube.com"


def _walk(o, key):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == key:
                yield v
            yield from _walk(v, key)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v, key)


def _data(html: str) -> dict:
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", html, re.S)
    return json.loads(m.group(1)) if m else {}


def views(text: str) -> int:
    m = re.search(r"([\d.,]+)\s*([KMB]?)", text or "")
    if not m:
        return 0
    unit = {"K": 1e3, "M": 1e6, "B": 1e9}.get(m.group(2), 1)
    num = m.group(1).replace(",", "")
    try:
        return int(float(num) * unit)
    except ValueError:
        return 0


def _videos(data) -> list[dict]:
    out = []
    for v in _walk(data, "lockupViewModel"):
        vid, title = v.get("contentId") or "", next((t.get("content") for t in _walk(v.get("metadata") or {}, "title") if isinstance(t, dict)), "")
        parts = [p.get("text", {}).get("content", "") for row in _walk(v.get("metadata") or {}, "metadataParts") for p in row]
        seen = next((p for p in parts if re.match(r"^[\d.,]+[KMB]?( views?)?$", p)), "")
        if vid and title:
            out.append({"title": title, "views": views(seen), "url": f"{HOME}/watch?v={vid}"})
    for v in _walk(data, "videoRenderer"):
        title = "".join(r.get("text", "") for r in (v.get("title") or {}).get("runs", []))
        if v.get("videoId") and title:
            out.append({"title": title, "views": views((v.get("viewCountText") or {}).get("simpleText", "")), "url": f"{HOME}/watch?v={v['videoId']}"})
    return list({v["url"]: v for v in out}.values())


def channel_page(channel: str) -> str:
    """The address of a channel from a link, a @handle or its name. Only ever a page of youtube.com."""
    c = (channel or "").strip()
    m = re.search(r"youtube\.com/(@[\w.\-%]+|channel/[\w-]+|c/[\w.\-%]+|user/[\w.-]+)", c)
    if m:
        return f"{HOME}/{m.group(1)}"
    if re.fullmatch(r"@[\w.\-]+", c):
        return f"{HOME}/{c}"
    r = requests.get(f"{HOME}/results?search_query={urllib.parse.quote_plus(c)}&sp=EgIQAg%253D%253D", headers=HEAD, timeout=10)
    found = next(_walk(_data(r.text), "channelRenderer"), None) or {}
    path = next((u for u in _walk(found, "canonicalBaseUrl")), "")
    return HOME + path if path.startswith("/") else ""


def most_viewed(channel: str, count: int = 10) -> dict:
    page = channel_page(channel)
    if not page:
        raise LookupError(f'No YouTube channel called "{channel}" was found.')
    r = requests.get(page + "/videos", headers=HEAD, timeout=12)
    if not r.ok:
        raise LookupError(f"YouTube did not open that channel (HTTP {r.status_code}).")
    d = _data(r.text)
    name = next((m.get("title") for m in _walk(d, "channelMetadataRenderer")), "") or channel
    videos, whole = _videos(d), False
    chip = next((c for c in _walk(d, "chipViewModel") if c.get("text") == "Popular"), None)
    token = next((t.get("token") for t in _walk(chip or {}, "continuationCommand")), "")
    key, ver = (re.search(rf'"{k}":"([^"]+)', r.text) for k in ("INNERTUBE_API_KEY", "INNERTUBE_CLIENT_VERSION"))
    if token and key and ver:
        try:
            p = requests.post(f"{HOME}/youtubei/v1/browse?key={key.group(1)}", headers=HEAD, timeout=12, json={
                "context": {"client": {"clientName": "WEB", "clientVersion": ver.group(1), "hl": "en", "gl": "US"}}, "continuation": token})
            if more := _videos(p.json()):
                videos, whole = more, True
        except (requests.RequestException, ValueError):
            pass
    videos.sort(key=lambda v: -v["views"])
    return {"channel": name, "url": page, "videos": videos[:count], "whole": whole or len(videos) < 30}
