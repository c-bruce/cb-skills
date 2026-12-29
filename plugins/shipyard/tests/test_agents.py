"""The stage agents: the reviewer's fields, the sections of each agent file, where it gets its format, and the skill
that starts it."""
import glob
import os
import re
import unittest

from test_shared import READ_FIRST

PLUGIN = os.path.join(os.path.dirname(__file__), "..")
SKILLS = {"reviewer": "review"}  # each stage agent, and the skill that starts it
SECTIONS = ["Input", "Job", "Output", "Report"]


def read(*path):
    with open(os.path.join(PLUGIN, *path), encoding="utf-8") as f:
        return f.read()


class Agents(unittest.TestCase):
    def test_reviewer_fields(self):
        front = read("agents", "reviewer.md").split("---\n")[1]
        fields = dict(re.findall(r"^(\w+): (.*)$", front, re.M))
        self.assertTrue(fields.pop("description"))
        self.assertEqual(fields, {"name": "reviewer", "model": "claude-opus-5-6", "effort": "high",
                                  "tools": "Read, Grep, Glob, Bash, Write"})

    def test_each_agent_has_a_skill(self):
        files = glob.glob(os.path.join(PLUGIN, "agents", "*.md"))
        self.assertEqual({os.path.splitext(os.path.basename(f))[0] for f in files}, set(SKILLS))

    def test_agent_sections(self):
        for agent in SKILLS:
            with self.subTest(agent=agent):
                body = read("agents", f"{agent}.md").split("---\n", 2)[2]
                self.assertIn("`<plugin root>` is `${CLAUDE_PLUGIN_ROOT}`. " + READ_FIRST, body.split("\n## ")[0])
                headings = re.findall(r"^## (.+)$", body, re.M)
                self.assertEqual(headings[:4], SECTIONS)
                self.assertIn(headings[4:], ([], ["Methods"]))

    def test_agent_gets_its_format_from_sy(self):
        """A copy of the format in the agent file could differ from the one that sy checks."""
        for agent, stage in SKILLS.items():
            with self.subTest(agent=agent):
                text = read("agents", f"{agent}.md")
                self.assertIn(f"`sy template {stage}`", text)
                self.assertNotIn("```json", text)

    def test_skill_uses_start_agent(self):
        for agent, skill in SKILLS.items():
            with self.subTest(agent=agent):
                text = read("skills", skill, "SKILL.md")
                self.assertIn("`<plugin root>/shared/start-agent.md`", text)
                self.assertIn(f"`shipyard:{agent}`", text)
        self.assertIn("`/reload-plugins`", read("shared", "start-agent.md"))

    def test_task_message(self):
        self.assertIn("The task message is the issue number, then the options of the run, if it has any, and nothing more",
                      read("shared", "start-agent.md"))
        self.assertIn("The run has no options.", read("skills", "review", "SKILL.md"))

    def test_review_skill_leaves_the_job_to_the_agent(self):
        """The input, the method, the output format and storing the review are only in reviewer.md."""
        text = read("skills", "review", "SKILL.md")
        for word in ("sy input", "review-input", "code-review", "JSON", "draft", "sy put"):
            with self.subTest(word=word):
                self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
