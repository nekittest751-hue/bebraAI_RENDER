"""Database-independent dataset utilities for Baza Learning Machine.

Storage adapters (owned separately) can persist the normalized records returned
by this module. JSONL import/export uses one JSON object per line.
"""
from __future__ import annotations

import json
import re
from typing import Dict, Iterable, List, Optional

MAX_QUERY = 2000
MAX_ANSWER = 12000
MAX_CONTEXT = 4000
MAX_CATEGORY = 80
MAX_TAGS = 20


class DatasetValidationError(ValueError):
    pass


def _text(value, field: str, limit: int, required: bool = False) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise DatasetValidationError(f"{field} must be a string")
    value = value.strip()
    if required and not value:
        raise DatasetValidationError(f"{field} is required")
    if len(value) > limit:
        raise DatasetValidationError(f"{field} exceeds {limit} characters")
    return value


def normalize_example(raw: dict) -> Dict[str, object]:
    """Validate and normalize one training example; does not assign a DB id."""
    if not isinstance(raw, dict):
        raise DatasetValidationError("example must be an object")

    query = _text(raw.get("query"), "query", MAX_QUERY, required=True)
    answer = _text(raw.get("answer"), "answer", MAX_ANSWER, required=True)
    context = _text(raw.get("context", ""), "context", MAX_CONTEXT)
    category = _text(raw.get("category", "general"), "category", MAX_CATEGORY) or "general"

    tags = raw.get("tags", [])
    if tags is None:
        tags = []
    if not isinstance(tags, list):
        raise DatasetValidationError("tags must be a list")
    clean_tags = []
    seen = set()
    for tag in tags[:MAX_TAGS]:
        value = _text(tag, "tag", 40)
        key = value.casefold()
        if value and key not in seen:
            clean_tags.append(value)
            seen.add(key)

    source = _text(raw.get("source", "manual"), "source", 40) or "manual"
    return {
        "query": query,
        "answer": answer,
        "context": context,
        "category": category,
        "tags": clean_tags,
        "source": source,
    }


def example_fingerprint(example: dict) -> str:
    """Stable deduplication key independent of optional metadata."""
    normalized = normalize_example(example)
    query = re.sub(r"\\s+", " ", normalized["query"].casefold())
    answer = re.sub(r"\\s+", " ", normalized["answer"].casefold())
    return query + "\\0" + answer


def import_jsonl(text: str, max_lines: int = 10000) -> Dict[str, object]:
    """Parse JSONL, collecting valid examples and line-specific errors."""
    if not isinstance(text, str):
        raise DatasetValidationError("JSONL input must be text")
    examples, errors, seen = [], [], set()
    lines = text.splitlines()
    if len(lines) > max_lines:
        raise DatasetValidationError(f"input exceeds {max_lines} lines")

    for line_number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
            item = normalize_example(raw)
            fingerprint = example_fingerprint(item)
            if fingerprint in seen:
                continue
            seen.add(fingerprint)
            examples.append(item)
        except (json.JSONDecodeError, DatasetValidationError) as exc:
            errors.append({"line": line_number, "error": str(exc)})

    return {"examples": examples, "errors": errors,
            "valid_count": len(examples), "error_count": len(errors)}


def export_jsonl(examples: Iterable[dict]) -> str:
    """Serialize valid examples as portable UTF-8 JSONL."""
    rows = []
    for example in examples:
        item = normalize_example(example)
        rows.append(json.dumps(item, ensure_ascii=False, separators=(",", ":")))
    return "\\n".join(rows) + ("\\n" if rows else "")


def merge_examples(existing: Iterable[dict], incoming: Iterable[dict]) -> Dict[str, object]:
    """Merge by query+answer, preserving existing records on duplicates."""
    merged, seen = [], set()
    for raw in list(existing) + list(incoming):
        item = normalize_example(raw)
        fingerprint = example_fingerprint(item)
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        merged.append(item)
    return {
        "examples": merged,
        "added": max(0, len(merged) - len(list(existing))) if not isinstance(existing, list) else max(0, len(merged) - len(existing)),
        "total": len(merged),
    }
