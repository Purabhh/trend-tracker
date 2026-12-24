"""Collects trends from TikTok, Roblox Charts, Steam and Know Your Meme.

Standard library only. Used by both the local server and the Vercel function.
"""
import html, json, os, re, sys, tempfile, threading, time
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

HOSTED = bool(os.environ.get("VERCEL"))
DATA = Path(tempfile.gettempdir()) / "trends" if HOSTED else Path(__file__).resolve().parent.parent / "data"
CACHE_SECONDS = 30 * 60
UA = "Mozilla/5.0 (compatible; trend-tracker/1.0)"
DAY = 86400
NEW_DAYS = 183  # "new" and "recently revamped" both mean about the last 6 months

# ---------------------------------------------------------------- age estimates
# None of these sources publishes audience age, so these are GUESSES.
# Order: under 13, 13-17, 18-24, 25+. 0 = unlikely, 100 = very likely.
# Edit the numbers here to change how the age filter behaves.
AGES = ["u13", "teen", "young", "adult"]
BASE = {
    "tiktok": (25, 65, 75, 50),
    "roblox": (65, 75, 35, 15),
    "steam":  (15, 60, 80, 65),
    "kym":    (20, 60, 70, 40),
}
STEAM_TAG = {
    "Family Friendly": (30, 5, -5, 0), "Anime": (0, 15, 5, -15), "FPS": (-5, 10, 5, 0),
    "Survival": (0, 10, 5, 0), "Battle Royale": (5, 15, 0, -10), "Building": (10, 5, 0, 0),
    "Strategy": (-5, -10, 0, 15), "Management": (-5, -10, 0, 15), "Simulation": (0, -5, 0, 10),
}
CATEGORY = {  # TikTok categories
    "Games": (20, 15, 5, -15),
    "Education": (0, 10, 10, 0),
    "Beauty & Personal Care": (-10, 10, 10, 5),
    "Apparel & Accessories": (-10, 5, 10, 5),
    "Sports & Outdoor": (-5, 0, 5, 15),
    "Baby, Kids & Maternity": (-10, -30, -10, 35),
    "Household Products": (-15, -30, -10, 30),
    "Home Improvement": (-15, -30, -10, 35),
    "Vehicle & Transportation": (-10, -10, 5, 20),
    "Travel": (-15, -20, 5, 25),
    "Food & Beverage": (-10, -10, 0, 20),
    "Health": (-15, -15, 0, 25),
}
GENRE = {  # Roblox genres
    "Obby & Platformer": (15, 0, -10, -5),
    "Roleplay & Avatar Sim": (15, 0, -10, -5),
    "Simulation": (10, 0, -5, 0),
    "Party & Casual": (10, 5, 0, 0),
    "Shooter": (-15, 10, 15, 5),
    "Survival": (-5, 10, 10, 0),
    "Action": (-5, 10, 5, 0),
    "RPG": (-5, 10, 10, 0),
    "Strategy": (-5, 5, 10, 5),
    "Sports & Racing": (0, 5, 10, 5),
}
MATURITY = {"minimal": (10, 0, -5, 0), "mild": (0, 5, 0, 0),
            "moderate": (-35, 5, 20, 5), "restricted": (-100, -100, 50, 40)}
KEYWORDS = [  # (label, pattern, adjustment)
    ("kids' games", r"roblox\w*|minecraft\w*|fortnite\w*|brainrot|skibidi|gorilla ?tag", (30, 20, -5, -20)),
    ("school", r"school\w*|homework|teacher\w*|classroom|prom", (10, 25, -5, -10)),
    ("college", r"college\w*|university|finals ?week|dorm\w*", (-20, 5, 25, -5)),
    ("anime and fandom", r"anime\w*|genshin\w*|\w*edits?|manga|kpop|cosplay", (0, 20, 15, -15)),
    ("politics and news", r"trump\w*|melania|biden|president\w*|congress|election\w*|politic\w*|senator", (-20, -15, 10, 30)),
    ("grown-up life", r"mortgage|parenting|momlife|dadlife|marriage|retire\w*|millennials?|gen ?x|boomers?", (-20, -25, -5, 35)),
]
MATURE = r"fetish\w*|porn\w*|nsfw|sex|sexual\w*|onlyfans|nude\w*|drugs?|cocaine|weed|suicid\w*|murder\w*|gooning|gooner\w*"


