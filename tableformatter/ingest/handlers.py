"""Container handlers: decide what the rows of an input are."""
from __future__ import annotations

import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from ..model import Column, IndexAccessor


@dataclass
class Extracted:
    """What a container handler found: the row items and, when the container names them, the columns."""

    items: list[Any]
    columns: list[Column] | None = None


class ContainerHandler(Protocol):
    def matches(self, data: Any) -> bool:
        """Cheap check: is this input a shape this handler understands?"""
        ...

    def extract(self, data: Any) -> Extracted:
        """Return the row items, and the columns if the container knows them. One-shot iterables are read here, once."""
        ...


class IterableHandler:
    """Any iterable of row items. Strings, bytes and mappings are not treated as rows."""

    def matches(self, data: Any) -> bool:
        return isinstance(data, Iterable) and not isinstance(data, (str, bytes, bytearray, Mapping))

    def extract(self, data: Any) -> Extracted:
        return Extracted(list(data))


class DictOfColumnsHandler:
    """A mapping of column name to equal-length lists or tuples: one row per position (the 0.1.x dict input)."""

    def matches(self, data: Any) -> bool:
        if not isinstance(data, Mapping):
            return False
        values = list(data.values())
        if not all(isinstance(value, (list, tuple)) for value in values):
            return False
        return len({len(value) for value in values}) <= 1

    def extract(self, data: Any) -> Extracted:
        columns = [Column(str(key), accessor=IndexAccessor(i)) for i, key in enumerate(data)]
        return Extracted(list(zip(*data.values(), strict=True)), columns)


class DataFrameHandler:
    """pandas DataFrames: their column labels become headers. The index is not shown, as in 0.1.x."""

    def matches(self, data: Any) -> bool:
        pandas = sys.modules.get("pandas")  # never import pandas just to check
        return pandas is not None and isinstance(data, pandas.DataFrame)

    def extract(self, data: Any) -> Extracted:
        columns = [Column(str(label), accessor=IndexAccessor(i)) for i, label in enumerate(data.columns)]
        return Extracted(list(data.itertuples(index=False, name=None)), columns)


class StructuredArrayHandler:
    """numpy structured and record arrays: their field names become headers."""

    def matches(self, data: Any) -> bool:
        numpy = sys.modules.get("numpy")  # never import numpy just to check
        return (numpy is not None and isinstance(data, numpy.ndarray) and data.dtype.names is not None
                and data.ndim == 1)

    def extract(self, data: Any) -> Extracted:
        columns = [Column(name, accessor=IndexAccessor(i)) for i, name in enumerate(data.dtype.names)]
        return Extracted(list(data), columns)
