"""Turn input data into a Table."""
from __future__ import annotations

import copy
from collections.abc import Sequence
from typing import Any

from ..model import CallableAccessor, Cell, Column, IndexAccessor, NameAccessor, Row, Table
from . import registry
from .handlers import ContainerHandler, Extracted
from .inspectors import ItemInspector
from .registry import register_handler, register_inspector, unregister_handler, unregister_inspector

__all__ = [
    "ContainerHandler",
    "Extracted",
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
    # A tf.Row among the data carries one row's options: take its item and keep its style.
    given = [item if type(item) is Row else None for item in extracted.items]
    items = [item if row is None else row.item for item, row in zip(extracted.items, given, strict=True)]

    if columns is not None:
        table_columns = _bind_columns(columns)
    elif extracted.columns is not None:
        table_columns = [column.copy() for column in extracted.columns]  # handlers may reuse their columns
    else:
        table_columns = _infer_columns(items, [*inspectors, *registry.INSPECTORS])

    rows = [Row.of(item, {col: Cell(_accessor(col).get(item)) for col in table_columns}) for item in items]
    for row, source in zip(rows, given, strict=True):
        if source is not None:
            row.style = copy.copy(source.style)
    return Table(columns=table_columns, rows=rows)


def _bind_columns(columns: Sequence[str | Column]) -> list[Column]:
    bound = []
    for position, spec in enumerate(columns):
        if isinstance(spec, str):
            column = Column(header=spec)
        elif not isinstance(spec, Column):
            raise TypeError(f"columns must be header strings or tableformatter.model.Column objects, not "
                            f"{type(spec).__name__}. The 0.1.x (name, options) tuples work with tf.generate_table().")
        else:
            column = spec.copy()  # with its own style, so adjusting the table never changes the caller's column
        if column.accessor is None:
            if column.obj_formatter is not None:
                column.accessor = CallableAccessor(column.obj_formatter)
            elif column.attrib is not None:
                column.accessor = NameAccessor(column.attrib)
            else:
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
