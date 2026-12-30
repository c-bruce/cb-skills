"""The stage agents: the fields and the sections of each agent file, where it gets its format, and the skill that
starts it."""
import glob
import os
import re
import unittest

from test_shared import READ_FIRST

PLUGIN = os.path.join(os.path.dirname(__file__), "..")
SKILLS = {"implementer": "implement", "reviewer": "review"}  # each stage agent, and the skill that starts it
SECTIONS = ["Input", "Job", "Output", "Report"]


def read(*path):
    with open(os.path.join(PLUGIN, *path), encoding="utf-8") as f:
        return f.read()


class Agents(unittest.TestCase):
    def check_fields(self, agent, **expected):
        front = read("agents", f"{agent}.md").split("---\n")[1]
        fields = dict(re.findall(r"^(\w+): (.*)$", front, re.M))
        self.assertTrue(fields.pop("description"))
        self.assertEqual(fields, {"name": agent, "model": "claude-opus-5-6", "effort": "high", **expected})

    def test_reviewer_fields(self):
        self.check_fields("reviewer", tools="Read, Grep, Glob, Bash, Write")

    def test_implementer_fields(self):
        """With no tools field, it has every tool that an agent can have."""
        self.check_fields("implementer")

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
        self.assertIn("The options of the run are the mode, then in a fix run `fix` and the findings that the user "
                      "named or chose, for example", read("skills", "implement", "SKILL.md"))

    def check_skill_leaves_out(self, skill, *words):
        text = read("skills", skill, "SKILL.md")
        for word in words:
            with self.subTest(word=word):
                self.assertNotIn(word, text)

    def test_review_skill_leaves_the_job_to_the_agent(self):
        """The skill does not say how to get the input, do the review, format it or store it."""
        self.check_skill_leaves_out("review", "sy input", "review-input", "code-review", "JSON", "draft", "sy put")

    def test_implement_skill_leaves_the_job_to_the_agent(self):
        """The skill does not say how to get the input, make a commit, format its entry or store it."""
        self.check_skill_leaves_out("implement", "sy input", "implement-input", "red-green-refactor", "fix-loop",
                                    "sy template", "implement.draft.json", "sy record", "git commit", "sy finish",
                                    "sy stop --issue")


if __name__ == "__main__":
    unittest.main()
