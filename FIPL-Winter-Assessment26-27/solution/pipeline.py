"""Per-ticket orchestration: run every requirement and assemble the prediction.

Order (see README, section 2):
  retrieve -> classify module -> solvable? -> clarity? -> needs dev? ->
  build grounded solution (public + private) -> confidence -> telemetry.

The returned dict validates against data/schema/prediction.schema.json.
"""
from __future__ import annotations

import time
from typing import List

from . import classify, config, decide, llm, solve, textutil
from .kb import KnowledgeBase
from .retrieval import Hit, Retriever


def _estimate_tokens(*texts: str) -> int:
    """Rough token estimate (~4 chars/token) for telemetry when no LLM runs."""
    chars = sum(len(t or "") for t in texts)
    return max(1, chars // 4)


def _confidence(solvable, clarity, grounded_relevance: float,
                requires_dev: bool, errcode_match: bool) -> float:
    """Overall confidence the proposed solution is correct (R7).

    Built from evidence, not an LLM self-report:
      * unclear or not-solvable tickets cap low;
      * strength comes from how well the ticket matched the KB.
    """
    if not solvable.value:
        return round(min(0.6, solvable.confidence), 4)
    if not clarity.is_clear:
        return round(min(0.4, 0.2 + 0.2 * grounded_relevance), 4)
    base = 0.35 + 0.55 * grounded_relevance
    if errcode_match:
        base = max(base, 0.8)
    return round(min(0.95, base), 4)


class Assistant:
    """Holds the KB + retriever so index-building happens once."""

    def __init__(self, kb: KnowledgeBase):
        self.kb = kb
        self.retriever = Retriever(kb)

    @classmethod
    def load(cls, past_tickets_path=config.DEFAULT_PAST_TICKETS) -> "Assistant":
        return cls(KnowledgeBase.build(past_tickets_path))

    def predict(self, ticket: dict) -> dict:
        t0 = time.perf_counter()
        subject = ticket.get("subject", "") or ""
        description = ticket.get("description", "") or ""
        attachments = ticket.get("attachments_text") or ""
        full = f"{subject}\n{description}\n{attachments}"

        # 1. Retrieve
        hits: List[Hit] = self.retriever.search(full)
        top_rel = hits[0].relevance if hits else 0.0
        errcode_match = any(h.matched_error_code for h in hits)

        # 2. Classify module (R6)
        module, _mconf = classify.classify_module(full, hits)

        # 3. Solvable (R1)
        solvable = decide.decide_solvable(subject, description)

        # 4. Clarity (R2)
        clarity = decide.decide_clarity(subject, description)

        # 5. Needs developer (R4)
        requires_dev, _devreason = decide.decide_requires_dev(subject, description, attachments, hits)

        # 6. Build solution (R3, R5). Not-solvable short-circuits to manual.
        citations = solve.build_citations(hits)
        if not solvable.value:
            built = solve.build_manual(solvable.reason)
            requires_dev = False
            citations = []  # a human handles it; no grounded fix is proposed
        elif requires_dev:
            built = solve.build_technical(hits, module)
        else:
            built = solve.build_direct(hits, module)

        # Optional LLM polish of the PUBLIC summary only (extra; off by default).
        in_tok = _estimate_tokens(full)
        out_tok = 0
        if built["solution"] is not None and llm.available():
            new_summary, lin, lout = llm.enrich_solution(built["solution"]["summary"], module)
            built["solution"]["summary"] = new_summary
            in_tok += lin
            out_tok += lout
        if out_tok == 0 and built["solution"] is not None:
            out_tok = _estimate_tokens(built["solution"]["summary"],
                                       " ".join(built["solution"]["steps"]))

        confidence = _confidence(solvable, clarity, top_rel, requires_dev, errcode_match)

        latency_ms = (time.perf_counter() - t0) * 1000.0
        cost = (in_tok / 1000.0) * config.PRICE_INPUT_PER_1K + \
               (out_tok / 1000.0) * config.PRICE_OUTPUT_PER_1K

        prediction = {
            "ticket_id": ticket["ticket_id"],
            "solvable_by_ai": {
                "value": solvable.value,
                "confidence": round(solvable.confidence, 4),
                "reason": solvable.reason,
            },
            "clarity": {
                "is_clear": clarity.is_clear,
                "missing_information": clarity.missing_information,
                "suggested_rewrite": clarity.suggested_rewrite,
            },
            "classification": {"module": module},
            "requires_technical_team": requires_dev,
            "visibility": built["visibility"],
            "solution": built["solution"],
            "technical_solution": built["technical_solution"],
            "citations": citations,
            "similar_ticket_ids": [h.source.id for h in hits
                                   if h.source.source_type == "ticket"
                                   and h.relevance >= config.SIMILAR_MIN_SCORE][:5],
            "confidence": confidence,
            "telemetry": {
                "latency_ms": round(latency_ms, 3),
                "input_tokens": int(in_tok),
                "output_tokens": int(out_tok),
                "cost_usd": round(cost, 6),
                "model": config.MODEL_NAME,
            },
            "debug": {
                "top_hits": [{"id": h.source.id, "relevance": h.relevance,
                              "role": h.source.resolved_by_role,
                              "errcode_match": h.matched_error_code} for h in hits],
            },
        }
        return prediction

    def predict_safe(self, ticket: dict) -> dict:
        """Never raise: on failure, emit a valid manual-routed line (BUILD.md)."""
        try:
            return self.predict(ticket)
        except Exception as e:  # pragma: no cover
            return {
                "ticket_id": ticket.get("ticket_id", "UNKNOWN"),
                "solvable_by_ai": {"value": False, "confidence": 0.0,
                                   "reason": f"Internal error: {type(e).__name__}"},
                "clarity": {"is_clear": False, "missing_information": ["processing failed"],
                            "suggested_rewrite": "Resubmit the ticket."},
                "classification": {"module": config.OTHER},
                "requires_technical_team": False,
                "visibility": "manual",
                "solution": None,
                "technical_solution": None,
                "citations": [],
                "similar_ticket_ids": [],
                "confidence": 0.0,
                "telemetry": {"latency_ms": 0.0, "input_tokens": 0, "output_tokens": 0,
                              "cost_usd": 0.0, "model": config.MODEL_NAME},
            }
