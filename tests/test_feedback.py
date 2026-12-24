"""What the tool says when a command did less than it might seem to."""

import json
import os
import unittest

from helpers import ProjectTest


class NotHeldTest(ProjectTest):
    def claim(self, who, item, *extra):
        return self.ok("claim", "--who", who, "--item", item, *extra)

    def age(self, item):
        """Make the claims on `item` long expired."""
        records = [json.loads(line) for line in self.contents(self.board).splitlines()]
        for record in records:
            if record["item"] == item and record["action"] == "claim":
                record.update(ts="2000-01-01T00:00:00Z")
        self.write(self.board, "".join(json.dumps(r) + "\n" for r in records))

    def test_held(self):
        for action in ("done", "release", "handoff"):
            self.claim("alice", action)
            extra = ["--to", "bob"] if action == "handoff" else []
            self.assertTrue(self.json(action, "--who", "alice", "--item", action, *extra)["was_held"])

    def test_mistyped_job(self):
        self.claim("alice", "folder")
        for action, extra in (("done", []), ("release", []), ("handoff", ["--to", "bob"])):
            args = [action, "--who", "alice", "--item", "fodler", *extra]
            self.assertFalse(self.json(*args)["was_held"])
            output = self.ok(*args)
            self.assertIn("Nobody holds fodler. alice still holds: folder.", output)
            self.assertNotIn("OK", output)
        self.assertIn("bob holds nothing.", self.ok("done", "--who", "bob", "--item", "x"))

    def test_expired(self):
        self.claim("alice", "a")
        self.age("a")
        output = self.ok("done", "--who", "alice", "--item", "a")
        self.assertIn("alice's claim on a expired at 2000-01-01T00:30:00Z", output)

    def test_taken_since(self):
        self.claim("alice", "a")
        self.age("a")
        self.claim("bob", "a")
        self.json("done", "--who", "alice", "--item", "a", code=3)
        self.ok("done", "--who", "bob", "--item", "a")
        output = self.ok("done", "--who", "alice", "--item", "a")
        self.assertIn("bob claimed a after alice's claim expired.", output)


class OtherFeedbackTest(ProjectTest):
    def test_since_past_the_end(self):
        self.assertFalse(self.json("since", "--after", "0")["reset"])
        self.ok("note", "--who", "a", "--item", "x", "--note", "n")
        self.assertFalse(self.json("since", "--after", "1")["reset"])
        self.assertTrue(self.json("since", "--after", "2")["reset"])
        self.assertIn("may have been reset", self.ok("since", "--after", "2"))

    def test_check_names_expired_damaged_or_both(self):
        self.ok("claim", "--who", "a", "--item", "x", "--ttl", "1")
        record = json.loads(self.contents(self.board))
        record["ts"] = "2000-01-01T00:00:00Z"
        self.write(self.board, json.dumps(record) + "\n")
        report = self.json("check", code=4)
        self.assertEqual((report["error"], report["problems"]), ("expired", []))
        self.write(self.board, "junk\n", "a")
        report = self.json("check", code=4)
        self.assertEqual((report["error"], report["expired"][0]["item"]), ("damaged", "x"))
        self.assertIn("line 2", report["problems"][0])
        self.assertIn("expired", report["message"])
        self.write(self.board, "junk\n")
        report = self.json("check", code=4)
        self.assertEqual((report["error"], report["expired"]), ("damaged", []))

    def test_claim_prints_full_paths(self):
        folder = os.path.join(self.project, "sub")
        os.makedirs(folder)
        os.makedirs(os.path.join(self.project, ".git"))
        output = self.ok("claim", "--who", "a", "--item", "x", "--file", "..", cwd=folder)
        self.assertIn("\n  locked {}\n".format(self.project), output)

    def test_mistyped_option_is_named(self):
        for args in (["claim", "--whom", "alice"], ["claim", "--whom=alice", "--item", "x"], ["status", "--jsn"]):
            result = self.run_cli(*args)
            self.assertEqual(result.returncode, 2)
            self.assertIn("unknown option " + args[1].split("=")[0], result.stderr)
        self.ok("note", "--who", "a", "--item", "x", "--note", "--not an option")

    def test_send_to_a_name_never_seen(self):
        send = ["send", "--who", "alice", "--to", "bbo", "--note", "hi"]
        self.assertFalse(self.json(*send)["recipient_seen"])
        self.assertIn("bbo hasn't been seen on this board yet", self.ok(*send))
        self.ok("note", "--who", "bob", "--item", "x", "--note", "n")
        for name in ("bob", "alice"):
            who = "alice" if name == "bob" else "bob"
            self.assertTrue(self.json("send", "--who", who, "--to", name, "--note", "hi")["recipient_seen"])


if __name__ == "__main__":
    unittest.main()
