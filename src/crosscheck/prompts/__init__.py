"""Prompt templates shipped with the package (one Markdown file per role)."""

from importlib.resources import files


def load_prompt(name: str) -> str:
    return (files("crosscheck") / "prompts" / f"{name}.md").read_text(encoding="utf-8")
