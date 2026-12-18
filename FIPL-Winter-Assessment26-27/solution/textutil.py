"""Small, dependency-free text utilities: tokenising and error-code/ID parsing.

Kept separate so retrieval, classification and decision logic all tokenise the
same way.
"""
from __future__ import annotations

import re
from typing import List

# Error codes look like FIN-AP-217, INV-VAL-900, HR-ATT-206, SYS-EXP-408.
ERRCODE_RE = re.compile(r"\b([A-Z]{2,4}(?:-[A-Z0-9]+){1,3})\b")
# Hotfix / patch references such as HF-9.2.6-044.
HOTFIX_RE = re.compile(r"\bHF-[0-9][0-9A-Za-z.\-]*\b")
# Version strings such as 9.2.6 or 9.2.0.
VERSION_RE = re.compile(r"\b\d+\.\d+(?:\.\d+)?\b")

_TOKEN_RE = re.compile(r"[a-z0-9]+")

# Very small stop-word list. Deliberately short: domain words matter here.
_STOP = {
    "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "is", "it",
    "we", "i", "our", "us", "this", "that", "with", "as", "at", "by", "be",
    "are", "was", "were", "has", "have", "had", "do", "does", "did", "but",
    "not", "no", "so", "if", "then", "than", "from", "up", "out", "can", "will",
    "would", "should", "could", "there", "here", "its", "their", "them", "they",
    "please", "help", "need", "want", "still", "again", "now", "any", "some",
}


def tokenize(text: str | None) -> List[str]:
    """Lower-case word tokens with stop-words and 1-char tokens removed.

    Error codes are preserved as whole tokens (e.g. ``fin-ap-217``) *and* split,
    so both exact-code and partial matches can fire.
    """
    if not text:
        return []
    out: List[str] = []
    for code in ERRCODE_RE.findall(text):
        out.append(code.lower())
    lowered = text.lower()
    for tok in _TOKEN_RE.findall(lowered):
        if len(tok) > 1 and tok not in _STOP:
            out.append(tok)
    return out


def error_codes(text: str | None) -> List[str]:
    """Distinct upper-case error codes found in text, order preserved."""
    if not text:
        return []
    seen, out = set(), []
    for c in ERRCODE_RE.findall(text):
        # A bare version like 9.2.6 never matches ERRCODE_RE; codes have letters.
        if c not in seen:
            seen.add(c)
            out.append(c)
    return out


def has_hotfix(text: str | None) -> bool:
    return bool(text) and bool(HOTFIX_RE.search(text))


def has_version(text: str | None) -> bool:
    return bool(text) and bool(VERSION_RE.search(text))
