"""Unified orchestration layer for Baza Learning Machine B 1.0.

Coordinates reviewed-example retrieval, feedback storage, and model-weight training.
This remains a retrieval/association engine, not a generative language model.
"""
from __future__ import annotations

from . import dataset, trainer


def record_feedback(question: str, answer: str, positive: bool) -> bool:
    return dataset.add(
        question, answer,
        label=1 if positive else -1,
        source="feedback",
    )


def answer(question: str, limit: int = 500, min_score: float = 0.65) -> dict:
    """Return a reviewed answer assembled from relevant positive examples."""
    from learning_trainer import answer_from_examples, build_index

    rows = [
        row for row in dataset.all_examples(limit)
        if int(row.get("label", 1)) > 0
    ]
    examples = [{
        "query": row["question"],
        "answer": row["answer"],
        "context": row.get("context", ""),
        "category": row.get("category", "общее"),
        "tags": [],
        "source": row.get("source", "manual"),
    } for row in rows]
    if not examples:
        return {"found": False, "answer": None, "matches": [], "sources": 0}
    index = build_index(examples)
    result = answer_from_examples(question, index, min_score=min_score)
    result["example_count"] = len(examples)
    return result


def train() -> dict:
    return trainer.train()
