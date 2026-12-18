"""Optional LLM enrichment layer (an extra; OFF by default).

The default pipeline is fully deterministic and needs no network or key. When
USE_LLM=1 and a provider key is set, `enrich_solution` may be used to rewrite the
public solution summary into friendlier prose. It must NEVER change a decision
(solvable / clarity / module / routing / visibility) and NEVER see or emit the
developer fix — access control stays in code (R5), not in a prompt.

This module deliberately keeps the provider call behind a single function so the
system degrades gracefully to the deterministic text if anything fails.
"""
from __future__ import annotations

import os
from typing import Tuple

from . import config


def available() -> bool:
    return config.USE_LLM and bool(os.getenv("LLM_API_KEY"))


def enrich_solution(summary: str, module: str) -> Tuple[str, int, int]:
    """Return (text, input_tokens, output_tokens).

    Falls back to the deterministic summary if no LLM is configured or the call
    fails. Token counts feed telemetry/cost. Kept intentionally minimal; wire a
    provider SDK here if you enable this extra.
    """
    if not available():
        return summary, 0, 0
    try:  # pragma: no cover - only runs when a key is configured
        # Example wiring point. Left unimplemented on purpose so the submitted
        # system has no hidden external dependency. A provider call would go here
        # and return (text, usage.input_tokens, usage.output_tokens).
        raise NotImplementedError
    except Exception:
        return summary, 0, 0
