"""Claims, releases, notes and handoffs on the shared board."""

import os
import sys

from . import store
from .errors import Held


def _fold(path):
    # macOS file names are normally case-insensitive.
    return path.casefold() if sys.platform == "darwin" else path


def overlaps(first, second):
    """True if the two paths are the same, or one is a folder holding the other."""
    first, second = _fold(first), _fold(second)
    return os.path.commonpath([first, second]) in (first, second)


def claims(records, moment):
    """Replay the board. Returns (held, expired), each a list of claim records."""
    open_claims = {}
    for record in records:
        action, item = record["action"], record["item"]
        if action == "claim":
            open_claims[item] = record
        elif action in ("release", "done", "handoff") and item in open_claims:
            holder = open_claims[item]
            if holder["who"] == record["who"] or store.expires(holder) <= store.parse_time(record["ts"]):
                del open_claims[item]
    held, expired = [], []
    for record in open_claims.values():
        until = store.expires(record)
        view = dict(record, until=store.stamp(until))
        (held if until > moment else expired).append(view)
    return held, expired


def _refuse_if_held(record, held):
    """Raise if another agent holds what `record` wants to change."""
    for claim in held:
        if claim["who"] == record["who"]:
            continue
        clash = None
        if claim["item"] != record["item"]:
            clash = next(
                (mine for mine in record["files"] for theirs in claim["files"] if overlaps(mine, theirs)),
                None,
            )
            if clash is None:
                continue
        what = "{} (part of item {})".format(clash, claim["item"]) if clash else "item " + claim["item"]
        raise Held(
            "{} is held by {} until {}".format(what, claim["who"], claim["until"]),
            item=claim["item"],
            who=claim["who"],
            until=claim["until"],
            file=clash,
        )


def write(settings, record):
    """Append one board record, unless someone else holds the item or a file."""
    store.ensure_data_dir(settings)
    with store.locked(settings.board):
        records = store.load(settings.board)
        # A note never changes who holds what, so anyone may add one.
        if record["action"] != "note":
            held, _ = claims(records, store.now())
            _refuse_if_held(record, held)
        return store.append(settings.board, records, record)


def snapshot(settings):
    """Every record, then the held and expired claims."""
    records = store.read(settings.board)
    held, expired = claims(records, store.now())
    return records, held, expired
