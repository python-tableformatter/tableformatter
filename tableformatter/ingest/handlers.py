"""Container handlers: decide what the rows of an input are."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Protocol


class ContainerHandler(Protocol):
    def matches(self, data: Any) -> bool:
        """Cheap check: is this input a shape this handler understands?"""
        ...

    def items(self, data: Any) -> list[Any]:
        """Return the row items. One-shot iterables are consumed here, once."""
        ...


class IterableHandler:
    """Any iterable of row items. Strings, bytes and mappings are not treated as rows."""

    def matches(self, data: Any) -> bool:
        return isinstance(data, Iterable) and not isinstance(data, (str, bytes, bytearray, Mapping))

    def items(self, data: Any) -> list[Any]:
        return list(data)
