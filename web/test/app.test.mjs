import { test } from "node:test";
import assert from "node:assert/strict";
import { uptime, pct, lastDates, chartPath } from "../dist/app.js";

test("uptime over days", () => {
  assert.equal(uptime([]), null);
  assert.equal(uptime([{ date: "a", checks: 3, up: 3, avg_ms: 1 }, { date: "b", checks: 1, up: 0, avg_ms: 1 }]), 75);
});

test("pct format", () => {
  assert.equal(pct(null), "no data");
  assert.equal(pct(100), "100%");
  assert.equal(pct(99.123), "99.12%");
  assert.equal(pct(99.999), "100%");
});

test("last dates end today, oldest first", () => {
  const d = lastDates(new Date("2026-12-11T10:00:00Z"), 3);
  assert.deepEqual(d, ["2026-12-09", "2026-12-10", "2026-12-11"]);
});

test("chart path", () => {
  assert.equal(chartPath([5], 100, 10), "");
  assert.equal(chartPath([0, 10], 100, 10), "M0.0,9.0 L100.0,1.0");
});
