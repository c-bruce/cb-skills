"""The steps of each in-session stage's skill and the sections of its job, and how the summary of every skill ends."""
import glob
import os
import re
import unittest

PLUGIN = os.path.join(os.path.dirname(__file__), "..")
IN_SESSION = ["plan-commits", "implement"]
SKILLS = sorted(os.path.basename(os.path.dirname(file))
                for file in glob.glob(os.path.join(PLUGIN, "skills", "*", "SKILL.md")))
STEPS = ["1. Begin", "2. Do the job", "3. Summary", "4. Record the user's decisions"]
SECTIONS = ["Input", "Job", "Output"]


def read_steps(stage):
    """The text below each second-level heading of the stage's skill, by heading."""
    with open(os.path.join(PLUGIN, "skills", stage, "SKILL.md"), encoding="utf-8") as f:
        _, *parts = re.split(r"^## (.+)\n", f.read(), flags=re.M)
    return dict(zip(parts[::2], parts[1::2]))


class Skills(unittest.TestCase):
    def test_in_session_sections(self):
        for stage in IN_SESSION:
            with self.subTest(stage=stage):
                steps = read_steps(stage)
                self.assertEqual(list(steps), [*STEPS, "Methods"])
                self.assertEqual(re.findall(r"^### (.+)$", steps["2. Do the job"], re.M), SECTIONS)
                self.assertIn(f"`sy input {stage} --issue <n>`", steps["2. Do the job"])

    def test_summary_ends_with_the_report_and_done_when(self):
        """The format ends with the report link, and the last paragraph says when the summary is complete."""
        for stage in SKILLS:
            with self.subTest(stage=stage):
                summary = read_steps(stage)["3. Summary"]
                self.assertIn("\n\nThe report is at:\n<where the report is>\n```\n", summary)
                self.assertRegex(summary.strip().split("\n\n")[-1], r"^Done when ")


if __name__ == "__main__":
    unittest.main()
