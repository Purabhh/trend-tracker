"""What Steam horror games sell. Reads every horror game on Steam and estimates copies and money from its reviews.

    python steam.py              one scan, saved to data/steam-money.json
    python steam.py --publish    one scan, then push it to the "steam" branch the website reads

Steam never publishes sales. It does show how many people reviewed a game, and roughly 1 buyer in 20 to 60 does.
"""
import json, statistics, sys, time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

from money import HERE, attempt, get, h, log, publish

DAY, YEAR = 86400, 365 * 86400
OUT, NAMES = HERE / "data" / "steam-money.json", HERE / "data" / "steam-monsters.json"

# Copies per review, low and high. Where real sales are known the middle is about 30 to 40, and viral co-op games go past 60.
COPIES = 20, 60
# What the developer keeps of the full price, per copy: Steam takes 30%, then sales, cheaper countries, refunds and tax.
KEEP = .35
HORROR, NEAR_TOP = 1667, 8  # players vote on tags, and a real horror game has Horror among its first 8
TYPES = {3843: "Online co-op", 3859: "Multiplayer", 1721: "Psychological horror", 3978: "Survival horror", 5900: "Walking simulator",
         3799: "Visual novel", 1664: "Puzzle", 1662: "Survival", 3839: "First-person", 1697: "Third person", 21978: "VR",
         3964: "Pixel graphics", 1774: "Shooter", 1659: "Zombies", 7432: "Lovecraftian", 5716: "Mystery", 4136: "Funny", 1716: "Roguelike"}


def page(start):
    body = {"query": {"start": start, "count": 1000, "sort": 2, "filters": {"released_only": True, "type_filters": {"include_games": True},
                                                                            "tagids_must_match": [{"tagids": [HORROR]}]}},
            "context": {"language": "english", "country_code": "US"},
            "data_request": {"include_reviews": True, "include_release": True, "include_tag_count": 20, "include_basic_info": True}}
    r = get("https://api.steampowered.com/IStoreQueryService/Query/v1/?input_json=" + quote(json.dumps(body)))["response"]
    return r.get("store_items", []), r["metadata"]["total_matching_records"]


def everything():
    first, total = page(0)
    with ThreadPoolExecutor(3) as pool:
        rest = list(pool.map(lambda s: page(s)[0], range(1000, total, 1000)))
    games = {g["id"]: g for part in [first, *rest] for g in part}
    if len(games) < total * .95:
        raise ValueError(f"Steam sent {len(games)} of {total} games")
    return list(games.values())


def pace(appid, now):
    """Reviews in the past 30 days, and in the 30 days before that."""
    r = get(f"https://store.steampowered.com/appreviewhistogram/{appid}?l=english")["results"]
    count = lambda p: p["recommendations_up"] + p["recommendations_down"]
    bars = r.get("rollups") or []
    if not bars:
        return None
    ends = [p["date"] for p in bars[1:]] + [max(now, bars[-1]["date"] + 1)]
    part = lambda a, b: sum(count(p) * max(0, min(b, e) - max(a, p["date"])) / (e - p["date"]) for p, e in zip(bars, ends))
    month = sum(count(p) for p in r.get("recent") or [] if now - p["date"] <= 31 * DAY)
    return round(month), round(part(now - 61 * DAY, now - 31 * DAY)), bars[0]["date"]


def money(reviews, price):
    return [round(reviews * c * price * KEEP) for c in COPIES] if price else None


def middle(pair):
    return (pair[0] * pair[1]) ** .5 if pair else 0


def read(g):
    tags = [t["tagid"] for t in sorted(g.get("tags", []), key=lambda t: -t.get("weight", 0))]
    buy, when = g.get("best_purchase_option") or {}, g.get("release") or {}
    price = int(buy.get("original_price_in_cents") or buy.get("final_price_in_cents") or 0) / 100
    info, score = g.get("basic_info") or {}, (g.get("reviews") or {}).get("summary_filtered") or {}
    reviews = score.get("review_count", 0)
    return {"id": g["id"], "name": g["name"].strip(), "by": ((info.get("developers") or info.get("publishers") or [{}])[0]).get("name", ""),
            "made": when.get("original_steam_release_date") or when.get("steam_release_date") or 0, "early": bool(g.get("is_early_access")),
            "price": price, "free": bool(g.get("is_free")), "reviews": reviews, "liked": score.get("percent_positive"),
            "copies": [reviews * c for c in COPIES], "money": money(reviews, price),
            "tags": tags, "about": info.get("short_description") or "", "horror": tags.index(HORROR) < NEAR_TOP if HORROR in tags else False}


