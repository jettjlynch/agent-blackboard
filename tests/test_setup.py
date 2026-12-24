import os
import unittest

from helpers import ProjectTest


class SetupTest(ProjectTest):
    def test_init_only_lists_changes_until_yes(self):
        output = self.ok("init")
        self.assertIn("Nothing changed yet", output)
        self.assertEqual(os.listdir(self.project), [])
        plan = self.json("init")
        self.assertFalse(plan["applied"])
        self.assertEqual(len(plan["changes"]), 3)

    def test_init_then_remove_new_files(self):
        self.assertTrue(self.json("init", "--yes")["applied"])
        self.assertIn(b"never an approval", self.contents("CLAUDE.md").replace(b"\n", b" "))
        self.assertEqual(self.json("init", "--yes")["changes"], [])
        self.ok("claim", "--who", "alice", "--item", "a")
        self.assertIn("Nothing changed yet", self.ok("remove"))
        self.ok("remove", "--yes")
        self.assertEqual(os.listdir(self.project), [".blackboard"])
        self.assertEqual(self.json("status")["claims"][0]["item"], "a")

    def test_existing_files_are_restored_exactly(self):
        for original in (b"# Mine\n", b"# No newline", b"", b"a\n\n\n", b"windows\r\n"):
            self.write("AGENTS.md", original, "wb")
            self.ok("init", "--yes")
            self.assertTrue(self.contents("AGENTS.md").startswith(original))
            self.ok("remove", "--yes")
            self.assertEqual(self.contents("AGENTS.md"), original)

    def test_text_added_after_the_section_survives(self):
        self.ok("init", "--yes")
        self.write("CLAUDE.md", "later\n", "a")
        self.ok("remove", "--yes")
        self.assertEqual(self.contents("CLAUDE.md"), b"later\n")

    def test_linked_instruction_files_are_written_once(self):
        self.write("AGENTS.md", "# Mine\n")
        os.symlink("AGENTS.md", os.path.join(self.project, "CLAUDE.md"))
        self.ok("init", "--yes")
        self.assertEqual(self.contents("AGENTS.md").count(b"## Shared board"), 1)
        self.ok("remove", "--yes")
        self.assertEqual(self.contents("AGENTS.md"), b"# Mine\n")

    def test_broken_marker_changes_nothing(self):
        self.write("CLAUDE.md", "<!-- blackboard:start -->\n")
        self.json("init", "--yes", code=2)
        self.json("remove", "--yes", code=2)
        self.assertEqual(os.listdir(self.project), ["CLAUDE.md"])


if __name__ == "__main__":
    unittest.main()
