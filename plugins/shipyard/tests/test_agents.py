"""The plugin's agents: the reviewer's fields, and the review skill that starts it."""
import os
import re
import unittest

PLUGIN = os.path.join(os.path.dirname(__file__), "..")


def read(*path):
    with open(os.path.join(PLUGIN, *path), encoding="utf-8") as f:
        return f.read()


class Agents(unittest.TestCase):
    def test_reviewer_fields(self):
        front = read("agents", "reviewer.md").split("---\n")[1]
        fields = dict(re.findall(r"^(\w+): (.*)$", front, re.M))
        self.assertTrue(fields.pop("description"))
        self.assertEqual(fields, {"name": "reviewer", "model": "claude-opus-5-6", "effort": "high",
                                  "tools": "Read, Grep, Glob, Bash"})

    def test_review_skill_starts_reviewer(self):
        start = read("skills", "review", "SKILL.md").split("\n## 2. Start the reviewer\n")[1].split("\n## ")[0]
        self.assertIn("`shipyard:reviewer`", start)
        self.assertIn("`/reload-plugins`", start)


if __name__ == "__main__":
    unittest.main()
