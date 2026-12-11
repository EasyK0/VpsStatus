"""Writes sample API files for the GitHub Pages demo (no checker, no real sites).

Usage: python3 make_data.py OUT_DIR
Creates OUT_DIR/api/status, api/summary and api/history, the same JSON the Go
checker serves, with made-up sites and numbers ending today.
"""

import json
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# name: (base ms, SSL days, days in the last 90 with an outage)
SITES = {
    "Panel": (140, 61, {12, 47}),
    "Jobs": (210, 38, {5}),
    "Status": (60, 74, set()),
    "Blog": (320, 12, {30, 31, 70}),
}


def main(out: Path) -> None:
    rnd = random.Random(42)
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    today = now.date()
    summary, history, status = {}, [], []
    for name, (base, ssl, bad) in SITES.items():
        days = []
        for i in range(89, -1, -1):
            checks = 1440
            up = checks - (rnd.randint(8, 60) if i in bad else 0)
            avg = base + rnd.randint(-15, 25)
            days.append({"date": str(today - timedelta(days=i)), "checks": checks, "up": up, "avg_ms": avg})
        summary[name] = days
        for m in range(48 * 60, -1, -10):
            t = now - timedelta(minutes=m)
            ms = max(20, int(base * (1 + 0.25 * rnd.random()) + (base if rnd.random() < 0.03 else 0)))
            history.append({"time": t.isoformat().replace("+00:00", "Z"), "target": name, "up": True,
                            "status": 200, "ms": ms, "ssl_days": ssl})
        status.append(history[-1])
    api = out / "api"
    api.mkdir(parents=True, exist_ok=True)
    (api / "status").write_text(json.dumps(status))
    (api / "summary").write_text(json.dumps(summary))
    (api / "history").write_text(json.dumps(history))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
