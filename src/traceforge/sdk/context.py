"""Helpers for carrying trace context across threads and asyncio tasks."""

from __future__ import annotations

from collections.abc import Callable
from contextvars import copy_context
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def bind_context[**P, R](fn: Callable[P, R]) -> Callable[P, R]:
    """Return a wrapper that runs fn inside a copy of the current context."""
    ctx = copy_context()

    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        return ctx.run(fn, *args, **kwargs)

    return wrapper
