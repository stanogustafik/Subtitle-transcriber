"""Rozhranie v prehliadači (na vývoj a testovanie bez okna):
    python devserver.py   ->  http://127.0.0.1:8765/index.html?dev=1
Dialógy na výber súborov sú nahradené písaním cesty."""
import sys
from pathlib import Path

from subtitler.api import Api
from subtitler.server import serve

if __name__ == "__main__":
    serve(Api(), Path(__file__).resolve().parent / "ui", int(sys.argv[1]) if len(sys.argv) > 1 else 8765)
