"""Bad input, damaged files and each exit code."""

import contextlib
import io
import json
import os
import sys
import unittest
from unittest import mock

from helpers import SOURCE, ProjectTest

sys.path.insert(0, SOURCE)

from blackboard import cli  # noqa: E402

CLAIM = ["claim", "--who", "alice", "--item", "a"]


class BadInputTest(ProjectTest):
    def test_usage_errors_exit_2_and_write_nothing(self):
        # Built from parts so that scanners do not mistake it for a real key.
        key = "AKIA" + "ABCDEFGHIJKLMNOP"
        cases = [
            [],
            ["clame"],
            ["claim"],
            ["claim", "--wh", "alice", "--item", "a"],
            ["claim", "--who", "../x", "--item", "a"],
            ["claim", "--who", "a b", "--item", "a"],
            ["claim", "--who", "alice", "--item", "  "],
            ["claim", "--who", "alice", "--item", "a\nb"],
            ["claim", "--who", "alice", "--item", "x" * 129],
            CLAIM + ["--ttl", "0"],
            CLAIM + ["--ttl", "86401"],
            CLAIM + ["--ttl", "soon"],
            CLAIM + ["--file", ""],
            CLAIM + ["--note", "key " + key],
            CLAIM + ["--pointer", "x" * 501],
            ["note", "--who", "alice", "--item", "a"],
            ["note", "--who", "alice", "--item", "a", "--note", "\x1b[31mred"],
            ["note", "--who", "alice", "--item", "a", "--note", "x" * 2001],
            ["handoff", "--who", "alice", "--item", "a"],
            ["send", "--who", "alice", "--to", "alice", "--note", "me"],
            ["send", "--who", "alice", "--to", "bob"],
            ["read", "--who", "/etc/passwd"],
            ["since"],
            ["since", "--after", "-1"],
            ["status", "--recent", "-1"],
        ]
        for case in cases:
            result = self.run_cli(*case)
            self.assertEqual(result.returncode, 2, "{}: {}".format(case, result.stderr))
            self.assertNotIn(key, result.stdout + result.stderr)
            self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(os.listdir(self.project), [])

    def test_usage_error_in_json(self):
        self.assertEqual(self.json("clame", code=2)["error"], "usage")

    def test_every_command_takes_json(self):
        commands = [
            CLAIM,
            ["note", "--who", "alice", "--item", "a", "--note", "n"],
            ["handoff", "--who", "alice", "--item", "a", "--to", "bob"],
            ["release", "--who", "alice", "--item", "a"],
            ["done", "--who", "alice", "--item", "a"],
            ["send", "--who", "alice", "--to", "bob", "--note", "n"],
            ["read", "--who", "bob"],
            ["status"],
            ["since", "--after", "0"],
            ["check"],
            ["version"],
            ["init"],
            ["remove"],
        ]
        for command in commands:
            payload = self.json(*command)
            self.assertEqual((payload["schema"], payload["ok"]), (1, True), command)


class DamageTest(ProjectTest):
    def assert_unhealthy(self):
        before = self.contents(self.board)
        for command in (["check"], ["status"], ["since", "--after", "0"], CLAIM):
            kind = "damaged" if command == ["check"] else "unhealthy"
            self.assertEqual(self.json(*command, code=4)["error"], kind, command)
        self.assertEqual(self.contents(self.board), before)

    def test_damaged_board(self):
        self.ok(*CLAIM)
        good = self.contents(self.board).decode()
        record = json.loads(good)
        damaged = [
            good + "not json\n",
            good + good,
            good[:-1],
            good + "[]\n",
            json.dumps(dict(record, action="steal")) + "\n",
            json.dumps(dict(record, ts="yesterday")) + "\n",
            json.dumps(dict(record, ttl_s=10**20)) + "\n",
            json.dumps(dict(record, files=[1])) + "\n",
            json.dumps({"seq": 1}) + "\n",
        ]
        for content in damaged:
            self.write(self.board, content)
            self.assert_unhealthy()
        self.write(self.board, b"\xff\xfe\n", "wb")
        self.assert_unhealthy()

    def test_damaged_inbox(self):
        self.ok("send", "--who", "alice", "--to", "bob", "--note", "n")
        self.ok("read", "--who", "bob")
        marker = self.write(".blackboard/board.inbox/bob.read", "junk")
        self.json("read", "--who", "bob", code=4)
        self.json("check", code=4)
        os.remove(marker)
        self.write(".blackboard/board.inbox/bob.jsonl", "junk\n", "a")
        self.json("check", code=4)
        self.json("send", "--who", "alice", "--to", "bob", "--note", "n", code=4)

    def test_board_that_cannot_be_opened(self):
        os.makedirs(self.board)
        self.json("status", code=4)


class CrashTest(ProjectTest):
    def test_unexpected_error_exits_1(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.config, "load", side_effect=RuntimeError("boom")):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(["status", "--json"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out.getvalue())["error"], "crash")


if __name__ == "__main__":
    unittest.main()
