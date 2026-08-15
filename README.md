# Guard Suite

Guard Suite is a local-first `uv` workspace for detecting configuration drift and operational gaps.

## Packages

- `guard-core`: OS-, product-, and API-independent snapshot and policy foundations.
- `monitor-guard`: Linux cron/systemd and Healthchecks monitoring-gap detection.
- `analytics-backend`: isolated NFR-009 analytics backend.

## Development

```bash
uv sync --all-packages --all-groups --locked
uv run pytest -q
```

Use `scripts/dev-host.sh` on the host. Use `scripts/dev-wsl.sh` from the WSL ext4 filesystem; it intentionally rejects `/mnt/*` paths.

## Product site

The bilingual MonitorGuard product site lives in `site/`. Use `/ja/` for Japanese and `/en/` for English.
