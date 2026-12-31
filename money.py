"""What Roblox games earn. Reads Roblox's own lists, keeps a history of visits and players, and estimates the money.

    python money.py              one scan, saved to data/money.json
    python money.py --publish    one scan, then push it to the "money" branch the website reads

Roblox never publishes sales. It does publish a list of games in order of Robux spent over the past 7 days, and how
much its top creators are paid in total. The estimate turns a game's place on that list into dollars.
"""
import json, re, statistics, subprocess, sys, tempfile, time, uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "api"))
import _horror as h

OUT, PAST = HERE / "data" / "money.json", HERE / "data" / "money-history.json"
DAY = 86400
YEAR = 365 * DAY

# Dollars a year for place r on the earning list: SCALE * r ** -SLOPE. Fitted to what Roblox says it paid creators in
# the year to June 2026: top 10 averaged $65.7M, top 100 $10.8M, top 1,000 $1.4M. This curve gives 74M, 11.6M, 1.5M.
SCALE, SLOPE = 290e6, 1.13
SPREAD = 2  # the real figure is likely within half to double: creators own several games, and years differ
# Dollars to the developer per visit, low and high. A common rule of thumb, only used for games off the earning list.
VISIT = .00335, .01452
LISTS = "top-trending up-and-coming top-playing-now most-popular trending-in-survival trending-in-adventure trending-in-puzzle " \
        "trending-in-action trending-in-simulation trending-in-entertainment trending-in-party-and-casual " \
        "trending-in-obby-and-platformer trending-in-rpg trending-in-roleplay-and-avatar-sim trending-in-shooter " \
        "trending-in-strategy trending-in-sports-and-racing".split()
SEARCHES = ["horror", "scary", "horror story", "horror chapter 1", "survive the monster", "skinwalker", "anomaly horror", "co-op horror"]
TITLE = re.compile(r"horror|\bscar(?:y|iest)\b|creepy|haunt|nightmare|skinwalker|paranormal|backrooms|slasher|anomal", re.I)
FEAR = "https://apis.roblox.com/experience-guidelines-api/experience-guidelines/get-age-recommendation"



def log(*parts):
    print(time.strftime("%H:%M:%S"), *parts, flush=True)


def get(url):
    for tries in range(5):
        try:
            return json.loads(h.get(url))
        except OSError as e:
            if tries == 4 or getattr(e, "code", 429) in (400, 401, 403, 404):
                raise
            asked = getattr(e, "headers", None) or {}
            wait = asked.get("retry-after") or asked.get("x-ratelimit-reset") or ""
            time.sleep(min(60, int(wait) + 1) if wait.isdigit() else 3 * 2 ** tries)  # as long as Roblox asks for


def sort_list(name):
    """Every page of one Roblox list, best first."""
    ids, page = [], ""
    for _ in range(12):
        d = get(f"https://apis.roblox.com/explore-api/v1/get-sort-content?sessionId={uuid.uuid4()}&sortId={name}&device=all&country=all" + page)
        ids += [g["universeId"] for g in d.get("games", [])]
        if not d.get("nextPageToken"):
            break
        page = "&pageToken=" + quote(d["nextPageToken"])
    return list(dict.fromkeys(ids))


def search(words):
    d = get(f"https://apis.roblox.com/search-api/omni-search?searchQuery={quote(words)}&pageType=all&sessionId={uuid.uuid4()}")
    return [c["universeId"] for g in d.get("searchResults", []) for c in g.get("contents", []) if (c.get("playerCount") or 0) >= 20]


def attempt(f, *a):
    try:
        return f(*a)
    except Exception as e:
        log("skipped", *a, repr(e)[:120])


def sold(uid):
    """What a game sells: how many passes and one-off items, their middle price, and the priciest passes."""
    passes = [p for p in get(f"https://apis.roblox.com/game-passes/v1/universes/{uid}/game-passes?passView=Full&pageSize=100").get("gamePasses", []) if p.get("price")]
    items = [p for p in get(f"https://apis.roblox.com/developer-products/v2/universes/{uid}/developerproducts?limit=100").get("developerProducts", []) if p.get("PriceInRobux")]
    prices = [p["price"] for p in passes] + [p["PriceInRobux"] for p in items]
    return {"at": round(time.time()), "passes": len(passes), "items": len(items), "mid": round(statistics.median(prices)) if prices else 0,
            "top": max(prices, default=0), "names": [[p["name"][:40], p["price"]] for p in sorted(passes, key=lambda p: -p["price"])[:4]]}