def monsters(games):
    """Which Steam games each known monster is in, going by title and store description."""
    found = {}
    clear = {k: n for k, n in h.KNOWN.items() if k not in h.AMBIGUOUS and h.key_of(n) not in h.AMBIGUOUS}
    for g in games:
        titled = {h.KNOWN[k] for k in h.named_in(g["name"], h.KNOWN)}
        for name in titled | {clear[k] for k in h.named_in(g["about"], clear)}:
            loose = {h.key_of(o.lstrip("~")) for o in h.MONSTERS[name]}  # "Slender" is clear enough once the description fits
            found.setdefault(name, []).append((g, name in titled or bool(h.named_in(g["name"], loose))))
    out = {}
    for name, hits in found.items():
        hits.sort(key=lambda x: -x[0]["reviews"])
        out[name] = {"count": len(hits), "titled": sum(t for _, t in hits),
                     "games": [{k: g[k] for k in ("id", "name", "made", "reviews", "copies", "money", "free")} | {"titled": t} for g, t in hits[:4]]}
    return out


def odds(games):
    """How many of these games made it past each amount, using the middle of each estimate."""
    m = sorted(middle(g["money"]) for g in games)
    return {"games": len(m), "mid": round(statistics.median(m)) if m else 0, **{k: sum(x >= v for x in m) for k, v in (("k10", 1e4), ("k100", 1e5), ("m1", 1e6))}}


def scan():
    now = time.time()
    games = [read(g) for g in everything()]
    horror = [g for g in games if g["horror"]]
    log(len(games), "games read,", len(horror), "of them mainly horror")
    keep = [g for g in horror if g["reviews"] >= (100 if now - g["made"] < 3 * YEAR else 2000)]
    busy = [g for g in keep if g["reviews"] >= (250 if now - g["made"] < 3 * YEAR else 5000)]
    with ThreadPoolExecutor(6) as pool:
        for g, p in zip(busy, pool.map(lambda g: attempt(pace, g["id"], now), busy)):
            if p:
                g["month"], g["before"] = p[:2]
                g["made"] = min(g["made"] or p[2], p[2] + 31 * DAY)  # early access counts as the start, bars can begin up to a month early
    log("monthly reviews read for", sum("month" in g for g in busy), "of", len(busy), "games")
    # Judged after 3 months, so a game that just came out doesn't count as a failure. Free games are left out.
    judged = [g for g in horror if g["price"] and 90 * DAY < now - g["made"] < 2 * YEAR]
    types = [{"name": TYPES[t], **odds([g for g in judged if t in g["tags"][:12]])} for t in TYPES]
    prices = [{"name": n, **odds([g for g in judged if a <= g["price"] < b])} for n, a, b in
              (("Under $5", 0, 5), ("$5 to $9.99", 5, 10), ("$10 to $19.99", 10, 20), ("$20 to $39.99", 20, 40), ("$40 and up", 40, 1e9))]
    rows = [{k: v for k, v in g.items() if k not in ("about", "horror", "tags")} | {"types": [TYPES[t] for t in g["tags"][:12] if t in TYPES]} for g in keep]
    out = {"fetched": round(now), "read": len(horror), "odds": odds(judged), "types": types, "prices": prices,
           "games": sorted(rows, key=lambda g: -middle(g["money"]))}
    names = {"fetched": round(now), "checked": list(h.MONSTERS), "monsters": monsters(games)}
    log(len(rows), "games kept,", len(names["monsters"]), "monsters found in", f"{time.time() - now:.0f}s")
    return out, names


if __name__ == "__main__":
    out, names = scan()
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False), "utf-8")
    NAMES.write_text(json.dumps(names, ensure_ascii=False), "utf-8")
    if "--publish" in sys.argv:
        publish("steam", {"steam-money.json": out, "steam-monsters.json": names})