def estimate(source, title, *tables, body=""):
    score = list(BASE[source])
    why = [{"tiktok": "typical TikTok audience", "roblox": "typical Roblox audience",
            "kym": "typical meme-site audience", "steam": "typical Steam audience"}[source]]

    def add(delta, label):
        for i, n in enumerate(delta):
            score[i] += n
        why.append(label)

    for table, key, label in tables:
        if key in table:
            add(table[key], label)
    for label, pattern, delta in KEYWORDS:
        if re.search(rf"\b(?:{pattern})\b", title, re.I):
            add(delta, f"mentions {label}")
    # Roblox rates its own games, so a title like "Murder Mystery 2" needs no word check.
    mature = source != "roblox" and bool(re.search(rf"\b(?:{MATURE})\b", title + " " + body, re.I))
    if mature:
        add((-100, -100, 0, 0), "mature topic")
    return dict(zip(AGES, (max(0, min(100, n)) for n in score))), why, mature


# --------------------------------------------------------------------- fetching
def get(url, body=None):
    headers = {"User-Agent": UA}
    if body is not None:
        body = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=20) as r:
        return r.read()


TIKTOK_CATEGORIES = {
    None: "All", 25000000000: "Games", 23000000000: "News & Entertainment",
    28000000000: "Sports & Outdoor", 10000000000: "Education",
    14000000000: "Beauty & Personal Care", 22000000000: "Apparel & Accessories",
    15000000000: "Tech & Electronics", 27000000000: "Food & Beverage",
    19000000000: "Pets", 17000000000: "Travel", 29000000000: "Health",
    11000000000: "Vehicle & Transportation", 12000000000: "Baby, Kids & Maternity",
    18000000000: "Household Products", 21000000000: "Home Improvement",
}


def tiktok_momentum(curve):
    """TikTok scales each curve so 0 is the tag's lowest day in the window and 100 its best."""
    if len(curve) < 3:
        return ""
    last, before = curve[-1], curve[-2]
    if last >= 60:
        return "rising" if last > before + 5 else "peaking"
    return "fading" if last < 35 and last <= before + 10 else "steady"


def fetch_tiktok(days):
    """What TikTok shows logged-out visitors: the top few tags per category."""
    def ask(code):
        body = {"timeRange": days, "countryCode": "US", "page": 1, "limit": 20}
        if code:
            body["industryID"] = code
        try:
            return json.loads(get("https://ads.tiktok.com/CreativeOne/KnowledgeAPI/GetHashtagList", body))
        except Exception:
            return None

    with ThreadPoolExecutor(4) as pool:
        replies = list(pool.map(ask, TIKTOK_CATEGORIES))
    found, failures = {}, replies.count(None)
    for name, reply in zip(TIKTOK_CATEGORIES.values(), replies):
        if not reply:
            continue
        for row in reply.get("items") or []:
            tag = row["hashtagName"]
            if tag in found:
                continue
            curve = [float(p.get("value") or 0) for p in row.get("popularityCurve") or []]
            cats = [TIKTOK_CATEGORIES[int(c)] for c in row.get("industryIDs") or []
                    if int(c) in TIKTOK_CATEGORIES]
            category = "Games" if "Games" in cats else (cats[0] if cats else name)
            fit, why, mature = estimate("tiktok", tag, (CATEGORY, category, f"{category} category"))
            found[tag] = {
                "id": "tt:" + tag, "themes": themes(tag), "title": "#" + tag, "query": tag, "category": category,
                "url": "https://www.tiktok.com/tag/" + urllib.request.quote(tag),
                "views": int(row.get("vv") or 0), "posts": int(row.get("publishCnt") or 0),
                "curve": [round(v, 1) for v in curve], "momentum": tiktok_momentum(curve),
                "fit": fit, "why": why, "mature": mature,
            }
    if not found:
        raise RuntimeError("TikTok returned no hashtags")
    note = f"{failures} of {len(TIKTOK_CATEGORIES)} categories did not load" if failures else ""
    return sorted(found.values(), key=lambda x: -x["views"]), note


