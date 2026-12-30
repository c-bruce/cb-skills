"""The skills that do their stage's job in the main session: their steps, and the sections of the job."""
import os
import re
import unittest

PLUGIN = os.path.join(os.path.dirname(__file__), "..")
IN_SESSION = ["plan-commits", "implement"]
STEPS = ["1. Begin", "2. Do the job", "3. Summary", "4. Record the user's decisions"]
SECTIONS = ["Input", "Job", "Output"]


class Skills(unittest.TestCase):
    def test_in_session_sections(self):
        for stage in IN_SESSION:
            with open(os.path.join(PLUGIN, "skills", stage, "SKILL.md"), encoding="utf-8") as f, self.subTest(stage=stage):
                _, *parts = re.split(r"^## (.+)\n", f.read(), flags=re.M)
                steps = dict(zip(parts[::2], parts[1::2]))
                self.assertEqual(list(steps), [*STEPS, "Methods"])
                self.assertEqual(re.findall(r"^### (.+)$", steps["2. Do the job"], re.M), SECTIONS)
                self.assertIn(f"`sy input {stage} --issue <n>`", steps["2. Do the job"])


if __name__ == "__main__":
    unittest.main()
