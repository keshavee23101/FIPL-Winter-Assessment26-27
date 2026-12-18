"""The five evaluation metrics, computed exactly as validation/VALIDATION.md says.

Positives:
  * clarity_f1            -> an *unclear* ticket (gold.is_clear == false)
  * technical_routing_f1  -> a ticket that needs a developer
"""
from __future__ import annotations

from typing import Dict, List


def _f1(tp: int, fp: int, fn: int) -> float:
    # Special cases per VALIDATION.md.
    if tp == 0 and fp == 0 and fn == 0:
        return 1.0
    if tp == 0:
        return 0.0
    precision = tp / (tp + fp)
    recall = tp / (tp + fn)
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


def compute(predictions: List[dict], golds: List[dict]) -> Dict[str, float]:
    assert len(predictions) == len(golds)
    n = len(predictions)

    solv_correct = 0
    c_tp = c_fp = c_fn = 0          # clarity (positive = unclear)
    t_tp = t_fp = t_fn = 0          # technical routing (positive = needs dev)
    cite_denom = cite_hits = 0
    total_cost = 0.0

    for p, g in zip(predictions, golds):
        # solvability_accuracy
        if bool(p["solvable_by_ai"]["value"]) == bool(g["solvable_by_ai"]):
            solv_correct += 1

        # clarity F1 (positive = unclear)
        pred_pos = (p["clarity"]["is_clear"] is False)
        gold_pos = (g["is_clear"] is False)
        c_tp += pred_pos and gold_pos
        c_fp += pred_pos and not gold_pos
        c_fn += (not pred_pos) and gold_pos

        # technical routing F1 (positive = needs dev)
        pred_t = bool(p["requires_technical_team"])
        gold_t = bool(g["requires_technical_team"])
        t_tp += pred_t and gold_t
        t_fp += pred_t and not gold_t
        t_fn += (not pred_t) and gold_t

        # citation hit rate (only tickets with non-empty gold sources)
        gold_srcs = set(g.get("relevant_source_ids") or [])
        if gold_srcs:
            cite_denom += 1
            pred_ids = {c["id"] for c in p.get("citations", [])}
            if pred_ids & gold_srcs:
                cite_hits += 1

        total_cost += float(p["telemetry"]["cost_usd"])

    return {
        "solvability_accuracy": round(solv_correct / n, 4),
        "clarity_f1": round(_f1(c_tp, c_fp, c_fn), 4),
        "technical_routing_f1": round(_f1(t_tp, t_fp, t_fn), 4),
        "citation_hit_rate": round((cite_hits / cite_denom) if cite_denom else 0.0, 4),
        "avg_cost_usd_per_ticket": round(total_cost / n, 4),
    }
