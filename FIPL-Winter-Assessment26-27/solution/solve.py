"""Build the answer for a ticket, grounded in retrieved knowledge-base sources.

Design rules:
  * Grounded (R3): solution text is extracted from real sources (past-ticket
    solutions / module-note lines). Nothing is invented. If no source is strong
    enough, the system says so instead of guessing (R7).
  * Private by construction (R5): the developer fix is only ever written into
    `technical_solution`. The public `solution` is additionally sanitised to
    strip any developer-only / hotfix text, as defence in depth.
"""
from __future__ import annotations

import re
from typing import List, Optional

from . import config
from .retrieval import Hit

# Markers that must never appear in public solution text.
_DEVONLY_RE = re.compile(r"(assigned developer only|developer only|HF-[0-9]|hotfix|"
                         r"\bpatch\b|deadlock|renderer|so-save-handler|\bworker\b)", re.I)
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")


def _sentences(text: Optional[str]) -> List[str]:
    if not text:
        return []
    return [s.strip() for s in _SENT_SPLIT.split(text.strip()) if s.strip()]


def _sanitise_public(text: str) -> str:
    """Drop any sentence containing developer-only / fix detail."""
    kept = [s for s in _sentences(text) if not _DEVONLY_RE.search(s)]
    return " ".join(kept).strip()


def build_citations(hits: List[Hit]) -> list[dict]:
    cites = []
    for h in hits:
        if h.relevance < config.CITE_MIN_SCORE:
            continue
        quote = None
        if h.source.error_codes:
            quote = h.source.error_codes[0]
        cites.append({
            "source_type": h.source.source_type,
            "id": h.source.id,
            "relevance": h.relevance,
            "quote": quote,
        })
        if len(cites) >= config.CITE_MAX:
            break
    return cites


def _best_source(hits: List[Hit], role: Optional[str] = None) -> Optional[Hit]:
    """Best hit overall, or best hit resolved by a given role."""
    if role is None:
        return hits[0] if hits else None
    for h in hits:
        if h.source.source_type == "ticket" and h.source.resolved_by_role == role:
            return h
    return None


def build_manual(reason: str) -> dict:
    """Not AI-solvable -> routed to a person. No solution content."""
    return {
        "visibility": "manual",
        "solution": None,
        "technical_solution": None,
    }


def build_technical(hits: List[Hit], module: str) -> dict:
    """Developer fix kept private; only a neutral public summary is shown."""
    # Prefer a developer source that shares the error code, else any developer hit.
    dev = None
    for h in hits:
        if h.matched_error_code and h.source.resolved_by_role == "developer":
            dev = h
            break
    dev = dev or _best_source(hits, "developer") or (hits[0] if hits else None)

    root_cause = "A likely code-level defect; needs developer investigation."
    fix_steps: List[str] = []
    components: List[str] = []
    if dev is not None:
        s = dev.source
        if s.root_cause:
            root_cause = s.root_cause
        fix_steps = list(s.resolution_steps) if s.resolution_steps else _sentences(s.solution)[:4]
        components = list(s.config_keys)
        # Capture hotfix / component tokens from the source solution text.
        for mobj in re.findall(r"HF-[0-9][0-9A-Za-z.\-]*|[a-z]+-[a-z]+-[a-z]+", s.solution or ""):
            if mobj not in components:
                components.append(mobj)
    if not fix_steps:
        fix_steps = ["Reproduce the issue, capture logs, and assign to the module owner."]

    technical = {
        "root_cause_hypothesis": root_cause,
        "fix_steps": fix_steps,
    }
    if components:
        technical["affected_components"] = components[:6]

    public = {
        "summary": ("This looks like a known technical issue and has been escalated to the "
                    "technical team. You will be updated once the fix is confirmed."),
        "steps": ["Avoid repeating the action that triggered the problem until the technical "
                  "team confirms the fix.",
                  "Keep the error code and a screenshot for the technical team."],
        "audience": "client",
    }
    return {
        "visibility": "technical_restricted",
        "solution": public,
        "technical_solution": technical,
    }


def build_direct(hits: List[Hit], module: str) -> dict:
    """Safe-to-show functional/support solution grounded in the KB."""
    best = _best_source(hits) if hits else None
    grounded = best is not None and best.relevance >= config.CITE_MIN_SCORE

    if grounded and best.source.source_type == "ticket":
        summary = _sanitise_public(best.source.solution or best.source.title) or \
            "A documented fix exists for a very similar past ticket."
        steps = [s for s in (best.source.resolution_steps or []) if not _DEVONLY_RE.search(s)]
        if not steps:
            steps = _sentences(summary)[:4]
    elif grounded and best.source.source_type == "module_note":
        summary = f"Guidance is available in the {module} module notes for this situation."
        steps = _module_steps(best.source.text)
    else:
        # Honest "no documented answer" path (R7): a genuine problem we cannot
        # ground. Do not invent a fix.
        summary = ("No documented answer matches this ticket closely. Collect dated evidence "
                   "(screens, references, filters) and route to functional support for "
                   "investigation. Do not apply an unverified change.")
        steps = ["Gather the exact records, dates and settings involved.",
                 "Hand to functional support with the evidence attached."]

    audience = "support" if grounded else "functional"
    return {
        "visibility": "direct",
        "solution": {"summary": summary, "steps": steps[:6] or ["See the cited source."],
                     "audience": audience},
        "technical_solution": None,
    }


def _module_steps(note_text: str, limit: int = 3) -> List[str]:
    """Pull the bullet 'common call' lines from a module note as candidate steps."""
    steps = []
    for line in note_text.splitlines():
        line = line.strip(" -\t")
        if line and ":" in line and not line.lower().startswith(("problems", "common", "not sure")):
            steps.append(line)
        if len(steps) >= limit:
            break
    return steps or ["Follow the relevant flow described in the module notes."]
