# DevOps Job Radar

Finds London / UK-remote DevOps, Platform, SRE, Cloud and Infrastructure roles whose adverts
name **AKS** and **Terraform** on a mainly-Azure stack, from in-house employers only. Daily
collection, a Tuesday 08:00 digest, instant alerts for strong matches. Rules: `CLAUDE.md`;
design: `SPEC.md`.

```
pip install -e .[dev]
pytest
devops-radar status
devops-radar --db /tmp/demo.db seed-sample
devops-radar --db /tmp/demo.db run-daily --dry-run --force
devops-radar --db /tmp/demo.db send-digest --dry-run --force     # writes out/*.html
```
