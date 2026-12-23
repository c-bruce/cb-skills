"""The files that the skills share: each path that a skill names exists."""
import glob
import os
import re
import unittest

PLUGIN = os.path.join(os.path.dirname(__file__), "..")
PLUGIN_PATH = re.compile(r"<plugin root>/([\w/.-]*\w)")


class Shared(unittest.TestCase):
    def test_paths_exist(self):
        for file in sorted(glob.glob(os.path.join(PLUGIN, "skills", "*", "*.md"))):
            with open(file, encoding="utf-8") as f:
                paths = PLUGIN_PATH.findall(f.read())
            for path in paths:
                with self.subTest(file=os.path.relpath(file, PLUGIN), path=path):
                    self.assertTrue(os.path.isfile(os.path.join(PLUGIN, path)))


if __name__ == "__main__":
    unittest.main()
