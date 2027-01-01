import contextlib
import datetime as dt
import io
import json
import tempfile
import unittest

import vpsreport as v


def r(t, up=True, ms=100, ssl=60, target="a", status=None):
    status = status or (200 if up else 502)
    return {"time": t, "target": target, "up": up, "ms": ms, "ssl_days": ssl, "status": status}


def t(minute):
    """A time as the Go checker writes it: UTC, with nanoseconds."""
    return f"2026-12-11T14:{minute:02}:00.123456789Z"


def at(minute):
    return dt.datetime(2026, 12, 11, 14, minute, tzinfo=dt.timezone.utc)


class Tests(unittest.TestCase):
    def test_load_reads_last_days(self):
        with tempfile.TemporaryDirectory() as d:
            today = dt.date(2026, 12, 11)
            for day, n in (("2026-12-09", 1), ("2026-12-10", 2), ("2026-12-11", 3)):
                with open(f"{d}/{day}.jsonl", "w") as f:
                    f.write("".join(json.dumps(r(day)) + "\n" for _ in range(n)))
            self.assertEqual(len(v.load(d, 2, today)), 5)
            self.assertEqual(v.load(d, 3, today)[0]["time"], "2026-12-09")

    def test_load_skips_a_torn_line(self):
        with tempfile.TemporaryDirectory() as d:
            with open(f"{d}/2026-12-11.jsonl", "w") as f:
                f.write(json.dumps(r("1")) + "\n" + '{"time":"2026-12-11T1\n' + json.dumps(r("2")) + "\n")
            self.assertEqual([c["time"] for c in v.load(d, 1, dt.date(2026, 12, 11))], ["1", "2"])

    def test_incidents(self):
        checks = [r("1"), r("2", False), r("3", False), r("4"), r("5", False)]
        self.assertEqual(v.incidents(checks), [("2", "4", 2), ("5", None, 1)])

    def test_stats(self):
        checks = [r(str(i), ms=i) for i in range(1, 101)] + [r("x", False, ssl=30)]
        s = v.stats(checks)
        self.assertAlmostEqual(s["uptime"], 100 * 100 / 101)
        self.assertEqual(s["avg_ms"], 50)
        self.assertEqual(s["p95_ms"], 96)
        self.assertEqual(s["ssl_days"], 30)
        self.assertEqual(len(s["incidents"]), 1)

    def test_report(self):
        text = v.report([r("1"), r("2", False), r("3", target="b")], 1)
        self.assertIn("| a | 50.00% |", text)
        self.assertIn("| b | 100.00% |", text)
        self.assertIn("- a: down from 2 to now (1 failed checks)", text)
        self.assertIn("No data.", v.report([], 7))

    def test_alert_down_needs_two_checks_then_up(self):
        msgs, st = v.alerts([r(t(1)), r(t(2), False)], {}, at(2))
        self.assertEqual(msgs, [])
        msgs, st = v.alerts([r(t(1)), r(t(2), False), r(t(3), False)], st, at(3))
        self.assertEqual(msgs, ["🔴 a is DOWN (HTTP 502)"])
        msgs, st = v.alerts([r(t(2), False), r(t(3), False), r(t(4), False)], st, at(4))
        self.assertEqual(msgs, [])  # no repeat while still down
        msgs, st = v.alerts([r(t(4), False), r(t(5), ms=80)], st, at(5))
        self.assertEqual(msgs, ["🟢 a is back UP (80 ms)"])

    def test_alert_ssl_once(self):
        msgs, st = v.alerts([r(t(1), ssl=10)], {}, at(1))
        self.assertEqual(msgs, ["🟠 a: SSL certificate ends in 10 days"])
        msgs, st = v.alerts([r(t(2), ssl=9)], st, at(2))
        self.assertEqual(msgs, [])
        msgs, st = v.alerts([r(t(3), ssl=90)], st, at(3))
        self.assertFalse(st["a"]["ssl_warned"])

    def test_alert_error_text(self):
        down = {"time": t(1), "target": "a", "up": False, "ms": 0, "error": "timeout"}
        msgs, _ = v.alerts([down, dict(down, time=t(2))], {}, at(2))
        self.assertEqual(msgs, ["🔴 a is DOWN (timeout)"])

    def test_alert_when_the_checker_stops_then_runs_again(self):
        checks = [r(t(8)), r(t(10), target="b"), r(t(9))]  # the newest check of any site counts
        msgs, st = v.alerts(checks, {}, at(15))
        self.assertEqual(msgs, [])  # 5 minutes old: still fine
        msgs, st = v.alerts(checks, st, at(16))
        self.assertEqual(msgs, ["🔴 No new checks since 2026-12-11 14:10 UTC. Is the checker running?"])
        msgs, st = v.alerts(checks, st, at(40))
        self.assertEqual(msgs, [])  # no repeat while it is still stopped
        msgs, st = v.alerts([*checks, r(t(41))], st, at(41))
        self.assertEqual(msgs, ["🟢 New checks are coming in again"])
        msgs, st = v.alerts([*checks, r(t(41))], st, at(42))
        self.assertEqual(msgs, [])

    def test_alert_stale_limit_can_be_changed(self):
        self.assertEqual(v.alerts([r(t(0))], {}, at(20), stale_minutes=30)[0], [])
        self.assertEqual(len(v.alerts([r(t(0))], {}, at(20), stale_minutes=10)[0]), 1)

    def test_alert_without_any_check(self):
        msgs, st = v.alerts([], {}, at(0))
        self.assertEqual(msgs, ["🔴 No checks found. Is the checker running?"])
        self.assertEqual(v.alerts([], st, at(1))[0], [])

    def test_alert_command(self):
        now = dt.datetime.now(dt.timezone.utc)
        yesterday = f"{now.date() - dt.timedelta(days=1)}.jsonl"

        def run(age, *args):
            """The output of `alert` when the only check is `age` minutes old and in yesterday's file."""
            time = (now - dt.timedelta(minutes=age)).strftime("%Y-%m-%dT%H:%M:%SZ")
            with open(f"{d}/{yesterday}", "w") as f:
                f.write(json.dumps(r(time)) + "\n")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                v.main(["alert", "--data", d, "--state", f"{d}/state.json", *args])
            return out.getvalue()

        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run(1), "")  # right after midnight the newest check is in yesterday's file
            self.assertEqual(run(20, "--stale-minutes", "30"), "")
            self.assertIn("No new checks since", run(20))
            self.assertEqual(run(21), "")  # the state file remembers the alert
            self.assertEqual(run(1), "🟢 New checks are coming in again\n")


if __name__ == "__main__":
    unittest.main()
