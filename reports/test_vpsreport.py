import datetime as dt
import json
import tempfile
import unittest

import vpsreport as v


def r(t, up=True, ms=100, ssl=60, target="a", status=None):
    status = status or (200 if up else 502)
    return {"time": t, "target": target, "up": up, "ms": ms, "ssl_days": ssl, "status": status}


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
        msgs, st = v.alerts([r("1"), r("2", False)], {})
        self.assertEqual(msgs, [])
        msgs, st = v.alerts([r("1"), r("2", False), r("3", False)], st)
        self.assertEqual(msgs, ["🔴 a is DOWN (HTTP 502)"])
        msgs, st = v.alerts([r("2", False), r("3", False), r("4", False)], st)
        self.assertEqual(msgs, [])  # no repeat while still down
        msgs, st = v.alerts([r("4", False), r("5", ms=80)], st)
        self.assertEqual(msgs, ["🟢 a is back UP (80 ms)"])

    def test_alert_ssl_once(self):
        msgs, st = v.alerts([r("1", ssl=10)], {})
        self.assertEqual(msgs, ["🟠 a: SSL certificate ends in 10 days"])
        msgs, st = v.alerts([r("2", ssl=9)], st)
        self.assertEqual(msgs, [])
        msgs, st = v.alerts([r("3", ssl=90)], st)
        self.assertFalse(st["a"]["ssl_warned"])

    def test_alert_error_text(self):
        down = {"time": "1", "target": "a", "up": False, "ms": 0, "error": "timeout"}
        msgs, _ = v.alerts([down, dict(down, time="2")], {})
        self.assertEqual(msgs, ["🔴 a is DOWN (timeout)"])


if __name__ == "__main__":
    unittest.main()
