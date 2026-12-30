"""The always-on scanner. Reads every watched monster and account, spots new ones, and publishes the result.

    python scan.py              one scan, saved to data/live.json
    python scan.py --publish    one scan, then push it to the "live" branch the website reads
    python scan.py --loop       scan and publish every 2 hours, for a computer that stays on
"""
import json, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "api"))
import _horror as h

OUT = HERE / "data" / "live.json"
WATCH = HERE / "api" / "_watch.json"
EVERY = 2 * 3600
DAY = h.DAY
# A monster is blowing up when 3 accounts post it within 14 days, or one video passes 1M views in its first week.
CROWD, CROWD_DAYS, HIT_PLAYS, HIT_DAYS = 3, 14, 1_000_000, 7
QUIET_DAYS = 7  # an account that hasn't posted for longer than this is marked quiet


def log(*parts):
    print(time.strftime("%H:%M:%S"), *parts, flush=True)


def load(path, default):
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return default


def read_pages(paths, old):
    """{path: videos}. TikTok allows few account pages in a row, so refusals mean a rest and another try.
    A page still refused after four rounds falls back to the last good read."""
    pages, left = {}, list(paths)
    for attempt in range(4):
        failed, row = [], 0
        for path in left:
            try:
                pages[path] = h.tiktok_page(path)[1]
                row = 0
            except Exception as e:
                failed.append(path)
                row += 1
                log("refused", path, e)
            time.sleep(4 if path[0] == "@" else .5)
            if row == 3:
                time.sleep(45)
                row = 0
        left = failed
        if not left:
            break
        if attempt < 3:
            time.sleep(45)
    for path in left:
        if path in old:
            pages[path] = old[path]
    return pages, left


def blowing_up(pages, watched, accounts, now):
    """Monsters and unknown names outside the watch list that meet the rule above."""
    names = {}
    for path, videos in pages.items():
        for v in videos:
            if now - v["date"] > CROWD_DAYS * DAY:
                continue
            found = {h.KNOWN[k]: True for k in h.named_in(v["text"], h.KNOWN)}
            if v["by"] in accounts:  # hashtags nobody has listed yet only count on monster accounts
                for tag in re.findall(r"#([^\W_]+)", v["text"]):
                    k = h.key_of(tag)
                    if 4 <= len(k) <= 22 and k not in h.KNOWN and k not in h.PLACES and not h.GENERIC.search(k) and k not in v["by"]:
                        found.setdefault(k, False)
            for name, known in found.items():
                names.setdefault(name, {"name": name, "known": known, "videos": {}})["videos"][v["url"]] = v
    out = []
    for e in names.values():
        videos = sorted(e["videos"].values(), key=lambda v: -v["plays"])
        by = sorted({v["by"] for v in videos})
        hits = [v for v in videos if v["plays"] >= HIT_PLAYS and now - v["date"] <= HIT_DAYS * DAY and v["monsters"] <= 3]
        if e["name"] in watched or not (len(by) >= CROWD or hits and e["known"]):
            continue
        why = f"{len(by)} accounts posted it in {CROWD_DAYS} days" if len(by) >= CROWD else "One video passed 1M views in its first week"
        out.append({"name": e["name"], "known": e["known"], "why": why, "by": by[:8], "plays": sum(v["plays"] for v in videos),
                    "videos": [{k: v[k] for k in ("plays", "by", "date", "url", "monsters")} for v in videos[:8]]})
    return sorted(out, key=lambda e: (not e["known"], -len(e["by"]), -e["plays"]))


