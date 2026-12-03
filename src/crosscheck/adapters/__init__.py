"""Test-runner adapters, selected by RepoProfile.adapter."""

from crosscheck.adapters.base import Adapter
from crosscheck.adapters.pytest_adapter import PytestAdapter
from crosscheck.adapters.vitest_adapter import VitestAdapter

_ADAPTERS: dict[str, type] = {"pytest": PytestAdapter, "vitest": VitestAdapter}


def get_adapter(name: str) -> Adapter:
    try:
        return _ADAPTERS[name]()
    except KeyError:
        raise ValueError(f"unknown test adapter {name!r}; known: {sorted(_ADAPTERS)}") from None


__all__ = ["Adapter", "PytestAdapter", "VitestAdapter", "get_adapter"]
