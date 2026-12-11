// Status page: reads the Go checker's JSON API and draws one card per site.

interface Result {
  time: string;
  target: string;
  up: boolean;
  status?: number;
  ms: number;
  ssl_days?: number;
  error?: string;
}

interface Day {
  date: string;
  checks: number;
  up: number;
  avg_ms: number;
}

const DAYS = 90;

async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(path); // relative, so the page also works under a sub-path
  if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
  return (await res.json()) as T;
}

function el(tag: string, cls = "", text = ""): HTMLElement {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  e.textContent = text;
  return e;
}

export function uptime(days: Day[]): number | null {
  const checks = days.reduce((n, d) => n + d.checks, 0);
  if (checks === 0) return null;
  return (100 * days.reduce((n, d) => n + d.up, 0)) / checks;
}

export function pct(v: number | null): string {
  return v === null ? "no data" : `${v.toFixed(2).replace(/\.00$/, "")}%`;
}

// Last DAYS dates (UTC) ending today, oldest first.
export function lastDates(today: Date, n = DAYS): string[] {
  const out: string[] = [];
  for (let i = n - 1; i >= 0; i--) {
    const d = new Date(today.getTime() - i * 86400000);
    out.push(d.toISOString().slice(0, 10));
  }
  return out;
}

function dayClass(d: Day | undefined): string {
  if (!d || d.checks === 0) return "none";
  if (d.up === d.checks) return "up";
  return d.up === 0 ? "down" : "part";
}

// SVG path of response times; x = position in the list, y = ms scaled to height.
export function chartPath(points: number[], w: number, h: number): string {
  if (points.length < 2) return "";
  const max = Math.max(...points, 1);
  return points
    .map((ms, i) => {
      const x = (i / (points.length - 1)) * w;
      const y = h - (ms / max) * (h - 2) - 1;
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

function card(r: Result, days: Day[], today: Result[]): HTMLElement {
  const box = el("section", "site");
  const top = el("div", "top");
  const name = el("div", "name");
  name.append(el("span", `dot ${r.up ? "up" : "down"}`), r.target);
  const info = [r.up ? `${r.ms} ms` : r.status ? `Down (HTTP ${r.status})` : "Down (no answer)"];
  if (r.ssl_days !== undefined) info.push(`SSL ${r.ssl_days} days`);
  const meta = el("div", "meta", info.join(" · "));
  if (r.error) meta.title = r.error;
  top.append(name, meta);

  const byDate = new Map(days.map((d) => [d.date, d]));
  const bars = el("div", "bars");
  for (const date of lastDates(new Date())) {
    const d = byDate.get(date);
    const bar = el("span", dayClass(d));
    bar.title = d ? `${date}: ${pct(uptime([d]))}, avg ${d.avg_ms} ms` : `${date}: no data`;
    bars.append(bar);
  }

  const legend = el("div", "legend");
  legend.append(el("span", "", `${DAYS} days ago`), el("span", "", `${pct(uptime(days))} uptime`), el("span", "", "today"));

  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("class", "chart");
  svg.setAttribute("viewBox", "0 0 600 60");
  svg.setAttribute("preserveAspectRatio", "none");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", chartPath(today.filter((x) => x.up).map((x) => x.ms), 600, 60));
  svg.append(path);

  box.append(top, bars, legend, el("div", "meta", "Response time, last 24 h"), svg);
  return box;
}

async function load(): Promise<void> {
  const [latest, summary, history] = await Promise.all([
    getJSON<Result[]>("api/status"),
    getJSON<Record<string, Day[]>>("api/summary"),
    getJSON<Result[]>("api/history?days=2"),
  ]);
  const since = Date.now() - 86400000;
  const sites = document.getElementById("sites")!;
  sites.replaceChildren(
    ...latest
      .sort((a, b) => a.target.localeCompare(b.target))
      .map((r) =>
        card(r, summary[r.target] ?? [], history.filter((h) => h.target === r.target && Date.parse(h.time) > since)),
      ),
  );
  const down = latest.filter((r) => !r.up).length;
  document.getElementById("overall")!.textContent =
    down === 0 ? "All systems up" : `${down} of ${latest.length} down`;
  document.getElementById("updated")!.textContent = `Last update ${new Date().toLocaleTimeString()}.`;
}

function refresh(): void {
  load().catch((e: unknown) => {
    document.getElementById("overall")!.textContent = `Cannot load status (${String(e)})`;
  });
}

if (typeof document !== "undefined") {
  refresh();
  setInterval(refresh, 60000);
}
