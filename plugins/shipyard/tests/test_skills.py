"""How every skill opens, the steps of every skill and of the README, the links to them, the sections of the job in each
in-session stage's skill, and how the summary of every skill ends."""
import glob
import os
import re
import unittest

from plugin_files import PLUGIN, read

IN_SESSION = ["plan-commits", "implement"]
SKILLS = sorted(os.path.basename(os.path.dirname(file))
                for file in glob.glob(os.path.join(PLUGIN, "skills", "*", "SKILL.md")))
OPENING = ["Issue", "Needs", "Output"]
STEPS = ["1. Begin", "2. Do the job", "3. Summary", "4. Act on the user's response"]
SECTIONS = ["Input", "Job", "Output"]
HEADING = re.compile(r"^#+ (?:\d+\. )?(.+)$", re.M)
LABEL = re.compile(r"^ *(?:\d+\. |- )?\*\*(.+?)[.:]?\*\*", re.M)  # starts a line, for example "3. **Refactor.**"
OPENING_LABEL = re.compile(r"\*\*([^*]+):\*\*")  # anywhere in a line, for example "**Output:**"
ROW = re.compile(r"^\| \*\*(.+?)\*\* \|", re.M)
BOLD = re.compile(r"\*\*(.+?)\*\*")
CODE = re.compile(r"^(`{3,})\w*\n.*?^\1\n|(`+)[^\n]+?\2", re.M | re.S)
LEAVE_OUT = re.compile(r"Leave out [^.]*\.")  # names parts of what the skill shows the user, not steps


def read_steps(stage):
    """The text below each second-level heading of the stage's skill, by heading."""
    _, *parts = re.split(r"^## (.+)\n", read("skills", stage, "SKILL.md"), flags=re.M)
    return dict(zip(parts[::2], parts[1::2]))


class Skills(unittest.TestCase):
    def test_opening(self):
        """After the paragraph that names the shared files, each label starts a paragraph of its own. More labels can
        follow."""
        for stage in SKILLS:
            with self.subTest(stage=stage):
                opening = read("skills", stage, "SKILL.md").split("\n# ", 1)[1].split("\n## ", 1)[0]
                _title, _shared_files, *paragraphs = opening.split("\n\n")
                first_labels = [OPENING_LABEL.findall(paragraph) for paragraph in paragraphs[:len(OPENING)]]
                self.assertEqual(first_labels, [[label] for label in OPENING])
                for label, paragraph in zip(OPENING, paragraphs):
                    self.assertTrue(paragraph.startswith(f"**{label}:** "), paragraph)
                self.assertNotIn("**Input:**", opening)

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
        """Each bold name inside a line, such as "go to **Summary**", is a heading, a label or a table row of the same
        skill. The labels above the first step, such as **Output:**, are not steps."""
        for stage in SKILLS:
            with self.subTest(stage=stage):
                text = LEAVE_OUT.sub("", CODE.sub("", read("skills", stage, "SKILL.md")))
                steps = text[text.index("\n## "):]
                names = {*HEADING.findall(steps), *LABEL.findall(steps), *ROW.findall(steps)}
                links = {name for name in BOLD.findall(LABEL.sub("", text)) if not name.endswith(":")}
                self.assertTrue(links)
                self.assertEqual(links - names, set())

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
