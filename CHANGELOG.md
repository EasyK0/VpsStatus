# Changelog

## [Unreleased]
### Changed
- The page footer says "Checked automatically." instead of "Checked every minute.", because the time between checks is set for each site.

## [0.5.3] - 2027-01-01
### Added
- MIT licence.
- `alert --stale-minutes`: how old the newest check may be before the checker counts as stopped (default 5 minutes). Raise it when every site is checked only every 5 minutes or less often, otherwise every check brings a "stopped" and a "back" message.
- The live demo says under its title that its sites and numbers are made up. A real installation does not show this.

### Fixed
- When the checker itself stopped, no alert was ever sent, because the script looked only at the results that were there. It now sends one message when there are no new checks, and one when they are back.
- `alert` read only today's file, so a stopped checker left nothing to look at after midnight (UTC). It now reads yesterday's file too.

### Changed
- README: the problem first, the versions that are needed, all settings of a target, no more status column.
- New pictures of the status page and the badge, taken from the demo.

## [0.5.2] - 2026-12-22
### Fixed
- The daily average response time was rounded down after every check and drifted too low; it is now the sum divided by the number of checks.
- A half-written line in a data file (after a crash or a full disk) stopped every report and alert. Such lines are skipped.
- README: the start command ran the checker inside `checker/`, so it did not find the `web` folder and wrote data in the wrong place.

## [0.5.1] - 2026-12-15
### Fixed
- `/api/summary` read all 90 daily files on every request, and every badge asks for it each minute. The summary is now read at most once a minute and kept in memory.

## [0.5.0] - 2026-12-11
### Added
- Live demo of the status page on GitHub Pages with made-up sample data (`demo/make_data.py`, `.github/workflows/pages.yml`), rebuilt daily.

## [0.4.0] - 2026-12-11
### Added
- JavaScript badge (`web/badge.js`): one `<script>` tag shows "Site: up · 99.9%" on any page, with tests.
- GitHub Actions workflow that runs the Go, TypeScript/JavaScript and Python tests on every push.
- Screenshots in the README.

## [0.3.0] - 2026-12-11
### Added
- Python reports (`reports/vpsreport.py`, standard library only):
  - `report`: uptime %, average and p95 response time, SSL days left and incidents per site, as Markdown; can also post to Discord.
  - `alert`: Discord message when a site is down for 2 checks in a row, when it comes back, and once when the SSL certificate has less than 14 days left. State is kept in `alert-state.json`, so the same alert is not sent twice.
- Unit tests (`python3 -m unittest`).

## [0.2.0] - 2026-12-11
### Added
- TypeScript status page (`web/`): one card per site with current state, response time, SSL days left, 90-day uptime bars and a 24-hour response-time chart (plain SVG). Refreshes every minute.
- `GET /api/summary`: daily totals per site for the last 90 days, used by the uptime bars.
- Unit tests for the page helpers (`node --test`).

## [0.1.0] - 2026-12-11
### Added
- Go checker: checks each site from `config.json` on a schedule (status code, response time, days left on the SSL certificate).
- Results saved to daily JSON Lines files in `data/`.
- JSON API: `GET /api/status` (latest result per site) and `GET /api/history?target=&days=` (up to 90 days).
