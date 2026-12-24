"""Where the board lives, and the optional settings file."""

import json
import os
from typing import NamedTuple

from . import COMMAND, store
from .errors import BoardError

DATA_DIR = "." + COMMAND
PATH_VARIABLE = COMMAND.upper() + "_PATH"
MAX_CLAIM_SECONDS = 86400

# name: (default, highest allowed value)
NUMBERS = {
    "claim_seconds": (1800, MAX_CLAIM_SECONDS),
    "max_message_chars": (2000, 100000),
}


class Settings(NamedTuple):
    root: str
    board: str
    claim_seconds: int
    max_message_chars: int

    @property
    def data_dir(self):
        return os.path.join(self.root, DATA_DIR)

    @property
    def inbox_dir(self):
        return os.path.splitext(self.board)[0] + ".inbox"


def find_root(start):
    """The nearest folder upwards that has a board or is a git checkout, else `start`."""
    start = os.path.realpath(start)
    folder = start
    while True:
        if os.path.isdir(os.path.join(folder, DATA_DIR)) or os.path.exists(os.path.join(folder, ".git")):
            return folder
        parent = os.path.dirname(folder)
        if parent == folder:
            return start
        folder = parent


def _read_file(path):
    if not os.path.lexists(path):
        return {}
    try:
        data = json.loads(store.read_bytes(path).decode("utf-8"))
    except (OSError, ValueError) as error:
        raise BoardError("cannot read settings file {}: {}".format(path, error))
    if not isinstance(data, dict):
        raise BoardError("settings file {} must hold a JSON object".format(path))
    unknown = sorted(set(data) - set(NUMBERS) - {"board"})
    if unknown:
        raise BoardError("unknown setting in {}: {}".format(path, ", ".join(unknown)))
    return data


def inside(root, path):
    """Whether `path`, once links are followed, is in the project folder."""
    root = os.path.realpath(root)
    return os.path.commonpath([root, os.path.realpath(path)]) == root


def load(board_flag=None):
    """The board path comes from --board, then the variable, the file, the default."""
    root = find_root(os.getcwd())
    path = os.path.join(root, DATA_DIR, "config.json")
    data = _read_file(path)

    values = {}
    for key, (default, highest) in NUMBERS.items():
        value = data.get(key, default)
        if type(value) is not int or not 1 <= value <= highest:
            raise BoardError("{} in {} must be a whole number from 1 to {}".format(key, path, highest))
        values[key] = value

    board = board_flag or os.environ.get(PATH_VARIABLE)
    if board:
        board = os.path.expanduser(board)
    else:
        board = data.get("board", os.path.join(DATA_DIR, "board.jsonl"))
        if not isinstance(board, str) or not board:
            raise BoardError("board in {} must be a path".format(path))
        # The file may have come with a cloned project, so it cannot choose a
        # place outside it. Only the user can, with the flag or the variable.
        if os.path.isabs(board) or board.startswith("~") or not inside(root, os.path.join(root, board)):
            raise BoardError(
                "the board must be inside the project ({}). To keep it elsewhere, use --board or {}".format(
                    root, PATH_VARIABLE
                )
            )
        board = os.path.join(root, board)
    board = os.path.realpath(board)
    # Two boards can then never share an inbox, and no other file is written to by mistake.
    if not board.endswith(".jsonl"):
        raise BoardError("the board file must end in .jsonl: {}".format(board))
    return Settings(root=root, board=board, **values)
