"""Horror tracker: spots monster names on TikTok, then checks each one on TikTok, YouTube, Roblox and Steam."""
import hashlib, json, re, threading, time, unicodedata, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

from _collect import DATA, DAY, get, save

ACCOUNTS = ["dreadarchives1", "wheelofdread", "bynighthorror", "cursed.cells"]
TAGS = ["horrorstories", "horrorstory", "scarystories", "folklorestories", "urbanlegend", "aihorror"]
FRESH_DAYS = 90
SPOT_HOURS, LOOKUP_HOURS = 3, 6

# Known creatures with the other names and spellings people use. A name starting with ~ is also an everyday
# phrase, so a title using it only counts when the title sounds like a horror game too.
MONSTERS = {name.strip(): [o.strip() for o in others.split(",") if o.strip()] for name, _, others in (
    line.partition(":") for line in """
El Silbón: silbon, ~the whistler, ~whistler, ~whistling man
The Hob: hobb
Hachishakusama: hasshakusama, hachishaku sama, hachishaku, eight feet tall, 8 feet tall, ~eight foot tall woman, ~tall lady, 八尺様
La Llorona: llorona, ~weeping woman, ~crying woman, ~wailing woman
Krampus: krampusnacht
Wendigo: windigo
Skinwalker: skin walker, skinwalkers, yee naaldlooshii
Nykur: nokken, nøkken, nökken, nykk, nixie, ~water horse
Kuchisake-onna: kuchisake, slit mouthed woman, slit mouth woman, ~slit mouth
Teke Teke: teketeke, tek tek
Pocong: pochong
Kuntilanak: ~pontianak, matianak, kuntilanak merah, mbak kunti
Aswang: asuwang
Manananggal: mananangal, mananggal
Tikbalang: tigbalang
Penanggalan: penanggal, hantu penanggal
Krasue: ~ahp, kra sue
Leyak: leak bali
Baba Yaga: babayaga, baba jaga
El Chupacabra: chupacabra, chupacabras, chupa cabra
El Cucuy: cucuy, el coco, el cuco, coco man, ~boogeyman, ~bogeyman, ~boogieman
El Charro Negro: charro negro, ~black horseman
La Lechuza: lechuza, ~witch owl, ~owl witch
Tokoloshe: tokoloshi, tikoloshe, thokolosi
Popobawa: popo bawa
Ghoul: ghul
Jinn: djinn, ~jin
Banshee: bean sidhe
Kelpie: each uisge
Nuckelavee: nuckalavee
Black Annis: black agnes
Redcap: ~red cap, powrie
Jenny Greenteeth: ginny greenteeth
Draugr: draug, draugar
Rake: the rake
Mothman: moth man
Jersey Devil: leeds devil
Slenderman: slender man, ~slender
Siren Head: sirenhead
Bloody Mary:
Kappa:
Oni:
Jorogumo: joro gumo, ~spider woman
Gashadokuro: gasha dokuro, ~giant skeleton
Noppera-bo: nopperabo, ~faceless ghost
Hanako-san: hanako, toire no hanako, ~toilet ghost
Okiku: okiku doll
Kunekune: kune kune
Kisaragi Station: kisaragi
Grim Reaper: ~the reaper, ~reaper
Huldra: hulder, huldufolk
Aka Manto: akamanto, ~red cape, ~red paper blue paper
Jiangshi: jiang shi, hopping vampire, chinese vampire
Gumiho: kumiho, nine tailed fox, ~9 tailed fox
Kitsune:
Bunyip:
Yara-ma-yha-who: yara ma
Mapinguari:
Curupira:
Saci: saci perere
Cuca:
La Ciguapa: ciguapa
Tué Tué: tue tue, chonchon
Pishtaco: pistaco
Bell Witch:
Strigoi: strigoi vampire
Leshy: leshen, leshiy
Rusalka:
Domovoi: domovoy
Churel: chudail, churail, petni
Rakshasa:
Vetala: vetal, betaal, baital
Nale Ba: naale ba
Crooked Man:
Bagul: bughuul
Lamia:
Anansi:
Grýla: gryla
Perchta: frau perchta
Yule Cat: jolakotturinn
La Sayona: sayona
Madremonte: madre monte
Dullahan: headless horseman
Aicha Kandicha: kandicha, aisha kandisha, aicha kandisha, qandisha
Abu Fanous: abu fanoos
Umm Al Duwais: um al duwais
Myling: mylingar
Pombero:
Luison: lobizon
Cadejo: el cadejo
La Siguanaba: siguanaba, cegua, la cegua
Phi Tai Hong: phi tai
Nang Tani:
Nang Nak: mae nak
Tiyanak: impakto baby
Tuyul: toyol
Genderuwo: gendruwo
Sundel Bolong: ~hollow back ghost
Mimic: ~the mimic
Black Eyed Kids: black eyed children
Smile Dog: smiledog
Momo:
Cartoon Cat:
Goatman: goat man
Bigfoot: sasquatch
Dogman: ~dog man
Backrooms Entity: bacteria entity
Serbian Dancing Lady: siberian dancing lady, russian dancing lady, dancing serbian lady, serbian lady, siberian lady, serbian dancing woman, serbian lady dancing, ~dancing lady, ~creepy dancing lady, ~dancing woman
Smiling Woman: smiling women, the smiling lady, ~smile woman
Smiling Man: the smiling man
Evil Nun: valak, the nun valak, ~demon nun, ~scary nun
Annabelle: annabelle doll
Pennywise: ~it clown
Hat Man: hatman, the hat man
Shadow People: shadow person, ~shadow man
Sleep Paralysis Demon: ~sleep demon
Fresno Nightcrawler: fresno nightcrawlers
Flatwoods Monster: braxton county monster
Not Deer: the not deer
Fleshgait: flesh gait
Rougarou: rugaru, loup garou, ~werewolf
Pukwudgie: puckwudgie
Kushtaka: kooshdakhaa
Qallupilluk: qalupalik
Mahaha: mahaha demon
Deer Woman: deer lady
Boo Hag: boohag
Ningen: ningen creature
Rokurokubi: rokuro kubi
Yuki-onna: yuki onna, ~snow woman
Nure-onna: nure onna
Futakuchi-onna: futakuchi, ~two mouthed woman
Tsuchigumo: tsuchi gumo
Hitori Kakurenbo: ~one man hide and seek
Phi Pop: phi pob, pee pob
Pret: preta, phi pret
Pichal Peri: pichal pairi, pichal peri witch
Bhoot: bhootni
Kapre: kapre giant
Sigbin: sigben
Batibat: bangungot
White Lady: balete drive, ~lady in white, ~woman in white
Suster Ngesot: ngesot
Wewe Gombel: wewe
Kuyang: kuyang ghost
Orang Minyak: ~oily man
Madam Koi Koi: madam koikoi, lady koi koi, miss koi koi
Mami Wata: mamiwata, mami water
Ninki Nanka: ninkinanka
Impundulu: ~lightning bird
Grootslang: groot slang
Sasabonsam: asanbosam
Soucouyant: soucriant, soukouyan
La Diablesse: ladiablesse
Douen: douens
Rolling Calf: rollin calf
Duppy: duppies
El Sombrerón: sombreron
La Patasola: patasola
La Tunda: tunda bruja
La Mano Peluda: mano peluda, ~hairy hand
El Duende: duende, duendes
Pesadeira: pisadeira
Loira do Banheiro: ~blonde in the bathroom
Mula Sem Cabeça: mula sem cabeca, ~headless mule
Ankou: l'ankou
Nachtkrapp: ~night raven
Der Grossmann: grossman tall man
Erlking: erlkonig
Kikimora: kikimora house spirit
Likho: likho one eyed
Poludnitsa: lady midday, ~noon witch, ~noonwraith
Vodyanoy: vodnik
Strzyga: strzygi
Koschei: koschei the deathless, kashchey
Drekavac: drekavci
Babaroga: baba roga
Muma Pădurii: muma padurii
Karakoncolos: kallikantzaros, kallikantzaroi
Karabasan: al basti, albasti
Nasnas: nesnas
Pazuzu: pazuzu demon
Lamashtu: lamashtu demon
Spring-heeled Jack: spring heeled jack
Black Shuck: barghest, ~hellhound
Boggart: boggarts
Bean Nighe: ~washer at the ford
Cailleach: beira queen of winter
Sluagh: sluagh sidhe
Cat Sith: cait sith cat
Pooka: puca, phooka
Selkie: selkies
Tilberi: tilberi iceland
Eyeless Jack: eyelessjack
Jeff the Killer: jeffthekiller
Laughing Jack: laughingjack
SCP-096: scp096, ~shy guy
SCP-173: scp173
Zalgo: zalgo creepypasta
Boiled One: the boiled one phenomenon, boiled one phenomenon
Alternates: mandela catalogue, mandela catalog
Vita Carnis: vitacarnis
Long Horse: longhorse trevor henderson
Bridge Worm: bridgeworm
Country Road Creature: countryroadcreature
Man From The Window: the man from the window
Carmen Winstead: carmenwinstead
Robert the Doll: robert doll
La Pascualita: pascualita
Mr. Widemouth: mr widemouth
Obake: yokai
""".strip().splitlines())}
# Hashtags to read when the name itself isn't the right one (#hob is mostly stoves) or people use two.
HASHTAGS = {"The Hob": ["thehob"], "Nykur": ["nykur", "nokken"], "El Cucuy": ["elcucuy", "cucuy"],
            "El Chupacabra": ["elchupacabra", "chupacabra"], "La Siguanaba": ["lasiguanaba", "siguanaba"],
            "Skinwalker": ["skinwalker", "skinwalkers"], "Aicha Kandicha": ["aichakandicha", "kandicha"]}
