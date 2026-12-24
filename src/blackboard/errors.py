"""Exit codes and the errors that carry them."""

EXIT_OK = 0
EXIT_CRASH = 1
EXIT_USAGE = 2
EXIT_HELD = 3
EXIT_UNHEALTHY = 4


class BoardError(Exception):
    """An expected failure. `details` are added to the JSON output."""

    code = EXIT_USAGE
    kind = "usage"

    def __init__(self, message, **details):
        super().__init__(message)
        self.details = details


class Held(BoardError):
    """Someone else holds the item or one of the files."""

    code = EXIT_HELD
    kind = "held"


class Unhealthy(BoardError):
    """The board or an inbox cannot be trusted or used."""

    code = EXIT_UNHEALTHY
    kind = "unhealthy"
