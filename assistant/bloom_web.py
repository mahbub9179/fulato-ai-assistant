"""Reading the web: pages, tables and lists on them, and figures that change all the time.

Only public addresses, also after a redirect. What a site forbids to programs in its robots.txt is left alone, and
between two pages of the same site there is a pause."""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.robotparser
from collections import Counter

import requests

from . import bloom_data
from .pilot_skills import _is_safe_public_url

AGENT = "FULATO/1.8 (personal assistant)"
LARGEST = 12_000_000


def get(url: str, seconds: float = 15, accept: str = "") -> requests.Response:
    """One address. Every step of a redirect is checked, so that no page can lead into the home network."""
    ses = requests.Session()
    ses.trust_env = False
    end = time.monotonic() + seconds * 2
    for _ in range(6):
        if not _is_safe_public_url(url):
            raise ValueError(f"This address is not public, so it is not opened: {url[:120]}")
        r = ses.get(url, timeout=seconds, stream=True, allow_redirects=False, headers={"User-Agent": AGENT, "Accept-Language": "*", **({"Accept": accept} if accept else {})})
        if r.is_redirect or r.is_permanent_redirect:
            url = urllib.parse.urljoin(url, r.headers.get("location") or "")
            r.close()
            continue
        got = bytearray()
        for part in r.iter_content(65536):
            got += part
            if len(got) > LARGEST or time.monotonic() > end:
                break
        r._content, r.url = bytes(got), url
        if "charset" not in (r.headers.get("content-type") or "").lower():
            m = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", r.content[:4000], re.I)
            r.encoding = m.group(1).decode("ascii") if m else r.apparent_encoding if len(r.content) < 400_000 else "utf-8"
        return r
    raise ValueError("The address leads in a circle.")


def allowed(url: str) -> bool:
    """What the site says about programs that collect."""
    u = urllib.parse.urlparse(url)
    try:
        r = get(f"{u.scheme}://{u.netloc}/robots.txt", 8)
    except (requests.RequestException, ValueError):
        return True
    if r.status_code in (401, 403):
        return False
    if not r.ok or "<html" in r.text[:300].lower():
        return True
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(r.text.splitlines())
    return rp.can_fetch("FULATO", url)


