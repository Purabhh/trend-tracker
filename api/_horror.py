"""Horror tracker: spots monster names on TikTok, then checks each one on TikTok, YouTube, Roblox and Steam."""
import hashlib, json, re, threading, time, unicodedata, uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

from _collect import DATA, DAY, get, save

ACCOUNTS = ["dreadarchives1", "wheelofdread", "bynighthorror", "cursed.cells"]
TAGS = ["horrorstories", "horrorstory", "scarystories", "folklorestories", "urbanlegend", "aihorror"]
FRESH_DAYS = 90
SPOT_HOURS, LOOKUP_HOURS = 3, 6

# Known creatures, with other spellings. Used to read captions and to match game names.
MONSTERS = {
    "El Silbón": ["silbon"], "The Hob": [], "Hachishakusama": ["hasshakusama", "eight feet tall", "8 feet tall"],
    "La Llorona": ["llorona"], "Krampus": [], "Wendigo": [], "Skinwalker": [], "Nykur": ["nokken", "nykk"],
    "Kuchisake-onna": ["slit mouthed woman"], "Teke Teke": [], "Pocong": [], "Kuntilanak": ["pontianak"],
    "Aswang": [], "Manananggal": [], "Tikbalang": [], "Penanggalan": ["krasue", "leyak"], "Baba Yaga": [],
    "El Chupacabra": ["chupacabra", "chupacabras"], "El Cucuy": ["cucuy", "el coco"], "El Charro Negro": ["charro negro"],
    "La Lechuza": ["lechuza"], "Tokoloshe": [], "Popobawa": [], "Ghoul": [], "Jinn": ["djinn"], "Banshee": [],
    "Kelpie": [], "Nuckelavee": [], "Black Annis": [], "Redcap": [], "Jenny Greenteeth": [], "Draugr": [],
    "Rake": [], "Mothman": [], "Jersey Devil": [], "Slenderman": ["slender man"], "Siren Head": [], "Bloody Mary": [],
    "Kappa": [], "Oni": [], "Jorogumo": [], "Gashadokuro": [], "Noppera-bo": ["nopperabo"], "Hanako-san": ["hanako"],
    "Okiku": [], "Kunekune": [], "Grim Reaper": [], "Huldra": [], "Aka Manto": [], "Jiangshi": [], "Gumiho": ["kumiho", "kitsune", "nine tailed fox"], "Bunyip": [], "Yara-ma-yha-who": [],
    "Mapinguari": [], "Curupira": [], "Saci": ["saci perere"], "Cuca": [], "La Ciguapa": ["ciguapa"], "Tué Tué": [],
    "Pishtaco": [], "Bell Witch": [], "Strigoi": [], "Leshy": [], "Rusalka": [], "Domovoi": [], "Churel": ["chudail"],
    "Rakshasa": [], "Vetala": ["vetal"], "Nale Ba": [], "Crooked Man": [], "Bagul": [], "Lamia": [], "Anansi": [],
    "Grýla": [], "Perchta": [], "Yule Cat": [], "Sayona": ["la sayona"], "Madremonte": [], "Dullahan": [],
}
START = ["El Silbón", "The Hob", "Hachishakusama", "La Llorona", "Krampus", "Wendigo", "Skinwalker", "Kuchisake-onna"]
AMBIGUOUS = {"hob", "rake", "oni", "kappa", "jinn", "ghoul", "cuca", "saci", "okiku", "lamia", "redcap", "banshee"}
# Hashtags that describe a video instead of naming a creature.
GENERIC = re.compile(
    r"horror|scar[ey]|creep|spook|stor(?:y|ies)|historia|legend|leyenda|folk|myth|mitolog|terror|miedo|fyp|foryou|parati|viral"
    r"|trend|tok$|tiktok|movie|film|cinema|short|animat|cartoon|art$|edit|capcut|sora|^ai|ai$|aigenerated|artificial|video|game"
    r"|roblox|survival|survive|night|dark|halloween|christmas|ghost|haunt|paranormal|supernatural|monster|creature|cryptid"
    r"|demon|mystery|truecrime|crime|killer|fiction|narrat|podcast|book|fantasy|lore$|scream|death|dead|blood|uncanny|curse"
    r"|nightmare|explore|fact|history|culture|animal|funny|comedy|meme|prank|pov|life|fear|liminal|analog|footage|escape")
PLACES = set("""africa ghana nigeria kenya egypt morocco southafrica america usa canada mexico brazil brasil colombia venezuela peru
argentina chile ecuador bolivia honduras guatemala spain espana portugal france germany italy greece russia ukraine poland romania
iceland norway norwegian sweden finland denmark uk england scotland scottish ireland irish wales japan japanese korea korean china
chinese india indian pakistan bangladesh indonesia malaysia philippines filipino thailand vietnam australia saudi saudiarabia iran
iraq turkey favela appalachia appalachian texas florida latino latina mexican nordic slavic arabic desert forest woods water ocean
sea snow winter camping love satisfying challenge new part1 part2 fy fypage followme follow like comment reddit youtube asmr
louisiana southcarolina northcarolina virginia westvirginia kentucky tennessee georgia alabama ohio michigan alaska oregon
basketball choose choice vampire zombie bucket survivor choices quiz whatwouldyoudo""".split())

