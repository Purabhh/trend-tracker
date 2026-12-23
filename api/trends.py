"""GET /api/trends?source=tiktok7|tiktok30|roblox|steam|kym"""
import json, sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _collect import HOSTED, SOURCES, trends


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        query = parse_qs(urlparse(self.path).query)
        source = query.get("source", [""])[0]
        if source not in SOURCES:
            return self.reply(400, "application/json", b'{"error": "Unknown source"}')
        result = trends(source, query.get("force") == ["1"])
        # On Vercel the CDN shares one copy between visitors, so the sources aren't hit on every view.
        cache = "public, s-maxage=1800, stale-while-revalidate=86400" if HOSTED and not result["stale"] else "no-store"
        self.reply(200, "application/json", json.dumps(result).encode(), cache)

    def reply(self, status, kind, body, cache="no-store"):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)
