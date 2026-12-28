"""Golden tests: each fixture folder must render to its saved HTML. Set UPDATE_GOLDEN=1 to save new HTML."""
import json, os, subprocess, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from shipyard import ShipyardError, report, status, store  # noqa: E402

FIXTURES = os.path.join(HERE, "fixtures", "reports")
GOLDEN = os.path.join(HERE, "golden")
GOLDEN_VERSION = "0.0.0"  # fixed, so that a release does not change the golden files


def render(name):
    """Render a fixture. Its progress.json stands in for `sy progress`, which needs a git repo."""
    d = os.path.join(FIXTURES, name)
    with open(os.path.join(d, "progress.json"), encoding="utf-8") as f:
        prog = json.load(f)
    files = {k: store.load(d, k) for k in report.KINDS}
    planned_stale = bool(files["plan-commits"] and store.changed_inputs(d, files["plan-commits"]))
    st = status.stages(files["grill"], files["plan-commits"], planned_stale, files["review"], files["stop"], prog)
    return report.render(files, prog, st)


class Report(unittest.TestCase):
    def check(self, name):
        with mock.patch.object(sys.modules["shipyard.report.render"], "VERSION", GOLDEN_VERSION):
            html = render(name)
        path = os.path.join(GOLDEN, f"{name}.html")
        if os.environ.get("UPDATE_GOLDEN"):
            os.makedirs(GOLDEN, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(html)
        with open(path, encoding="utf-8") as f:
            self.assertEqual(html, f.read(), f"{name}: report changed; check it, then run with UPDATE_GOLDEN=1")

    def test_full(self):
        self.check("full")

    def test_stopped(self):
        self.check("stopped")

    def test_escapes_untrusted_text(self):
        html = render("full")
        self.assertNotIn("<script>alert", html)
        self.assertNotIn("<img src=x", html)

    def test_version_is_the_plugin_version(self):
        with open(os.path.join(HERE, "..", ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            version = json.load(f)["version"]
        self.assertIn(f"<footer>Shipyard {version}. ", render("full"))
        sy_help = subprocess.run([sys.executable, os.path.join(HERE, "..", "scripts", "sy.py"), "--help"],
                                 capture_output=True, text=True, check=True).stdout
        self.assertIn(f"shipyard {version}\n", sy_help)

    def test_no_inline_styles(self):
        with open(os.path.join(os.path.dirname(report.__file__), "render.py"), encoding="utf-8") as f:
            self.assertNotIn("style=", f.read(), "put the style in report.css")

    def test_unknown_schema_is_refused(self):
        with self.assertRaises(ShipyardError):
            store.load(os.path.join(HERE, "fixtures", "bad-schema"), "work")


if __name__ == "__main__":
    unittest.main()
