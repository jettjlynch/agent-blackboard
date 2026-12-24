"""Asks git whether it would commit the board. Used only inside a git checkout."""

import os
import subprocess

from .errors import Unhealthy

EXPLANATION = (
    "git would commit {}, so nothing private should be written there. Add it to a .gitignore; "
    "if the project already tracks it, also run: git rm -r --cached on it"
)


NOT_A_CHECKOUT = b"fatal: not a git repository"


def _candidates(path):
    """The folders above `path` that have a .git, nearest first."""
    folder, parent = path, os.path.dirname(path)
    while parent != folder:
        folder, parent = parent, os.path.dirname(parent)
        if os.path.lexists(os.path.join(folder, ".git")):
            yield folder


def would_add(paths):
    """Those of `paths`, all in one folder tree, that git tracks or doesn't ignore."""
    for root in _candidates(paths[0]):
        ignored = _ignored(root, paths)
        if ignored is not None:
            return [path for path in paths if os.fsencode(path) not in ignored]
    return []


def _ignored(root, paths):
    """Those of `paths` that git ignores, as bytes, or None if `root` is not really a checkout."""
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
        return None  # no git here, so nothing will be committed from here
    except subprocess.TimeoutExpired:
        raise Unhealthy("git did not answer, so it is not known whether it would commit the board")
    # Git's own words can quote a file that the project's settings point at, so they are
    # never shown, and only this one exact beginning counts as "not a checkout".
    if result.returncode == 128 and result.stderr.startswith(NOT_A_CHECKOUT):
        return None
    if result.returncode not in (0, 1):
        message = "git could not check {} (exit {}). To see why, run git status there"
        raise Unhealthy(message.format(root, result.returncode), path=root)
    return set(result.stdout.split(b"\0"))
