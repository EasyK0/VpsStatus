// VpsStatus badge: shows "Panel: up · 99.95%" on any web page.
//
// <script src="https://status.example.com/badge.js" data-site="Panel"></script>
//
// The badge reads /api/status and /api/summary from the same server the script
// was loaded from, and refreshes every minute.

function badgeText(site, latest, days) {
  const now = latest.find((r) => r.target === site);
  if (!now) return { text: `${site}: unknown`, color: "#6e7781" };
  const checks = days.reduce((n, d) => n + d.checks, 0);
  const up = days.reduce((n, d) => n + d.up, 0);
  const pct = checks ? ` · ${(100 * up / checks).toFixed(2).replace(/\.00$/, "")}%` : "";
  return now.up
    ? { text: `${site}: up${pct}`, color: "#2da44e" }
    : { text: `${site}: down${pct}`, color: "#cf222e" };
}

if (typeof document !== "undefined") {
  const script = document.currentScript;
  const site = script.dataset.site;
  const base = new URL(".", script.src);
  const badge = document.createElement("a");
  badge.href = base.href;
  badge.style.cssText =
    "display:inline-block;padding:2px 8px;border-radius:10px;color:#fff;" +
    "font:12px/18px system-ui,sans-serif;text-decoration:none;background:#6e7781";
  badge.textContent = `${site}: ...`;
  script.after(badge);

  const update = async () => {
    try {
      const [latest, summary] = await Promise.all(
        ["api/status", "api/summary"].map((p) => fetch(new URL(p, base)).then((r) => r.json())),
      );
      const b = badgeText(site, latest, (summary[site] || []).slice(-30));
      badge.textContent = b.text;
      badge.style.background = b.color;
    } catch {
      badge.textContent = `${site}: no data`;
    }
  };
  update();
  setInterval(update, 60000);
}

if (typeof module !== "undefined") module.exports = { badgeText };
