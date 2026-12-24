"""Claims, releases, notes and handoffs on the shared board."""

import os
import sys

from . import store, validate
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
        item = validate.display(claim["item"])
        what = "{} (part of item {})".format(validate.display(clash), item) if clash else "item " + item
        raise Held(
            "{} is held by {} until {}".format(what, claim["who"], claim["until"]),
            item=claim["item"],
            who=claim["who"],
            until=claim["until"],
            file=clash,
        )


def holding(records, record):
    """For a release, done or handoff: did the author hold the item?

    Returns (was_held, explanation). The explanation is None if they did.
    """
    who, item = record["who"], record["item"]
    moment = store.parse_time(record["ts"])
    mine, taken_by = None, None  # the author's open claim, and who claimed over it
    for earlier in records:
        if earlier["item"] != item or earlier["action"] == "note":
            continue
        if earlier["who"] == who:
            mine = earlier if earlier["action"] == "claim" else None
            taken_by = None
        elif mine and earlier["action"] == "claim":
            taken_by = earlier["who"]

    held, expired = claims(records, moment)
    if any(c["item"] == item and c["who"] == who for c in held):
        return True, None
    if taken_by:
        return False, "{} claimed {} after {}'s claim expired.".format(taken_by, item, who)
    for claim in expired:
        if claim["item"] == item:
            return False, "{}'s claim on {} expired at {}. It is now closed.".format(
                claim["who"], item, claim["until"]
            )
    others = ", ".join(c["item"] for c in held if c["who"] == who)
    still = "{} still holds: {}".format(who, others) if others else "{} holds nothing".format(who)
    return False, "Nobody holds {}. {}.".format(item, still)


def write(settings, record):
    """Append one board record, unless someone else holds the item or a file.

    Returns the record and the records that were there before it.
    """
    store.ensure_private(settings)
    with store.locked(settings.board):
        records = store.load(settings.board)
        # Stamped after waiting for the lock, so entries are in time order.
        moment = store.now()
        record["ts"] = store.stamp(moment)
        # A note never changes who holds what, so anyone may add one.
        if record["action"] != "note":
            held, _ = claims(records, moment)
            _refuse_if_held(record, held)
        return store.append(settings.board, records, record), records


def snapshot(settings):
    """Every record, then the held and expired claims."""
    records = store.read(settings.board)
    held, expired = claims(records, store.now())
    return records, held, expired
