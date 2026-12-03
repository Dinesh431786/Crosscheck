"""S2 — variation planner: classify seeds into feature cards, then pick a maximally diverse set."""

from __future__ import annotations

from crosscheck.models import CATEGORIES, FeatureCard, Seed
from crosscheck.prompts import load_prompt

CARD_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "summary": {"type": "string"},
        "category": {"type": "string", "enum": list(CATEGORIES)},
        "modules": {"type": "array", "items": {"type": "string"}},
        "interacts_with": {"type": "array", "items": {"type": "string"}},
        "size": {"type": "string", "enum": ["S", "M", "L"]},
    },
    "required": ["title", "summary", "category", "modules", "interacts_with", "size"],
    "additionalProperties": False,
}


def make_card(seed: Seed, surface, llm, *, repo: str, tag: str, model: str = "claude-opus-5-5",
              categories: tuple[str, ...] | list[str] = CATEGORIES) -> FeatureCard:
    """Classify a seed into a feature card; `categories` comes from the repository profile (click's by default)."""
    schema = {**CARD_SCHEMA, "properties": {**CARD_SCHEMA["properties"],
                                            "category": {"type": "string", "enum": list(categories)}}}
    response = llm.complete(
        role="card_classifier",
        provider="anthropic",
        model=model,
        system=load_prompt("card_classify").format(repo=repo, tag=tag, categories=", ".join(categories),
                                                    surface=surface.to_prompt()),
        user=f"Feature request: {seed.title}\n\n{seed.body}",
        schema=schema,
        effort="medium",
    )
    d = response.data
    return FeatureCard(
        card_id=f"card-{seed.seed_id}",
        seed_id=seed.seed_id,
        title=d["title"],
        summary=d["summary"],
        category=d["category"],
        modules=frozenset(d["modules"]),
        interacts_with=frozenset(d["interacts_with"]),
        size=d["size"],
    )


def _features(card: FeatureCard) -> set[str]:
    return {f"cat:{card.category}"} | {f"mod:{m}" for m in card.modules} | {f"int:{i}" for i in card.interacts_with}


def _distance(a: FeatureCard, b: FeatureCard) -> float:
    fa, fb = _features(a), _features(b)
    return 1.0 - len(fa & fb) / len(fa | fb) if fa | fb else 0.0


def select_diverse(cards: list[FeatureCard], n: int, already: list[FeatureCard] = ()) -> list[FeatureCard]:
    """Greedy max-min distance (Jaccard over category, modules, interactions); ties -> lower card_id.

    With `already`, the greedy selection continues from those cards and only the n new picks are returned
    (used to top up a run whose first candidates were dropped)."""
    taken = {c.card_id for c in already}
    pool = sorted((c for c in cards if c.card_id not in taken), key=lambda c: c.card_id)
    chosen, picked = list(already), []
    if not chosen and pool and n > 0:
        chosen.append(pool.pop(0))
        picked.append(chosen[0])
    while pool and len(picked) < n:
        best = max(pool, key=lambda c: (min(_distance(c, s) for s in chosen), [-ord(ch) for ch in c.card_id]))
        chosen.append(best)
        picked.append(best)
        pool.remove(best)
    return picked
