"""Turn input data into a Table."""
from __future__ import annotations

import copy
import dataclasses
import sys
from collections.abc import Mapping, Sequence
from typing import Any

from .. import describe
from ..model import (
    MISSING,
    CallableAccessor,
    Cell,
    ChainAccessor,
    Column,
    IndexAccessor,
    KeyAccessor,
    LabelAccessor,
    NameAccessor,
    Nesting,
    Row,
    Style,
    Table,
    is_marked_method,
    is_scalar,
)
from . import registry
from .handlers import ContainerHandler, Extracted
from .inspectors import InspectOptions, ItemInspector
from .registry import register_handler, register_inspector, unregister_handler, unregister_inspector

__all__ = [
    "ContainerHandler",
    "Extracted",
    "InspectOptions",
    "ItemInspector",
    "ingest",
    "register_handler",
    "register_inspector",
    "unregister_handler",
    "unregister_inspector",
]


@dataclasses.dataclass(frozen=True)
class IngestOptions:
    """How a table was ingested; kept on the table so nested values are ingested the same way later."""

    sample: int | None = None
    inspect: InspectOptions = dataclasses.field(default_factory=InspectOptions)
    handlers: tuple[ContainerHandler, ...] = ()
    inspectors: tuple[ItemInspector, ...] = ()

    def all_inspectors(self) -> list[ItemInspector]:
        return [inspector.configure(self.inspect) if hasattr(inspector, "configure") else inspector
                for inspector in [*self.inspectors, *registry.INSPECTORS]]


def ingest(data: Any,
           columns: Sequence[str | Column] | None = None,
           *,
           sample: int | None = None,
           properties: bool = True,
           standard_signals: bool = True,
           annotations: bool = True,
           handlers: Sequence[ContainerHandler] = (),
           inspectors: Sequence[ItemInspector] = ()) -> Table:
    """Build a Table from almost any data, guessing rows and columns unless columns are given.

    :param data: a list, tuple, set or generator of rows; a dict; a DataFrame or numpy array; or a single object.
        Rows may be dicts, sequences, dataclasses, attrs classes, pydantic models, namedtuples, plain objects or
        scalars, and need not all be of one kind.
    :param columns: headers or Column objects. A plain name selects the key or attribute of that name on dict
        and object rows, and labels a position on sequence rows. Column objects passed in are copied.
    :param sample: look only at the first N rows to find the columns and measure their widths.
    :param properties: include the properties of plain objects as columns.
    :param standard_signals: read what dataclasses, attrs and pydantic say about fields (repr=False, title...).
    :param annotations: read tableformatter annotations on classes (tfmt.Col, @tfmt.column, __tableformatter__).
    :param handlers: container handlers tried before the registered ones.
    :param inspectors: item inspectors tried before the registered ones.
    """
    if isinstance(columns, (str, bytes, bytearray)):
        raise TypeError("columns must be a sequence of headers or Columns, not a single string")
    options = IngestOptions(sample=sample,
                            inspect=InspectOptions(properties, standard_signals, annotations),
                            handlers=tuple(handlers), inspectors=tuple(inspectors))
    return _ingest(data, columns, options)


def _ingest(data: Any, columns: Sequence[str | Column] | None, options: IngestOptions) -> Table:
    handler = next(h for h in [*options.handlers, *registry.HANDLERS] if h.matches(data))
    extracted = handler.extract(data)
    items = [item.item if isinstance(item, Row) else item for item in extracted.items]  # tfmt.Row wraps one row's item
    sampled = items if options.sample is None else items[:options.sample]
    all_inspectors = options.all_inspectors()

    key_column = Column(None)
    if columns is not None and extracted.columns is not None:
        # The container has columns of its own (a DataFrame's, a dict of lists', a record's key and value).
        columns = list(columns)
        if extracted.keys is not None and columns:
            key_column = _as_column(columns.pop(0))  # the first name given labels the keys
            columns += [column.copy() for column in extracted.columns[len(columns):]]
        columns = _bind_to_container(columns, extracted.columns, by_position=extracted.keys is not None)
    if columns is not None:
        table_columns = _bind_columns(columns, sampled, all_inspectors)
    elif extracted.columns is not None:
        table_columns = [column.copy() for column in extracted.columns]  # handlers may reuse their columns
    else:
        table_columns = _infer_columns(sampled, all_inspectors)
    table_columns = _expand_flattened(table_columns, sampled, all_inspectors)

    rows = build_rows(extracted.items, table_columns, options)

    row_header = extracted.row_header
    if extracted.keys is not None:
        table_columns.insert(0, key_column)
        for row, key in zip(rows, extracted.keys, strict=True):
            row.cells[key_column] = Cell(key)
    return Table(columns=table_columns, rows=rows, row_header=row_header and extracted.keys is not None,
                 sample=options.sample, options=options, fields_in_rows=extracted.fields)


