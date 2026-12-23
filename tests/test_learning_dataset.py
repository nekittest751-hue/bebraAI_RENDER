import unittest

from learning_dataset import (
    DatasetValidationError,
    export_jsonl,
    example_fingerprint,
    import_jsonl,
    merge_examples,
    normalize_example,
)


class LearningDatasetTests(unittest.TestCase):
    def setUp(self):
        self.example = {
            "query": "  Как создать сайт? ",
            "answer": "Сначала определи структуру.",
            "context": "Для учебного проекта",
            "category": "coding",
            "tags": ["HTML", "html", "web"],
        }

    def test_normalize_trims_and_deduplicates_tags(self):
        item = normalize_example(self.example)
        self.assertEqual(item["query"], "Как создать сайт?")
        self.assertEqual(item["tags"], ["HTML", "web"])
        self.assertEqual(item["source"], "manual")

    def test_required_fields_are_checked(self):
        with self.assertRaises(DatasetValidationError):
            normalize_example({"query": "вопрос", "answer": " "})

    def test_jsonl_round_trip(self):
        serialized = export_jsonl([self.example])
        result = import_jsonl(serialized)
        self.assertEqual(result["valid_count"], 1)
        self.assertEqual(result["error_count"], 0)
        self.assertEqual(result["examples"][0]["query"], "Как создать сайт?")

    def test_import_reports_bad_lines_and_skips_duplicates(self):
        row = export_jsonl([self.example]).strip()
        result = import_jsonl(row + "\\nnot-json\\n" + row)
        self.assertEqual(result["valid_count"], 1)
        self.assertEqual(result["error_count"], 1)
        self.assertEqual(result["errors"][0]["line"], 2)

    def test_fingerprint_ignores_whitespace_and_case(self):
        a = normalize_example(self.example)
        b = normalize_example({**self.example, "query": "как   создать сайт?", "answer": "СНАЧАЛА ОПРЕДЕЛИ СТРУКТУРУ."})
        self.assertEqual(example_fingerprint(a), example_fingerprint(b))

    def test_merge_accepts_generators_and_counts_new_rows(self):
        first = normalize_example(self.example)
        second = normalize_example({"query": "Что такое CSS?", "answer": "Язык стилей."})
        result = merge_examples((x for x in [first]), (x for x in [first, second]))
        self.assertEqual(result["added"], 1)
        self.assertEqual(result["total"], 2)


if __name__ == "__main__":
    unittest.main()
