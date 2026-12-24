"""Append-only JSON Lines files, guarded by a lock file beside each one.

Everything here is private to the user (0600 files in 0700 folders), and links
are refused, so a cloned project cannot point the board at another file.
"""

import contextlib
import errno
import fcntl
import json
import os
import stat
import tempfile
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


def open_file(path, flags):
    """A descriptor for `path`, which must be an ordinary file and not a link."""
    try:
        # O_NONBLOCK, so that a named pipe is refused instead of waited for.
        descriptor = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    except OSError as error:
        if error.errno in (errno.ELOOP, errno.EMLINK):
            raise Unhealthy("{} is a link, which is not allowed here".format(path), path=path)
        raise
    if not stat.S_ISREG(os.fstat(descriptor).st_mode):
        os.close(descriptor)
        raise Unhealthy("{} is not an ordinary file".format(path), path=path)
    return descriptor


def read_bytes(path):
    with os.fdopen(open_file(path, os.O_RDONLY), "rb") as handle:
        return handle.read()


def make_folder(path):
    os.makedirs(path, mode=0o700, exist_ok=True)
    if os.path.islink(path):
        raise Unhealthy("{} is a link, which is not allowed here".format(path), path=path)


def write_all(descriptor, data):
    """Add `data` at the end and flush it. After a failure the file is as it was."""
    size = os.fstat(descriptor).st_size
    try:
        while data:
            written = os.write(descriptor, data)
            if not written:
                raise OSError(errno.EIO, "nothing could be written")
            data = data[written:]
        os.fsync(descriptor)
    except BaseException:
        os.ftruncate(descriptor, size)
        raise


def replace(path, data, mode=0o600):
    """Swap in new contents all at once, so a crash leaves the old or the new file."""
    folder = os.path.dirname(path)
    descriptor, temporary = tempfile.mkstemp(prefix=".new-", dir=folder)
    try:
        try:
            os.fchmod(descriptor, mode)
            write_all(descriptor, data)
        finally:
            os.close(descriptor)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise
    descriptor = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


@contextlib.contextmanager
def locked(path, shared=False):
    """Hold the lock for `path`. The lock is released if the process dies."""
    make_folder(os.path.dirname(path))
    descriptor = open_file(path + ".lock", os.O_CREAT | os.O_RDWR)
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
    if not all(os.path.isabs(f) for f in record["files"]):
        return "a file path is not a full path"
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
        data = read_bytes(path)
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
    if not os.path.lexists(path):
        return []
    with locked(path, shared=True):
        return load(path)


def append(path, records, record, after=0):
    """Number `record` after `records`, and after `after`, and write it.

    Call while holding the lock.
    """
    record["seq"] = max(records[-1]["seq"] if records else 0, after) + 1
    data = (json.dumps(record, separators=(",", ":")) + "\n").encode("utf-8")
    descriptor = open_file(path, os.O_CREAT | os.O_WRONLY | os.O_APPEND)
    try:
        write_all(descriptor, data)
    finally:
        os.close(descriptor)
    return record


def ensure_data_dir(settings):
    """Create the project data folder, ignored by git, if the board lives in it."""
    folder = settings.data_dir
    if not settings.board.startswith(folder + os.sep):
        return
    make_folder(folder)
    ignore = os.path.join(folder, ".gitignore")
    if not os.path.lexists(ignore):
        replace(ignore, b"*\n")