_pace, _last = threading.Lock(), [0.0]


def words(text):
    text = unicodedata.normalize("NFKD", text.lower())
    return re.findall(r"[^\W_]+", "".join(c for c in text if not unicodedata.combining(c)))


def key_of(name):
    w = words(name)
    return "".join(w[1:] if len(w) > 1 and w[0] == "the" else w)


KNOWN = {key_of(form): name for name, others in MONSTERS.items() for form in [name, *others]}


def named_in(text, keys):
    """Which of `keys` appear in the text as whole words, however they are spaced ("El Silbon", "#elsilbon")."""
    w, found = words(text), set()
    for i in range(len(w)):
        joined = ""
        for part in w[i:i + 4]:
            joined += part
            found.update(k for k in (joined, joined.removesuffix("s")) if k in keys)
    return found


# --------------------------------------------------------------------- sources
def tiktok_page(path):
    """A public TikTok embed page. One at a time and spaced out, because TikTok refuses fast lookups."""
    with _pace:
        time.sleep(max(0, _last[0] + 1.3 - time.time()))
        try:
            page = get("https://www.tiktok.com/embed/" + path).decode("utf-8", "replace")
        finally:
            _last[0] = time.time()
    state = re.search(r'__FRONTITY_CONNECT_STATE__"[^>]*>(.*?)</script>', page, re.S)
    if not state:
        raise ValueError("TikTok sent a page without data")
    entries = json.loads(state.group(1))["source"]["data"]
    entry = next((v for k, v in entries.items() if "/embed/" in k), {})
    videos = [{"date": int(v["id"]) >> 32, "plays": v.get("playCount") or 0, "by": v.get("authorUniqueId") or "",
               "text": (v.get("desc") or "")[:2500], "url": f"https://www.tiktok.com/@{v.get('authorUniqueId')}/video/{v['id']}"}
              for v in entry.get("videoList") or []]
    info = entry.get("embedInfo") or {}
    info = json.loads(info) if isinstance(info, str) else info
    return info, videos


def tiktok(name, keys):
    key = key_of(name)
    info, videos = tiktok_page("tag/" + quote(key))
    return {"tag": key, "views": int(info.get("viewCount") or 0), "posts": int(info.get("videoCount") or 0),
            "videos": sorted(videos, key=lambda v: -v["date"])}


def roblox(name, keys):
    games = {}
    for query in dict.fromkeys([name, name + " horror", *MONSTERS.get(name, [])[:3]]):
        url = f"https://apis.roblox.com/search-api/omni-search?searchQuery={quote(query)}&pageType=all&sessionId={uuid.uuid4()}"
        for wait in (1.5, 3, None):  # Roblox turns away some lookups when many arrive together
            try:
                found = json.loads(get(url))
                break
            except OSError:
                if wait is None:
                    raise
                time.sleep(wait)
        for group in found.get("searchResults", []):
            for c in group.get("contents", []):
                if "playerCount" in c and named_in(c.get("name", ""), keys):
                    games[c["universeId"]] = {"name": c["name"], "players": c["playerCount"] or 0,
                                              "url": f"https://www.roblox.com/games/{c['rootPlaceId']}"}
    return {"games": sorted(games.values(), key=lambda g: -g["players"])}


def youtube(name, keys):
    page = get(f"https://www.youtube.com/results?hl=en&gl=US&search_query={quote(name)}&sp=CAMSBAgEEAE%3D").decode("utf-8", "replace")
    state = re.search(r"var ytInitialData = (\{.*?\});</script>", page, re.S)
    if not state:
        raise ValueError("YouTube sent a page without data")
    videos, todo = [], [json.loads(state.group(1))]
    while todo:
        node = todo.pop()
        if isinstance(node, list):
            todo.extend(node)
        elif isinstance(node, dict):
            v = node.get("videoRenderer")
            if v:
                title = "".join(r["text"] for r in v.get("title", {}).get("runs", []))
                views = re.sub(r"\D", "", v.get("viewCountText", {}).get("simpleText", ""))
                if views and named_in(title, keys):
                    videos.append({"title": title, "views": int(views), "url": "https://www.youtube.com/watch?v=" + v["videoId"],
                                   "when": v.get("publishedTimeText", {}).get("simpleText", "")})
            todo.extend(node.values())
    videos.sort(key=lambda v: -v["views"])
    return {"views": sum(v["views"] for v in videos), "count": len(videos), "videos": videos[:3]}


