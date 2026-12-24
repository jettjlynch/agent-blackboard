"""Run the command line in a temporary project."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SOURCE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")

# Waits for stdin to close, so that many processes can be started together.
# Each argument is a JSON list of command line arguments, run in order.
GATED = """
import json, sys
from blackboard.cli import main
sys.stdin.read()
sys.exit(max(main(json.loads(command)) for command in sys.argv[1:]))
"""


class ProjectTest(unittest.TestCase):
    def setUp(self):
        self.project = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.project)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("BLACKBOARD")}
        self.env.update(PYTHONPATH=SOURCE, PYTHONDONTWRITEBYTECODE="1")
        self.board = os.path.join(self.project, ".blackboard", "board.jsonl")

    def run_cli(self, *args, cwd=None):
        return subprocess.run(
            [sys.executable, "-m", "blackboard", *args],
            cwd=cwd or self.project,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def ok(self, *args, **kwargs):
        result = self.run_cli(*args, **kwargs)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def json(self, *args, code=0, **kwargs):
        result = self.run_cli(*args, "--json", **kwargs)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def together(self, command_lists):
        """Start one process per list, release them at once, return exit codes."""
        processes = [
            subprocess.Popen(
                [sys.executable, "-c", GATED, *map(json.dumps, commands)],
                cwd=self.project,
                env=self.env,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            for commands in command_lists
        ]
        for process in processes:
            process.stdin.close()
        return [process.wait(timeout=120) for process in processes]

    def write(self, path, content, mode="w"):
        full = os.path.join(self.project, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, mode) as handle:
            handle.write(content)
        return full

    def contents(self, path):
        with open(os.path.join(self.project, path), "rb") as handle:
            return handle.read()