# Themes used by the Connections page. Matched on the title plus the opening of the description.
THEMES = {name: re.compile(pattern, re.I) for name, pattern in {
    "Eggs": r"\beggs?\b",
    "Ragdolls": r"ragdoll",
    "Stealing": r"\bsteal|thief|\brob\b|heist|\bloot",
    "Sniping": r"\bsnip|\bhunt|hitman",
    "Raising": r"\bgrow|\braise|\bfeed|\btame|\bbaby",
    "Launching": r"\bthrow|launch|crash down|\bjump to",
    "Anime": r"anime|shinobi|ninja|jujutsu|catgirl|catboy",
    "Horror": r"horror|scary|skinwalker|haunted|\bsiren|creepy|auntie|backrooms",
    "Spot the fake": r"anomal|not auntie|don.t trust|skinwalker|impost[eo]r|100% murderer",
    "Real physics": r"crash|destruct|damage|realistic|physics|wreck",
    "Animals": r"animal|monkey|\bape\b|mouse|\bfish|bunny|\bcats?\b|\bdogs?\b|\bworms?\b",
    "Food": r"\beat\b|\bfeed|cook|burger|\bfood|bakery|pizza",
    "Hiding": r"\bhide|hideout|disguise|\bblend in",
    "Dumb jokes": r"\bfart|\bmog\b|bestie|cheater|streamer|goof|lucy says",
    "Word and party": r"\bwords?\b|chess|draft|answers|feud",
    "Tycoon": r"tycoon|\bbuild|flip for|record shop",
    "Survival": r"surviv|escape|invasion|purge|\bdays\b",
    "AI": r"\bai\b|\brobots?\b",
    "Christmas": r"christmas|\bx-?mas|santa|\U0001F384",
}.items()}


def themes(text):
    return [name for name, pattern in THEMES.items() if pattern.search(text)]


ROBLOX_REVAMP = re.compile(r"\b(?:rework\w*|revamp\w*|remaster\w*|remake|overhaul\w*|reborn|relaunch\w*"
                           r"|v\.?\s?[2-9]|[2-9]\.0|full release)\b", re.I)


def roblox_status(name, made, updated, visits, players, lists):
    """Return (is_new, reason, revamp). Roblox doesn't publish what changed, so a revamp is inferred."""
    now = time.time()
    if not made:
        return False, "", None
    age = (now - made) / DAY
    if age <= NEW_DAYS:
        return True, f"Made {round(age)} days ago", None
    hot = [f"#{lists[n]} {n}" for n in ("Top Trending", "Up-and-Coming") if n in lists]
    # The creation date can be long before launch. Few lifetime visits per current player = it only just took off.
    if hot and players and visits / players < 500:
        return True, f"Made {round(age)} days ago but only just took off", None
    word = ROBLOX_REVAMP.search(name)
    if now - updated <= 14 * DAY and (hot or word):
        reason = f'Title says "{word[0]}"' if word else "Older game surging again: " + ", ".join(hot)
        return False, "", {"text": reason, "date": updated}
    return False, "", None


