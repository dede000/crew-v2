"""Who may do what."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class Role(IntEnum):
    VIEWER = 1
    STAFF = 2
    MANAGER = 3


@dataclass(frozen=True)
class User:
    name: str
    role: Role


class Forbidden(PermissionError):
    pass


def require(user: User, role: Role) -> None:
    if user.role < role:
        raise Forbidden(f"{user.name} needs {role.name.lower()}")
