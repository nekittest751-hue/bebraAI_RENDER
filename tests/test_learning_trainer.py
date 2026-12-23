import unittest

from learning_trainer import answer_from_examples, build_index, retrieve_examples


class LearningTrainerTests(unittest.TestCase):
    def setUp(self):
        self.examples = [
            {
                "query": "Как создать сайт на HTML?",
                "answer": "Создай HTML-файл и добавь в него структуру страницы.",
                "category": "coding",
                "tags": ["html", "web"],
            },
            {
                "query": "Что такое CSS?",
                "answer": "CSS задаёт внешний вид веб-страницы.",
                "category": "coding",
                "tags": ["css", "web"],
            },
            {
                "query": "Как ухаживать за комнатным растением?",
                "answer": "Учитывай освещение, полив и особенности растения.",
                "category": "everyday",
                "tags": ["plants"],
            },
        ]
        self.index = build_index(self.examples)

    def test_index_counts_documents(self):
        self.assertEqual(self.index["document_count"], 3)

    def test_retrieval_prefers_relevant_example(self):
        hits = retrieve_examples("Как сделать сайт HTML?", self.index)
        self.assertTrue(hits)
        self.assertIn("HTML", hits[0]["example"]["query"])

    def test_answer_uses_reviewed_example(self):
        result = answer_from_examples("Как создать сайт на HTML?", self.index)
        self.assertTrue(result["found"])
        self.assertEqual(result["answer"], self.examples[0]["answer"])

    def test_unrelated_query_does_not_force_answer(self):
        result = answer_from_examples("Почему идёт дождь?", self.index)
        self.assertFalse(result["found"])
        self.assertIsNone(result["answer"])

    def test_limit_is_bounded(self):
        hits = retrieve_examples("сайт html css веб", self.index, limit=100)
        self.assertLessEqual(len(hits), 10)


if __name__ == "__main__":
    unittest.main()
