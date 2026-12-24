"""Offline retrieval-quality checks for Baza Learning.
Metrics are lexical diagnostics, not proof of factual correctness.
"""
from __future__ import annotations

from . import dataset


def _tokens(text):
    from learning_core import tokenize
    return set(tokenize(str(text)))


def _similarity(left, right):
    a, b = _tokens(left), _tokens(right)
    return len(a & b) / len(a | b) if a or b else 0.0


def evaluate_retrieval(limit: int = 500) -> dict:
    from learning_trainer import build_index, retrieve_examples

    rows = [r for r in dataset.all_examples(limit) if int(r.get("label", 1)) > 0]
    if len(rows) < 5:
        return {"ready": False,
                "message": "Нужно минимум 5 положительных примеров для контрольной проверки.",
                "total_examples": len(rows), "evaluated": 0}

    held = [r for r in rows if int(r["id"]) % 5 == 0]
    train = [r for r in rows if int(r["id"]) % 5 != 0]
    if not held or not train:
        held, train = rows[-1:], rows[:-1]

    examples = [{
        "query": r["question"], "answer": r["answer"],
        "context": r.get("context", ""), "category": r.get("category", "общее"),
        "tags": [], "source": r.get("source", "manual"),
    } for r in train]
    index = build_index(examples)

    top1 = top3 = evaluated = 0
    answer_scores = []
    for row in held:
        hits = retrieve_examples(row["question"], index, limit=3)
        if not hits:
            continue
        evaluated += 1
        category = row.get("category", "общее")
        top1 += int(hits[0]["example"]["category"] == category)
        top3 += int(any(h["example"]["category"] == category for h in hits))
        answer_scores.append(_similarity(
            row["answer"], " ".join(h["example"]["answer"] for h in hits[:3])
        ))

    if not evaluated:
        return {"ready": False,
                "message": "Контрольные вопросы не нашли совпадений в обучающей части.",
                "total_examples": len(rows), "training_examples": len(train),
                "holdout_examples": len(held), "evaluated": 0}

    return {
        "ready": True,
        "metric_note": "Лексические показатели поиска; не измеряют истинность или понимание смысла.",
        "total_examples": len(rows), "training_examples": len(train),
        "holdout_examples": len(held), "evaluated": evaluated,
        "top1_category_accuracy": round(top1 / evaluated, 3),
        "top3_category_recall": round(top3 / evaluated, 3),
        "answer_token_similarity": round(sum(answer_scores) / len(answer_scores), 3),
    }