def rendered(url: str) -> str:
    """The page after its scripts have run, for sites that are empty without them. "" when no browser is there."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return ""
    known: dict[str, bool] = {}

    def gate(route):
        host = urllib.parse.urlparse(route.request.url).netloc
        if host not in known:
            known[host] = _is_safe_public_url(route.request.url)
        if route.request.resource_type in ("image", "media", "font") or not known[host]:
            return route.abort()
        return route.continue_()
    try:
        with sync_playwright() as p:
            b = next((x for how in ({}, {"channel": "msedge"}, {"channel": "chrome"}) if (x := _start(p, how))), None)
            if not b:
                return ""
            try:
                page = b.new_context(accept_downloads=False).new_page()
                page.route("**/*", gate)
                page.goto(url, timeout=20_000, wait_until="domcontentloaded")
                try:
                    page.wait_for_load_state("networkidle", timeout=6000)
                except Exception:  # noqa: BLE001 - some pages never stop loading
                    pass
                return page.content()
            finally:
                b.close()
    except Exception:  # noqa: BLE001
        return ""


def _start(p, how):
    try:
        return p.chromium.launch(**how)
    except Exception:  # noqa: BLE001
        return None


# ── tables and lists of a page ──────────────────────────────────────────────
def _text(x) -> str:
    return " ".join(x.get_text(" ").split())


def _blocks(soup, url: str) -> bloom_data.Table | None:
    """The list a page is about: many parts side by side that are built alike, such as products, jobs or news."""
    best, most = None, 0.0
    for parent in soup.find_all(["ul", "ol", "div", "section", "main", "tbody", "article"]):
        if parent.find_parent(["nav", "footer", "header", "aside"]):
            continue
        groups: dict = {}
        for c in parent.find_all(recursive=False):
            groups.setdefault((c.name, next(iter(c.get("class") or []), "")), []).append(c)
        for same in groups.values():
            if len(same) < 4:
                continue
            texts = [_text(s) for s in same[:60]]
            full = [t for t in texts if len(t) > 12]
            if len(full) < len(texts) * 0.7 or len(set(texts)) < len(texts) * 0.6:
                continue
            parts = sum(len([1 for _ in s.stripped_strings]) for s in same[:20]) / min(20, len(same))
            score = min(len(same), 60) ** 0.7 * min(parts, 12) * min(1, sum(map(len, full)) / len(full) / 60)
            if score > most:
                best, most = same, score
    if not best:
        return None
    recs = []
    for item in best:
        rec: dict = {}
        head = item.find(["h1", "h2", "h3", "h4", "h5"]) or max(item.find_all("a", href=True), key=lambda a: len(_text(a)), default=None)
        link = (head.find("a", href=True) or head.find_parent("a", href=True) if head is not None and head.name != "a" else head) or item.find("a", href=True)
        if head is not None:
            a = head if head.name == "a" else head.find("a")
            rec["name"] = (a.get("title") if a is not None and "…" in _text(head) + ("…" if _text(head).endswith("...") else "") else "") or _text(head)
        count: Counter = Counter()
        for s in item.find_all(string=True):
            t, e = " ".join(s.split()), s.parent
            if not t or e.name in ("script", "style", "noscript") or t in rec.get("name", ""):
                continue
            k = next((c for p in (e, e.parent) for c in (p.get("itemprop"), *(p.get("class") or [])) if c and re.search(r"[a-z]{3}", c) and len(c) < 30), None) or e.name
            k = "price" if re.search(r"price|cost", k, re.I) else "date" if e.name == "time" else k.replace("_", " ").replace("-", " ")
            count[k] += 1
            rec[k if count[k] == 1 else f"{k} {count[k]}"] = t
        stars = item.find(class_=re.compile(r"star|rating", re.I))
        if stars is not None and not _text(stars) and (w := [c for c in stars.get("class") or [] if not re.search("star|rating", c, re.I)]):
            rec["rating"] = " ".join(w)
        if link is not None:
            rec["link"] = urllib.parse.urljoin(url, link["href"])
        recs.append(rec)
    often = Counter(k for r in recs for k in r)
    keep = [k for k in often if often[k] >= max(2, len(recs) * 0.3)][:14]
    keep = [k for k in keep if k in ("name", "link") or len({r.get(k) for r in recs}) > 1]
    return bloom_data.of_records("list", [{k: r.get(k) for k in keep} for r in recs], url) if keep else None


def _marked(soup, url: str) -> bloom_data.Table | None:
    """Lists the site itself describes for search engines."""
    recs = []
    for s in soup.find_all("script", type="application/ld+json"):
        try:
            d = json.loads(s.string or "")
        except ValueError:
            continue
        stack = d if isinstance(d, list) else [d]
        while stack:
            x = stack.pop(0)
            if isinstance(x, dict):
                if isinstance(x.get("itemListElement"), list) and x.get("@type") != "BreadcrumbList":
                    recs += [i.get("item") if isinstance(i, dict) and isinstance(i.get("item"), dict) else i for i in x["itemListElement"]]
                elif isinstance(x.get("@graph"), list):
                    stack += x["@graph"]
                elif x.get("@type") in ("Product", "JobPosting", "Event", "Recipe", "NewsArticle"):
                    recs.append(x)
    recs = [{k: (v.get("name") or v.get("price") or v.get("ratingValue")) if isinstance(v, dict) else v for k, v in r.items() if not k.startswith("@") and not isinstance(v, list)}
            for r in recs if isinstance(r, dict)]
    return bloom_data.of_records("list", recs, url) if len(recs) > 2 and len({k for r in recs for k in r}) > 1 else None


def _next(soup, url: str) -> str:
    a = soup.find(["a", "link"], rel=lambda r: r and "next" in r, href=True) or next(
        (x for li in soup.find_all(class_=re.compile(r"(^|[-_ ])next($|[-_ ])", re.I)) if (x := li if li.name == "a" and li.get("href") else li.find("a", href=True))), None)
    got = urllib.parse.urljoin(url, a["href"]) if a else ""
    return got if got.startswith("http") and urllib.parse.urlparse(got).netloc == urllib.parse.urlparse(url).netloc and got.split("#")[0] != url.split("#")[0] else ""


def collect(url: str, pages: int = 1, check=lambda: None, pause: float = 1.2) -> tuple[list[bloom_data.Table], int, str]:
    """(tables, pages read, note). The tables of several pages become one."""
    from bs4 import BeautifulSoup
    if not allowed(url):
        return [], 0, "The site does not allow programs to collect from this page."
    got: dict[tuple, bloom_data.Table] = {}
    seen, note, n = set(), "", 0
    while url and n < max(1, min(pages, 40)) and url not in seen:
        check()
        if n:
            time.sleep(pause)
            if not allowed(url):
                note = "The site does not allow programs on the next page."
                break
        seen.add(url)
        r = get(url)
        if not r.ok:
            note = f"Page {n + 1} answered with error {r.status_code}."
            break
        n += 1
        kind = (r.headers.get("content-type") or "").lower()
        if "json" in kind:
            return bloom_data._json("data", r.json(), url), n, ""
        if "csv" in kind or url.split("?")[0].endswith((".csv", ".tsv")):
            t = bloom_data._table("data", bloom_data._rows_of_text(bloom_data._decode(r.content)), url)
            return [t] if t else [], n, ""
        text = r.text
        for again in (False, True):
            soup = BeautifulSoup(text, "lxml")
            found = [t for t in bloom_data._html("table", text, url) if len(t.rows) > 1 and len(t.columns) > 1]
            found += [t for t in (_marked(soup, url), _blocks(soup, url)) if t and len(t.rows) > 2]
            if found or again or not (text := rendered(url)):
                break
        for t in found:
            k = tuple(t.columns)
            old = got.get(k) or next((o for c, o in got.items() if n > 1 and o.name.split("_")[0] == t.name.split("_")[0] and len(set(c) & set(k)) >= len(set(c) | set(k)) * 0.5), None)
            if old and n > 1:
                spot = {c: i for i, c in enumerate(t.columns)}
                known = {json.dumps(x, default=str) for x in old.rows}
                new = [[x[spot[c]] if c in spot else None for c in old.columns] for x in t.rows]
                old.rows += [x for x in new if json.dumps(x, default=str) not in known]
            elif not old:
                got[k] = t
        url = _next(soup, url)
    return sorted(got.values(), key=lambda t: -len(t.rows) * min(len(t.columns), 8)), n, note


# ── figures of this moment ──────────────────────────────────────────────────
def _json(url: str, **params):
    r = get(url + ("?" + urllib.parse.urlencode(params) if params else ""), 12, "application/json")
    if not r.ok:
        raise ValueError(f"the source answered with error {r.status_code}")
    return r.json()


def _money(amount: float, a: str, b: str) -> str:
    """Two sources; the second one knows more currencies."""
    try:
        d = _json("https://api.frankfurter.dev/v1/latest", base=a, symbols=b)
        rate, when, src = d["rates"][b], d["date"], "European Central Bank"
    except (requests.RequestException, ValueError, KeyError):
        d = _json(f"https://open.er-api.com/v6/latest/{a}")
        if b not in d.get("rates", {}):
            return f"I know no rate for {a} to {b}."
        rate, when, src = d["rates"][b], d["time_last_update_utc"][:16], "open.er-api.com"
    return f"{amount:,.10g} {a} = {amount * rate:,.2f} {b} (1 {a} = {rate:,.6g} {b}, {src}, {when}). Banks and cards take a little more."


def _place(name: str) -> dict:
    got = _json("https://geocoding-api.open-meteo.com/v1/search", count=1, format="json", name=name).get("results")
    if not got:
        raise ValueError(f"I found no place called {name}")
    return got[0]


def live(kind: str, what: str = "", to: str = "", amount: float = 1) -> str:
    """Every answer says where it comes from and from when it is."""
    kind, what, to = kind.strip().lower(), what.strip(), to.strip()
    if kind == "currency":
        a, b = (re.sub(r"[^A-Za-z]", "", x).upper() for x in (what, to or "USD"))
        if len(a) != 3 or len(b) != 3:
            return "Give the currencies as three letters, e.g. EUR and USD."
        return _money(amount or 1, a, b) if a != b else "That is the same currency."
    if kind == "crypto":
        cur = (to or "usd").lower()
        found = _json("https://api.coingecko.com/api/v3/search", query=what or "bitcoin").get("coins") or []
        exact = [c for c in found if what.lower() in (c["symbol"].lower(), c["name"].lower(), c["id"])]
        coin = min(exact or found, key=lambda c: c.get("market_cap_rank") or 10**9, default=None)
        if not coin:
            return f"I found no coin called {what}."
        d = _json("https://api.coingecko.com/api/v3/simple/price", ids=coin["id"], vs_currencies=cur, include_24hr_change="true", include_last_updated_at="true").get(coin["id"]) or {}
        if cur not in d:
            return f"There is no price of {coin['name']} in {cur.upper()}."
        return (f"{coin['name']} ({coin['symbol'].upper()}): {d[cur]:,.6g} {cur.upper()}, {d.get(cur + '_24h_change') or 0:+.1f}% in 24 hours "
                f"(CoinGecko, {time.strftime('%H:%M', time.localtime(d['last_updated_at']))}). A price, not advice.")
    if kind == "weather":
        from . import tools
        return tools.get_weather(what)
    if kind == "time":
        p = _place(what)
        d = _json("https://api.open-meteo.com/v1/forecast", latitude=p["latitude"], longitude=p["longitude"], current="is_day", timezone="auto")
        off = d["utc_offset_seconds"]
        there, here = time.gmtime(time.time() + off), time.localtime()
        diff = (off - here.tm_gmtoff) / 3600
        return (f"{p['name']}, {p.get('country', '')}: {time.strftime('%A %d %B, %H:%M', there)} ({d['timezone']}), "
                + ("the same time as here." if not diff else f"{abs(diff):g} hours {'ahead of' if diff > 0 else 'behind'} here."))
    if kind == "earthquakes":
        rows = [(f["properties"], f["geometry"]["coordinates"]) for f in _json("https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson")["features"]]
        if what:
            import math
            p = _place(what)
            a, b = math.radians(p["latitude"]), math.radians(p["longitude"])

            def far(c):
                x, y = math.radians(c[1]), math.radians(c[0])
                return 6371 * math.acos(min(1, math.sin(a) * math.sin(x) + math.cos(a) * math.cos(x) * math.cos(b - y)))
            rows = sorted((r for r in rows if far(r[1]) < 1500), key=lambda r: far(r[1]))
            if not rows:
                return f"No earthquake of 4.5 or more within 1500 km of {p['name']} in the last 24 hours (USGS). Smaller ones are not in this list."
            return "; ".join(f"{q['mag']:.1f}, {q['place']}, {far(c):.0f} km away, {time.strftime('%d %b %H:%M', time.localtime(q['time'] / 1000))}" for q, c in rows[:6]) + " (USGS, last 24 hours)"
        rows.sort(key=lambda r: -(r[0]["mag"] or 0))
        return f"{len(rows)} earthquakes of 4.5 or more in 24 hours (USGS). Strongest: " + "; ".join(f"{q['mag']:.1f}, {q['place']}, {time.strftime('%d %b %H:%M', time.localtime(q['time'] / 1000))}" for q, _ in rows[:6])
    if kind == "holidays":
        code = what.upper() if re.fullmatch(r"[A-Za-z]{2}", what) else _place(what).get("country_code", "")
        r = get(f"https://date.nager.at/api/v3/NextPublicHolidays/{code}")
        if r.status_code != 200 or not r.content:
            return f"The source has no holidays for {what or 'this country'}. Use web_research."
        return f"Next public holidays in {code}: " + "; ".join(f"{h['date']} {h['name']}" + ("" if h["global"] else " (some regions)") for h in r.json()[:6]) + " (date.nager.at)"
    return "Possible: currency, crypto, weather, time, earthquakes, holidays. For everything else use web_research."
