import os
import unittest
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

from baza_learning import learning_memory as lm


class UnitTests(unittest.TestCase):
    def test_translate(self):
        self.assertEqual(lm.translate("SELECT '?' WHERE a LIKE 'x%' AND id=?", True),
                         "SELECT '?' WHERE a LIKE 'x%%' AND id=%s")
        self.assertEqual(lm.translate("INSERT OR IGNORE INTO t VALUES(?)", True),
                         "INSERT INTO t VALUES(%s) ON CONFLICT DO NOTHING")

    def test_row(self):
        row = lm.Row(["id", "answer"], [1, "a"])
        self.assertEqual((row[0], row["answer"], dict(row)), (1, "a", {"id": 1, "answer": "a"}))

    def test_commit_and_rollback(self):
        with patch.object(lm, "_ready", True):
            good, bad = MagicMock(), MagicMock()
            with patch.object(lm, "_connect", side_effect=[good, bad]):
                with lm.db():
                    pass
                with self.assertRaises(KeyError):
                    with lm.db():
                        raise KeyError()
        good.commit.assert_called_once()
        bad.commit.assert_not_called()
        bad.rollback.assert_called_once()
        bad.close.assert_called_once()

    def test_migration_schema_uses_integer_labels(self):
        migration = (Path(lm.__file__).with_name("migrations") / "001_bl_tables.sql").read_text()
        self.assertIn("label    INTEGER NOT NULL DEFAULT 1", migration)
        self.assertNotIn("label    TEXT", migration)


@unittest.skipUnless(os.environ.get("TEST_DATABASE_URL"), "needs real PostgreSQL")
class PostgresTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, DATABASE_URL=os.environ["TEST_DATABASE_URL"])
        env.start()
        self.addCleanup(env.stop)

    def test_tables(self):
        key = uuid.uuid4().hex
        with lm.db() as run:
            sql = "INSERT OR IGNORE INTO bl_examples(question, answer, hash) VALUES(?,?,?)"
            run(sql, ("q", "a", key))
            run(sql, ("q", "a", key))
            self.assertEqual(len(run("SELECT id FROM bl_examples WHERE hash=?", (key,))), 1)
            run("INSERT INTO bl_weights(q,a,w) VALUES(?,?,?)", [(key, "x", 1), (key, "y", 2)], many=True)
            self.assertEqual(len(run("SELECT w FROM bl_weights WHERE q=?", (key,))), 2)
            run("INSERT INTO bl_history(examples, loss) VALUES(?,?)", (1, 0.5))
            run("DELETE FROM bl_examples WHERE hash=?", (key,))
            run("DELETE FROM bl_weights WHERE q=?", (key,))


if __name__ == "__main__":
    unittest.main()
