"""Budgeted, recording LLM client: every call is cached by request hash (record/replay) and
its cost appended to a ledger; a provider's calls stop once its budget is spent."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from crosscheck.llm.pricing import INPUT_INCLUDES_CACHE, cost_usd
from crosscheck.llm.providers import Provider, ProviderResult

DEFAULT_BUDGET_USD = 300.0


class BudgetExceeded(RuntimeError):
    pass


class LLMOutputError(RuntimeError):
    pass


class ReplayMiss(LookupError):
    pass


@dataclass
class LLMResponse:
    text: str
    data: dict | list | None
    input_tokens: int
    output_tokens: int
    cost_usd: float
    from_cache: bool


class LLMClient:
    def __init__(
        self,
        cache_dir: Path,
        ledger_path: Path,
        budgets_usd: dict[str, float],
        replay: bool = False,
        providers: dict[str, Provider] | None = None,
    ):
        self.cache_dir = Path(cache_dir)
        self.ledger_path = Path(ledger_path)
        self.budgets_usd = budgets_usd
        self.replay = replay
        self.providers = providers or {}
        self._ledger_lock = threading.Lock()  # pipeline workers record spend concurrently

    # ---- ledger -------------------------------------------------------------------------
    def spent(self, provider: str) -> float:
        with self._ledger_lock:
            if not self.ledger_path.exists():
                return 0.0
            text = self.ledger_path.read_text(encoding="utf-8")
        total = 0.0
        for line in text.splitlines():
            if line.strip():
                entry = json.loads(line)
                if entry.get("provider") == provider:
                    total += float(entry.get("cost_usd", 0.0))
        return total

    def _record(self, entry: dict) -> None:
        line = json.dumps(entry) + "\n"
        with self._ledger_lock:
            self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
            with self.ledger_path.open("a", encoding="utf-8") as fh:
                fh.write(line)

    def record_external(self, *, role: str, provider: str, model: str, input_tokens: int, output_tokens: int,
                        cache_tokens: int = 0) -> float:
        """Add spend from calls made outside this client (e.g. Harbor agents) to the ledger.
        `input_tokens` includes cached tokens, as LiteLLM reports them."""
        result = ProviderResult("", _provider_input(provider, input_tokens, cache_tokens, external=True),
                                output_tokens, cache_read_tokens=cache_tokens)
        cost = cost_usd(provider, model, result)
        self._record({"ts": time.time(), "provider": provider, "model": model, "role": role, "cost_usd": cost,
                      "input_tokens": input_tokens, "output_tokens": output_tokens, "cache_read_tokens": cache_tokens,
                      "external": True})
        return cost

    def check_budget(self, provider: str) -> None:
        budget = self.budgets_usd.get(provider, DEFAULT_BUDGET_USD)
        if self.spent(provider) >= budget:
            raise BudgetExceeded(f"{provider} spend reached the ${budget:.2f} cap")

    # ---- calls --------------------------------------------------------------------------
    def complete(
        self,
        *,
        role: str,
        provider: str,
        model: str,
        system: str,
        user: str,
        schema: dict | None = None,
        effort: str = "high",
        max_tokens: int = 16000,
    ) -> LLMResponse:
        request = {
            "provider": provider, "model": model, "system": system, "user": user,
            "schema": schema, "effort": effort, "max_tokens": max_tokens,
        }
        key = hashlib.sha256(json.dumps(request, sort_keys=True).encode("utf-8")).hexdigest()
        cache_file = self.cache_dir / f"{key}.json"
        if cache_file.exists():
            saved = json.loads(cache_file.read_text(encoding="utf-8"))
            return LLMResponse(saved["text"], saved.get("data"), saved["input_tokens"], saved["output_tokens"],
                               saved["cost_usd"], from_cache=True)
        if self.replay:
            raise ReplayMiss(f"no recorded response for role={role} key={key[:12]}")

        budget = self.budgets_usd.get(provider, DEFAULT_BUDGET_USD)
        if self.spent(provider) >= budget:
            raise BudgetExceeded(f"{provider} spend reached the ${budget:.2f} cap")

        backend = self.providers[provider]
        last_error = ""
        for attempt in range(2):
            result: ProviderResult = backend.call(
                model=model, system=system, user=user, schema=schema, effort=effort, max_tokens=max_tokens
            )
            cost = cost_usd(provider, model, result)
            self._record({
                "ts": time.time(), "provider": provider, "model": model, "role": role, "cost_usd": cost,
                "input_tokens": result.input_tokens, "output_tokens": result.output_tokens,
                "cache_read_tokens": result.cache_read_tokens, "cache_write_tokens": result.cache_write_tokens,
                "stop_reason": result.stop_reason,
            })
            if result.stop_reason == "refusal":
                raise LLMOutputError(f"{provider} refused the request (role={role})")
            data = None
            if schema is not None:
                try:
                    data = json.loads(result.text)
                except json.JSONDecodeError as exc:
                    last_error = f"invalid JSON from {provider} (attempt {attempt + 1}): {exc}"
                    continue
            response = LLMResponse(result.text, data, result.input_tokens, result.output_tokens, cost, from_cache=False)
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            # Keep cache entries small enough to commit (replay): fingerprint the prompts, don't store them.
            meta = {
                "provider": provider, "model": model, "role": role, "effort": effort,
                "system_sha256": hashlib.sha256(system.encode("utf-8")).hexdigest(), "system_chars": len(system),
                "user_sha256": hashlib.sha256(user.encode("utf-8")).hexdigest(), "user_chars": len(user),
            }
            cache_file.write_text(json.dumps({"request_meta": meta, **response.__dict__}, indent=1), encoding="utf-8")
            return response
        raise LLMOutputError(last_error)


# ---- pricing of recorded usage --------------------------------------------------------------
def _provider_input(provider: str, input_tokens: int, cache_tokens: int, external: bool) -> int:
    """Input tokens in the provider's own usage semantics (see pricing.INPUT_INCLUDES_CACHE). External
    (LiteLLM-reported) counts always include cached tokens; Anthropic's own counts exclude them."""
    if external and not INPUT_INCLUDES_CACHE[provider]:
        return max(input_tokens - cache_tokens, 0)
    return input_tokens


