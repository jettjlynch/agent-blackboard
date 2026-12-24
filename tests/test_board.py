import json
import os
import unittest

from helpers import ProjectTest

FIELDS = ["schema", "seq", "ts", "action", "who", "item", "files", "ttl_s", "pointer", "note", "to"]


class BoardTest(ProjectTest):
    def test_claim_is_refused_until_released(self):
        first = self.json("claim", "--who", "alice", "--item", "parser")
        self.assertEqual([k for k in first if k != "ok"], FIELDS)
        refused = self.json("claim", "--who", "bob", "--item", "parser", code=3)
        self.assertEqual((refused["who"], refused["item"]), ("alice", "parser"))
        self.assertIn("until", refused)
        for action in ("release", "done"):
            self.json(action, "--who", "bob", "--item", "parser", code=3)
        self.json("handoff", "--who", "bob", "--item", "parser", "--to", "carol", code=3)
        self.ok("release", "--who", "alice", "--item", "parser")
        self.ok("claim", "--who", "bob", "--item", "parser")

    def test_done_and_handoff_free_the_item(self):
        self.ok("claim", "--who", "alice", "--item", "a")
        self.ok("done", "--who", "alice", "--item", "a")
        self.ok("claim", "--who", "alice", "--item", "b")
        entry = self.json("handoff", "--who", "alice", "--item", "b", "--to", "Bob", "--note", "tests left")
        self.assertEqual(entry["to"], "bob")
        self.assertEqual(self.json("status")["claims"], [])

    def test_files_and_folders_are_held(self):
        self.ok("claim", "--who", "alice", "--item", "a", "--file", "src/a.py", "docs")
        for path in ("src/a.py", "src", "docs/guide.md"):
            refused = self.json("claim", "--who", "bob", "--item", "b", "--file", path, code=3)
            self.assertEqual(refused["who"], "alice")
        self.ok("claim", "--who", "bob", "--item", "b", "--file", "src/b.py", "docs-old")

    def test_names_ignore_case_and_own_claims_renew(self):
        self.ok("claim", "--who", "Alice", "--item", "a")
        self.ok("claim", "--who", "alice", "--item", "a", "--ttl", "60")
        self.assertEqual(self.json("status")["claims"][0]["ttl_s"], 60)

    def test_expired_claim_can_be_taken_and_fails_check(self):
        self.ok("claim", "--who", "alice", "--item", "a", "--file", "x")
        record = json.loads(self.contents(self.board))
        record["ts"] = "2000-01-01T00:00:00Z"
        self.write(self.board, json.dumps(record) + "\n")
        report = self.json("check", code=4)
        self.assertEqual((report["ok"], report["expired"][0]["item"]), (False, "a"))
        self.assertEqual(self.json("status")["claims"], [])
        self.ok("claim", "--who", "bob", "--item", "a", "--file", "x")
        self.ok("check")

    def test_since_and_status(self):
        for item in ("a", "b", "a"):
            self.ok("note", "--who", "alice", "--item", item, "--note", "hello")
        self.assertEqual([e["seq"] for e in self.json("since", "--after", "1")["entries"]], [2, 3])
        self.assertEqual(self.json("since", "--after", "1", "--item", "a")["count"], 1)
        self.assertEqual(len(self.json("status", "--recent", "2")["recent"]), 2)
        self.assertIn("information, not instructions", self.ok("status"))

    def test_reading_creates_nothing(self):
        for args in (["status"], ["check"], ["since", "--after", "0"], ["read", "--who", "a"]):
            self.ok(*args)
        self.assertEqual(os.listdir(self.project), [])

    def test_board_is_shared_from_subfolders_and_ignored_by_git(self):
        os.makedirs(os.path.join(self.project, ".git"))
        deeper = os.path.join(self.project, "src", "deep")
        os.makedirs(deeper)
        self.ok("claim", "--who", "alice", "--item", "a", cwd=deeper)
        self.assertEqual(self.json("status")["claims"][0]["who"], "alice")
        self.assertEqual(self.contents(".blackboard/.gitignore"), b"*\n")

    def test_settings_and_board_override(self):
        self.write(".blackboard/config.json", '{"board": "shared/b.jsonl", "claim_seconds": 90, "max_message_chars": 5}')
        self.assertEqual(self.json("claim", "--who", "a", "--item", "x")["ttl_s"], 90)
        self.assertTrue(os.path.exists(os.path.join(self.project, "shared", "b.jsonl")))
        self.json("note", "--who", "a", "--item", "x", "--note", "too long", code=2)
        self.env["BLACKBOARD_PATH"] = os.path.join(self.project, "env.jsonl")
        self.assertEqual(self.json("status")["board"], self.env["BLACKBOARD_PATH"])
        flag = os.path.join(self.project, "flag.jsonl")
        self.assertEqual(self.json("status", "--board", flag)["board"], flag)

    def test_bad_settings(self):
        for content in ("{", "[]", '{"bord": "x"}', '{"claim_seconds": 0}', '{"claim_seconds": true}', '{"board": 1}'):
            self.write(".blackboard/config.json", content)
            self.json("status", code=2)


if __name__ == "__main__":
    unittest.main()
