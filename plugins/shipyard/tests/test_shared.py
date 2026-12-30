"""The files that the skills and agents share: every skill reads the terms and rules first, each plugin path that a
skill, an agent or a shared file names exists, each skill runs sy begin and knows its choices, and no doc names the old commit trailers."""
import glob
import os
import re
import sys
import unittest

PLUGIN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(PLUGIN, "scripts"))
from shipyard.stages import BEGIN, implement, plan_commits  # noqa: E402

CHOICES = {"plan-commits": plan_commits.CHOICES, "review": (),
           "implement": implement.PLANNED_RUN_CHOICES + implement.FIX_RUN_CHOICES}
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
        agent_files = glob.glob(os.path.join(PLUGIN, "agents", "*.md"))
        for file in sorted(skill_files + shared_files + agent_files):
            with open(file, encoding="utf-8") as f:
                paths = PLUGIN_PATH.findall(f.read())
            for path in paths:
                with self.subTest(file=os.path.relpath(file, PLUGIN), path=path):
                    self.assertTrue(os.path.isfile(os.path.join(PLUGIN, path)))

    def test_skills_run_sy_begin(self):
        """Each skill runs sy begin for its own stage, and its table says what to do for exactly the choices that
        sy can offer. The Stop section of implement names them too, for each kind of run."""
        self.assertEqual(set(CHOICES), set(BEGIN))
        for stage, choices in CHOICES.items():
            with open(os.path.join(PLUGIN, "skills", stage, "SKILL.md"), encoding="utf-8") as f, self.subTest(stage=stage):
                text = f.read()
                self.assertEqual(set(re.findall(r"`sy begin ([\w-]+)", text)), {stage})
                table = re.search(r"^\| Choice \| Do \|\n.*\n((?:\|.*\n)*)", text, re.M)
                rows = re.findall(r"^\| `(\w+)` \|", table[1], re.M) if table else []
                self.assertEqual(sorted(rows), sorted(set(choices)))
        with open(os.path.join(PLUGIN, "skills", "implement", "SKILL.md"), encoding="utf-8") as f:
            stop_section = re.search(r"^#### Stop\n(.*?)^### ", f.read(), re.M | re.S)[1]
        runs = re.search(r"`choices` of the run: (.*) in a planned run, (.*) in a fix run\.", stop_section).groups()
        self.assertEqual([tuple(re.findall(r"`(\w+)`", names)) for names in runs],
                         [implement.PLANNED_RUN_CHOICES, implement.FIX_RUN_CHOICES])

    def test_no_doc_names_the_old_trailers(self):
        """The record of a commit is its entry in implement.json."""
        for file in sorted(p for pattern in DOCS for p in glob.glob(os.path.join(PLUGIN, pattern), recursive=True)):
            with open(file, encoding="utf-8") as f:
                found = [line.strip() for line in f if OLD_TRAILER.search(line)]
            with self.subTest(file=os.path.relpath(file, PLUGIN)):
                self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
