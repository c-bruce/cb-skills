"""Method blocks in the skills: balanced tags, a heading for each, general bodies, and each method named outside
its block."""
import glob
import os
import re
import unittest

SKILLS = os.path.join(os.path.dirname(__file__), "..", "skills")
OPEN = re.compile(r'<method name="([a-z-]+)">')
LEAK = re.compile(r"shipyard|\bsy\b|\.json\b|\bgrill\b|\bplan entry\b", re.I)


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

    def test_skills(self):
        names = set()
        for path in sorted(glob.glob(os.path.join(SKILLS, "*", "*.md"))):
            with open(path, encoding="utf-8") as f, self.subTest(path=os.path.relpath(path, SKILLS)):
                names |= set(self.check(f.read()))
        self.assertEqual(names, {"commit-planning", "red-green-refactor", "fix-loop", "code-review"})

    def test_rejects_bad_blocks(self):
        ok = 'Plan as the `x` method says.\n\n### x\n\n<method name="x">\n\nRead the specification.\n\n</method>\n'
        self.check(ok)
        for bad in (ok.replace("specification", "grill.json"),
                    ok.replace("specification", "Shipyard docs"),
                    ok.replace("`x` method", "x"),
                    ok.replace("</method>\n", ""),
                    ok.replace('<method name="x">', 'Text <method name="x">'),
                    ok.replace("### x", "### y")):
            with self.subTest(bad=bad), self.assertRaises(AssertionError):
                self.check(bad)


if __name__ == "__main__":
    unittest.main()
