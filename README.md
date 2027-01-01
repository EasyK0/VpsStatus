# VpsStatus

A small uptime monitor for the websites on my VPS.
Each part is written in a different language on purpose:

| Part | Language | What it does | Status |
|------|----------|--------------|--------|
| `checker/` | Go | Checks every site on a schedule, stores results, serves a JSON API | done (0.1.0) |
| `web/` | TypeScript | Status page with uptime bars and response-time chart | done (0.2.0) |
| `reports/` | Python | Daily/weekly uptime reports and Discord alerts | done (0.3.0) |
| `web/badge.js` | JavaScript | Small "up 99.9%" badge for any web page | done (0.4.0) |

Only standard libraries are used. The one build tool is the TypeScript compiler.

**Live demo:** https://easyk0.github.io/VpsStatus/ (made-up sample data, no server behind it)

![Status page](docs/status-page.png)

*(Screenshot with demo data.)*

## How it works

1. The **Go checker** sends a GET request to every site in `config.json` once a minute. It saves the status code, response time and SSL days left as one JSON line per check.
2. The same Go program serves a JSON API and the status page.
3. The **TypeScript page** reads the API and draws 90-day uptime bars and a 24-hour response-time chart.
4. The **Python script** reads the same files. It sends Discord alerts and writes weekly reports.
5. The **JavaScript badge** lets any other page show a live status.

## Run the checker

```sh
cp config.example.json config.json   # edit the targets
cd checker && go build -o ../vpsstatus . && cd ..
./vpsstatus
```

Then open http://127.0.0.1:8795/api/status. `data_dir` and `web_dir` in `config.json` are relative to the folder you start the program in.

Each check is one line in `data/YYYY-MM-DD.jsonl`:

```json
{"time":"2026-12-11T14:20:00Z","target":"Example","up":true,"status":200,"ms":142,"ssl_days":61}
```

A site is "up" when it answers with the expected status (default `200`).
Redirects are not followed, so a redirect to a login page counts as down unless you expect it.

Endpoints: `/api/status`, `/api/history?target=&days=`, `/api/summary`.

## Build the status page

The page is TypeScript compiled with `tsc` (no other packages). If you do not have it, install it with `npm install -g typescript`.

```sh
(cd web && tsc -p .)
```

Set `"web_dir"` in `config.json` to the `web` folder and open http://127.0.0.1:8795/.

## Reports and alerts

```sh
cd reports
python3 vpsreport.py report --data ../data --days 7
python3 vpsreport.py alert --data ../data --webhook https://discord.com/api/webhooks/...
```

Run `alert` every minute (cron or a systemd timer) and `report` once a week.

`alert` sends one message when

- a site is down for 2 checks in a row, and one when it is back,
- its SSL certificate has less than 14 days left,
- there has been no new check for 5 minutes, so the checker itself may have stopped, and one when new checks come in again.

If every site in `config.json` has an `interval_s` near or above 5 minutes, raise that limit, for example with `--stale-minutes 30`.
The script runs on the same server as the checker, so nobody gets a message when the whole server is off.

## Live demo

The demo page is built by `.github/workflows/pages.yml`: it compiles the TypeScript page and writes sample API files with `demo/make_data.py`, then publishes them on GitHub Pages. It is rebuilt every day so the dates stay current.

## Badge

```html
<script src="https://status.example.com/badge.js" data-site="Panel"></script>
```

![Badge](docs/badge.png)

## Tests

They run on every push in GitHub Actions (`.github/workflows/test.yml`).

```sh
(cd checker && go vet . && go test .)
(cd web && tsc -p . && node --test test/app.test.mjs test/badge.test.cjs)
(cd reports && python3 -m unittest)
```

## Licence

[MIT](LICENSE)
