"""Columns from a class definition.

class_info(cls) reads what a class says about itself and turns it into columns:

- declared fields of dataclasses, attrs classes, pydantic models and NamedTuples, in declared order;
- for plain classes, __match_args__ and class-level annotations, then (per instance) public attributes, then
  properties;
- standard signals those libraries already carry (repr=False, pydantic title/description/exclude...);
- tableformatter's own annotations: Annotated[..., tfmt.Col(...)], field metadata under the "tableformatter" key,
  @tfmt.column on a property or a no-argument method, and a __tableformatter__ class attribute.

Nothing here imports attrs or pydantic, and nothing calls user code: a class is only inspected.
"""
from __future__ import annotations

import dataclasses
import functools
import typing
from collections.abc import Callable, Mapping
from typing import Any

from .model import COLUMN_MARK, AttrAccessor, Column, ColumnAlignment, NameAccessor, Nesting, WrapMode

METADATA_KEY = "tableformatter"
_MARK = COLUMN_MARK
_PROTOCOL_KEYS = ("columns", "include", "exclude", "order", "row")
_ROW_KEYS = ("text_color",)


class Col:
    """Column options attached to a field: in Annotated[...], in field metadata, or through @tfmt.column.

    Every option is optional; one left as None is decided by the next source down (standard metadata, then
    guessing). `align` is the horizontal alignment of the cells, and of the header unless `header_align` is given.
    """

    def __init__(self,
                 header: str | None = None,
                 *,
                 formatter: Callable[[Any], str] | None = None,
                 align: ColumnAlignment | None = None,
                 header_align: ColumnAlignment | None = None,
                 width: int | None = None,
                 min_width: int | None = None,
                 wrap_mode: WrapMode | None = None,
                 nesting: Nesting | str | None = None,
                 hidden: bool | None = None,
                 order: float | None = None,
                 description: str | None = None) -> None:
        self.header = header
        self.formatter = formatter
        self.align = align
        self.header_align = header_align
        self.width = width
        self.min_width = min_width
        self.wrap_mode = wrap_mode
        self.nesting = Nesting(nesting) if nesting is not None else None
        self.hidden = hidden
        self.order = order
        self.description = description

    @classmethod
    def of(cls, value: Any) -> Col | None:
        """A Col from a Col, or from a plain dict with the same keys (so a class need not import tableformatter)."""
        if isinstance(value, Col):
            return value
        if isinstance(value, Mapping):
            return cls(**value)
        return None

    def over(self, base: Col | None) -> Col:
        """This Col's options where set, the base's elsewhere."""
        if base is None:
            return self
        merged = Col()
        for name in vars(merged):
            mine = getattr(self, name)
            setattr(merged, name, mine if mine is not None else getattr(base, name))
        return merged

    def __repr__(self) -> str:
        given = ", ".join(f"{name}={value!r}" for name, value in vars(self).items() if value is not None)
        return f"Col({given})"


def column(header: Any = None, **options: Any) -> Any:
    """Mark a property or a no-argument method as a table column.

    @tfmt.column("Area", align=...) goes directly on the function, under @property if there is one. It also works
    bare (@tfmt.column) and above @property. A marked method is the only kind of method guessing will call.
    """
    if callable(header) or isinstance(header, property):
        return _mark(header, Col())  # used bare: @tfmt.column
    col = Col(header, **options)
    return lambda target: _mark(target, col)


def _mark(target: Any, col: Col) -> Any:
    setattr(target.fget if isinstance(target, property) else target, _MARK, col)
    return target


@dataclasses.dataclass
class _Field:
    name: str
    col: Any = None               # tableformatter's own options for it: a Col, or a dict of its options
    standard: Col | None = None   # what standard metadata says
    call: bool = False            # a marked method: the value comes from calling it


@dataclasses.dataclass
class ClassInfo:
    declared: bool
    """The class declares its fields (dataclass, attrs, pydantic, NamedTuple, slots), so instances are not searched."""
    fields: list[Column]
    """Columns for declared fields, __match_args__, class annotations and instance attributes, in order."""
    properties: list[Column]
    """Columns for properties and marked methods."""
    row_color: Any = None
    """A text colour for rows of this class: a string, or a callable taking the row item."""


def class_info(cls: type, standard: bool = True, annotations: bool = True, properties: bool = True,
               instance_names: tuple[str, ...] = ()) -> ClassInfo:
    """What a class says about its columns. Columns are templates to copy.

    The most recently used answers are remembered (see clear_cache()); a class that cannot be hashed is read
    afresh each time.
    """
    try:
        return _class_info(cls, standard, annotations, properties, instance_names)
    except TypeError:
        return _class_info.__wrapped__(cls, standard, annotations, properties, instance_names)


