import unittest
from unittest.mock import patch

from baza_learning import quality


class RetrievalQualityTests(unittest.TestCase):
    @patch("baza_learning.dataset.all_examples")
    def test_requires_five_positive_examples(self, all_examples):
        all_examples.return_value = [
            {"id": 1, "question": "q", "answer": "a", "label": 1}
        ]
        result = quality.evaluate_retrieval()
        self.assertFalse(result["ready"])
        self.assertEqual(result["evaluated"], 0)

    @patch("learning_trainer.retrieve_examples")
    @patch("learning_trainer.build_index")
    @patch("baza_learning.dataset.all_examples")
    def test_uses_held_out_examples_not_in_training_index(
        self, all_examples, build_index, retrieve_examples
    ):
        all_examples.return_value = [
            {"id": i, "question": f"вопрос {i}", "answer": f"ответ {i}",
             "context": "", "category": "общая", "label": 1, "source": "manual"}
            for i in range(1, 6)
        ]
        build_index.return_value = {"documents": []}
        retrieve_examples.return_value = [
            {"example": {"category": "общая", "answer": "ответ 1"}}
        ]

        result = quality.evaluate_retrieval()

        self.assertTrue(result["ready"])
        self.assertEqual(result["training_examples"], 4)
        self.assertEqual(result["holdout_examples"], 1)
        self.assertEqual(result["evaluated"], 1)
        indexed = build_index.call_args.args[0]
        self.assertEqual(len(indexed), 4)
        self.assertNotIn("вопрос 5", [row["query"] for row in indexed])


if __name__ == "__main__":
    unittest.main()
