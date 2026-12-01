"""Test-runner adapters, selected by RepoProfile.adapter."""

from triadforge.adapters.base import Adapter
from triadforge.adapters.pytest_adapter import PytestAdapter

_ADAPTERS: dict[str, type] = {"pytest": PytestAdapter}


def get_adapter(name: str) -> Adapter:
    try:
        return _ADAPTERS[name]()
    except KeyError:
        raise ValueError(f"unknown test adapter {name!r}; known: {sorted(_ADAPTERS)}") from None


__all__ = ["Adapter", "PytestAdapter", "get_adapter"]
