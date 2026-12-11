"""Non-configurable execution boundary for observation-only strategy sources."""
from __future__ import annotations

from collections.abc import Mapping


def is_research_source(value: object) -> bool:
    return isinstance(value, str) and value.strip().lower().startswith("stonkfly")


def shadow_execution_forbidden(signal: object) -> bool:
    def get(name: str):
        return signal.get(name) if isinstance(signal, Mapping) else getattr(signal, name, None)

    return (any(is_research_source(get(k)) for k in
                ("strategy_id", "learning_source", "source", "paper_source"))
            or any(bool(get(k)) for k in ("shadow_only", "learning_shadow_only"))
            or get("execution_allowed") is False)
