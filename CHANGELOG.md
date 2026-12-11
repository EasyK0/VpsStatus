# Changelog

## [0.1.0] - 2026-12-11
### Added
- Go checker: checks each site from `config.json` on a schedule (status code, response time, days left on the SSL certificate).
- Results saved to daily JSON Lines files in `data/`.
- JSON API: `GET /api/status` (latest result per site) and `GET /api/history?target=&days=` (up to 90 days).
