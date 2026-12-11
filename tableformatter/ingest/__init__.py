"""Turn input data into a Table."""
from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from typing import Any

from ..model import Cell, Column, IndexAccessor, Row, Table
from . import registry
from .handlers import ContainerHandler
from .inspectors import ItemInspector
from .registry import register_handler, register_inspector, unregister_handler, unregister_inspector

__all__ = [
    "ContainerHandler",
    "ItemInspector",
    "ingest",
    "register_handler",
    "register_inspector",
    "unregister_handler",
    "unregister_inspector",
]


def ingest(data: Any,
           columns: Sequence[str | Column] | None = None,
           *,
           handlers: Sequence[ContainerHandler] = (),
           inspectors: Sequence[ItemInspector] = ()) -> Table:
    """Build a Table from data, guessing rows and columns unless columns are given.

    Column objects passed in are copied, never modified.
    """
    if isinstance(columns, (str, bytes, bytearray)):
        raise TypeError("columns must be a sequence of headers or Columns, not a single string")
    handler = next((h for h in [*handlers, *registry.HANDLERS] if h.matches(data)), None)
    if handler is None:
        raise TypeError(f"tableformatter cannot ingest {type(data).__name__}")
    extracted = handler.extract(data)
    items = extracted.items

    if columns is not None:
        table_columns = _bind_columns(columns)
    elif extracted.columns is not None:
        table_columns = list(extracted.columns)
    else:
        table_columns = _infer_columns(items, [*inspectors, *registry.INSPECTORS])

    rows = [Row(item, {col: Cell(_accessor(col).get(item)) for col in table_columns}) for item in items]
    return Table(columns=table_columns, rows=rows)


def _bind_columns(columns: Sequence[str | Column]) -> list[Column]:
    bound = []
    for position, spec in enumerate(columns):
        if isinstance(spec, str):
            column = Column(header=spec)
        elif not isinstance(spec, Column):
            raise TypeError(f"columns must be header strings or tableformatter.model.Column objects, not "
                            f"{type(spec).__name__}. The 0.1.x tf.Column() specs work with tf.generate_table().")
        else:
            # Copy the style too, so adjusting the table never changes the caller's column.
            column = dataclasses.replace(spec, style=dataclasses.replace(spec.style))
        if column.accessor is None:
            column.accessor = IndexAccessor(position)
        bound.append(column)
    return bound


def _infer_columns(items: list[Any], inspectors: list[ItemInspector]) -> list[Column]:
    found: dict[Any, Column] = {}  # keyed by accessor, so the first-seen order is kept
    for item in items:
        inspector = next((i for i in inspectors if i.matches(item)), None)
        if inspector is None:
            raise TypeError(f"no inspector for row item of type {type(item).__name__}")
        for column in inspector.columns(item):
            found.setdefault(column.accessor, column)
    return list(found.values())


def _accessor(column: Column):
    assert column.accessor is not None  # bound or inferred columns always have one
    return column.accessor
