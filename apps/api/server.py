"""The name tool on this computer: python apps/api/server.py, then open http://127.0.0.1:8770

Serves apps/web and answers POST /api/player {"name": "Name#TAG", "server": "NA1"} with one JSON
object per line: {"done", "total"} while the games are read, then {"report"} or {"error"}.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from services.name_tool import LookupFailed, find_player, load_reference, player_report  # noqa: E402
from services.riot import RiotConfig, RiotConfigError  # noqa: E402

ADDRESS = ("127.0.0.1", 8770)
ENV = ROOT / ".env"
LOOKUPS = ROOT / "storage/processed/lookups"
TFT_SET, SET_START = 19, int(datetime(2026, 12, 1, 8, tzinfo=timezone.utc).timestamp())  # midnight Pacific time
MAX_BODY = 1000


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, reference: dict, **kwargs):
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
            player = find_player(config, LOOKUPS, name, server, tft_set=TFT_SET, since=SET_START,
                                 on_progress=lambda done, total: self._line({"done": done, "total": total}))
            report = player_report(self.reference, player.games, server, player.group)
            self._line({"report": {"name": player.name, "rank": player.rank, "group": player.group, **report}})
        except (LookupFailed, RiotConfigError) as e:
            self._line({"error": str(e)})

    def _line(self, data: dict) -> None:
        self.wfile.write(json.dumps(data).encode() + b"\n")
        self.wfile.flush()

    def log_message(self, *args):
        pass  # names typed in are nobody else's business


def main() -> int:
    handler = partial(Handler, reference=load_reference())
    with ThreadingHTTPServer(ADDRESS, handler) as httpd:
        print(f"http://{ADDRESS[0]}:{ADDRESS[1]}", flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