def fetch_roblox():
    raw = json.loads(get("https://apis.roblox.com/explore-api/v1/get-sorts"
                         "?sessionId=trendtracker&device=computer&country=us"))
    wanted = {"top-trending": "Top Trending", "up-and-coming": "Up-and-Coming", "top-playing-now": "Top Playing"}
    games = {}
    for sort in raw.get("sorts", []):
        label = wanted.get(sort.get("sortId"))
        if not label:
            continue
        for rank, g in enumerate((g for g in sort.get("games") or [] if not g.get("isSponsored")), 1):
            item = games.setdefault(str(g["universeId"]), {"game": g, "lists": {}})
            item["lists"][label] = rank
    if not games:
        raise RuntimeError("Roblox returned no games")
    changes = track_players({k: v["game"].get("playerCount") or 0 for k, v in games.items()})
    icons, details, missing = {}, {}, 0
    ids = list(games)
    for i in range(0, len(ids), 50):
        try:
            reply = json.loads(get("https://games.roblox.com/v1/games?universeIds=" + ",".join(ids[i:i + 50])))
            details.update({str(d["id"]): d for d in reply["data"]})
        except Exception:
            missing += 1
    for i in range(0, len(ids), 100):
        try:
            reply = json.loads(get("https://thumbnails.roblox.com/v1/games/icons?size=150x150&format=Png"
                                   "&isCircular=false&universeIds=" + ",".join(ids[i:i + 100])))
            icons.update({str(t["targetId"]): t.get("imageUrl") for t in reply["data"]})
        except Exception:
            pass  # icons are optional
    out = []
    for key, item in games.items():
        g, genre, maturity = item["game"], item["game"].get("genreL1") or "", item["game"].get("contentMaturity") or ""
        fit, why, mature = estimate("roblox", g["name"], (GENRE, genre, f"{genre} genre"),
                                    (MATURITY, maturity, f"{maturity} maturity rating"))
        up, down = g.get("totalUpVotes") or 0, g.get("totalDownVotes") or 0
        change = changes.get(key)
        hot = "Top Trending" in item["lists"] or "Up-and-Coming" in item["lists"]
        momentum = (("rising" if hot else "") if change is None else
                    "rising" if change >= 15 else "fading" if change <= -15 else "steady")
        d = details.get(key, {})
        made, updated = (datetime.fromisoformat(d[k][:19]).replace(tzinfo=timezone.utc).timestamp()
                         if d.get(k) else 0 for k in ("created", "updated"))
        fresh, reason, revamp = roblox_status(g["name"], made, updated, d.get("visits") or 0,
                                              g.get("playerCount") or 0, item["lists"])
        out.append({
            "id": "rb:" + key, "title": g["name"], "category": genre, "maturity": maturity,
            "url": f"https://www.roblox.com/games/{g['rootPlaceId']}", "image": icons.get(key),
            "players": g.get("playerCount") or 0, "likes": round(100 * up / (up + down)) if up + down else None,
            "lists": item["lists"], "change": change, "momentum": momentum,
            "new": fresh, "reason": reason, "revamp": revamp,
            "themes": themes(g["name"] + " " + (d.get("description") or "")[:140]),
            "fit": fit, "why": why, "mature": mature,
        })
    return sorted(out, key=lambda x: min(x["lists"].values())), "Some release dates did not load" if missing else ""


def track_players(counts):
    """Save hourly counts; return % change against about 24 hours ago.
    Same time of day matters because player counts swing a lot between day and night."""
    path, now = DATA / "roblox_history.json", time.time()
    try:
        history = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        history = []
    changes = {}
    if HOSTED:  # no permanent storage there
        return changes
    past = [h for h in history if 21 * 3600 <= now - h["t"] <= 27 * 3600]
    if past:
        old = min(past, key=lambda h: abs(now - h["t"] - 86400))["counts"]
        changes = {k: round(100 * (n - old[k]) / old[k]) for k, n in counts.items() if old.get(k)}
    if not history or now - history[-1]["t"] >= 3000:
        history = [h for h in history if now - h["t"] < 8 * 86400] + [{"t": now, "counts": counts}]
        save(path, history)
    return changes


STEAM_REVAMP = re.compile(r"\b(?:rework\w*|revamp\w*|remaster\w*|overhaul\w*|reborn|relaunch\w*"
                          r"|engine upgrade|full release)\b", re.I)


ROUTINE = re.compile(r"\b(?:seasons?|event|halloween|christmas|xmas|holidays?|winter|feast|anniversary|skins?|outfits?"
                     r"|patch notes|hotfix|balance|sale|sneak peek|preview|coming)\b", re.I)


def steam_revamp(appid, release):
    """Newest solid sign that an older game changed a lot: left early access, or a major update or expansion.
    Steam labels its own posts: 12 and 13 are ordinary patches, 14 is a major update, 15 is an expansion."""
    now = time.time()
    left = release.get("release_from_early_access_date") or 0
    if 0 <= now - left <= NEW_DAYS * DAY:
        return {"text": "Left early access (full release)", "date": left}
    try:
        events = json.loads(get("https://store.steampowered.com/events/ajaxgetpartnereventspageable/"
                                f"?clan_accountid=0&appid={appid}&offset=0&count=30&l=english"))["events"]
    except Exception:
        return None
    recent = sorted((e for e in events if 0 <= now - e["rtime32_start_time"] <= NEW_DAYS * DAY),
                    key=lambda e: -e["rtime32_start_time"])
    # Live-service games post a "major update" every few weeks, so it only means something when it's rare.
    rare = sum(e["event_type"] == 14 for e in recent) <= 1
    for e in recent:
        name, kind = e["event_name"].strip(), e["event_type"]
        if ROUTINE.search(name):
            continue
        if ((kind == 14 and rare) or (kind == 15 and re.search(r"\b(?:now|out|available)\b", name, re.I))
                or (kind in (12, 13, 14) and STEAM_REVAMP.search(name))):
            return {"text": ("Expansion: " if kind == 15 else "Major update: ") + name, "date": e["rtime32_start_time"],
                    "url": f"https://store.steampowered.com/news/app/{appid}/view/{e['gid']}"}
    return None