START = ["Serbian Dancing Lady", "El Silbón", "The Hob", "Hachishakusama", "La Llorona", "Krampus", "Wendigo", "Skinwalker", "Kuchisake-onna"]
AMBIGUOUS = {"hob", "rake", "oni", "kappa", "jinn", "ghoul", "cuca", "saci", "okiku", "lamia", "redcap", "banshee", "momo", "mimic",
             "obake", "alternates", "pret", "annabelle", "whitelady", "notdeer", "elduende", "kunekune", "babayaga", "duppy", "selkie", "ankou"}
# Hashtags that describe a video instead of naming a creature.
GENERIC = re.compile(
    r"horror|scar[ey]|creep|spook|stor(?:y|ies)|historia|legend|leyenda|folk|myth|mitolog|terror|miedo|fyp|foryou|parati|viral"
    r"|trend|tok$|tiktok|movie|film|cinema|short|animat|cartoon|art$|edit|capcut|sora|^ai|ai$|aigenerated|artificial|video|game"
    r"|roblox|survival|survive|night|dark|halloween|christmas|ghost|haunt|paranormal|supernatural|monster|creature|cryptid"
    r"|demon|mystery|truecrime|crime|killer|fiction|narrat|podcast|book|fantasy|lore$|scream|death|dead|blood|uncanny|curse"
    r"|nightmare|explore|fact|history|culture|animal|funny|comedy|meme|prank|pov|life|fear|liminal|analog|footage|escape|inthistown")
