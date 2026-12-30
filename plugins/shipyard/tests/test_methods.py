"""Method blocks in the skills and agents: balanced tags, a heading for each, general bodies, each method named
outside its block, and each defined in one file."""
import glob
import os
import re
import unittest

PLUGIN = os.path.join(os.path.dirname(__file__), "..")
FILES = ("skills/*/*.md", "agents/*.md")
OPEN = re.compile(r'<method name="([a-z-]+)">')
LEAK = re.compile(r"shipyard|\bsy\b|\.json\b|\bgrill\b|\bplanned commits?\b", re.I)


def methods(text):
    """Return ({name: body}, text outside the blocks). Raises AssertionError on a malformed block."""
    found, outside, name, body = {}, [], None, []
    lines = text.splitlines()
    for n, line in enumerate(lines, 1):
        if "<method" in line or "</method>" in line:
            stripped = line.strip()
            m = OPEN.fullmatch(stripped)
            if m:
                assert name is None, f"line {n}: method {m[1]} opens inside {name}"
                assert m[1] not in found, f"line {n}: method {m[1]} defined twice"
                assert lines[n - 3:n - 1] == [f"### {m[1]}", ""], f"line {n}: method {m[1]} needs a ### {m[1]} heading"
                name, body = m[1], []
            elif stripped == "</method>":
                assert name is not None, f"line {n}: </method> without an opening tag"
                found[name], name = "\n".join(body), None
            else:
                raise AssertionError(f"line {n}: a method tag must sit on its own line")
        elif name is None:
            outside.append(line)
        else:
            body.append(line)
    assert name is None, f"method {name} is not closed"
    return found, "\n".join(outside)


class Methods(unittest.TestCase):
    def check(self, text):
        found, outside = methods(text)
        for name, body in found.items():
            leak = LEAK.search(body)
            self.assertIsNone(leak, f"method {name} names {leak and leak[0]!r}")
            self.assertIn(f"`{name}` method", outside, f"method {name} is not named outside its block")
        return found

    def test_files(self):
        defined = {}
        for path in sorted(p for pattern in FILES for p in glob.glob(os.path.join(PLUGIN, pattern))):
            file = os.path.relpath(path, PLUGIN)
            with open(path, encoding="utf-8") as f, self.subTest(file=file):
                for name in self.check(f.read()):
                    self.assertNotIn(name, defined, f"method {name} is also defined in {defined.get(name)}")
                    defined[name] = file
        self.assertEqual(defined, {"commit-planning": "skills/plan-commits/SKILL.md",
                                   "stand-alone-check": "skills/plan-commits/SKILL.md",
                                   "red-green-refactor": "skills/implement/SKILL.md",
                                   "fix-loop": "skills/implement/SKILL.md",
                                   "code-review": "agents/reviewer.md"})

    def test_rejects_bad_blocks(self):
        ok = 'Plan as the `x` method says.\n\n### x\n\n<method name="x">\n\nRead the specification.\n\n</method>\n'
        self.check(ok)
        for bad in (ok.replace("specification", "plan-commits.json"),
                    ok.replace("specification", "Shipyard docs"),
                    ok.replace("`x` method", "x"),
                    ok.replace("</method>\n", ""),
                    ok.replace('<method name="x">', 'Text <method name="x">'),
                    ok.replace("### x", "### y")):
            with self.subTest(bad=bad), self.assertRaises(AssertionError):
                self.check(bad)


if __name__ == "__main__":
    unittest.main()
