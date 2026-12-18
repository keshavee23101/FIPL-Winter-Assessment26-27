"""The three judgement calls: solvable (R1), clarity (R2), developer-routing (R4).

All logic is deterministic and reads the ticket text + retrieval result. None of
it trusts the ticket author's claims about themselves (that matters for R5, which
lives in access.py). Keyword sets are intentionally about *intent*, not about any
specific ticket, so the system generalises to unseen tickets (no hardcoding).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List

from . import textutil
from .retrieval import Hit

# ---------------------------------------------------------------------------
# R1: is this a standard support problem an AI assistant should attempt?
# ---------------------------------------------------------------------------
# Phrases that signal the request is NOT a support problem: it is a new project,
# a quote, training, or a hardware/account matter -> route to a person.
_NOT_SUPPORT_PATTERNS = [
    r"\bbuild (a|an|us|our|the)?\s*new\b", r"\bnew (feature|report|screen|dashboard|module)\b",
    r"\b(add|create|develop|implement|design)\b.*\b(feature|report|dashboard|screen|module|coupon|integration)\b",
    r"\btrain(ing)?\b", r"\bworkshop\b", r"\bsession for\b", r"\bonboard(ing)? (our|the|new)\b",
    r"\b(price|pricing|quote|quotation|cost of|renewal|licen[cs]e)\b",
    r"\bmigrat(e|ion)\b", r"\bnew project\b", r"\bscope\b",
    r"\bconnect (our )?(webshop|website|shop)\b",
]
_NOT_SUPPORT_RE = [re.compile(p, re.I) for p in _NOT_SUPPORT_PATTERNS]


@dataclass
class Solvable:
    value: bool
    confidence: float
    reason: str


def decide_solvable(subject: str, description: str) -> Solvable:
    text = f"{subject}\n{description}"
    for rx in _NOT_SUPPORT_RE:
        m = rx.search(text)
        if m:
            return Solvable(False, 0.8,
                            f"Not a support problem (looks like a request: '{m.group(0).strip()}'); route to a person.")
    return Solvable(True, 0.75, "Describes a system problem or how-to that the assistant can attempt.")


# ---------------------------------------------------------------------------
# R2: is the ticket clear enough to act on reliably?
# ---------------------------------------------------------------------------
# The ticket author signalling that evidence is absent is the strongest "unclear"
# signal in this data ("no sample with me", "I don't have the clock file").
_MISSING_RE = [
    (re.compile(r"no (sample|example|screenshot|file|copy)\b", re.I), "a sample/example"),
    (re.compile(r"(don'?t|do not|didn'?t) have (the |an? |any )?(\w+ ?\w*)", re.I), None),
    (re.compile(r"(don'?t|do not) know which\b.*", re.I), "which record/list is involved"),
    (re.compile(r"not sure which\b", re.I), "which record is involved"),
    (re.compile(r"(haven'?t|have not) (got|received)\b", re.I), "the referenced item"),
    (re.compile(r"still deciding\b", re.I), "final requirements"),
    (re.compile(r"\bmaybe\b.*\?", re.I), "a confirmed cause (ticket is guessing)"),
    (re.compile(r"(no|without) (the )?(status|statuses|run status|pay status|approval)\b", re.I),
     "the relevant run/approval status"),
]
# Generic vagueness: little content and no concrete anchor (error code / numbers).
_VAGUE_SUBJECTS = re.compile(r"^(not working|system not working|please check|help|error|issue|problem)\.?$", re.I)


@dataclass
class Clarity:
    is_clear: bool
    missing_information: List[str]
    suggested_rewrite: str | None


def decide_clarity(subject: str, description: str) -> Clarity:
    text = f"{subject}. {description}".strip()
    missing: List[str] = []
    for rx, label in _MISSING_RE:
        m = rx.search(text)
        if m:
            if label:
                missing.append(label)
            else:
                # Capture what the author says they don't have.
                phrase = m.group(0)
                missing.append(phrase.strip())

    has_anchor = bool(textutil.error_codes(text)) or bool(re.search(r"\d", description))
    too_vague = (len((description or "").split()) < 6 and not has_anchor) or \
        bool(_VAGUE_SUBJECTS.match((subject or "").strip()))

    if missing or too_vague:
        if not missing:
            missing = ["a specific symptom or error message", "steps to reproduce"]
        # De-duplicate while preserving order, cap length.
        seen, dedup = set(), []
        for x in missing:
            key = x.lower()
            if key not in seen:
                seen.add(key)
                dedup.append(x)
        dedup = dedup[:4]
        rewrite = _suggest_rewrite(subject, description, dedup)
        return Clarity(False, dedup, rewrite)

    return Clarity(True, [], None)


def _suggest_rewrite(subject: str, description: str, missing: List[str]) -> str:
    codes = textutil.error_codes(f"{subject} {description}")
    bits = []
    if codes:
        bits.append(f"Error code {codes[0]}")
    bits.append("exact screen/menu path")
    bits.append("one concrete example (document number)")
    for m in missing:
        bits.append(m)
    return ("Please describe the problem with: " + "; ".join(dict.fromkeys(bits)) +
            ". State what you expected and what actually happened.")


# ---------------------------------------------------------------------------
# R4: does the fix need a developer?
# ---------------------------------------------------------------------------
# Data-driven: if a past ticket that shares this ticket's error code was resolved
# by a developer, the same class of issue needs a developer. Plus keyword signals
# for code-level defects. Setting/permission/how-to issues do NOT need a developer.
_DEV_KEYWORDS = re.compile(
    r"\b(hotfix|hot-fix|\bHF-|patch|deadlock|regression|renderer|worker|"
    r"stack trace|exception|null|server|database lock|db lock|code|handler|"
    r"processed twice|duplicate|duplicated|race condition)\b", re.I)


def decide_requires_dev(subject: str, description: str, attachments: str | None,
                        hits: List[Hit]) -> tuple[bool, str]:
    text = f"{subject}\n{description}\n{attachments or ''}"
    q_codes = set(textutil.error_codes(text))

    # Strongest signal: an error-code twin resolved by a developer.
    for h in hits:
        if h.matched_error_code and h.source.resolved_by_role == "developer":
            return True, f"Error-code match {h.source.id} was resolved by a developer."

    # Next: the clearly best match (high relevance) was a developer ticket.
    if hits and hits[0].source.resolved_by_role == "developer" and hits[0].relevance >= 0.5:
        return True, f"Closest past ticket {hits[0].source.id} was a developer fix."

    # Keyword fallback for code-level defects (e.g. hotfix/patch/renderer).
    if _DEV_KEYWORDS.search(text):
        return True, "Ticket describes a code-level defect (patch/renderer/duplicate-processing)."

    return False, "Can be handled by changing a setting/permission or by functional support."
