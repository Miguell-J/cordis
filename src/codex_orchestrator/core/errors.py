"""Stable errors for programmatic callers and the CLI."""


class CoreError(Exception):
    """A rejected operation with a stable code and actionable explanation."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")
