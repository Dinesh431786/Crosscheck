"""Load and validate repository profiles (the factory's reusability boundary)."""

from __future__ import annotations

import re
from dataclasses import fields
from pathlib import Path

import yaml

from crosscheck.models import RepoProfile

_HASH = re.compile(r"^[0-9a-f]{40}$")


class ProfileError(ValueError):
    """A repository profile is missing fields or has invalid values."""


def load_profile(path: Path) -> RepoProfile:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    optional = {"adapter", "test_deps", "system_packages", "test_config"}
    required = [f.name for f in fields(RepoProfile) if f.name not in optional]
    missing = [k for k in required if k not in data]
    if missing:
        raise ProfileError(f"profile {path} is missing: {', '.join(missing)}")
    if not _HASH.match(str(data["commit"])):
        raise ProfileError(f"commit must be a full 40-character hex hash, got {data['commit']!r}")
    data["env"] = {str(k): str(v) for k, v in (data.get("env") or {}).items()}
    known = {f.name for f in fields(RepoProfile)}
    return RepoProfile(**{k: v for k, v in data.items() if k in known})
