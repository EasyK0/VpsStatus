"""Uptime reports and Discord alerts for VpsStatus.

Reads the JSON Lines files written by the Go checker (data/YYYY-MM-DD.jsonl).

    python3 vpsreport.py report --data ../data --days 7
    python3 vpsreport.py alert  --data ../data --state alert-state.json --webhook URL
"""

import argparse
import datetime as dt
import json
import pathlib
import urllib.request

SSL_WARN_DAYS = 14
DOWN_AFTER = 2  # checks in a row before we call a site down (avoids alerts for one slow answer)
STALE_MINUTES = 5  # no new check for this long: the checker has stopped (by default it checks every minute)
CHECKER = "(checker)"  # key of the checker itself in the alert state, next to the site names


def load(data_dir, days, today=None):
    """All results from the last `days` daily files, oldest first."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    out = []
    for i in range(days - 1, -1, -1):
        path = pathlib.Path(data_dir) / f"{today - dt.timedelta(days=i)}.jsonl"
        if path.exists():
            for line in path.read_text().splitlines():
                try:
                    out.append(json.loads(line))
                except ValueError:  # blank, or cut off by a crash or a full disk
                    continue
    return out


def by_target(results):
    groups = {}
    for r in results:
        groups.setdefault(r["target"], []).append(r)
    return groups


def incidents(checks):
    """Runs of down checks: list of (start time, end time or None if still down, check count)."""
    out, start, count = [], None, 0
    for r in checks:
        if not r["up"]:
            start = start or r["time"]
            count += 1
        elif start:
            out.append((start, r["time"], count))
            start, count = None, 0
    if start:
        out.append((start, None, count))
    return out


def stats(checks):
    ms = sorted(r["ms"] for r in checks if r["up"])
    ssl = [r["ssl_days"] for r in checks if r.get("ssl_days") is not None]
    return {
        "checks": len(checks),
        "uptime": 100 * sum(r["up"] for r in checks) / len(checks),
        "avg_ms": round(sum(ms) / len(ms)) if ms else None,
        "p95_ms": ms[min(len(ms) - 1, int(len(ms) * 0.95))] if ms else None,
        "ssl_days": ssl[-1] if ssl else None,
        "incidents": incidents(checks),
    }


def report(results, days):
    lines = [f"# Uptime report, last {days} day{'s' if days > 1 else ''}", ""]
    lines += ["| Site | Uptime | Avg ms | p95 ms | SSL days | Incidents |", "|---|---|---|---|---|---|"]
    groups = by_target(results)
    for name in sorted(groups):
        s = stats(groups[name])
        lines.append(
            f"| {name} | {s['uptime']:.2f}% | {s['avg_ms'] or '-'} | {s['p95_ms'] or '-'} "
            f"| {s['ssl_days'] if s['ssl_days'] is not None else '-'} | {len(s['incidents'])} |"
        )
    for name in sorted(groups):
        for start, end, count in stats(groups[name])["incidents"]:
            lines.append(f"- {name}: down from {start} to {end or 'now'} ({count} failed checks)")
    if not groups:
        lines.append("No data.")
    return "\n".join(lines) + "\n"


def alerts(results, state, now, stale_minutes=STALE_MINUTES):
    """Compare the newest checks with the saved state. Returns (messages, new state)."""
    messages, new = [], dict(state)
    newest = max((r["time"] for r in results), default="")[:19]  # UTC, whole seconds are enough
    stale = not newest or now - dt.datetime.fromisoformat(newest + "+00:00") > dt.timedelta(minutes=stale_minutes)
    was_stale = state.get(CHECKER, {}).get("stale", False)
    if stale and not was_stale:
        what = f"No new checks since {newest[:16].replace('T', ' ')} UTC" if newest else "No checks found"
        messages.append(f"🔴 {what}. Is the checker running?")
    elif was_stale and not stale:
        messages.append("🟢 New checks are coming in again")
    new[CHECKER] = {"stale": stale}
    for name, checks in sorted(by_target(results).items()):
        old = state.get(name, {"down": False, "ssl_warned": False})
        down = len(checks) >= DOWN_AFTER and not any(r["up"] for r in checks[-DOWN_AFTER:])
        up = checks[-1]["up"]
        cur = dict(old)
        if down and not old["down"]:
            last = checks[-1]
            why = f"HTTP {last['status']}" if last.get("status") else last.get("error", "no answer")
            messages.append(f"🔴 {name} is DOWN ({why})")
            cur["down"] = True
        elif up and old["down"]:
            messages.append(f"🟢 {name} is back UP ({checks[-1]['ms']} ms)")
            cur["down"] = False
        ssl = checks[-1].get("ssl_days")
        if ssl is not None and ssl < SSL_WARN_DAYS and not old["ssl_warned"]:
            messages.append(f"🟠 {name}: SSL certificate ends in {ssl} days")
            cur["ssl_warned"] = True
        elif ssl is not None and ssl >= SSL_WARN_DAYS:
            cur["ssl_warned"] = False
        new[name] = cur
    return messages, new


def send_discord(webhook, text):
    body = json.dumps({"content": text}).encode()
    req = urllib.request.Request(webhook, body, {"Content-Type": "application/json", "User-Agent": "VpsStatus"})
    urllib.request.urlopen(req, timeout=10).close()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    rp = sub.add_parser("report", help="print an uptime report (Markdown)")
    rp.add_argument("--data", default="data")
    rp.add_argument("--days", type=int, default=7)
    rp.add_argument("--webhook", help="also post the report to this Discord webhook")
    ap = sub.add_parser("alert", help="send alerts: site down or back, SSL ending, checker stopped")
    ap.add_argument("--data", default="data")
    ap.add_argument("--state", default="alert-state.json")
    ap.add_argument("--stale-minutes", type=int, default=STALE_MINUTES,
                    help="alert when the newest check is older than this (default: %(default)s)")
    ap.add_argument("--webhook", help="Discord webhook URL (without it, alerts are only printed)")
    a = p.parse_args(argv)

    if a.cmd == "report":
        text = report(load(a.data, a.days), a.days)
        print(text, end="")
        if a.webhook:
            send_discord(a.webhook, text[:1900])
        return
    state_path = pathlib.Path(a.state)
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    now = dt.datetime.now(dt.timezone.utc)
    messages, state = alerts(load(a.data, 2), state, now, a.stale_minutes)  # 2 days: also right after midnight
    for m in messages:
        print(m)
    if a.webhook and messages:
        send_discord(a.webhook, "\n".join(messages))
    state_path.write_text(json.dumps(state, indent=1))


if __name__ == "__main__":
    main()
