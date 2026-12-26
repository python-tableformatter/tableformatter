# tableformatter 2.0 Slices 6–8: Guessing, Self-Describing Classes, Type Formatters and Nesting — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** `tf.ingest(anything)` and `tf.generate_table(anything)` make a sensible table with no configuration;
classes can describe their own columns; values are formatted by type; nested values can be flattened into
columns or drawn as tables inside cells.

**Architecture:** Container handlers decide the rows (and, for dicts, a key column); item inspectors decide the
columns of each row and are merged across rows by accessor. One function, `describe.class_columns(cls)`, turns a
class into its columns from standard metadata and tableformatter annotations; the dataclass, attrs, pydantic,
NamedTuple and plain-object inspectors all use it. Formatting is one resolver used by every renderer:
column formatter, table type formatters, global type formatters, nesting, `str()`.

**Spec:** `docs/superpowers/specs/2026-12-08-v2-design.md` (Ingestion, Self-describing classes, Value
formatting, Compatibility break).

## Global Constraints

- Python ≥3.10; `wcwidth` only; pandas, numpy, attrs, pydantic and Rich are looked up in `sys.modules`, never
  imported by the package.
- Guessing has no side effects: it never calls methods. Property getters are read only for included columns;
  their exceptions render blank.
- A 0.1.x call with explicit columns draws the same table, except the listed break: plain column names select
  keys/attributes on mapping and object rows when any name matches.
- Existing tests pass unmodified except `tests/test_data_types.py::test_iterable_of_dicts` (rewritten).
- Speed guard holds. All work on `v2`. Tackdown: TF-8 (Tasks 1–2), TF-9 (Task 3), TF-10 (Tasks 4–5).

## Review Focus

1. **A single record passed as the data** (a dataclass instance, a namedtuple, a pydantic model — the last two
   are iterable): one row with its fields as columns, not a row per field. Test: Task 1
   `test_single_record_is_one_row`.
2. **Rows of mixed kinds** (dicts and objects with the same names, plus a scalar): one column per name, shared;
   the scalar gets its own column and blanks elsewhere. Test: Task 1 `test_mixed_rows_share_columns_by_name`.
3. **A property that raises during guessing:** blank cell, no crash; `properties=False` leaves properties out.
   Test: Task 1 `test_guessed_property_errors_are_blank`.
4. **A class whose type hints cannot be resolved** (forward reference to a missing name): columns still come
   from the raw annotations; no exception. Test: Task 3 `test_unresolvable_hints_do_not_break_guessing`.
5. **Nested tables several levels deep and a value that refers to itself:** depth is bounded by the option, so
   a self-referencing structure cannot recurse forever. Test: Task 5 `test_nested_depth_is_bounded`.

---

### Task 1: Handlers and inspectors for every input shape (TF-8)

**Files:** `tableformatter/model.py`, `tableformatter/ingest/{__init__,handlers,inspectors,registry}.py`;
tests `tests/v2/test_guessing.py`.

**Interfaces — produces:**
- Accessors (model): `KeyAccessor(key)` (mapping key, any hashable); `AttrAccessor(name)` for guessed columns
  (mapping key, else attribute; never calls; a bound method of the item or any exception is `MISSING`);
  `ScalarAccessor()` (the item itself when it is a scalar, else `MISSING`).
- `Extracted(items, columns=None, keys=None, row_header=False)`: `keys` adds a leading key column.
- Handlers, in order: `DataFrameHandler`, `StructuredArrayHandler`, `MappingHandler` (all values lists/tuples of
  equal length → columns; all values scalars → key/value rows with the key column as row header and no header
  row; otherwise one row per key with the key first), `RecordHandler` (a single dataclass/attrs/pydantic/
  namedtuple instance → one row), `IterableHandler`, `ObjectHandler` (anything else → one row).
- Inspectors, in order: `ScalarInspector`, `MappingInspector`, `RecordInspector` (dataclass, attrs, pydantic,
  namedtuple: declared fields in order), `NumpyRowInspector`, `SequenceInspector`, `ObjectInspector` (slots or
  public instance attributes, then properties; never methods).
