"""Module classification (R6).

Signals, strongest first:
  1. Error-code prefix in the ticket (FIN-/INV-/SAL-/PRC-/HR-) -> module.
     This is the most reliable signal; the portal `module` field is not.
  2. A weighted vote over the modules of the top retrieved sources.
  3. Module-note keyword overlap (already captured by retrieval hits).
Falls back to "other" when no module signal is present.
"""
from __future__ import annotations

from collections import defaultdict
from typing import List

from . import config, textutil
from .retrieval import Hit


def classify_module(text: str, hits: List[Hit]) -> tuple[str, float]:
    """Return (module, confidence 0..1)."""
    codes = textutil.error_codes(text)
    for c in codes:
        prefix = c.split("-", 1)[0]
        if prefix in config.ERRCODE_PREFIX_MODULE:
            return config.ERRCODE_PREFIX_MODULE[prefix], 0.95

    # Weighted vote over retrieved sources' modules (includes "other" from
    # non-support past tickets; skips sources with no module).
    votes: dict[str, float] = defaultdict(float)
    for h in hits:
        m = h.source.module
        if m:
            votes[m] += h.score
    if votes:
        best = max(votes, key=votes.get)
        total = sum(votes.values())
        conf = round(0.4 + 0.5 * votes[best] / total, 4) if total else 0.4
        return best, conf

    return config.OTHER, 0.3
