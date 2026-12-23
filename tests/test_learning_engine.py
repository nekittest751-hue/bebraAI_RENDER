import unittest
from unittest.mock import patch

from baza_learning import engine


class UnifiedLearningEngineTests(unittest.TestCase):
    @patch("baza_learning.engine.dataset.all_examples")
    def test_answer_uses_only_positive_reviewed_examples(self, all_examples):
        all_examples.return_value = [
            {"id": 1, "question": "Что такое HTML?", "answer": "HTML задаёт структуру страницы.",
             "context": "", "category": "web", "label": 1, "source": "manual"},
            {"id": 2, "question": "Что такое HTML?", "answer": "Неверный ответ.",
             "context": "", "category": "web", "label": -1, "source": "feedback"},
        ]
        result = engine.answer("Что такое HTML?", min_score=0.1)
        self.assertTrue(result["found"])
        self.assertEqual(result["answer"], "HTML задаёт структуру страницы.")
        self.assertEqual(result["example_count"], 1)

    @patch("baza_learning.engine.dataset.all_examples", return_value=[])
    def test_empty_memory_returns_no_answer(self, _all_examples):
        result = engine.answer("Вопрос без примеров")
        self.assertFalse(result["found"])
        self.assertIsNone(result["answer"])


if __name__ == "__main__":
    unittest.main()
