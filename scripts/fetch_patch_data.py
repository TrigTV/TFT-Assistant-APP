"""Download each calendar patch's CommunityDragon TFT file (about 24 MB each).

    python scripts/fetch_patch_data.py

Saves storage/raw/cdragon/<client_version>/en_us.json plus meta.json (URL,
download time, SHA-256). Files already present are kept, never overwritten:
delete the folder to download again.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services.patches import load_calendar  # noqa: E402

CDRAGON_ROOT = ROOT / "storage/raw/cdragon"
URL = "https://raw.communitydragon.org/{version}/cdragon/tft/en_us.json"
USER_AGENT = "TFT-Assistant-APP (github.com/TrigTV/TFT-Assistant-APP)"


def fetch(version: str, root: Path = CDRAGON_ROOT, opener=urllib.request.urlopen) -> str:
    folder = root / version
    if (folder / "en_us.json").is_file():
        return "kept"
    url = URL.format(version=version)
    # CommunityDragon answers 403 to urllib's default User-Agent.
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with opener(request, timeout=120) as response:
        body = response.read()
    json.loads(body)   # refuse to store something that isn't JSON
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / "en_us.json.part"
    tmp.write_bytes(body)
    tmp.replace(folder / "en_us.json")
    (folder / "meta.json").write_text(json.dumps({
        "url": url, "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)}, indent=2), encoding="utf-8")
    return "downloaded"


def main(argv=None) -> int:
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
                            ).parse_args(argv)
    for row in load_calendar().rows:
        print(f"{row.patch} ({row.client_version}): {fetch(row.client_version)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
