# VpsStatus

[![test](https://github.com/EasyK0/VpsStatus/actions/workflows/test.yml/badge.svg)](https://github.com/EasyK0/VpsStatus/actions/workflows/test.yml)

When a website stops answering, its owner should hear about it before the visitors do. VpsStatus is a small monitor for
the websites on a server: it checks each of them once a minute if nothing else is set, shows the last 90 days on a
status page and sends a Discord message when a site goes down, when it is back and when its SSL certificate is about to
run out.

Live demo: https://easyk0.github.io/VpsStatus/ (the sites and numbers are made up, no server is checked). GitHub Actions
rebuilds it every day with sample data from [`demo/make_data.py`](demo/make_data.py).

<img src="docs/status-page.png" alt="Status page with made-up demo data" width="640">

## Parts

Each part is written in a different language on purpose. They share only the data files and a small JSON API.

| Part | Language | What it does |
|------|----------|--------------|
| [`checker/`](checker/main.go) | Go | Checks every site on a schedule, stores the results, serves a JSON API and the status page |
| [`web/`](web/src/app.ts) | TypeScript | Status page with 90-day uptime bars and a 24-hour response-time chart |
| [`reports/`](reports/vpsreport.py) | Python | Uptime reports and Discord alerts, from the checker's files |
| [`web/badge.js`](web/badge.js) | JavaScript | Small "up 99.9%" badge for any web page |

Only standard libraries are used. The one build tool is the TypeScript compiler.

## Install and run

You need Go 1.22 or newer for the checker, Node.js with the TypeScript compiler to build the page, and Python 3 for the
reports.

```sh
cp config.example.json config.json   # edit the targets
npm install -g typescript            # only if you do not have tsc
(cd web && tsc -p .)
(cd checker && go build -o ../vpsstatus .)
./vpsstatus
```

Then open http://127.0.0.1:8795/ for the status page. The JSON is at `/api/status`, `/api/history?target=&days=` and
`/api/summary`.

In `config.json`, every target has a `name` and a `url`. `interval_s` is the time between two checks in seconds
(default 60, at least 10) and `expect` the HTTP status that counts as up (default 200). Redirects are not followed, so a
redirect to a login page counts as down unless you expect it. `data_dir` and `web_dir` are relative to the folder you
start the program in.

Each check is one line in `data/YYYY-MM-DD.jsonl`:

```json
{"time":"2026-12-11T14:20:00Z","target":"Example","up":true,"status":200,"ms":142,"ssl_days":61}
```

## Reports and alerts

```sh
cd reports
python3 vpsreport.py report --data ../data --days 7
python3 vpsreport.py alert --data ../data --webhook https://discord.com/api/webhooks/...
```

Run `alert` every minute (cron or a systemd timer) and `report` once a week.

`alert` sends one message when a site is down for 2 checks in a row and one when it is back. It also warns when an SSL
certificate has less than 14 days left, and when there has been no new check for 5 minutes, because then the checker
itself may have stopped. One more message follows when new checks come in again. If every site has an `interval_s`
near or above 5 minutes, raise that limit, for example with `--stale-minutes 30`.

The script reads the checker's files, so both normally run on the same server. Nobody gets a message when that whole
server is off.

## Badge

```html
<script src="https://status.example.com/badge.js" data-site="Panel"></script>
```

![Two badges on a web page, with made-up data](docs/badge.png)

## Tests

```sh
(cd checker && go vet . && go test .)
(cd web && tsc -p . && node --test test/app.test.mjs test/badge.test.cjs)
(cd reports && python3 -m unittest)
```

GitHub Actions runs them on every push with Go 1.22, Node.js 22, TypeScript 7.1.2 and Python 3.12.

## Licence

[MIT](LICENSE)
