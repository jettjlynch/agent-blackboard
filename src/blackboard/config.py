"""Where the board lives, and the optional settings file."""

import json
import os
from typing import NamedTuple

from . import COMMAND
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
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as error:
        raise BoardError("cannot read settings file {}: {}".format(path, error))
    if not isinstance(data, dict):
        raise BoardError("settings file {} must hold a JSON object".format(path))
    unknown = sorted(set(data) - set(NUMBERS) - {"board"})
    if unknown:
        raise BoardError("unknown setting in {}: {}".format(path, ", ".join(unknown)))
    return data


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
    elif "board" in data:
        if not isinstance(data["board"], str) or not data["board"]:
            raise BoardError("board in {} must be a path".format(path))
        # A relative path in the file is relative to the project, not the caller.
        board = os.path.join(root, os.path.expanduser(data["board"]))
    else:
        board = os.path.join(root, DATA_DIR, "board.jsonl")
    return Settings(root=root, board=os.path.realpath(board), **values)
