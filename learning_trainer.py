"""Example-based training and retrieval for Baza Learning Machine.

The trainer learns searchable associations from reviewed question/answer examples.
It does not train neural-network parameters; it builds a deterministic retrieval
index that can be reconstructed from any database adapter's stored examples.
"""
from __future__ import annotations

import math
from collections import Counter
from typing import Dict, Iterable, List

from learning_core import tokenize
from learning_dataset import normalize_example


def build_index(examples: Iterable[dict]) -> Dict[str, object]:
    rows = [normalize_example(item) for item in examples]
    document_frequency = Counter()
    prepared = []
    for index, row in enumerate(rows):
        terms = set(tokenize(row["query"] + " " + row["context"] + " " + " ".join(row["tags"])))
        for term in terms:
            document_frequency[term] += 1
        prepared.append({"index": index, "example": row, "terms": terms})

    return {
        "documents": prepared,
        "document_count": len(prepared),
        "document_frequency": dict(document_frequency),
    }


def _idf(term: str, index: dict) -> float:
    count = max(1, int(index.get("document_count", 0)))
    frequency = int(index.get("document_frequency", {}).get(term, 0))
    return math.log(1.0 + (count - frequency + 0.5) / (frequency + 0.5))


def retrieve_examples(query: str, index: dict, limit: int = 3) -> List[dict]:
    """Rank reviewed examples using weighted token overlap and phrase matching."""
    query_terms = Counter(tokenize(query))
    if not query_terms or not index.get("documents"):
        return []

    query_normalized = " ".join(query.lower().split())
    hits = []
    for document in index["documents"]:
        row = document["example"]
        terms = document["terms"]
        overlap = set(query_terms) & terms
        if not overlap:
            continue

        weighted = sum(_idf(term, index) * min(2, query_terms[term]) for term in overlap)
        coverage = len(overlap) / max(1, len(set(query_terms)))
        phrase_bonus = 1.0 if " ".join(row["query"].lower().split()) in query_normalized else 0.0
        score = weighted * (0.65 + 0.35 * coverage) + phrase_bonus * 2.0
        hits.append({
            "score": round(score, 4),
            "coverage": round(coverage, 3),
            "example": row,
        })

    hits.sort(key=lambda hit: hit["score"], reverse=True)
    return hits[:max(1, min(int(limit), 10))]


def answer_from_examples(query: str, index: dict, min_score: float = 0.7) -> dict:
    """Combine up to three closely matched, same-category reviewed examples.

    The engine reuses stored text verbatim; it does not invent connecting facts.
    """
    hits = retrieve_examples(query, index, limit=5)
    if not hits or hits[0]["score"] < float(min_score):
        return {"found": False, "answer": None, "matches": hits}

    best = hits[0]
    category = best["example"]["category"]
    cutoff = max(float(min_score), best["score"] * 0.78)
    selected = []
    seen_answers = set()
    for hit in hits:
        row = hit["example"]
        answer_key = " ".join(row["answer"].casefold().split())
        if hit["score"] < cutoff or row["category"] != category or answer_key in seen_answers:
            continue
        selected.append(hit)
        seen_answers.add(answer_key)
        if len(selected) == 3:
            break

    if len(selected) == 1:
        answer = selected[0]["example"]["answer"]
    else:
        answer = "\\n\\n".join(
            hit["example"]["answer"] for hit in selected
        )

    return {
        "found": True,
        "answer": answer,
        "category": category,
        "score": best["score"],
        "sources": len(selected),
        "matches": selected,
    }
