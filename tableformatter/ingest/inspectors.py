"""Item inspectors: decide what the columns of a row item are."""
from __future__ import annotations

import sys
from collections.abc import Sequence
from typing import Any, Protocol

from ..model import Column, IndexAccessor


class ItemInspector(Protocol):
    def matches(self, item: Any) -> bool:
        ...

    def columns(self, item: Any) -> list[Column]:
        """The columns this item contributes, each with an accessor."""
        ...


class SequenceInspector:
    """Plain tuples and lists: one column per position, with no header."""

    def matches(self, item: Any) -> bool:
        return isinstance(item, Sequence) and not isinstance(item, (str, bytes))

    def columns(self, item: Any) -> list[Column]:
        return [Column(None, accessor=IndexAccessor(i)) for i in range(len(item))]


class NumpyRowInspector:
    """Rows of a 2-D numpy array: one column per position, with no header."""

    def matches(self, item: Any) -> bool:
        numpy = sys.modules.get("numpy")
        return numpy is not None and isinstance(item, numpy.ndarray) and item.ndim == 1 and item.dtype.names is None

    def columns(self, item: Any) -> list[Column]:
        return [Column(None, accessor=IndexAccessor(i)) for i in range(len(item))]