def steam_new_releases():
    """App ids from Steam's own Popular New Releases list."""
    found = []
    for start in (0, 50, 100):
        try:
            reply = json.loads(get("https://store.steampowered.com/search/results/?filter=popularnew&sort_by=Released_DESC"
                                   f"&os=win&json=1&cc=us&l=english&count=50&start={start}"))
        except Exception:
            continue
        found += [int(m[1]) for i in reply.get("items", []) if (m := re.search(r"/apps/(\d+)/", i.get("logo", "")))]
    return list(dict.fromkeys(found))


def steam_players(appid):
    try:
        return json.loads(get("https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/"
                              f"?appid={appid}"))["response"].get("player_count") or 0
    except Exception:
        return 0


def fetch_steam():
    """Steam's top 100 by daily peak players, plus its popular new releases."""
    api = "https://api.steampowered.com/"
    ranks = json.loads(get(api + "ISteamChartsService/GetMostPlayedGames/v1/"))["response"]["ranks"]
    tags = {t["tagid"]: t["name"] for t in
            json.loads(get(api + "IStoreService/GetTagList/v1/?language=english"))["response"]["tags"]}
    ranked = {r["appid"] for r in ranks}
    extra = [a for a in steam_new_releases() if a not in ranked]
    ranks += [{"appid": a} for a in extra]
    info = {}
    for i in range(0, len(ranks), 50):
        query = {"ids": [{"appid": r["appid"]} for r in ranks[i:i + 50]],
                 "context": {"language": "english", "country_code": "US"},
                 "data_request": {"include_basic_info": True, "include_assets": True,
                                  "include_tag_count": 6, "include_reviews": True, "include_release": True}}
        reply = json.loads(get(api + "IStoreBrowseService/GetItems/v1/?input_json="
                               + urllib.request.quote(json.dumps(query))))
        info.update({x["appid"]: x for x in reply["response"].get("store_items", []) if x.get("name")})
    now = time.time()

    def first_release(appid):
        release = info.get(appid, {}).get("release") or {}
        return release.get("original_steam_release_date") or release.get("steam_release_date") or 0

    older = [a for a in ranked if a in info and now - first_release(a) > NEW_DAYS * DAY]
    # Early access games that hit 1.0 count as revamped even when Steam reset their release date.
    older += [a for a in info if a not in older and (info[a].get("release") or {}).get("release_from_early_access_date")]
    with ThreadPoolExecutor(8) as pool:
        revamps = dict(zip(older, pool.map(lambda a: steam_revamp(a, info[a].get("release") or {}), older)))
        online = dict(zip(extra, pool.map(steam_players, extra)))
    out = []
    for r in ranks:
        app = info.get(r["appid"])
        if not app or app.get("type") != 0:  # 0 = game; skips software and tools
            continue
        born = first_release(r["appid"])
        fresh = r["appid"] not in revamps and 0 <= now - born <= NEW_DAYS * DAY
        rank, last = r.get("rank"), r.get("last_week_rank") or -1
        if not rank and not fresh and not revamps.get(r["appid"]):
            continue
        climb = 0 if not rank else last / rank if last > 0 else 101 / rank
        momentum = ("" if not rank else "new" if last <= 0 else "rising" if climb >= 1.2 and last - rank >= 3
                    else "fading" if climb <= 1 / 1.2 and rank - last >= 3 else "steady")
        names = [tags[t["tagid"]] for t in app.get("tags", []) if t["tagid"] in tags]
        flags = set(app.get("content_descriptorids") or [])
        tables = [(STEAM_TAG, n, n + " tag") for n in names]
        if flags & {3, 4}:    # adult-only or frequent sexual content
            tables.append(({1: (-100, -100, 0, 0)}, 1, "adult content warning"))
        elif flags & {2, 5}:  # violence or general mature content
            tables.append(({1: (-15, -5, 0, 0)}, 1, "violence or mature content warning"))
        fit, why, _ = estimate("steam", app["name"], *tables)
        assets = app.get("assets") or {}
        image = assets.get("small_capsule") and (
            "https://shared.akamai.steamstatic.com/store_item_assets/"
            + assets["asset_url_format"].replace("${FILENAME}", assets["small_capsule"]))
        reviews = (app.get("reviews") or {}).get("summary_filtered") or {}
        out.append({
            "id": f"st:{r['appid']}", "title": app["name"], "query": app["name"], "category": ", ".join(names[:3]),
            "themes": themes(app["name"] + " " + ", ".join(names)),
            "url": f"https://store.steampowered.com/app/{r['appid']}", "image": image,
            "players": r.get("peak_in_game") or online.get(r["appid"], 0),
            "new": fresh, "reason": f"Released {round((now - born) / DAY)} days ago" if fresh else "",
            "revamp": revamps.get(r["appid"]), "likes": reviews.get("percent_positive"),
            "rank": rank, "last": last if last > 0 else None, "climb": climb,
            "free": bool(app.get("is_free")), "momentum": momentum,
            "fit": fit, "why": why, "mature": bool(flags & {3, 4}),
        })
    if not out:
        raise RuntimeError("Steam returned no games")
    return sorted(out, key=lambda x: -x["climb"]), ""


