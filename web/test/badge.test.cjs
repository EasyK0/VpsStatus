const { test } = require("node:test");
const assert = require("node:assert/strict");
const { badgeText } = require("../badge.js");

test("badge up with uptime", () => {
  const b = badgeText("a", [{ target: "a", up: true }], [{ checks: 4, up: 3 }]);
  assert.deepEqual(b, { text: "a: up · 75%", color: "#2da44e" });
});

test("badge down and unknown", () => {
  assert.equal(badgeText("a", [{ target: "a", up: false }], []).text, "a: down");
  assert.equal(badgeText("x", [], []).text, "x: unknown");
});
