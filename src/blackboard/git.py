"""Asks git whether it would commit the board. Used only inside a git checkout."""

import os
import subprocess

from .errors import Unhealthy

EXPLANATION = (
    "git would commit {}, so nothing private should be written there. Add it to a .gitignore; "
    "if the project already tracks it, also run: git rm -r --cached on it"
)


def _checkout(path):
    """The nearest folder above `path` that is a git checkout, or None."""
    folder = os.path.dirname(path)
    while not os.path.lexists(os.path.join(folder, ".git")):
        parent = os.path.dirname(folder)
        if parent == folder:
            return None
        folder = parent
    return folder


def would_add(paths):
    """Those of `paths`, all in one folder tree, that git tracks or doesn't ignore."""
    root = _checkout(paths[0])
    if root is None:
        return []
    # A git hook sets GIT_ variables, which would point this at another project.
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env["LC_ALL"] = "C"  # for the message looked for below
    try:
        # Prints the ignored ones. A tracked file is never ignored. The paths need not exist yet.
        result = subprocess.run(
            ["git", "-C", root, "-c", "core.fsmonitor=false", "check-ignore", "-z", "--stdin"],
            input=b"\0".join(map(os.fsencode, paths)) + b"\0",
            capture_output=True,
            env=env,
            timeout=30,
        )
    except FileNotFoundError:
        return []  # no git here, so nothing will be committed from here
    except subprocess.TimeoutExpired:
        raise Unhealthy("git did not answer, so it is not known whether it would commit the board")
    if b"not a git repository" in result.stderr:
        return []  # a .git that isn't one
    if result.returncode not in (0, 1):
        raise Unhealthy("git could not check {}: {}".format(root, os.fsdecode(result.stderr).strip()), path=root)
    ignored = set(result.stdout.split(b"\0"))
    return [path for path in paths if os.fsencode(path) not in ignored]
