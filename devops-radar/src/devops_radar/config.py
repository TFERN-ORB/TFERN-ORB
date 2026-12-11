"""Load the YAML config files in config/."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = Path(os.environ.get("DEVOPS_RADAR_CONFIG_DIR", PROJECT_ROOT / "config"))
DEFAULT_DB = Path(os.environ.get("DEVOPS_RADAR_DB", PROJECT_ROOT / "data" / "radar.db"))
DEFAULT_OUT = Path(os.environ.get("DEVOPS_RADAR_OUT", PROJECT_ROOT / "out"))


def _load(name: str, config_dir: Path) -> Any:
    with open(config_dir / name, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


@dataclass
class Config:
    criteria: dict[str, Any]
    brands: list[dict[str, Any]]
    blocklist: dict[str, list[str]]
    sources: dict[str, Any]
    excluded: dict[str, list[str]] = field(default_factory=dict)
    config_dir: Path = field(default=CONFIG_DIR)

    @classmethod
    def load(cls, config_dir: Path | None = None) -> "Config":
        d = Path(config_dir or CONFIG_DIR)
        return cls(
            criteria=_load("criteria.yaml", d),
            brands=_load("target_brands.yaml", d) or [],
            blocklist=_load("agency_blocklist.yaml", d),
            sources=_load("sources.yaml", d),
            excluded=(_load("excluded_employers.yaml", d) or {}) if (d / "excluded_employers.yaml").exists() else {},
            config_dir=d,
        )

    def brand(self, employer: str) -> dict[str, Any]:
        """The target_brands.yaml entry for this employer name ({} if none)."""
        from devops_radar.models import normalise_employer

        if not hasattr(self, "_brand_index"):
            self._brand_index = {normalise_employer(b["name"]): b for b in self.brands}
        return self._brand_index.get(normalise_employer(employer), {})

    def source_enabled(self, name: str) -> bool:
        return bool((self.sources.get(name) or {}).get("enabled"))

    def missing_env(self, name: str) -> list[str]:
        needs = (self.sources.get(name) or {}).get("needs") or []
        return [k for k in needs if not os.environ.get(k)]