PLACES = set("""africa ghana nigeria kenya egypt morocco southafrica america usa canada mexico brazil brasil colombia venezuela peru
argentina chile ecuador bolivia honduras guatemala spain espana portugal france germany italy greece russia ukraine poland romania
iceland norway norwegian sweden finland denmark uk england scotland scottish ireland irish wales japan japanese korea korean china
chinese india indian pakistan bangladesh indonesia malaysia philippines filipino thailand vietnam australia saudi saudiarabia iran
iraq turkey favela appalachia appalachian texas florida latino latina mexican nordic slavic arabic desert forest woods water ocean
sea snow winter camping love satisfying challenge new part1 part2 fy fypage followme follow like comment reddit youtube asmr
louisiana southcarolina northcarolina virginia westvirginia kentucky tennessee georgia alabama ohio michigan alaska oregon
basketball choose choice vampire zombie bucket survivor choices quiz whatwouldyoudo""".split())

# TikTok view totals on one day ({tag: [time, views]}), so growth can be measured on a device's first visit.
try:
    BASELINE = json.loads((Path(__file__).resolve().parent / "_baseline.json").read_text("utf-8"))
except (OSError, ValueError):
    BASELINE = {}

# The hashtags worth reading for each monster, found by checking every name and related hashtag once.
try:
    TAGS_FOR = json.loads((Path(__file__).resolve().parent / "_tags.json").read_text("utf-8"))
