"""Tests for shelf.py, on a throw-away copy of the example books:  python3 test_shelf.py"""
import json, os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import shelf


class Tests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="shelf-test-")
        self.books, self.db = os.path.join(self.d, "books"), os.path.join(self.d, "shelf.db")
        shutil.copytree(os.path.join(HERE, "example-books"), self.books)
        self.first = shelf.add(self.db, self.books)

    def tearDown(self):
        shutil.rmtree(self.d)

    def top(self, q):
        hits = shelf.find(self.db, q)
        return hits[0]["title"] if hits else None

    def test_finds_the_right_book(self):
        self.assertEqual(self.first["read"], 3)
        self.assertEqual(self.top("how long do I knead the dough?"), "Plain bread for beginners")
        self.assertEqual(self.top("where is the hole in the tube"), "bicycle")
        self.assertEqual(self.top("days between full moons"), "Why the moon changes shape")

    def test_nothing_found(self):
        self.assertEqual(shelf.find(self.db, "submarine periscope"), [])
        self.assertEqual(shelf.find(self.db, "?!"), [])

    def test_some_words_are_marked(self):
        self.assertFalse(shelf.find(self.db, "yeast submarine")[0]["all_words"])
        self.assertTrue(shelf.find(self.db, "yeast flour")[0]["all_words"])

    def test_html_is_cleaned(self):
        text = " ".join(h["text"] for h in shelf.find(self.db, "moon"))
        self.assertNotIn("<", text)
        self.assertNotIn("color", text)

    def test_again_changed_gone(self):
        self.assertEqual(shelf.add(self.db, self.books), {"read": 0, "unchanged": 3, "gone": 0, "failed": 0})
        os.remove(os.path.join(self.books, "bicycle.txt"))
        with open(os.path.join(self.books, "bread.md"), "a") as f:
            f.write("\nPumpernickel needs rye.\n")
        self.assertEqual(shelf.add(self.db, self.books), {"read": 1, "unchanged": 1, "gone": 1, "failed": 0})
        self.assertIsNone(self.top("tire levers"))
        self.assertEqual(len(shelf.find(self.db, "pumpernickel")), 1)
        self.assertEqual(len(shelf.find(self.db, "yeast")), 1)

    def test_two_folders_do_not_push_each_other_out(self):
        other = os.path.join(self.d, "more")
        os.mkdir(other)
        with open(os.path.join(other, "tea.txt"), "w") as f:
            f.write("Green tea likes water that is not boiling.")
        shelf.add(self.db, other)
        self.assertEqual(self.top("green tea"), "tea")
        self.assertEqual(self.top("knead dough"), "Plain bread for beginners")

    def test_odd_searches_do_not_crash(self):
        for q in ('"', "a AND OR NOT", "x* NEAR(y)", "'; DROP TABLE books;--", "über", ""):
            shelf.find(self.db, q)
        self.assertEqual(self.top("knead dough"), "Plain bread for beginners")

    def test_long_paragraph_loses_nothing(self):
        text = " ".join("Sentence number %d is here." % i for i in range(400))
        parts = shelf.split(text)
        self.assertLessEqual(max(map(len, parts)), 1100)
        self.assertEqual(" ".join(parts), text)

    def test_command_line(self):
        r = subprocess.run([sys.executable, os.path.join(HERE, "shelf.py"), "--db", self.db, "find", "yeast", "--json"], capture_output=True, text=True)
        self.assertEqual(json.loads(r.stdout)[0]["title"], "Plain bread for beginners")


if __name__ == "__main__":
    unittest.main(warnings="ignore")
