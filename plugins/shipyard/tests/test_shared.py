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
STORES = {"grill": "grill", "plan-commits": "plan-commits", "review": "review"}  # the kind that each skill stores with sy put
APPROVES = {"grill": "grill", "plan-commits": "plan-commits"}
PLAN_NOUN = re.compile(r"\b(a|an|the|this|its|each|every|no|stale|shipyard|commit|(grill|entries|specification) (and|or)( the)?) plan\b(?!-)"
                       r"|\bplan (entry|commit|order|ID)\b", re.I)
READ_FIRST = "Read `<plugin root>/shared/terms.md` and `<plugin root>/shared/rules.md` first."


def skills():
    """Each skill's name and the text of its SKILL.md."""
    for file in sorted(glob.glob(os.path.join(PLUGIN, "skills", "*", "SKILL.md"))):
        with open(file, encoding="utf-8") as f:
            yield os.path.basename(os.path.dirname(file)), f.read()


def plugin_files():
    """Every text file in the plugin except this one, and the root README."""
    for folder, _, names in os.walk(PLUGIN):
        if "__pycache__" not in folder:
            yield from (os.path.join(folder, name) for name in names if name != os.path.basename(__file__))
    yield os.path.join(PLUGIN, "..", "..", "README.md")


class Shared(unittest.TestCase):
    def test_each_skill_stores_only_its_own_file(self):
        for name, text in skills():
            with self.subTest(skill=name):
                self.assertEqual(set(re.findall(r"\bsy put ([\w-]+)", text)), {STORES[name]} if name in STORES else set())
                self.assertEqual(set(re.findall(r"\bsy approve ([\w-]+)", text)), {APPROVES[name]} if name in APPROVES else set())

    def test_skills_allow_no_approval(self):
        for name, text in skills():
            if name in APPROVES:
                with self.subTest(skill=name):
                    self.assertRegex(text, r"If the user asked for no approval, do not ask for it: .* not approved\.")

    def test_no_file_names_the_old_plan_command(self):
        for file in plugin_files():
            with open(file, encoding="utf-8") as f, self.subTest(file=os.path.relpath(file, PLUGIN)):
                self.assertNotRegex(f.read(), r"/shipyard:plan(?!-)")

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
        """The record of a commit is its entry in implement.json."""
        for file in sorted(p for pattern in DOCS for p in glob.glob(os.path.join(PLUGIN, pattern), recursive=True)):
            with open(file, encoding="utf-8") as f:
                found = [line.strip() for line in f if OLD_TRAILER.search(line)]
            with self.subTest(file=os.path.relpath(file, PLUGIN)):
                self.assertEqual(found, [])

    def test_no_file_names_the_old_plan_stage(self):
        for file in plugin_files():
            with open(file, encoding="utf-8") as f, self.subTest(file=os.path.relpath(file, PLUGIN)):
                self.assertNotRegex(f.read(), r"\bplan\.json\b|\bsy (put|approve|template) plan\b(?!-)|shipyard/plan@")

    def test_docs_say_planned_commits(self):
        """The docs, the messages and the comments use one term for the list of commits."""
        with open(os.path.join(PLUGIN, "shared", "terms.md"), encoding="utf-8") as f:
            terms = re.findall(r"^- \*\*(.+?)\*\*", f.read(), re.M)
        self.assertIn("planned commits", terms)
        self.assertNotIn("plan", terms)
        for pattern in (*DOCS, "scripts/**/*.py", ".claude-plugin/*.json", "../../.claude-plugin/*.json"):
            for file in sorted(glob.glob(os.path.join(PLUGIN, pattern), recursive=True)):
                with open(file, encoding="utf-8") as f:
                    found = [line.strip() for line in f if PLAN_NOUN.search(line)]
                with self.subTest(file=os.path.relpath(file, PLUGIN)):
                    self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