def fear(uid):
    """Whether Roblox's own content rating says the game has fear in it."""
    d = json.loads(h.get(FEAR, {"universeId": str(uid)}))
    return any(u["name"] == "fear" for u in (d.get("ageRecommendationDetails") or {}).get("descriptorUsages") or [])


def is_horror(name, genre, scary):
    return bool(TITLE.search(name) or h.named_in(name, h.KNOWN) - h.AMBIGUOUS or scary and genre in ("Survival", "Adventure", "Puzzle"))


def at_place(rank):
    return SCALE * rank ** -SLOPE / 365


def estimate(rank, last, per_day):
    """Low and high dollars a day to the developer, and what it is based on."""
    if rank:
        return at_place(rank) / SPREAD, at_place(rank) * SPREAD, "list"
    if not per_day:
        return None
    # A game missing from the list earns no more than the game in last place, give or take the same spread.
    ceiling = at_place(last) * SPREAD
    return min(per_day * VISIT[0], ceiling / 4), min(per_day * VISIT[1], ceiling), "visits"


def pace(past, now, visits, age):
    """Visits a day, and how it was worked out."""
    # Roblox can be hours late updating visits, so shorter gaps than these mislead.
    for least, most, how in (.8 * DAY, 3 * DAY, "day"), (5 * 3600, .8 * DAY, "hours"):
        old = next((p for p in past if least <= now - p[0] <= most), None)
        if old and visits > old[1]:
            return (visits - old[1]) / ((now - old[0]) / DAY), how
    return (visits / max(age / DAY, 1), "life") if age < 120 * DAY else (None, None)


