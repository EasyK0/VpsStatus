# VpsStatus

A small uptime monitor for the websites on my VPS.
Each part is written in a different language on purpose:

| Part | Language | What it does | Status |
|------|----------|--------------|--------|
| `checker/` | Go | Checks every site on a schedule, stores results, serves a JSON API | done (0.1.0) |
| `web/` | TypeScript | Status page with uptime bars and response-time chart | done (0.2.0) |
| `reports/` | Python | Daily/weekly uptime reports and Discord alerts | done (0.3.0) |
| `badge/` | JavaScript | Small "up 99.9%" badge for any web page | planned |

Only standard libraries are used.

## Run the checker

```sh
cp config.example.json config.json   # edit the targets
cd checker && go run . -config ../config.json
curl http://127.0.0.1:8795/api/status
```

Each check is one line in `data/YYYY-MM-DD.jsonl`:

```json
{"time":"2026-12-11T14:20:00Z","target":"Example","up":true,"status":200,"ms":142,"ssl_days":61}
```

A site is "up" when it answers with the expected status (default `200`).
Redirects are not followed, so a redirect to a login page counts as down unless you expect it.

Endpoints: `/api/status`, `/api/history?target=&days=`, `/api/summary`.

## Build the status page

The page is TypeScript compiled with `tsc` (no other packages):

```sh
cd web && tsc -p .
```

Set `"web_dir"` in `config.json` to the `web` folder and open http://127.0.0.1:8795/.

## Reports and alerts

```sh
cd reports
python3 vpsreport.py report --data ../data --days 7
python3 vpsreport.py alert --data ../data --webhook https://discord.com/api/webhooks/...
```

Run `alert` every minute (cron or a systemd timer) and `report` once a week.

## Tests

```sh
cd checker && go vet . && go test .
cd web && tsc -p . && node --test test/app.test.mjs
cd reports && python3 -m unittest
```
