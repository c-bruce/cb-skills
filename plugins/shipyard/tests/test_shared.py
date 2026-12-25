"""The files that the skills share: every skill reads the terms and rules first, each plugin path that a skill or
a shared file names exists, and no doc names the old commit trailers."""
import glob
import os
import re
import unittest

PLUGIN = os.path.join(os.path.dirname(__file__), "..")
PLUGIN_PATH = re.compile(r"<plugin root>/([\w/.-]*\w)")
OLD_TRAILER = re.compile(r"\btrailers?\b|\b(Plan|TDD|Deviation|Fixes|Reviewed-by|Refs):(?!\*)", re.I)  # not the bold **TDD:**
DOCS = ("skills/**/*.md", "shared/*.md", "agents/*.md", "README.md", "../../README.md")
READ_FIRST = "Read `<plugin root>/shared/terms.md` and `<plugin root>/shared/rules.md` first."


class Shared(unittest.TestCase):
    def test_skills_read_shared_files_first(self):
        for file in sorted(glob.glob(os.path.join(PLUGIN, "skills", "*", "SKILL.md"))):
            with open(file, encoding="utf-8") as f, self.subTest(file=os.path.relpath(file, PLUGIN)):
                after_title = f.read().split("\n# ", 1)[1]
                first_paragraph = after_title.split("\n\n")[1]
                self.assertIn(READ_FIRST, first_paragraph)

    def test_paths_exist(self):
        skill_files = glob.glob(os.path.join(PLUGIN, "skills", "**", "*.md"), recursive=True)
        shared_files = glob.glob(os.path.join(PLUGIN, "shared", "*.md"))
        for file in sorted(skill_files + shared_files):
            with open(file, encoding="utf-8") as f:
                paths = PLUGIN_PATH.findall(f.read())
            for path in paths:
                with self.subTest(file=os.path.relpath(file, PLUGIN), path=path):
                    self.assertTrue(os.path.isfile(os.path.join(PLUGIN, path)))

    def test_no_doc_names_the_old_trailers(self):
        """The record of a commit is its entry in implementation.json."""
        for file in sorted(p for pattern in DOCS for p in glob.glob(os.path.join(PLUGIN, pattern), recursive=True)):
            with open(file, encoding="utf-8") as f:
                found = [line.strip() for line in f if OLD_TRAILER.search(line)]
            with self.subTest(file=os.path.relpath(file, PLUGIN)):
                self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
