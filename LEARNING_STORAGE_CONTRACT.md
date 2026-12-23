# Baza Learning Machine — storage adapter contract

This document defines the boundary between the learning engine and persistence.
The database implementation is maintained separately. Learning modules must not
open database connections or depend on a specific SQL dialect.

## Data records

### Training example
- query: required text, max 2000 chars
- answer: required text, max 12000 chars
- context: optional text, max 4000 chars
- category: text, defaults to general
- tags: list of short strings
- source: text, defaults to manual
- created_at / updated_at: database timestamps
- id: database-generated stable identifier

### Feedback
- query: original user question
- answer: answer that was rated
- rating: integer -1 or +1
- concepts: JSON/list of retrieved concepts
- created_at: database timestamp

### Learned token weight
- token: unique normalized token
- weight: bounded numeric value [-2, 2]
- positive_count / negative_count: integers
- updated_at: database timestamp

## Required storage operations

The adapter should expose equivalent operations (names may differ):
- list_examples(limit, offset, category=None)
- add_example(normalized_example)
- delete_example(example_id)
- count_examples()
- add_feedback(feedback_record)
- list_feedback(limit, offset)
- get_token_weights(tokens)
- update_token_weight(token, delta, rating)
- learning_statistics()

The adapter must use parameterized SQL, transactions for feedback + weight updates,
and stable IDs. Imported examples must be validated by learning_dataset.normalize_example
before they are written.

## Learning engine integration

- learning_dataset.py validates records and imports/exports JSONL.
- learning_trainer.py builds a retrieval index from stored examples.
- learning_core.py tokenizes, applies bounded feedback weights, and computes
  heuristic answer diagnostics.
- The storage adapter persists examples, feedback, and weights.
- Flask routes call the storage adapter; no route should contain SQL logic.

## Safety and correctness requirements

- Do not silently train from every generated assistant answer.
- Only explicitly reviewed examples or user-approved feedback may influence learning.
- Never let one rating produce an unbounded weight change.
- Keep heuristic quality signals separate from factual verification.
- Do not claim that this system is a neural network or understands facts
  merely because a record was stored.
- Render Free local filesystem storage is ephemeral. Use configured PostgreSQL
  for durable records.