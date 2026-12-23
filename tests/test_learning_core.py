import unittest

from learning_core import (
    apply_token_weights,
    evaluate_answer,
    extract_cooccurrences,
    feedback_step,
    tokenize,
    updated_weight,
)


class LearningCoreTests(unittest.TestCase):
    def test_tokenize_removes_stop_words(self):
        self.assertEqual(tokenize("Как создать сайт для телефона"), ["создать", "сайт", "телефона"])

    def test_feedback_step_has_correct_sign(self):
        self.assertGreater(feedback_step(1, 1, 3), 0)
        self.assertLess(feedback_step(-1, 1, 3), 0)
        self.assertEqual(feedback_step(0, 1, 3), 0)

    def test_weight_is_bounded(self):
        self.assertEqual(updated_weight(1.9, 1), 2.0)
        self.assertEqual(updated_weight(-1.9, -1), -2.0)

    def test_feedback_adjustment_is_limited(self):
        score = apply_token_weights(10, "создать сайт", {"создать": 2, "сайт": 2})
        self.assertLessEqual(score, 10.525)
        self.assertGreater(score, 10)

    def test_cooccurrences_are_unique_pairs(self):
        pairs = extract_cooccurrences("создать сайт приложение")
        self.assertEqual(len(pairs), 3)
        self.assertEqual(len(set(pairs)), 3)

    def test_evaluator_detects_list_structure(self):
        result = evaluate_answer(
            "как создать сайт",
            "План работы:\n1. Определи страницы.\n2. Собери интерфейс.",
            ["Создание сайта"],
        )
        self.assertTrue(result["signals"]["has_structure"])
        self.assertEqual(result["signals"]["retrieved_concepts"], ["Создание сайта"])


if __name__ == "__main__":
    unittest.main()
