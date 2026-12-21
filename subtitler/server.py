"""Lokálny HTTP server s rozhraním: vývojový server aj záložný režim aplikácie.

Záložný režim sa použije, keď sa okno (pywebview/pythonnet) nedá spustiť: rozhranie sa otvorí
v predvolenom prehliadači na 127.0.0.1 (nič nejde von z počítača) a server sa ukončí po zatvorení karty.
"""
from __future__ import annotations

import json
import os
import threading
import time
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .api import Api


def make_handler(api: Api, state: dict, allow_dialogs: bool):
    allowed = {n for n in dir(Api) if not n.startswith("_") and callable(getattr(Api, n))}
    if not allow_dialogs:
        allowed -= {"pick_file", "pick_save"}

    class Handler(SimpleHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            name = self.path.removeprefix("/api/")
            if name not in allowed:
                self.send_error(404)
                return
            if name == "ping":
                state["ping"] = time.time()
            args = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"[]")
            body = json.dumps(getattr(api, name)(*args), ensure_ascii=False).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):  # nič sa neloguje
            pass

    return Handler


def serve(api: Api, ui_dir: Path, port: int = 0, open_browser: bool = False, allow_dialogs: bool = False,
          auto_exit: bool = False, on_ready=None) -> None:
    state: dict = {"ping": 0.0}
    httpd = ThreadingHTTPServer(("127.0.0.1", port), partial(make_handler(api, state, allow_dialogs), directory=str(ui_dir)))
    url = f"http://127.0.0.1:{httpd.server_address[1]}/index.html"
    print(url + ("" if auto_exit else "?dev=1"), flush=True)
    if on_ready:
        on_ready(url)
    if auto_exit:
        def watchdog():
            started = time.time()
            while True:
                time.sleep(3)
                idle = time.time() - (state["ping"] or started)
                busy = api._job.get("running")  # noqa: SLF001
                if not busy and idle > (30 if state["ping"] else 120):
                    os._exit(0)  # karta sa zatvorila (alebo sa nikdy neotvorila)

        threading.Thread(target=watchdog, daemon=True).start()
    if open_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    httpd.serve_forever()
