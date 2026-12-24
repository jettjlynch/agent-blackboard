"""Append-only JSON Lines files, guarded by a lock file beside each one."""

import contextlib
import fcntl
import json
import os
from datetime import datetime, timedelta, timezone

from . import SCHEMA
from .errors import Unhealthy

ACTIONS = ("claim", "release", "done", "note", "handoff", "send")
FIELDS = ("schema", "seq", "ts", "action", "who", "item", "files", "ttl_s", "pointer", "note", "to")
TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def stamp(moment):
    return moment.strftime(TIME_FORMAT)


def parse_time(value):
    return datetime.strptime(value, TIME_FORMAT).replace(tzinfo=timezone.utc)


def expires(entry):
    return parse_time(entry["ts"]) + timedelta(seconds=entry["ttl_s"])


def entry(action, who, **fields):
    """A record with every field present, in a fixed order."""
    record = dict.fromkeys(FIELDS)
    record.update(schema=SCHEMA, ts=stamp(now()), action=action, who=who, files=[])
    record.update(fields)
    return record


@contextlib.contextmanager
def locked(path, shared=False):
    """Hold the lock for `path`. The lock is released if the process dies."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    descriptor = os.open(path + ".lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def _problem(record, last_seq):
    """Why a stored record is invalid, or None."""
    if not isinstance(record, dict):
        return "not a JSON object"
    if any(field not in record for field in FIELDS):
        return "a field is missing"
    if record["schema"] != SCHEMA:
        return "unknown schema"
    if type(record["seq"]) is not int or record["seq"] <= last_seq:
        return "sequence number is not increasing"
    if record["action"] not in ACTIONS:
        return "unknown action"
    if not isinstance(record["who"], str) or not record["who"]:
        return "no author"
    if record["action"] != "send" and not isinstance(record["item"], str):
        return "no item"
    if not isinstance(record["files"], list) or not all(isinstance(f, str) for f in record["files"]):
        return "files is not a list of paths"
    if any(record[key] is not None and not isinstance(record[key], str) for key in ("item", "pointer", "note", "to")):
        return "a text field is not text"
    try:
        parse_time(record["ts"])
        if record["action"] == "claim":
            if type(record["ttl_s"]) is not int or record["ttl_s"] <= 0:
                return "bad claim length"
            expires(record)
    except (TypeError, ValueError, OverflowError):
        return "bad time"
    return None


def scan(path):
    """The readable records in `path`, and what is wrong with the rest."""
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except FileNotFoundError:
        return [], []
    records, problems, last_seq = [], [], 0
    lines = data.split(b"\n")
    if lines.pop() != b"":
        problems.append("the last line is incomplete")
    for number, line in enumerate(lines, start=1):
        try:
            record = json.loads(line.decode("utf-8"))
        except (ValueError, RecursionError):
            problems.append("line {}: not valid JSON".format(number))
            continue
        problem = _problem(record, last_seq)
        if problem:
            problems.append("line {}: {}".format(number, problem))
            continue
        records.append(record)
        last_seq = record["seq"]
    return records, problems


def load(path):
    """All records in `path`, or raise if any is damaged. Call while holding the lock."""
    records, problems = scan(path)
    if problems:
        raise Unhealthy("{} is damaged ({})".format(path, problems[0]), path=path, problems=problems)
    return records


def read(path):
    """Like `load`, taking the lock. A missing file is empty and nothing is created."""
    if not os.path.exists(path):
        return []
    with locked(path, shared=True):
        return load(path)


def append(path, records, record):
    """Number `record` after `records` and write it. Call while holding the lock."""
    record["seq"] = records[-1]["seq"] + 1 if records else 1
    data = (json.dumps(record, separators=(",", ":")) + "\n").encode("utf-8")
    descriptor = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o600)
    try:
        while data:
            data = data[os.write(descriptor, data):]
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    return record


def ensure_data_dir(settings):
    """Create the project data folder, ignored by git, if the board lives in it."""
    folder = settings.data_dir
    if not settings.board.startswith(folder + os.sep):
        return
    os.makedirs(folder, exist_ok=True)
    ignore = os.path.join(folder, ".gitignore")
    if not os.path.exists(ignore):
        with open(ignore, "w", encoding="utf-8") as handle:
            handle.write("*\n")
