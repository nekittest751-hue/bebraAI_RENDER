"""Pure learning algorithms for Baza AI.

This module deliberately contains no database code. Persistence is owned by the
storage layer; these functions can be used with SQLite, PostgreSQL, or tests.
It performs lightweight statistical adaptation, not neural-network training.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Dict, Iterable, List, Mapping, Sequence, Tuple

STOP_WORDS = set("""
а без бы в во вы где да для до если есть же за и из или как когда кто ли мне
мы на над не нет ни но о об он она они оно от по под при про с со так там
то ты у уже что чтобы я хочу можно нужно это этот эта эти того тогда тут
""".split())

TOKEN_RE = re.compile(r"[a-zа-яё0-9+#.-]+", re.IGNORECASE)


def normalize(text: str) -> str:
    return str(text or "").lower().replace("ё", "е").strip()


def tokenize(text: str, limit: int = 80) -> List[str]:
    """Return useful tokens while preserving repeated terms for frequency data."""
    words = TOKEN_RE.findall(normalize(text))
    return [w for w in words if len(w) > 2 and w not in STOP_WORDS][:limit]


def token_counts(text: str) -> Counter:
    return Counter(tokenize(text))


def feedback_step(rating: int, token_frequency: int, total_tokens: int) -> float:
    """Calculate a bounded, frequency-normalized update for one token."""
    if rating not in (-1, 1) or total_tokens <= 0 or token_frequency <= 0:
        return 0.0
    # Common words in one query must not receive the same influence repeatedly.
    share = token_frequency / max(total_tokens, 1)
    magnitude = 0.18 * math.sqrt(share)
    return magnitude if rating > 0 else -magnitude


def updated_weight(old_weight: float, delta: float,
                   lower: float = -2.0, upper: float = 2.0) -> float:
    return max(lower, min(upper, float(old_weight) + float(delta)))


def apply_token_weights(base_score: float, query: str,
                        weights: Mapping[str, float]) -> float:
    """Apply learned token preferences without allowing them to dominate retrieval."""
    tokens = tokenize(query)
    if not tokens:
        return float(base_score)
    adjustment = sum(float(weights.get(token, 0.0)) for token in set(tokens))
    adjustment /= max(1, len(set(tokens)))
    # Keep feedback influence modest compared with actual semantic matches.
    adjustment = max(-1.5, min(1.5, adjustment * 0.35))
    return float(base_score) + adjustment


def extract_cooccurrences(text: str, max_pairs: int = 80) -> List[Tuple[str, str]]:
    """Extract candidate word associations for later review, not automatic truth."""
    terms = sorted(set(tokenize(text, limit=30)))
    pairs = []
    for i, left in enumerate(terms):
        for right in terms[i + 1:]:
            pairs.append((left, right))
            if len(pairs) >= max_pairs:
                return pairs
    return pairs


def evaluate_answer(query: str, answer: str,
                    retrieved_concepts: Sequence[str] = ()) -> Dict[str, object]:
    """Heuristic quality signals; this is a diagnostic, not a factuality oracle."""
    q_tokens = set(tokenize(query))
    a_tokens = set(tokenize(answer))
    concepts = [str(x).strip() for x in retrieved_concepts if str(x).strip()]
    overlap = len(q_tokens & a_tokens) / max(1, len(q_tokens))
    length = len(str(answer or "").strip())
    has_structure = bool(re.search(r"(^|\\n)\\s*(?:[-*]|\\d+[.)])\\s+", answer or ""))
    has_caveat = any(x in normalize(answer) for x in (
        "не уверен", "недостаточно данных", "не хватает сведений",
        "не могу подтвердить", "в базе пока нет"
    ))
    score = 0.0
    score += min(35.0, overlap * 70.0)
    score += 20.0 if 80 <= length <= 1800 else (10.0 if 30 <= length < 80 or 1800 < length <= 3000 else 0.0)
    score += 15.0 if concepts else 0.0
    score += 10.0 if has_structure else 0.0
    score += 10.0 if has_caveat else 0.0
    score -= 20.0 if length < 20 else 0.0
    score = max(0.0, min(100.0, score))
    return {
        "score": round(score, 1),
        "signals": {
            "query_token_coverage": round(overlap, 3),
            "answer_length": length,
            "retrieved_concepts": concepts[:8],
            "has_structure": has_structure,
            "has_uncertainty_caveat": has_caveat,
        },
        "warning": "Эвристическая оценка формы и соответствия запросу; она не проверяет истинность фактов."
    }


def summarize_learning(weights: Mapping[str, float]) -> Dict[str, object]:
    ordered = sorted(weights.items(), key=lambda item: abs(float(item[1])), reverse=True)
    return {
        "token_count": len(weights),
        "strongest_positive": [
            {"token": token, "weight": round(float(weight), 4)}
            for token, weight in ordered if float(weight) > 0
        ][:10],
        "strongest_negative": [
            {"token": token, "weight": round(float(weight), 4)}
            for token, weight in ordered if float(weight) < 0
        ][:10],
    }