except (OSError, ValueError):
    TAGS_FOR = {}

_pace, _last = threading.Lock(), [0.0]


def words(text):
    text = unicodedata.normalize("NFKD", text.lower())
    return re.findall(r"[^\W_]+", "".join(c for c in text if not unicodedata.combining(c)))


def key_of(name):
    w = words(name)
    return "".join(w[1:] if len(w) > 1 and w[0] == "the" else w)


KNOWN = {}
for _name, _others in MONSTERS.items():
    for _form in [_name, *_others]:
        if _form[0] != "~":
            KNOWN.setdefault(key_of(_form), _name)
FORMS = [(frozenset(words(f)), n) for n, o in MONSTERS.items() for f in [n, *o] if len(words(f)) > 1]


def canonical(name):
    """The monster someone means, even with the words swapped or one missing ("dancing siberian")."""
    if key_of(name) in KNOWN:
        return KNOWN[key_of(name)]
    typed = frozenset(words(name)) - {"the", "a"}
    for match in (typed.__eq__, typed.__le__):
        hits = {n for form, n in FORMS if len(typed) > 1 and match(form)}
        if len(hits) == 1:
            return hits.pop()
    return name


SCARY = re.compile(r"horror|scar[ey]|creepy|haunt|nightmare|anomal|ghost|monster|legend|folklore|surviv|escape|terror|miedo|💀|👻|🔪|🩸", re.I)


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
               "text": (v.get("desc") or "")[:2500], "monsters": max(1, len({KNOWN[k] for k in named_in(v.get("desc") or "", KNOWN)})), "url": f"https://www.tiktok.com/@{v.get('authorUniqueId')}/video/{v['id']}"}
              for v in entry.get("videoList") or []]
    info = entry.get("embedInfo") or {}
    info = json.loads(info) if isinstance(info, str) else info
    return info, videos


def tiktok(name, keys, others=()):
    """Reads several hashtags per monster. Views come from the biggest one, since the same video sits under many."""
    known, stop = TAGS_FOR.get(name), time.time() + 40
    tags = list(known or HASHTAGS.get(name) or name in MONSTERS and [key_of(name)] or dict.fromkeys(key_of(o) for o in [name, *others] if o[0] != "~"))[:5]
    read, videos, tried, error = [], {}, set(), None
    while tags:
        tag = tags.pop(0)
        if read and time.time() > stop:
            break
        try:
            info, found = tiktok_page("tag/" + quote(tag))
        except Exception as e:
            error = e
            if tag not in tried:  # one more try at the end
                tried.add(tag)
                tags.append(tag)
            continue
        videos.update((v["url"], v) for v in found)
        read.append({"tag": tag, "views": int(info.get("viewCount") or 0), "posts": int(info.get("videoCount") or 0)})
        if not known and len(read) == 1:  # a new name: follow the related hashtags its own videos use
            seen = {}
            for v in found:
                for t in set(re.findall(r"#([^\W_]+)", v["text"].lower())):
                    if t != tag and any(len(k) > 4 and k in t for k in keys):
                        seen[t] = seen.get(t, 0) + 1
            tags += [t for t in sorted(seen, key=lambda t: -seen[t]) if seen[t] > 1 and t not in tags][:2]
    if not read:
        raise error or ValueError("No hashtags to read")
    read.sort(key=lambda r: -r["views"])
    return {**read[0], "tags": read, "videos": sorted(videos.values(), key=lambda v: -v["date"])}


