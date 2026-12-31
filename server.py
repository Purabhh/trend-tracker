"""Run Trend Tracker on this computer:  python server.py"""
import sys, webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "api"))
from trends import handler
import horror

PORT = 8765


class Handler(handler):
    def do_GET(self):
        path = urlparse(self.path).path
        page = {"/": "index.html", "/connections.html": "connections.html", "/horror.html": "horror.html", "/money.html": "money.html", "/steam.html": "steam.html"}.get(path)
        if page:
            return self.reply(200, "text/html; charset=utf-8", (HERE / page).read_bytes())
        icon = {"/favicon.ico": "image/x-icon", "/trendtracker.svg": "image/svg+xml"}.get(path)
        if icon:
            return self.reply(200, icon, (HERE / path.lstrip("/")).read_bytes())
        if path in ("/live.json", "/money.json", "/steam-money.json", "/steam-monsters.json") and (HERE / "data" / path[1:]).exists():
            return self.reply(200, "application/json", (HERE / "data" / path[1:]).read_bytes())
        if path == "/api/horror":
            return horror.handler.do_GET(self)
        if path == "/api/trends":
            return super().do_GET()
        self.reply(404, "text/plain", b"Not found")

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    # On Windows, address reuse would let a second copy share the port.
    allow_reuse_address = sys.platform != "win32"


if __name__ == "__main__":
    address = f"http://localhost:{PORT}"
    try:
        server = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        print(f"Trend Tracker is already running. Opening {address}")
        if "--no-browser" not in sys.argv:
            webbrowser.open(address)
        sys.exit()
    print(f"Trend Tracker is running at {address}\nClose this window to stop it.")
    if "--no-browser" not in sys.argv:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