@functools.lru_cache(maxsize=512)
def _class_info(cls: type, standard: bool, annotations: bool, properties: bool,
                instance_names: tuple[str, ...]) -> ClassInfo:
    """class_info, remembered. Bounded, so a program that keeps making classes does not keep them all alive.

    instance_names are the attributes found on one instance: for a class that does not declare its fields, the
    public ones the class did not mention follow the fields it did.
    """
    declared, fields = _declared_fields(cls, standard)
    if not declared:
        mentioned = {field.name for field in fields}
        fields += [_Field(name) for name in instance_names if not name.startswith("_") and name not in mentioned]
    protocol = getattr(cls, "__tableformatter__", None) if annotations else None
    protocol = protocol if isinstance(protocol, Mapping) else {}
    row = protocol.get("row") or {}
    _check_keys(protocol, _PROTOCOL_KEYS, f"{cls.__qualname__}.__tableformatter__")
    if isinstance(row, Mapping):
        _check_keys(row, _ROW_KEYS, f'{cls.__qualname__}.__tableformatter__["row"]')

    markers = _annotated_markers(cls) if annotations else {}
    per_name = protocol.get("columns") or {}
    for field in fields:
        col = None
        for source in (per_name.get(field.name), field.col if annotations else None, markers.get(field.name)):
            try:
                found = Col.of(source)  # least specific first: each later source overrides the ones before
            except TypeError as error:  # a misspelt option: say whose
                raise TypeError(f"column options of {cls.__qualname__}.{field.name}: {error}") from None
            if found is not None:
                col = found.over(col)
        field.col = col

    members = _members(cls, annotations, include_unmarked=properties and not declared)
    known = {field.name for field in fields}
    members = [member for member in members if member.name not in known]

    excluded = frozenset(protocol.get("exclude") or ())
    include = protocol.get("include")
    if include is not None:  # an include list selects and orders fields and members together
        shown_fields, shown_members = _arrange([*fields, *members], include, excluded, None), []
    else:
        shown_fields = _arrange(fields, None, excluded, protocol.get("order"))
        shown_members = _arrange(members, None, excluded, None)

    return ClassInfo(declared=declared,
                     fields=[_column(field) for field in shown_fields],
                     properties=[_column(member) for member in shown_members],
                     row_color=row.get("text_color") if isinstance(row, Mapping) else None)


def _check_keys(given: Mapping, known: tuple[str, ...], where: str) -> None:
    unknown = [key for key in given if key not in known]
    if unknown:
        raise TypeError(f"{where}: unknown key {unknown[0]!r} (the keys are {', '.join(known)})")


def _declared_fields(cls: type, standard: bool) -> tuple[bool, list[_Field]]:
    """The fields a class declares, with what its own (standard) metadata says about each."""
    model_fields = getattr(cls, "model_fields", None)
    if isinstance(model_fields, Mapping) and hasattr(cls, "model_computed_fields"):  # pydantic v2
        fields = [_Field(name, _from_extra(info), _pydantic_standard(info) if standard else None)
                  for name, info in model_fields.items()]
        fields += [_Field(name, _from_extra(info), _pydantic_standard(info) if standard else None)
                   for name, info in cls.model_computed_fields.items()]
        return True, fields
    if dataclasses.is_dataclass(cls):
        return True, [_Field(f.name, f.metadata.get(METADATA_KEY),
                             Col(hidden=True if not f.repr else None, description=getattr(f, "doc", None))
                             if standard else None)
                      for f in dataclasses.fields(cls)]
    attrs_fields = getattr(cls, "__attrs_attrs__", None)
    if attrs_fields is not None:
        return True, [_Field(a.name, a.metadata.get(METADATA_KEY), _attrs_standard(a) if standard else None)
                      for a in attrs_fields]
    tuple_fields = getattr(cls, "_fields", None)
    if isinstance(tuple_fields, tuple) and issubclass(cls, tuple):
        return True, [_Field(name) for name in tuple_fields]

    names: list[str] = []
    slots = [name for klass in reversed(cls.__mro__) for name in _as_names(vars(klass).get("__slots__"))]
    for name in [*(getattr(cls, "__match_args__", None) or ()), *_class_annotations(cls), *slots]:
        if isinstance(name, str) and not name.startswith("_") and name not in names:
            names.append(name)
    has_slots = bool(slots) and not hasattr(cls, "__dict__")
    return has_slots, [_Field(name) for name in names]


