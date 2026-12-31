"""sy init, and what a command run before it leaves behind."""
import os, unittest

from flow_case import FIX, FlowCase

NOT_SET_UP = "work.json does not exist; run sy init --issue 10 first"


class Setup(FlowCase):
    def leave_folder(self):
        """The untracked issue folder that a command run before setup left, in versions before 1.17.2."""
        os.makedirs(self.d)
        self.write(os.path.join(self.d, ".lock"), "")
        self.assertEqual(self.git("status", "--porcelain"), "?? .shipyard/")

    def test_init_with_a_leftover_folder(self):
        self.leave_folder()
        self.sy("init", "--issue", "10", "--check", "test=make test")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_input_with_a_leftover_folder(self):
        self.leave_folder()
        self.assertIn(NOT_SET_UP, self.sy("input", "plan-commits", "--issue", "10", ok=False))

    def test_commands_before_setup_leave_no_files(self):
        """Every command that takes the lock, except init."""
        def check(error, run, *args):
            with self.subTest(args=args):
                self.assertIn(error, run(*args, ok=False))
                self.assertEqual(self.git("status", "--porcelain"), "")
        for args in (["put", "plan-commits", os.path.join(FIX, "plan-commits.json")],
                     ["put", "review", os.path.join(FIX, "review.json")],
                     ["progress"],
                     ["stop", "--reason", "x"],
                     ["stop", "--clear", "--answer", "x"],
                     ["resolve", "R1", "--accepted", "--reason", "x"],
                     ["approve", "plan-commits"],
                     ["start-over"],
                     ["input", "plan-commits"]):
            check(NOT_SET_UP, self.sy, *args, "--issue", "10")
        check(NOT_SET_UP, self.record)
        # These two fail in their begin function, before the lock.
        check("this needs plan-commits.json", self.sy, "input", "implement", "--issue", "10")
        check("work.json does not exist for this issue", self.sy, "input", "review", "--issue", "10")
        self.sy("init", "--issue", "10", "--check", "test=make test")  # each failure left the repo as it was


if __name__ == "__main__":
    unittest.main()
