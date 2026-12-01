"""Host-side access to the in-container grader (single source of truth: templates/tests/compute_reward.py)."""

from __future__ import annotations

import importlib.util
from importlib.resources import files
from pathlib import Path

_PATH = Path(str(files("crosscheck") / "templates" / "tests" / "compute_reward.py"))
_spec = importlib.util.spec_from_file_location("crosscheck_compute_reward", _PATH)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)

load_outcomes = _module.load_outcomes
compute_reward = _module.compute_reward

__all__ = ["compute_reward", "load_outcomes"]