def _as_names(slots: Any) -> tuple[str, ...]:
    if slots is None:
        return ()
    return (slots,) if isinstance(slots, str) else tuple(slots)


def _class_annotations(cls: type) -> list[str]:
    """Names annotated at class level across the MRO, base classes first, without ClassVars."""
    names = []
    for klass in reversed(cls.__mro__[:-1]):
        for name, hint in (vars(klass).get("__annotations__") or {}).items():
            text = hint if isinstance(hint, str) else getattr(hint, "__name__", "") or str(hint)
            if "ClassVar" in text or typing.get_origin(hint) is typing.ClassVar:
                continue
            names.append(name)
    return names


def _annotated_markers(cls: type) -> dict[str, Col]:
    """tfmt.Col markers found in Annotated[...] hints. Hints that cannot be resolved are simply skipped."""
    try:
        hints = typing.get_type_hints(cls, include_extras=True)
    except Exception:  # a forward reference to something that does not exist, for example
        hints = {}
        for klass in reversed(cls.__mro__[:-1]):
            hints.update(vars(klass).get("__annotations__") or {})
    markers = {}
    for name, hint in hints.items():
        for extra in getattr(hint, "__metadata__", ()):
            if isinstance(extra, Col):
                markers[name] = extra
    return markers


def _from_extra(info: Any) -> Any:
    extra = getattr(info, "json_schema_extra", None)
    return extra.get(METADATA_KEY) if isinstance(extra, Mapping) else None


def _attrs_standard(attribute: Any) -> Col:
    """A private attrs field (_x) is headed by the name its class takes it under (x)."""
    alias = getattr(attribute, "alias", None)
    public = alias if isinstance(alias, str) and alias != attribute.name else None
    return Col(public, hidden=True if attribute.repr is False else None)


def _pydantic_standard(info: Any) -> Col:
    hidden = getattr(info, "repr", True) is False or getattr(info, "exclude", None) is True
    return Col(getattr(info, "title", None), hidden=True if hidden else None,
               description=getattr(info, "description", None))


def _members(cls: type, annotations: bool, include_unmarked: bool) -> list[_Field]:
    """Properties and marked methods, base classes first. Unmarked properties only when asked for."""
    found: dict[str, _Field] = {}
    for klass in reversed(cls.__mro__[:-1]):
        for name, member in vars(klass).items():
            target = member.fget if isinstance(member, property) else member
            col = getattr(target, _MARK, None) if annotations and callable(target) else None
            if isinstance(member, property):
                if col is not None or (include_unmarked and not name.startswith("_")):
                    found[name] = _Field(name, col)
            elif col is not None:
                found[name] = _Field(name, col, call=True)
            elif name in found:
                del found[name]  # overridden by something that is not a column
    return list(found.values())


def _arrange(fields: list[_Field], include: Any, excluded: frozenset[str], first: Any) -> list[_Field]:
    """Apply hidden/include/exclude and ordering."""
    if include is not None:
        by_name = {field.name: field for field in fields}
        return [by_name[name] for name in include if name in by_name]
    shown = []
    for field in fields:
        hidden = None
        for source in (field.standard, field.col):
            if source is not None and source.hidden is not None:
                hidden = source.hidden
        if not hidden and field.name not in excluded:
            shown.append(field)
    if first:
        rank = {name: position for position, name in enumerate(first)}
        shown.sort(key=lambda field: rank.get(field.name, len(rank)))
    ordered = [field for field in shown if field.col is not None and field.col.order is not None]
    if ordered:
        ordered.sort(key=lambda field: field.col.order)
        shown = ordered + [field for field in shown if field not in ordered]
    return shown


def _column(field: _Field) -> Column:
    col = field.col.over(field.standard) if field.col is not None else field.standard or Col()
    accessor = NameAccessor(field.name) if field.call else AttrAccessor(field.name)
    return Column(col.header if col.header is not None else field.name, accessor=accessor,
                  formatter=col.formatter, width=col.width, min_width=col.min_width, wrap_mode=col.wrap_mode,
                  cell_halign=col.align, header_halign=col.header_align or col.align, nesting=col.nesting,
                  description=col.description)


def clear_cache() -> None:
    """Forget what has been read from classes (after changing a class's annotations at run time)."""
    _class_info.cache_clear()


class_info.cache_info = _class_info.cache_info  # type: ignore[attr-defined]
class_info.cache_clear = _class_info.cache_clear  # type: ignore[attr-defined]
