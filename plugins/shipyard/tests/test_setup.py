"""sy init, and what a command run before it leaves behind."""
import os, unittest

from flow_case import FlowCase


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


if __name__ == "__main__":
    unittest.main()
