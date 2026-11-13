"""The four CoreOps roles."""

from enum import StrEnum


class Role(StrEnum):
    EXEC = "exec"
    ANALYST = "analyst"
    SUPPORT = "support"
    ADMIN = "admin"