- `ingest(data, columns=None, *, sample=None, properties=True, handlers=(), inspectors=())`. Columns are the
  union over the inspected rows in first-seen order. `sample=N` inspects only the first N rows and sets
  `Table.sample`.
- `Table.sample: int | None`: the layout measures widths on the first N rows only; later, wider cells wrap to
  the frozen width with the column's wrap mode.

### Task 2: Columns by name; `generate_table` shares the guessing (TF-8)

**Files:** `tableformatter/ingest/__init__.py`, `tableformatter/compat.py`, `tests/conftest.py`,
`tests/test_data_types.py` (one test rewritten), tests `tests/v2/test_guessing.py`, `tests/v2/test_compat.py`.

**Interfaces — produces:**
- `ingest` with string column names: when any name matches a key or attribute of a mapping or object row, each
  name selects that key/attribute on such rows and is a positional label on sequence rows; when none match, all
  are positional labels.
- `compat.legacy_table` with no columns calls `ingest` (shared guessing), then applies `row_tagger`. With plain
  names and `use_attribs` false it applies the same by-name rule.
- conftest compares with the 0.1.x oracle only for calls that give columns.

### Task 3: Self-describing classes (TF-9)

**Files:** create `tableformatter/describe.py`; modify `tableformatter/ingest/inspectors.py`, `model.py`,
`__init__.py`; tests `tests/v2/test_describe.py`.

**Interfaces — produces:**
- `tf.Col(header=None, *, formatter=None, align=None, header_align=None, width=None, min_width=None,
  wrap_mode=None, nesting=None, hidden=None, order=None, description=None)`; the dict form uses the same keys.
- `@tf.column(header=None, **same options)` on a property or a no-argument method.
- `__tableformatter__` class attribute, a dict: `include` (only these, in this order), `order` (these first),
  `exclude`, `columns` ({name: options}), `row` ({"text_color": str or callable(item)}).
- `describe.class_columns(cls, *, standard=True, annotations=True) -> list[Column]`, cached per class.
- Standard signals: dataclass/attrs `repr=False` and pydantic `repr=False`/`exclude=True` hide a column;
  pydantic `title` is the header; `doc`/`description` go to `Column.description`; `__match_args__` then class
  annotations order plain classes; pydantic computed fields are columns; `Enum` values display as `.name`.
- Precedence: call columns; `Annotated` markers; field metadata; `__tableformatter__`; standard signals; guess.
- `ingest(..., standard_signals=True, annotations=True)` switches.
- `Column.description`, `Column.nesting`.

### Task 4: Type formatters (TF-10)

**Files:** `tableformatter/formatting.py`, `model.py`, `render/builtin/layout.py`, `__init__.py`; tests
`tests/v2/test_type_formatters.py`.

**Interfaces — produces:** `tf.register_formatter(type, func)`, `tf.unregister_formatter(type)`;
`Table.formatters: dict[type, Callable]`; `formatting.Resolver(table)` with `.text(column, cell)`; lookup walks
the value's MRO, table before global, cached per type. Order: cell/column formatter, table, global, nesting,
`str()`.

### Task 5: Nesting modes and the inner-lines grid (TF-10)

**Files:** `model.py`, `formatting.py`, `ingest/__init__.py`, `render/builtin/{grids,layout}.py`; tests
`tests/v2/test_nesting.py`.

**Interfaces — produces:**
- `tf.Nesting` enum: `STR`, `FLATTEN`, `NESTED`; strings `'str'`, `'flatten'`, `'nested'` accepted.
- `ChainAccessor(outer, inner)`; `Table.flatten(column) -> list[Column]` replaces a column by `parent.child`
  columns re-derived from the row items; a column given with `nesting='flatten'` is expanded during ingest.
  Sequences, scalars, and values a formatter applies to are left as they are.
- `Table.nesting_depth: int = 0`; `'nested'` (or a depth > 0) draws mappings, objects with fields and sequences
  of those as a table inside the cell, with `InnerGrid` (inner lines only) in the built-in renderer. Sequences
  of scalars stay `str`.
