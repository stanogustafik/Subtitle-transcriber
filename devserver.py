"""Rozhranie v prehliadači (na vývoj a testovanie bez okna):
    python devserver.py   ->  http://127.0.0.1:8765/index.html?dev=1
Dialógy na výber súborov sú nahradené písaním cesty."""
import json
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from subtitler.api import Api

UI = Path(__file__).resolve().parent / "ui"
api = Api()
ALLOWED = {n for n in dir(Api) if not n.startswith("_") and callable(getattr(Api, n))} - {"pick_file", "pick_save"}


class Handler(SimpleHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        name = self.path.removeprefix("/api/")
        if name not in ALLOWED:
            self.send_error(404)
            return
        args = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"[]")
        body = json.dumps(getattr(api, name)(*args), ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print(f"http://127.0.0.1:{port}/index.html?dev=1")
    ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(UI))).serve_forever()