def build_rows(items: Sequence[Any], columns: Sequence[Column], options: IngestOptions) -> list[Row]:
    """Rows for these items under already-bound columns.

    A tfmt.Row among the items carries one row's options: its item is used and its style kept. Row options a
    class declares in __tableformatter__ are applied to rows that have none of their own.
    """
    # A column with no accessor has no cells yet: Row.cell() gives it a missing value when it is asked for.
    accessors = [(column, column.accessor) for column in columns if column.accessor is not None]
    rows = []
    for item in items:
        given = item if isinstance(item, Row) else None
        if given is not None:
            item = given.item
        row = Row.of(item, {column: Cell(accessor.get(item)) for column, accessor in accessors})
        if given is not None:
            row.style = copy.copy(given.style)
        rows.append(row)
    if options.inspect.annotations:
        _apply_class_row_options(rows, options)
    return rows


def _as_column(spec: Any) -> Column:
    if isinstance(spec, str):
        return Column(header=spec)
    if isinstance(spec, Column):
        return spec.copy()
    raise TypeError(f"columns must be header strings or tfmt.Column objects, not {type(spec).__name__}. "
                    f"The 0.1.x (name, options) tuples work with tfmt.generate_table().")


def _bind_to_container(columns: Sequence[Any], own: Sequence[Column], *, by_position: bool) -> list[Column]:
    """Point the columns that only have a name at the container's own columns.

    By label when any name is one of the container's labels (a name that is not is then a blank column);
    otherwise, or when `by_position`, in order.
    """
    bound = [_as_column(spec) for spec in columns]
    unsourced = [column for column in bound
                 if column.accessor is None and column.attrib is None and column.obj_formatter is None]
    labels = {column.header: column for column in own if column.header is not None}
    by_label = not by_position and any(column.header in labels for column in unsourced)
    for position, column in enumerate(bound):
        if not any(column is other for other in unsourced):
            continue
        if by_label:
            source = labels.get(column.header) if column.header is not None else None
            column.accessor = source.accessor if source is not None else KeyAccessor(column.header)
        elif by_position and position < len(own):
            column.accessor = own[position].accessor
    return bound


def _bind_columns(columns: Sequence[str | Column], items: list[Any], inspectors: list[ItemInspector]) -> list[Column]:
    """Give each column asked for a source: an explicit one, or its name or position (see ingest)."""
    bound: list[Column] = []
    unsourced: list[tuple[int, Column]] = []
    for position, spec in enumerate(columns):
        if isinstance(spec, str):
            column = Column(header=spec)
        elif not isinstance(spec, Column):
            raise TypeError(f"columns must be header strings or tfmt.Column objects, not "
                            f"{type(spec).__name__}. The 0.1.x (name, options) tuples work with tfmt.generate_table().")
        else:
            column = spec.copy()  # with its own style, so adjusting the table never changes the caller's column
        if column.accessor is None:
            if column.obj_formatter is not None:
                column.accessor = CallableAccessor(column.obj_formatter)
            elif column.attrib is not None:
                column.accessor = NameAccessor(column.attrib)
            else:
                unsourced.append((position, column))
        bound.append(column)

    names = [column.header for _, column in unsourced if column.header]
    by_name = names_match(names, items)
    for position, column in unsourced:
        if by_name and column.header:
            column.accessor = LabelAccessor(column.header, position, tuple(names))
        else:
            column.accessor = IndexAccessor(position)
    _inherit_class_options(bound, items, inspectors)
    return bound


def names_match(names: Sequence[str], items: Sequence[Any]) -> bool:
    """Is any of these names a key or attribute of a mapping or object row?"""
    if not names:
        return False
    numpy = sys.modules.get("numpy")
    dunder = any(name.startswith("__") for name in names)
    for item in items:
        kind = type(item)
        if (kind is tuple or kind is list) and not dunder:
            continue  # all a plain tuple or list has under an ordinary name is its type's methods
        if isinstance(item, Mapping):
            if any(name in item for name in names):
                return True
        elif is_scalar(item) or (numpy is not None and isinstance(item, numpy.ndarray)):
            continue
        elif any(_has_field(item, name) for name in names):
            return True
    return False


def _has_field(item: Any, name: str) -> bool:
    """Does the row have this attribute as data (not as a method of its type, such as a list's count)?

    A method its class marked with @tfmt.column counts as data.
    """
    if is_marked_method(item, name):
        return True
    try:
        value = getattr(item, name)
    except Exception:
        return False
    return not (callable(value) and getattr(value, "__self__", None) is item) or name in getattr(item, "__dict__", ())


