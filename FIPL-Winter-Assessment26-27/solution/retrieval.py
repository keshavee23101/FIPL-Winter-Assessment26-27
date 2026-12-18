"""Hybrid retrieval over the knowledge base.

Two signals are combined, both computed with the standard library only:

  1. BM25 lexical similarity between the ticket text and every source. BM25 is
     used instead of plain TF-IDF cosine because it saturates term frequency and
     normalises for length, which suits short tickets against longer notes.

  2. Exact structured-match boosts: a shared error code (e.g. FIN-BANK-014) or a
     shared config key is a very strong "same issue" signal in this data, far
     stronger than word overlap, so it adds a large bonus.

Scores are squashed to 0..1 so they can be reported as `relevance`.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List

from . import config, textutil
from .kb import KnowledgeBase, Source

# BM25 parameters (standard defaults).
_K1 = 1.5
_B = 0.75

# Bonuses added to the BM25 score for exact structured matches.
_ERRCODE_BONUS = 6.0
_CONFIGKEY_BONUS = 2.0


@dataclass
class Hit:
    source: Source
    score: float        # raw combined score
    relevance: float    # 0..1 squashed score, for reporting
    matched_error_code: bool = False


class Retriever:
    """BM25 index over KB sources, built once and reused across tickets."""

    def __init__(self, kb: KnowledgeBase):
        self.kb = kb
        self.docs = kb.sources
        self.N = len(self.docs)
        self.doc_len = [len(s.tokens) for s in self.docs]
        self.avgdl = (sum(self.doc_len) / self.N) if self.N else 0.0
        # document frequency
        self.df: Dict[str, int] = {}
        self.tf: List[Dict[str, int]] = []
        for s in self.docs:
            counts: Dict[str, int] = {}
            for tok in s.tokens:
                counts[tok] = counts.get(tok, 0) + 1
            self.tf.append(counts)
            for tok in counts:
                self.df[tok] = self.df.get(tok, 0) + 1
        self.idf = {
            tok: math.log(1 + (self.N - n + 0.5) / (n + 0.5))
            for tok, n in self.df.items()
        }

    def _bm25(self, i: int, q_tokens: List[str]) -> float:
        counts = self.tf[i]
        dl = self.doc_len[i] or 1
        score = 0.0
        for tok in q_tokens:
            if tok not in counts:
                continue
            idf = self.idf.get(tok, 0.0)
            f = counts[tok]
            denom = f + _K1 * (1 - _B + _B * dl / (self.avgdl or 1))
            score += idf * (f * (_K1 + 1)) / denom
        return score

    def search(self, text: str, top_k: int = config.TOP_K,
               query_codes: List[str] | None = None,
               query_config_keys: List[str] | None = None) -> List[Hit]:
        q_tokens = textutil.tokenize(text)
        q_codes = set(query_codes or textutil.error_codes(text))
        q_keys = set(query_config_keys or [])

        raw: List[Hit] = []
        for i, s in enumerate(self.docs):
            score = self._bm25(i, q_tokens)
            matched_code = bool(q_codes and q_codes.intersection(s.error_codes))
            if matched_code:
                score += _ERRCODE_BONUS
            if q_keys and q_keys.intersection(s.config_keys):
                score += _CONFIGKEY_BONUS
            if score > 0:
                raw.append(Hit(source=s, score=score, relevance=0.0,
                               matched_error_code=matched_code))

        raw.sort(key=lambda h: h.score, reverse=True)
        top = raw[:top_k]
        # Squash to 0..1 for reporting. An exact error-code match is pinned high
        # so its relevance reads as the strong signal it is.
        for h in top:
            if h.matched_error_code:
                h.relevance = round(min(0.99, 0.80 + 0.04 * h.score / _ERRCODE_BONUS), 4)
            else:
                h.relevance = round(1 - math.exp(-h.score / 3.0), 4)
        return top