def _repriceable(entry: dict) -> bool:
    """True when the entry records every usage count its provider bills. Direct Anthropic calls also bill
    cache writes, which early ledger entries did not record; those keep the cost computed at call time."""
    if not entry.get("model") or "input_tokens" not in entry:
        return False
    return not (entry["provider"] == "anthropic" and not entry.get("external") and "cache_write_tokens" not in entry)


def reprice_ledger(path: Path) -> tuple[float, float]:
    """Recompute every entry's cost with the current price table (e.g. once a provider's published rates
    replace an estimate). The first recorded figure is kept as `cost_usd_recorded`. Returns (before, after)."""
    path = Path(path)
    before = after = 0.0
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        before += float(entry.get("cost_usd", 0.0))
        if _repriceable(entry):
            cache = int(entry.get("cache_read_tokens") or 0)
            usage = ProviderResult(
                "", _provider_input(entry["provider"], int(entry["input_tokens"]), cache, bool(entry.get("external"))),
                int(entry.get("output_tokens") or 0), cache_read_tokens=cache,
                cache_write_tokens=int(entry.get("cache_write_tokens") or 0))
            entry.setdefault("cost_usd_recorded", entry.get("cost_usd"))
            entry["cost_usd"] = cost_usd(entry["provider"], entry["model"], usage)
        after += float(entry.get("cost_usd", 0.0))
        rows.append(entry)
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    tmp.replace(path)
    return before, after


# ---- construction from the environment ------------------------------------------------------
_DEFAULT_MODELS = {"anthropic": "claude-opus-5-5"}


def default_model(provider: str) -> str:
    if provider == "azure":
        return os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-6.2-sol")
    return _DEFAULT_MODELS[provider]


def make_client(cache_dir: Path, ledger_path: Path, replay: bool = False, env_file: Path | None = None) -> LLMClient:
    from dotenv import load_dotenv

    load_dotenv(env_file or Path(".env"), override=False)

    class _Lazy:
        def __init__(self, factory):
            self._factory, self._backend = factory, None

        def call(self, **kwargs):
            if self._backend is None:
                self._backend = self._factory()
            return self._backend.call(**kwargs)

    from crosscheck.llm.providers import AnthropicProvider, AzureProvider

    return LLMClient(
        cache_dir=cache_dir,
        ledger_path=ledger_path,
        budgets_usd={"anthropic": DEFAULT_BUDGET_USD, "azure": DEFAULT_BUDGET_USD},
        replay=replay,
        providers={"anthropic": _Lazy(AnthropicProvider), "azure": _Lazy(AzureProvider)},
    )