def scan(kept):
    began, now = time.time(), time.time()
    with ThreadPoolExecutor(4) as pool:
        earning = pool.submit(sort_list, "top-earning")
        lists = [pool.submit(attempt, sort_list, s) for s in LISTS]
        found = [pool.submit(attempt, search, s) for s in SEARCHES]
        earning, lists, found = earning.result(), [j.result() or [] for j in lists], [j.result() or [] for j in found]
    if len(earning) < 50:
        raise ValueError(f"Roblox's earning list only had {len(earning)} games")
    place = {u: i for i, u in enumerate(earning, 1)}
    old = {int(u): g for u, g in kept.get("games", {}).items()}
    charted = {u for l in lists for u in l}
    seen_now = set(earning) | {u for l in lists + found for u in l}
    ids = list(seen_now | {u for u, g in old.items() if now - g["seen"] < 60 * DAY})
    batches = [ids[i:i + 50] for i in range(0, len(ids), 50)]
    ask = lambda b: get("https://games.roblox.com/v1/games?universeIds=" + ",".join(map(str, b))).get("data", [])
    details = []
    for b in batches:
        details += ask(b)
        time.sleep(.4)
    log(len(earning), "on the earning list,", len(details), "games read")

    rated = {u: g["fear"] for u, g in old.items() if "fear" in g}
    unrated = [g["id"] for g in details if g["id"] not in rated and g.get("genre_l1") in ("Survival", "Adventure", "Puzzle")]
    with ThreadPoolExecutor(6) as pool:
        rated.update({u: f for u, f in zip(unrated, pool.map(lambda u: attempt(fear, u), unrated)) if f is not None})
    log(len(unrated), "ratings read")

    rows, games, todo = [], {}, []
    for g in details:
        uid = g["id"]
        made = datetime.fromisoformat(re.sub(r"\.\d+|Z$", "", g["created"]).split("+")[0]).replace(tzinfo=timezone.utc).timestamp()
        age, genre = now - made, g.get("genre_l1") or "Other"
        horror = is_horror(g["name"], genre, rated.get(uid))
        if uid not in place and not (horror or age < YEAR):
            continue
        keep = old.get(uid, {"seen": now, "past": []})
        if uid in rated:
            keep["fear"] = rated[uid]
        if uid in seen_now:
            keep["seen"] = round(now)
        past, rank = keep["past"], place.get(uid)
        per_day, how = pace(past, now, g["visits"], age)
        money = estimate(rank, len(earning), per_day)
        week = [p for p in past if 5 * DAY <= now - p[0] <= 9 * DAY]
        row = {"id": uid, "name": g["name"].strip(), "url": f"https://www.roblox.com/games/{g['rootPlaceId']}", "by": g["creator"]["name"], "made": round(made),
               "playing": g["playing"], "visits": g["visits"], "genre": genre, "sub": g.get("genre_l2") or "", "horror": horror, "rank": rank, "chart": uid in charted,
               "perDay": per_day and round(per_day), "how": how, "cost": g.get("price") or 0,
               "week": round(statistics.mean(p[2] for p in week)) if week else None}
        if money:
            row["money"] = [round(money[0]), round(money[1])]
            row["basis"] = money[2]
            if age < YEAR and per_day:  # days at today's pace that would add up to all its visits so far
                days = min(g["visits"] / per_day, age / DAY)
                row["total"] = [round(money[0] * days), round(money[1] * days)]
        rows.append(row)
        if not past or now - past[-1][0] > 1800:
            past.append([round(now), g["visits"], g["playing"], rank or 0])
        # Every reading for 4 days, then one a day for 6 months.
        slim, days_kept = [], set()
        for p in past:
            d = p[0] // DAY
            if now - p[0] < 4 * DAY or (d not in days_kept and now - p[0] < 180 * DAY):
                slim.append(p)
                days_kept.add(d)
        keep["past"], games[uid] = slim, keep
        if (rank or 999) <= 100 or (age < YEAR / 2 or horror) and (rank or g["playing"] >= 200):
            if now - keep.get("sells", {}).get("at", 0) > 7 * DAY:
                todo.append((g["playing"], uid))
    todo = [u for _, u in sorted(todo, reverse=True)[:400]]
    with ThreadPoolExecutor(3) as pool:
        for uid, s in zip(todo, pool.map(lambda u: attempt(sold, u), todo)):
            if s:
                games[uid]["sells"] = s
    for r in rows:
        s = games[r["id"]].get("sells")
        if s:
            r["sells"] = {k: v for k, v in s.items() if k != "at"}
    rows = [r for r in rows if r["rank"] or r["playing"] >= 20]
    out = {"fetched": round(now), "listed": len(earning), "since": min((p[0] for g in games.values() for p in g["past"][:1]), default=round(now)),
           "games": sorted(rows, key=lambda r: r["rank"] or 9999)}
    log(len(rows), "games kept,", sum(r["horror"] for r in rows), "horror. Items read for", len(todo), f"in {time.time() - began:.0f}s")
    return out, {"games": games}


def git(*a, cwd=HERE):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True, encoding="utf-8").stdout


def published():
    """The history on the "money" branch. A failed read stops the scan, so old numbers are never replaced with nothing."""
    if not git("ls-remote", "--heads", "origin", "money").strip():
        return {}
    git("fetch", "-q", "--depth=1", "origin", "money")
    return json.loads(git("show", "FETCH_HEAD:history.json"))


def publish(branch, files):
    url, name, email = (git(*a).strip() for a in (("remote", "get-url", "origin"), ("config", "user.name"), ("config", "user.email")))
    keys = [git("config", "--get-regexp", r"^http\..*extraheader$").strip()] if "--ci" in sys.argv else []
    with tempfile.TemporaryDirectory() as box:
        git("init", "-q", "-b", branch, cwd=box)
        for file, data in {**files, "vercel.json": {"git": {"deploymentEnabled": False}}}.items():
            Path(box, file).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")
        git("add", ".", cwd=box)
        git("-c", f"user.name={name}", "-c", f"user.email={email}", "commit", "-qm", "Latest numbers", cwd=box)
        for k in keys:  # the key GitHub gives its own scheduled runs
            git("config", *k.split(" ", 1), cwd=box)
        git("push", "-qf", url, f"{branch}:{branch}", cwd=box)  # one commit only: any history is inside the files
    log("published")


if __name__ == "__main__":
    send = "--publish" in sys.argv
    if send:
        kept = published()
    else:
        kept = json.loads(PAST.read_text("utf-8")) if PAST.exists() else {}
    out, kept = scan(kept)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False), "utf-8")
    PAST.write_text(json.dumps(kept, ensure_ascii=False), "utf-8")
    if send:
        publish("money", {"money.json": out, "history.json": kept})