def scan():
    began, watch, old = time.time(), load(WATCH, {}), load(OUT, {})
    monsters, accounts = watch["monsters"], [a["name"] for a in watch["accounts"]]
    pages, missed = read_pages(["@" + a for a in accounts] + ["tag/" + t for t in watch["tags"]], old.get("pages", {}))
    now = time.time()
    up = blowing_up(pages, monsters, set(accounts), now)
    fresh = [e["name"] for e in up if e["known"]][:10]
    log(len(pages), "pages read,", len(missed), "missed. Blowing up:", fresh or "nothing new")

    history, rows = old.get("history", {}), []
    last = {r["name"]: r for r in old.get("monsters", [])}
    with ThreadPoolExecutor(3) as pool:
        jobs = [(name, pool.submit(h.lookup, name, True)) for name in monsters + fresh]
    for name, job in jobs:
        try:
            result = job.result()
        except Exception as e:
            log("failed", name, e)
            if name in last:
                rows.append(last[name])
            continue
        d, posts = result["data"], {}
        for videos in pages.values():
            for v in videos:
                if now - v["date"] < h.FRESH_DAYS * DAY and name in {h.KNOWN[k] for k in h.named_in(v["text"], h.KNOWN)}:
                    posts[v["url"]] = {k: v[k] for k in ("plays", "by", "date", "url", "monsters")}
        if d["tiktok"]:
            d["tiktok"]["videos"] = [{k: v[k] for k in ("plays", "by", "date", "url", "monsters")} for v in d["tiktok"]["videos"][:20]]
            past = history.setdefault(d["tiktok"]["tag"], [])
            d["base"] = next((p for p in past if .25 * DAY <= now - p[0] <= 7 * DAY), d["base"])  # growth over up to a week
            if not past or now - past[-1][0] > 5 * 3600:
                past.append([round(now), d["tiktok"]["views"]])
            history[d["tiktok"]["tag"]] = [p for p in past if now - p[0] < 30 * DAY]
        by = sorted(posts.values(), key=lambda v: -v["plays"])
        rows.append({"name": name, "data": d, "note": result["note"], "fetched": result["fetched"], "new": name in fresh,
                     "by": list(dict.fromkeys(v["by"] for v in by))[:6], "videos": by[:8]})
        log(name, "ok" if not result["note"] else result["note"])

    seen = []
    for a in watch["accounts"]:
        videos = pages.get("@" + a["name"], [])
        latest = max((v["date"] for v in videos), default=0)
        seen.append({"name": a["name"], "latest": latest, "quiet": bool(videos) and now - latest > QUIET_DAYS * DAY,
                     "plays": sorted(v["plays"] for v in videos)[len(videos) // 2] if videos else 0})
    people = {}
    for path, videos in pages.items():
        for v in videos:
            if path[0] != "@" and v["by"] not in accounts and now - v["date"] < 30 * DAY and h.named_in(v["text"], h.KNOWN):
                p = people.setdefault(v["by"], {"name": v["by"], "plays": 0, "video": v["url"]})
                p["plays"] = max(p["plays"], v["plays"])
    live = {"fetched": now, "took": round(time.time() - began), "monsters": rows, "up": up[:16], "accounts": seen,
            "found": sorted(people.values(), key=lambda p: -p["plays"])[:12], "missed": missed, "history": history, "pages": pages}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(live, ensure_ascii=False), "utf-8")
    log("saved", OUT, f"in {live['took']}s")
    return live


def publish(live):
    """Push the result to its own branch, so the website updates without being rebuilt."""
    git = lambda *a, cwd=HERE: subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
    url, name, email = git("remote", "get-url", "origin"), git("config", "user.name"), git("config", "user.email")
    with tempfile.TemporaryDirectory() as box:
        git("init", "-q", "-b", "live", cwd=box)
        Path(box, "live.json").write_text(json.dumps({k: v for k, v in live.items() if k not in ("pages", "history")}, ensure_ascii=False), "utf-8")
        Path(box, "vercel.json").write_text('{"git": {"deploymentEnabled": false}}\n')
        git("add", "live.json", "vercel.json", cwd=box)
        git("-c", f"user.name={name}", "-c", f"user.email={email}", "commit", "-qm", "Latest scan", cwd=box)
        git("push", "-qf", url, "live:live", cwd=box)  # one commit only: this branch holds nothing but the newest scan
    log("published")


if __name__ == "__main__":
    while True:
        start = time.time()
        try:
            live = scan()
            if "--publish" in sys.argv or "--loop" in sys.argv:
                publish(live)
        except Exception as e:
            log("scan failed:", getattr(e, "stderr", None) or repr(e))
            if "--loop" not in sys.argv:
                raise
        if "--loop" not in sys.argv:
            break
        time.sleep(max(600, EVERY - (time.time() - start)))