def steam(name, keys):
    found = json.loads(get(f"https://store.steampowered.com/api/storesearch/?cc=us&l=en&term={quote(name)}"))
    return {"games": [{"name": g["name"], "url": f"https://store.steampowered.com/app/{g['id']}"}
                      for g in found.get("items", []) if named_in(g["name"], keys)]}


# --------------------------------------------------------------------- results
def cached(name, hours, force, fetch):
    """fetch(previous) -> (data, note). Results with a note are shown but fetched again next time."""
    path = DATA / f"horror_{name}.json"
    try:
        old = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        old = None
    age = time.time() - old["fetched"] if old else None
    if old and age < (60 if force else hours * 3600 if not old["note"] else 600):
        return old
    data, note = fetch(old["data"] if old else None)
    result = {"data": data, "note": note, "fetched": time.time()}
    save(path, result)
    return result


PLATFORMS = {"tiktok": tiktok, "roblox": roblox, "youtube": youtube, "steam": steam}


def lookup(name, force=False):
    name = " ".join(name.split())
    name = KNOWN.get(key_of(name), name)
    keys = {key_of(form) for form in [name, *MONSTERS.get(name, [])]}

    def fetch(old):
        out, failed = {"name": name, "key": key_of(name), "ambiguous": key_of(name) in AMBIGUOUS}, []
        with ThreadPoolExecutor(4) as pool:
            jobs = {p: pool.submit(f, name, keys) for p, f in PLATFORMS.items()}
        for p, job in jobs.items():
            try:
                out[p] = job.result()
            except Exception as e:
                print(f"horror {name} {p}: {e}")
                out[p] = (old or {}).get(p)
                failed.append({"tiktok": "TikTok", "roblox": "Roblox", "youtube": "YouTube", "steam": "Steam"}[p])
        return out, f"Couldn't check {', '.join(failed)} just now." if failed else ""

    return cached(hashlib.sha1(key_of(name).encode()).hexdigest()[:16], LOOKUP_HOURS, force, fetch)


def spot(extra=(), force=False):
    """Read recent horror videos and pull out the creature names in their captions and hashtags."""
    accounts = list(dict.fromkeys([*ACCOUNTS, *extra]))

    def fetch(old):
        names, people, now = {}, {}, time.time()
        pages = dict((old or {}).get("pages", {}))  # the last good read of each page fills in when TikTok refuses it
        paths = [*("@" + a for a in accounts), *("tag/" + t for t in TAGS)]
        again = set()
        for path in paths:  # grows: a page TikTok refuses gets one more try at the end
            try:
                if path in again:
                    time.sleep(3)
                _, videos = tiktok_page(path)
            except Exception as e:
                print(f"horror {path}: {e}")
                if path not in again:
                    again.add(path)
                    paths.append(path)
                continue
            if videos:
                pages[path] = {"read": now, "videos": [v for v in videos if v["date"] >= now - FRESH_DAYS * DAY]}
        paths = list(dict.fromkeys(paths))
        pages = {path: pages[path] for path in paths if path in pages}
        for path, page in pages.items():
            for v in page["videos"]:
                if v["date"] < now - FRESH_DAYS * DAY:
                    continue
                found = {KNOWN[k]: True for k in named_in(v["text"], KNOWN)}
                if path[0] == "@":  # unknown hashtags are only worth a look on horror story accounts
                    for tag in re.findall(r"#([^\W_]+)", v["text"]):
                        k = key_of(tag)
                        if 4 <= len(k) <= 22 and k not in KNOWN and k not in PLACES and not GENERIC.search(k) and k not in v["by"]:
                            found.setdefault(tag, False)
                elif re.search(r"folklore|legend|horrorstor|scarystor|aihorror", v["text"], re.I) and v["by"] not in accounts:
                    p = people.setdefault(v["by"], {"name": v["by"], "plays": 0, "video": v["url"]})
                    p["plays"] = max(p["plays"], v["plays"])
                for n, known in found.items():
                    e = names.setdefault(n, {"name": n, "known": known, "videos": {}})
                    e["videos"][v["url"]] = {"plays": v["plays"], "by": v["by"]}
        failed = [path.replace("tag/", "#") for path in paths if path not in pages]
        spotted = [{"name": e["name"], "known": e["known"], "plays": sum(v["plays"] for v in e["videos"].values()),
                    "by": sorted({v["by"] for v in e["videos"].values()})} for e in names.values()]
        spotted.sort(key=lambda e: (not e["known"], -e["plays"]))
        return ({"names": spotted[:24], "accounts": accounts, "start": START, "pages": pages,
                 "found": sorted(people.values(), key=lambda p: -p["plays"])[:12]},
                f"TikTok didn't let the tracker read {', '.join(failed)} yet. Refresh later to try again." if failed else "")

    name = "spotted_" + hashlib.sha1(",".join(accounts).encode()).hexdigest()[:10]
    result = cached(name, SPOT_HOURS, force, fetch)
    return {**result, "data": {k: v for k, v in result["data"].items() if k != "pages"}}
