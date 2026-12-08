# Rachel Job Radar

Finds London / remote-UK client services and account management roles (£52k+, no sales,
no agencies) every day at 18:00 UK, emails an instant alert for perfect matches, and sends a
digest every Friday at 12:00 UK. Full brief: [SPEC.md](SPEC.md). Status by phase: [CLAUDE.md](CLAUDE.md).

## Setup
```bash
cd rachel-job-radar
pip install -e '.[dev]'
pytest
```

## Commands
Global options (`--db`, `--out`, `--config`, `-v`) go **before** the command.

| Command | What it does |
|---|---|
| `radar run-daily [--dry-run] [--force]` | collect, score, store; alert on new perfect matches. Exits unless it's 18:00 London (`--force` skips the check). |
| `radar send-digest [--dry-run] [--force]` | Friday digest. Exits unless it's Friday 12:00 London. |
| `radar backfill [--dry-run]` | deep run with the wider window (`deep_backfill_days`). |
| `radar recheck` | liveness re-check (phase 9). |
| `radar status` | DB counts and recent runs. |
| `radar --db /tmp/demo.db seed-sample` | load 4 sample jobs into a throwaway DB for a demo. |

`--dry-run` writes emails to `out/*.html` and marks nothing as sent. Live sending stays off
until Tom says "go live".

## Dry-run demo
```bash
radar --db /tmp/demo.db seed-sample
radar --db /tmp/demo.db run-daily --dry-run --force
radar --db /tmp/demo.db send-digest --dry-run --force
open out/*.html
```

## Config
All rules live in `config/`: `criteria.yaml` (salary floors, keywords, sectors, caps),
`target_brands.yaml`, `agency_blocklist.yaml`, `sources.yaml`.
