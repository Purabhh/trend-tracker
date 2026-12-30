"""GET /api/horror?spot=1[&accounts=a,b]  or  /api/horror?name=El+Silbon"""
import json, re, sys, threading
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _collect import HOSTED
from _horror import key_of, lookup, spot

LOCK = threading.Lock()


def respond(query):
    """(status, body, can be shared by the CDN)"""
    force = query.get("force") == ["1"] and not HOSTED
    if "spot" in query:
        extra = sorted({a.lower() for a in query.get("accounts", [""])[0].split(",") if re.fullmatch(r"[\w.]{2,24}", a, re.A)})[:8]
        with LOCK:
            result = spot(extra, force, "only" in query and bool(extra))
    else:
        name = query.get("name", [""])[0].strip()
        if len(name) > 160 or not any(key_of(part) for part in name.split(",")):
            return 400, {"error": "Type a name, with any other names after commas"}, False
        result = lookup(name, force)
    return 200, result, not result["note"]


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status, body, share = respond(parse_qs(urlparse(self.path).query))
        body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "public, s-maxage=10800, stale-while-revalidate=86400" if HOSTED and share else "no-store")
        self.end_headers()
        self.wfile.write(body)
