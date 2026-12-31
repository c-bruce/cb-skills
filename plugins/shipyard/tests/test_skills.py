"""The steps of every skill and of the README, the links to them, the sections of the job in each in-session stage's
skill, and how the summary of every skill ends."""
import glob
import os
import re
import unittest

PLUGIN = os.path.join(os.path.dirname(__file__), "..")
IN_SESSION = ["plan-commits", "implement"]
SKILLS = sorted(os.path.basename(os.path.dirname(file))
                for file in glob.glob(os.path.join(PLUGIN, "skills", "*", "SKILL.md")))
STEPS = ["1. Begin", "2. Do the job", "3. Summary", "4. Act on the user's response"]
SECTIONS = ["Input", "Job", "Output"]
HEADING = re.compile(r"^#+ (?:\d+\. )?(.+)$", re.M)
LABEL = re.compile(r"^ *(?:\d+\. )?\*\*(.+?)[.:]\*\*", re.M)  # starts a line, for example "3. **Refactor.**"
LINK = re.compile(r"\b(?:go to|go on from|starts at|do|do only|as) \*\*(.+?)\*\*", re.I)


def read(*path):
    with open(os.path.join(PLUGIN, *path), encoding="utf-8") as f:
        return f.read()


def read_steps(stage):
    """The text below each second-level heading of the stage's skill, by heading."""
    _, *parts = re.split(r"^## (.+)\n", read("skills", stage, "SKILL.md"), flags=re.M)
    return dict(zip(parts[::2], parts[1::2]))


class Skills(unittest.TestCase):
    def test_steps(self):
        """Only the skill of an in-session stage has methods: a stage agent has its own."""
        for stage in SKILLS:
            with self.subTest(stage=stage):
                headings = re.findall(r"^## (.+)$", read("skills", stage, "SKILL.md"), re.M)
                self.assertEqual(headings, [*STEPS, "Methods"] if stage in IN_SESSION else STEPS)

    def test_readme_lists_the_steps(self):
        items = re.findall(r"^ *(\d+\.) \*\*(.+?):\*\*", read("README.md"), re.M)
        self.assertEqual([f"{number} {name}" for number, name in items], STEPS)

    def test_links_name_a_step(self):
        """A link such as "go to **Summary**" names a heading or a label of the same skill."""
        for stage in SKILLS:
            with self.subTest(stage=stage):
                text = read("skills", stage, "SKILL.md")
                links = set(LINK.findall(text))
                self.assertTrue(links)
                self.assertEqual(links - {*HEADING.findall(text), *LABEL.findall(text)}, set())

    def test_in_session_sections(self):
        for stage in IN_SESSION:
            with self.subTest(stage=stage):
                job = read_steps(stage)["2. Do the job"]
                self.assertEqual(re.findall(r"^### (.+)$", job, re.M), SECTIONS)
                self.assertIn(f"`sy input {stage} --issue <n>`", job)

    def test_summary_ends_with_the_report_and_done_when(self):
        """The format ends with the report link, and the last paragraph says when the summary is complete."""
        for stage in SKILLS:
            with self.subTest(stage=stage):
                summary = read_steps(stage)["3. Summary"]
                self.assertIn("\n\nThe report is at:\n<where the report is>\n```\n", summary)
                self.assertRegex(summary.strip().split("\n\n")[-1], r"^Done when ")


if __name__ == "__main__":
    unittest.main()
