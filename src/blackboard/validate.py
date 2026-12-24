"""Checks on everything an agent writes, and safe display of what it reads."""

import re
import unicodedata

from .errors import BoardError

MAX_ITEM = 128
MAX_POINTER = 500
MAX_PATH = 4096

NAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")

# Text that looks like a credential is refused. The match is never echoed.
SECRET_PATTERNS = [
    ("private key", r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    ("API key", r"\bsk-(?:ant-|proj-|live-|test-)?[A-Za-z0-9_-]{16,}\b"),
    ("GitHub token", r"\bgh[pousr]_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    ("AWS access key", r"\bAKIA[0-9A-Z]{16}\b"),
    ("Google API key", r"\bAIza[0-9A-Za-z_-]{30,}\b"),
    ("Slack token", r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b"),
    ("bearer token", r"(?i:\bbearer)\s+[A-Za-z0-9._~+/=-]{16,}"),
    ("JWT", r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    (
        "password or key assignment",
        r"(?i:\b(?:api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|password|passwd))"
        r"\s*[:=]\s*['\"]?[A-Za-z0-9._~+/=-]{12,}",
    ),
]


# Invisible, but part of ordinary writing: joined emoji, Persian, Hindi.
JOINERS = "\u200c\u200d"


def _refuse_secrets(label, value):
    value = re.sub("[" + JOINERS + "]", "", value)
    for kind, pattern in SECRET_PATTERNS:
        if re.search(pattern, value):
            raise BoardError("{} looks like it contains a secret ({}); not saved".format(label, kind))


def text(label, value, limit, multiline=False):
    """Return `value` stripped, or raise if it is empty, too long or unsafe."""
    value = value.strip()
    if multiline:
        value = value.replace("\r\n", "\n")
    if not value:
        raise BoardError("{} is empty".format(label))
    if len(value) > limit:
        raise BoardError("{} is longer than {} characters".format(label, limit))
    allowed = "\n\t" + JOINERS if multiline else ""
    for char in value:
        category = unicodedata.category(char)
        if char not in allowed and category in ("Cc", "Cf", "Cs", "Zl", "Zp"):
            raise BoardError("{} contains a line break, or a hidden or control character".format(label))
    _refuse_secrets(label, value)
    return value


def is_name(value):
    """Whether a stored name is one that `name` could have returned."""
    return isinstance(value, str) and NAME_PATTERN.fullmatch(value) is not None


def name(label, value):
    """Agent names are case-insensitive, because they are used as file names."""
    lowered = value.strip().lower()
    if not NAME_PATTERN.fullmatch(lowered):
        raise BoardError(
            "{} must be 1 to 64 letters, digits, dots, dashes or underscores, "
            "starting with a letter or digit".format(label)
        )
    _refuse_secrets(label, value)
    return lowered


def display(value, spacing=False):
    """One terminal-safe line, even if a file was edited by hand.

    With `spacing`, indentation and gaps are kept, for messages that quote code.
    """
    line = str(value).expandtabs(4).rstrip() if spacing else " ".join(str(value).split())
    return "".join(
        "?" if c not in JOINERS and unicodedata.category(c) in ("Cc", "Cs", "Cf", "Zl", "Zp") else c for c in line
    )