def matcher(name, keys, others):
    """A test for whether a title is about this monster. Everyday phrases only count in horror-sounding or short titles."""
    strict, loose = set(keys), {key_of(o[1:]) for o in others if o[0] == "~"}
    if key_of(name) in AMBIGUOUS:  # "Rake And Roll Eggs" isn't about the Rake
        strict, loose = strict - {key_of(name)}, loose | {key_of(name)}
    return lambda title: bool(named_in(title, strict) or named_in(title, loose) and (SCARY.search(title) or len(words(title)) <= 3))


def roblox(name, keys, others=()):
    """Every game named after the creature, under any of its names. A game found under two names counts once."""
    games, about = {}, matcher(name, keys, others)
    queries = [name, name + " horror", *(o[1:] + " horror" if o[0] == "~" else o for o in others)]
    for query in list({key_of(q): q for q in reversed(queries)}.values())[::-1]:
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
                title = c.get("name", "")
                if "playerCount" in c and about(title):
                    games[c["universeId"]] = {"name": c["name"], "players": c["playerCount"] or 0,
                                              "url": f"https://www.roblox.com/games/{c['rootPlaceId']}"}
    return {"games": sorted(games.values(), key=lambda g: -g["players"])}


AGE = {"s": 0, "m": 0, "h": 0, "d": 1, "w": 7, "mo": 30, "y": 365}


def days_ago(text):
    m = re.search(r"(\d+)\s*(mo|[smhdwy])", text)
    return int(m[1]) * AGE[m[2]] if m else None


def youtube_search(query, only):
    page = get(f"https://www.youtube.com/results?hl=en&gl=US&search_query={quote(query)}{only}").decode("utf-8", "replace")
    state = re.search(r"var ytInitialData = (\{.*?\});</script>", page, re.S)
    if not state:
        raise ValueError("YouTube sent a page without data")
    out, todo = [], [json.loads(state.group(1))]
    while todo:
        node = todo.pop()
        if isinstance(node, list):
            todo.extend(node)
        elif isinstance(node, dict):
            v, s = node.get("videoRenderer"), node.get("shortsLockupViewModel")
            if v:
                out.append((v["videoId"], "".join(r["text"] for r in v.get("title", {}).get("runs", [])),
                            re.sub(r"\D", "", v.get("viewCountText", {}).get("simpleText", "")), v.get("publishedTimeText", {}).get("simpleText", "")))
            elif s:  # Shorts say "7.8M views · 3y ago"
                about = json.dumps(s.get("overlayMetadata"), ensure_ascii=False)
                title, m = re.search(r'"primaryText": \{"content": "((?:[^"\\]|\\.)*)"', about), re.search(r'"([\d.,]+)([KMB]?) views?(?: · ([^"]*))?', about)
                vid = re.search(r'"videoId": "([\w-]{11})"', json.dumps(s))
                if title and m and vid:
                    out.append((vid[1], json.loads(f'"{title[1]}"'), int(float(m[1].replace(",", "")) * {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}[m[2]]), m[3] or ""))
            todo.extend(node.values())
    return out