def fetch_kym():
    out, errors = {}, []
    for feed, kind in (("memes", "Meme page"), ("newsfeed", "News")):
        try:
            root = ET.fromstring(get(f"https://knowyourmeme.com/{feed}.rss"))
        except Exception as e:
            errors.append(f"{kind} feed: {e}")
            continue
        for node in root.iter("item"):
            title = (node.findtext("title") or "").strip()
            desc = node.findtext("description") or ""
            image = re.search(r'<img[^>]+src="(https://[^"]+)"', desc)
            text = html.unescape(re.sub(r"<[^>]+>", " ", desc)).replace("Read More", "")
            text = re.sub(r"\s+", " ", text).strip()
            when = parsedate_to_datetime(node.findtext("pubDate")).timestamp()
            days = (time.time() - when) / 86400
            fit, why, mature = estimate("kym", title, body=text)
            out[title] = {
                "id": "km:" + title, "themes": themes(title), "title": title, "query": title.split(" / ")[0], "category": kind,
                "url": node.findtext("link"), "image": html.unescape(image[1]) if image else None,
                "summary": text[:260] + ("…" if len(text) > 260 else ""), "date": when,
                "momentum": "new" if days <= 7 else "", "fit": fit, "why": why, "mature": mature,
            }
    if not out:
        raise RuntimeError("; ".join(errors) or "Know Your Meme returned nothing")
    return sorted(out.values(), key=lambda x: -x["date"]), "; ".join(errors)


# ----------------------------------------------------------------------- cache
def save(path, value):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value), "utf-8")
    tmp.replace(path)


def load(name, fetch, force):
    """Fresh cache if recent; otherwise fetch; on failure fall back to the last good copy."""
    path = DATA / f"{name}.json"
    try:
        cached = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        cached = None
    age = time.time() - cached["fetched"] if cached else None
    if cached and age < (60 if force else CACHE_SECONDS):
        return cached
    try:
        items, note = fetch()
        cached = {"items": items, "note": note, "fetched": time.time(), "stale": False}
        save(path, cached)
        return cached
    except Exception as e:
        print(f"{name}: {e}", file=sys.stderr)
        if cached:
            return {**cached, "stale": True, "note": f"Couldn't refresh ({e})"}
        return {"items": [], "fetched": None, "stale": True, "note": f"Couldn't load ({e})"}


SOURCES = {
    "tiktok7": lambda: fetch_tiktok(7), "tiktok30": lambda: fetch_tiktok(30),
    "roblox": fetch_roblox, "steam": fetch_steam, "kym": fetch_kym,
}
LOCKS = {name: threading.Lock() for name in SOURCES}


def trends(name, force=False):
    with LOCKS[name]:
        return load(name, SOURCES[name], force and not HOSTED)