def _inherit_class_options(columns: list[Column], items: list[Any], inspectors: list[ItemInspector]) -> None:
    """A column that names a field takes the options the field's class declares, where the call gave none."""
    named: dict[str, list[Column]] = {}
    for column in columns:
        accessor = column.accessor
        name = getattr(accessor, "name", None)  # any accessor that reads a named field, the 0.1.x ones included
        if isinstance(name, str):
            named.setdefault(name, []).append(column)
    if not named:
        return
    seen: set[type] = set()
    for item in items:
        if type(item) in seen or isinstance(item, Mapping) or is_scalar(item):
            continue
        seen.add(type(item))
        inspector = next((i for i in inspectors if i.matches(item)), None)
        if inspector is None:
            continue
        for template in inspector.columns(item):
            name = getattr(template.accessor, "name", None)
            for column in named.pop(name, ()) if isinstance(name, str) else ():
                column.formatter = column.formatter or template.formatter
                column.nesting = column.nesting or template.nesting
                column.description = column.description or template.description
                column.style = Style.merge(template.style, column.style)
        if not named:
            return


def _infer_columns(items: list[Any], inspectors: list[ItemInspector]) -> list[Column]:
    found: dict[Any, Column] = {}  # keyed by accessor, so the first-seen order is kept
    last: list[Column] | None = None
    unfilled: list[tuple[type, list[Column]]] = []
    for item in items:
        inspector = next((i for i in inspectors if i.matches(item)), None)
        if inspector is None:
            raise TypeError(f"no inspector for row item of type {type(item).__name__}")
        columns = inspector.columns(item)
        if columns is last:
            continue  # the same templates as the previous row: nothing new
        attributes = getattr(item, "__dict__", None)
        if attributes is not None and not attributes:
            unfilled.append((type(item), columns))  # an instance with no attributes (yet): decided below
            continue
        last = columns
        for column in columns:
            if column.accessor not in found:
                found[column.accessor] = column
    if unfilled:
        # Beside instances of its class that do have attributes, an empty one is a blank row, not a text value.
        filled = {type(item) for item in items if getattr(item, "__dict__", None)}
        for kind, columns in unfilled:
            if kind not in filled:
                for column in columns:
                    if column.accessor not in found:
                        found[column.accessor] = column
    return [column.copy() for column in found.values()]


def _expand_flattened(columns: list[Column], items: list[Any], inspectors: list[ItemInspector]) -> list[Column]:
    """Replace each column whose nesting mode is FLATTEN by the columns of its values."""
    if not any(column.nesting is Nesting.FLATTEN for column in columns):
        return columns
    expanded: list[Column] = []
    for column in columns:
        children = child_columns(column, items, inspectors) if column.nesting is Nesting.FLATTEN else None
        expanded.extend(children if children else [column])
    return expanded


def child_columns(column: Column, items: list[Any], inspectors: list[ItemInspector],
                  formatters: Sequence[Mapping[type, Any]] = ()) -> list[Column] | None:
    """The parent.child columns that replace a column when its values are flattened, or None when they cannot be.

    Values that are scalars or sequences are not flattened, and neither is a column a formatter applies to: its
    own, or a type formatter for one of its values.
    """
    from ..formatting import find_formatter  # formatting imports the model, as this module does

    if column.formatter is not None or column.accessor is None:
        return None
    present = [value for value in (column.accessor.get(item) for item in items) if value is not None and value]
    values = [value for value in present if not _is_plain(value)]
    if not values or any(find_formatter(type(value), formatters) is not None for value in values):
        return None
    children = _infer_columns(values, inspectors)
    for child in children:
        child.header = f"{column.header}.{child.header}" if column.header else child.header
        assert column.accessor is not None and child.accessor is not None  # both columns were found by inspectors
        child.accessor = ChainAccessor(column.accessor, child.accessor)
    if len(values) < len(present):
        # Some rows hold a plain value where others hold fields: those stay, in a column with the old header.
        plain = column.copy()
        plain.nesting = None
        plain.accessor = PlainAccessor(column.accessor)
        children.insert(0, plain)
    return children


def _is_plain(value: Any) -> bool:
    """A value flattening leaves alone: it has no fields to become columns."""
    return is_scalar(value) or _is_plain_sequence(value)


@dataclasses.dataclass(frozen=True)
class PlainAccessor:
    """The inner accessor's value when it has no fields of its own; missing when it was flattened into columns."""

    inner: Any

    def get(self, item: Any) -> Any:
        value = self.inner.get(item)
        return value if _is_plain(value) else MISSING


def _is_plain_sequence(value: Any) -> bool:
    return isinstance(value, Sequence) and not hasattr(type(value), "_fields")


def _apply_class_row_options(rows: list[Row], options: IngestOptions) -> None:
    """Row options a class declares in __tableformatter__ (a text colour, fixed or computed per item)."""
    colours: dict[type, Any] = {}
    inspect = options.inspect
    for row in rows:
        kind = type(row.item)
        if kind not in colours:
            declared = getattr(kind, "__tableformatter__", None)
            colours[kind] = describe.class_info(kind, inspect.standard_signals, True, inspect.properties).row_color \
                if isinstance(declared, Mapping) else None
        colour = colours[kind]
        if colour is not None and row.style.text_color is None:
            row.style.text_color = colour(row.item) if callable(colour) else colour

