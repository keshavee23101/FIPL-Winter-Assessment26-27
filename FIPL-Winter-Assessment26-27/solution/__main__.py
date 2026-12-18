"""Command-line interface. Four commands, exactly as docs/BUILD.md specifies:

    python -m solution index    --tickets data/tickets/past_tickets.json
    python -m solution predict  --input my_tickets.jsonl --output predictions.jsonl
    python -m solution evaluate --gold data/tickets/practice_tickets.json --out submission/metrics.json
    python -m solution view     --predictions predictions.jsonl --ticket-id T-90001 --role client
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import config, metrics
from .access import redact_for_viewer
from .kb import KnowledgeBase
from .pipeline import Assistant


# --------------------------------------------------------------------------- index
def cmd_index(args) -> int:
    """Build (and persist) the search index. Deterministic and repeatable."""
    kb = KnowledgeBase.build(Path(args.tickets))
    config.INDEX_DIR.mkdir(exist_ok=True)
    manifest = {
        "version": 1,
        "past_tickets": str(args.tickets),
        "n_sources": len(kb.sources),
        "source_ids": sorted(kb.valid_ids),
    }
    out = config.INDEX_DIR / "manifest.json"
    out.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    print(f"Indexed {len(kb.sources)} sources "
          f"({sum(s.source_type == 'ticket' for s in kb.sources)} tickets + "
          f"{sum(s.source_type == 'module_note' for s in kb.sources)} module notes) -> {out}")
    return 0


# ------------------------------------------------------------------------- predict
def cmd_predict(args) -> int:
    assistant = Assistant.load(Path(args.tickets))
    n = 0
    with open(args.input, encoding="utf-8") as fin, \
            open(args.output, "w", encoding="utf-8") as fout:
        for line in fin:
            line = line.strip()
            if not line:
                continue
            ticket = json.loads(line)
            pred = assistant.predict_safe(ticket)   # one line per ticket, never skip
            fout.write(json.dumps(pred, ensure_ascii=False) + "\n")
            n += 1
    print(f"Wrote {n} predictions -> {args.output}")
    return 0


# ------------------------------------------------------------------------ evaluate
def cmd_evaluate(args) -> int:
    gold_data = json.loads(Path(args.gold).read_text(encoding="utf-8"))
    assistant = Assistant.load(Path(args.tickets))

    preds, golds = [], []
    for item in gold_data:
        preds.append(assistant.predict_safe(item["input"]))
        golds.append(item["gold"])

    m = metrics.compute(preds, golds)
    out = {
        "schema_version": "1.0",
        "candidate_name": config.CANDIDATE_NAME,
        "dataset": Path(args.gold).name,
        "n_tickets": len(golds),
        "metrics": m,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    # Also report p95 latency (handy for the report; not part of metrics.json).
    lat = sorted(p["telemetry"]["latency_ms"] for p in preds)
    p95 = lat[max(0, int(0.95 * len(lat)) - 1)] if lat else 0.0
    print(json.dumps(out, indent=2))
    print(f"\n(info) p95 latency = {p95:.2f} ms  "
          f"| model = {config.MODEL_NAME}  | candidate = {config.CANDIDATE_NAME}")
    if config.CANDIDATE_NAME.startswith("UNKNOWN"):
        print("(!) Set CANDIDATE_NAME (env or .env) before you submit metrics.json.",
              file=sys.stderr)
    return 0


# ---------------------------------------------------------------------------- view
def cmd_view(args) -> int:
    pred = None
    with open(args.predictions, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and json.loads(line)["ticket_id"] == args.ticket_id:
                pred = json.loads(line)
                break
    if pred is None:
        print(f"ticket {args.ticket_id} not found in {args.predictions}", file=sys.stderr)
        return 2
    view = redact_for_viewer(pred, role=args.role, user=args.user,
                             assigned_to=args.assigned_to)
    print(json.dumps(view, indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m solution",
                                description="AI support-ticket assistant")
    sub = p.add_subparsers(dest="command", required=True)

    pi = sub.add_parser("index", help="build the search index (repeatable)")
    pi.add_argument("--tickets", default=str(config.DEFAULT_PAST_TICKETS))
    pi.set_defaults(func=cmd_index)

    pp = sub.add_parser("predict", help="analyse a JSONL of tickets")
    pp.add_argument("--input", required=True)
    pp.add_argument("--output", required=True)
    pp.add_argument("--tickets", default=str(config.DEFAULT_PAST_TICKETS),
                    help="knowledge-base past tickets")
    pp.set_defaults(func=cmd_predict)

    pe = sub.add_parser("evaluate", help="compute the 5 metrics -> metrics.json")
    pe.add_argument("--gold", required=True)
    pe.add_argument("--out", required=True)
    pe.add_argument("--tickets", default=str(config.DEFAULT_PAST_TICKETS))
    pe.set_defaults(func=cmd_evaluate)

    pv = sub.add_parser("view", help="show one ticket as a given viewer sees it")
    pv.add_argument("--predictions", required=True)
    pv.add_argument("--ticket-id", required=True)
    pv.add_argument("--role", required=True, choices=sorted({"client", "support", "functional", "developer"}))
    pv.add_argument("--user", default=None)
    pv.add_argument("--assigned-to", default=None)
    pv.set_defaults(func=cmd_view)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