def youtube(name, keys, others=()):
    """Videos from the last 3 months under any of the names: most viewed this month, this year, and the top results."""
    month, year, about = "&sp=CAMSBAgEEAE%3D", "&sp=CAMSBAgFEAE%3D", matcher(name, keys, others)
    names = [name, *(o for o in others if o[0] != "~")][:4]
    asks = [(name, month), (name, year), (name, ""), (name + " horror", month), *((n, only) for n in names[1:] for only in (month, ""))]
    videos, error, read = {}, None, 0
    with ThreadPoolExecutor(5) as pool:
        for job in [pool.submit(youtube_search, *ask) for ask in asks]:
            try:
                found = job.result()
                read += 1
            except Exception as e:
                error = e
                continue
            for vid, title, views, when in found:
                age = days_ago(when)
                if views and age is not None and age < 90 and about(title):
                    videos[vid] = {"title": title, "views": int(views), "when": when, "url": "https://www.youtube.com/watch?v=" + vid}
    if not read:
        raise error
    videos = sorted(videos.values(), key=lambda v: -v["views"])
    return {"views": sum(v["views"] for v in videos), "count": len(videos), "videos": videos[:3]}


def steam(name, keys, others=()):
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
    """`name` can carry extra names after commas: "El Silbon, The Whistler"."""
    name, *extra = [" ".join(part.split()) for part in name.split(",") if key_of(part)][:7]
    name = canonical(name)
    others = list({key_of(o): o for o in [*reversed(extra), *reversed(MONSTERS.get(name, []))] if key_of(o) != key_of(name)}.values())[::-1]
    keys = {key_of(form) for form in [name, *others] if form[0] != "~"}

    def fetch(old):
        out, failed = {"name": name, "key": key_of(name), "ambiguous": key_of(name) in AMBIGUOUS and name not in HASHTAGS,
                       "others": [o.lstrip("~") for o in others]}, []
        with ThreadPoolExecutor(4) as pool:
            jobs = {p: pool.submit(f, name, keys, others) for p, f in PLATFORMS.items()}
        for p, job in jobs.items():
            try:
                out[p] = job.result()
            except Exception as e:
                print(f"horror {name} {p}: {e}")
                out[p] = (old or {}).get(p)
                failed.append({"tiktok": "TikTok", "roblox": "Roblox", "youtube": "YouTube", "steam": "Steam"}[p])
        return out, f"Couldn't check {', '.join(failed)} just now." if failed else ""

    identity = ",".join(["2", key_of(name), *sorted(key_of(o) for o in others)])  # new names mean a new check
    result = cached(hashlib.sha1(identity.encode()).hexdigest()[:16], LOOKUP_HOURS, force, fetch)
    return {**result, "data": {**result["data"], "base": BASELINE.get((result["data"]["tiktok"] or {}).get("tag"))}}


def spot(extra=(), force=False, only=False):
    """Read recent horror videos and pull out the creature names in their captions and hashtags."""
    accounts = list(dict.fromkeys([*([] if only else ACCOUNTS), *extra]))

    def fetch(old):
        names, people, now = {}, {}, time.time()
        pages = dict((old or {}).get("pages", {}))  # the last good read of each page fills in when TikTok refuses it
        paths = [*("@" + a for a in accounts), *("tag/" + t for t in ([] if only else TAGS))]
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
                    e["videos"][v["url"]] = {k: v.get(k, 1) for k in ("plays", "by", "date", "url", "monsters")}
        failed = [path.replace("tag/", "#") for path in paths if path not in pages]
        spotted = [{"name": e["name"], "known": e["known"], "plays": sum(v["plays"] for v in e["videos"].values()),
                    "by": sorted({v["by"] for v in e["videos"].values()}),
                    "videos": sorted(e["videos"].values(), key=lambda v: -v["plays"])[:8]} for e in names.values()]
        spotted.sort(key=lambda e: (not e["known"], -e["plays"]))
        return ({"names": spotted[:24], "accounts": accounts, "start": START, "pages": pages,
                 "found": sorted(people.values(), key=lambda p: -p["plays"])[:12]},
                f"TikTok didn't let the tracker read {', '.join(failed)} yet. Refresh later to try again." if failed else "")

    name = ("only_" if only else "spotted_") + hashlib.sha1(",".join(accounts).encode()).hexdigest()[:10]
    result = cached(name, SPOT_HOURS, force, fetch)
    return {**result, "data": {k: v for k, v in result["data"].items() if k != "pages"}}
