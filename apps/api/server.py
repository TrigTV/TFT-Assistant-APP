"""The name tool on this computer: python apps/api/server.py, then open http://127.0.0.1:8770

Serves apps/web and answers POST /api/player {"name": "Name#TAG", "server": "NA1"} with one JSON
object per line: {"done", "total"} while the games are read, then {"report"} or {"error"}.
"""

from __future__ import annotations

import json
import pickle
import sys
from datetime import date, datetime, time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from services.coach import LookupFailed, Reference, find_player, player_report  # noqa: E402
from services.patches.calendar import PACIFIC  # noqa: E402
from services.riot import MatchArchive, RiotConfig, RiotConfigError  # noqa: E402

ADDRESS = ("127.0.0.1", 8770)
ENV = ROOT / ".env"
REFERENCE = ROOT / "storage/processed/coach.pkl"
LOOKUPS = ROOT / "storage/raw/lookups"  # apart from the study's games, so a lookup can never end up in a sample
TFT_SET, SET_START = 19, int(datetime.combine(date(2026, 12, 1), time(0), PACIFIC).timestamp())
MAX_BODY = 1000


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, reference: Reference, **kwargs):
        self.reference = reference
        super().__init__(*args, directory=str(ROOT / "apps/web"), **kwargs)

    def do_POST(self):
        try:
            asked = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), MAX_BODY)))
            name, server = str(asked["name"]), str(asked["server"])
        except (ValueError, KeyError, TypeError):
            return self.send_error(400)
        if self.path != "/api/player":
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        try:
            config = RiotConfig.from_env(ENV)  # read every time, so a renewed key works without a restart
            player = find_player(config, MatchArchive(LOOKUPS), name, server, tft_set=TFT_SET, since=SET_START,
                                 on_progress=lambda done, total: self._line({"done": done, "total": total}))
            report = player_report(self.reference, player.boards, player.puuid, server, player.group)
            self._line({"report": {"name": player.name, "rank": player.rank, "group": player.group, **report}})
        except (LookupFailed, RiotConfigError) as e:
            self._line({"error": str(e)})

    def _line(self, data: dict) -> None:
        self.wfile.write(json.dumps(data).encode() + b"\n")
        self.wfile.flush()

    def log_message(self, *args):
        pass  # names typed in are nobody else's business


def main() -> int:
    if not REFERENCE.is_file():
        print("Nothing to compare with yet. Run: python scripts/leak_finder.py pack")
        return 2
    handler = partial(Handler, reference=pickle.loads(REFERENCE.read_bytes()))
    with ThreadingHTTPServer(ADDRESS, handler) as httpd:
        print(f"http://{ADDRESS[0]}:{ADDRESS[1]}", flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
