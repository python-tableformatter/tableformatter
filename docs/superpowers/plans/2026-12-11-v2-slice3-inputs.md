# tableformatter 2.0 Slice 3: 0.1.x Inputs, Column Options, Row Tags, Colours — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Everything 0.1.x accepts, other than transposed tables (slice 4), can be built and drawn by the v2 core. This plan adds:
- handlers for dicts of columns, DataFrames and numpy arrays
- a by-name accessor
- per-renderer colour palettes
- a compatibility layer that turns 0.1.x arguments into a `Table` and draws exactly what 0.1.x draws

**Architecture:**
- Container handlers can now return the columns the container already names.
- `compat.legacy_table()` reproduces 0.1.x's input handling (`generate_table` plus the `TableFormatter` entry parsing) on the v2 model. It is temporary: it serves `generate_table` from slice 5 and loses its 0.1.x guessing in slice 6.
- Parity is proven differentially. While the tests run, every `tf.generate_table` call in the existing suite also renders through the v2 path and must match. A seeded fuzz test does the same over random tables.

**Tech Stack:** Python ≥3.10, wcwidth; tests use numpy, pandas, colorama and colored (all optional at runtime).

**Spec:** `docs/superpowers/specs/2026-12-08-v2-design.md`. Previous plan: `docs/superpowers/plans/2026-12-11-v2-foundation.md`.

## Global Constraints

- The Global Constraints of the foundation plan still hold: Python ≥3.10, `wcwidth` is the only runtime dependency, and every existing test under `tests/` passes unmodified at every commit.
- `tf.generate_table`, `tf.TableFormatter`, `tf.Column` and `tf.Row` stay on `_legacy.py` in this plan; slice 5 switches them.
- numpy and pandas are never imported by tableformatter. Handlers look them up in `sys.modules` (spec: "detected without importing the library unless already present").
- `tests/v2/test_performance.py` keeps passing: v2 is no more than 1.25× slower than 0.1.x.
- All work lands on the `v2` branch; nothing is merged to `master`.
- Tackdown: set TF-5 active at Task 1, and done after Task 5.
- Commit messages end with the session's attribution lines.

## Review Focus

1. **Mixed tagged and plain rows, and a row tagger returning `None`:** `[tf.Row(obj, text_color='R'), obj2]`, `row_tagger=lambda r: None`. Colours apply only where tagged, and `None` counts as "no options" (0.1.x crashed). Test: Task 5 `test_row_tagger_returning_none_means_no_options`.
2. **DataFrames with a non-default index or non-string column labels:** headers are `str(label)` and the index is not shown, as in 0.1.x. Test: Task 2 `test_dataframe_labels_are_strings_and_index_is_dropped`.
3. **Dict of columns with unequal lengths:** `ingest` raises `TypeError` (the one-row-per-key handler arrives in slice 6). The compatibility path pads short columns as 0.1.x did. Tests: Task 2 `test_unequal_dict_of_columns_is_not_guessed`, Task 5 `test_compat_pads_unequal_dict_columns`.
4. **A property that raises:** `AttributeError` inside a property means "missing", the same as `hasattr` in 0.1.x; any other exception propagates instead of being swallowed. Test: Task 3 `test_name_accessor_property_errors`.
5. **A palette for a colour library that isn't installed:** `Palette.for_library('colored')` raises `ImportError` naming the library, rather than silently drawing without colour. Test: Task 4 `test_palette_for_missing_library_raises`.

---

### Task 1: Handlers can supply columns; registry and `ingest` tidy-ups (card TF-5)

Review findings M4, M5 and M6 from the foundation review.

**Files:**
- Modify: `tableformatter/ingest/handlers.py`, `tableformatter/ingest/registry.py`, `tableformatter/ingest/__init__.py`, `tableformatter/model.py` (`Accessor` docstring only)
- Test: `tests/v2/test_ingest.py`

**Interfaces:**
- Produces:
  - `handlers.Extracted`: a dataclass with `items: list[Any]` and `columns: list[Column] | None = None`. The handler sets `columns` when the container itself names them.
  - `ContainerHandler` Protocol: `matches(self, data) -> bool`, `extract(self, data) -> Extracted`. This replaces `items()`.
  - `IterableHandler.extract` returns `Extracted(list(data))`.
  - `registry.unregister_handler(handler) -> None` and `registry.unregister_inspector(inspector) -> None`: remove by identity; `ValueError` if absent. Both are re-exported from `tableformatter.ingest`.
  - `ingest`:
    - With no `columns` and `extracted.columns` set, the table uses those columns, and inspectors are not consulted.
    - When `columns` is a `str`, `bytes` or `bytearray`, it raises `TypeError("columns must be a sequence of headers or Columns, not a single string")`.
  - The `Accessor` docstring states that accessors must be hashable and compare by value, because inference merges columns by accessor.

- [ ] **Step 1: Write the failing tests** (append to `tests/v2/test_ingest.py`; update `Pairs` in `test_per_call_and_registered_handlers_take_precedence` to define `extract` returning `Extracted([(i, i * i) for i in data])`, and replace its `registry.HANDLERS.pop(0)` with `unregister_handler(pairs)`)

```python
from tableformatter.ingest import unregister_handler
from tableformatter.ingest.handlers import Extracted


def test_handler_can_supply_columns():
    class Named:
        def matches(self, data): return isinstance(data, frozenset)
        def extract(self, data): return Extracted([(1, 2)], [Column("one", IndexAccessor(0)), Column("two", IndexAccessor(1))])
    t = tf.ingest(frozenset(), handlers=[Named()])
    assert [c.header for c in t.columns] == ["one", "two"]
    assert values(t) == [[1, 2]] and t.header_visible() is True


def test_explicit_columns_override_handler_columns():
    class Named:
        def matches(self, data): return isinstance(data, frozenset)
        def extract(self, data): return Extracted([(1, 2)], [Column("one", IndexAccessor(0))])
    t = tf.ingest(frozenset(), ["A", "B"], handlers=[Named()])
    assert [c.header for c in t.columns] == ["A", "B"] and values(t) == [[1, 2]]


def test_unregister_handler_and_inspector():
    from tableformatter.ingest import register_inspector, unregister_inspector
    class Never:
        def matches(self, data): return False
    h, i = Never(), Never()
    register_handler(h); register_inspector(i)
    unregister_handler(h); unregister_inspector(i)
    with pytest.raises(ValueError):
        unregister_handler(h)


def test_bare_string_columns_rejected():
    with pytest.raises(TypeError, match="single string"):
        tf.ingest([(1, 2, 3)], columns="abc")
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/v2/test_ingest.py -q`
Expected: FAIL (`ImportError: Extracted` at collection).

- [ ] **Step 3: Implement the Interfaces block.**

- [ ] **Step 4: Run the whole suite and lint**

Run: `uv run pytest -q && uv run ruff check`
Expected: all pass; ruff clean.

- [ ] **Step 5: Commit**

```bash
git add tableformatter/ingest tableformatter/model.py tests/v2/test_ingest.py
git commit -m "Let container handlers supply columns; add unregister; reject a bare string as columns"
```

---

### Task 2: Dict-of-columns, DataFrame and numpy array handlers

**Files:**
- Modify: `tableformatter/ingest/handlers.py`, `tableformatter/ingest/inspectors.py`, `tableformatter/ingest/registry.py`
- Test: `tests/v2/test_ingest_containers.py`

**Interfaces:**
- Consumes: `Extracted` (Task 1); `Column`, `IndexAccessor` (model).
- Produces. Registry order, which matters because DataFrames and arrays are also iterable: `HANDLERS = [DictOfColumnsHandler(), DataFrameHandler(), StructuredArrayHandler(), IterableHandler()]`; `INSPECTORS = [NumpyRowInspector(), SequenceInspector()]`.
  - `DictOfColumnsHandler`:
    - Matches a `Mapping` whose every value is a `list` or `tuple` and whose values all have the same length. An empty mapping matches.
    - `extract`: items are `list(zip(*values))`; columns are `Column(str(key), IndexAccessor(i))` in key order.
  - `DataFrameHandler`:
    - Matches when `sys.modules.get("pandas")` is loaded and `data` is a `pandas.DataFrame`.
    - Items are `list(data.itertuples(index=False, name=None))`; columns are `Column(str(label), IndexAccessor(i))`. The index is not shown, as in 0.1.x.
  - `StructuredArrayHandler`:
    - Matches when `sys.modules.get("numpy")` is loaded, `data` is a `numpy.ndarray`, and `data.dtype.names` is not `None` (this includes recarrays).
    - Items are `list(data)`; columns are `Column(name, IndexAccessor(i))` for `data.dtype.names`.
  - `NumpyRowInspector`: matches a `numpy.ndarray` with `ndim == 1` and no field names; positional columns with no header (like `SequenceInspector`).

- [ ] **Step 1: Write the failing tests** in `tests/v2/test_ingest_containers.py`

```python
import pytest

import tableformatter as tf
from tableformatter.model import MISSING


def values(table):
    return [[r.cell(c).value for c in table.columns] for r in table.rows]


def test_dict_of_columns():
    t = tf.ingest({"col1": [1, 5], "col2": (2, 6)})
    assert [c.header for c in t.columns] == ["col1", "col2"]
    assert values(t) == [[1, 2], [5, 6]]


def test_empty_dict_is_an_empty_table():
    t = tf.ingest({})
    assert t.columns == [] and t.rows == [] and t.render() == ""


def test_unequal_dict_of_columns_is_not_guessed():
    with pytest.raises(TypeError, match="cannot ingest dict"):
        tf.ingest({"a": [1, 2], "b": [3]})


def test_dataframe_labels_are_strings_and_index_is_dropped():
    pd = pytest.importorskip("pandas")
    df = pd.DataFrame({1: [10, 20], ("x", "y"): ["a", "b"]}, index=["r1", "r2"])
    t = tf.ingest(df)
    assert [c.header for c in t.columns] == ["1", "('x', 'y')"]
    assert [[str(v) for v in row] for row in values(t)] == [["10", "a"], ["20", "b"]]


def test_structured_and_record_arrays():
    np = pytest.importorskip("numpy")
    rec = np.rec.array([(1, 2.0, "Hello"), (2, 3.0, "World")], dtype=[("foo", "i4"), ("bar", "f4"), ("baz", "U10")])
    for data in (rec, np.array(rec)):
        t = tf.ingest(data)
        assert [c.header for c in t.columns] == ["foo", "bar", "baz"]
        assert [[str(v) for v in row] for row in values(t)] == [["1", "2.0", "Hello"], ["2", "3.0", "World"]]


def test_numpy_2d_array_rows_are_positional():
    np = pytest.importorskip("numpy")
    t = tf.ingest(np.array([[1, 2], [3, 4]]))
    assert t.header_visible() is False
    assert [[int(v) for v in row] for row in values(t)] == [[1, 2], [3, 4]]


def test_numpy_and_pandas_are_not_imported_by_ingest():
    import subprocess
    import sys
    code = "import sys, tableformatter as tf; tf.ingest([(1,)]); tf.ingest({'a': [1]}); " \
           "print('numpy' in sys.modules, 'pandas' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.strip() == "False False"
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/v2/test_ingest_containers.py -q`
Expected: the dict, DataFrame and array tests FAIL with `TypeError: tableformatter cannot ingest ...` or `no inspector`; the empty-dict test fails; the unequal-dict and no-import tests pass already (they are guards).

- [ ] **Step 3: Implement the Interfaces block.**

- [ ] **Step 4: Run the whole suite and lint**

Run: `uv run pytest -q && uv run ruff check`
Expected: all pass; ruff clean.

- [ ] **Step 5: Commit**

```bash
git add tableformatter/ingest tests/v2/test_ingest_containers.py
git commit -m "Ingest dicts of columns, DataFrames and numpy arrays"
```

---

### Task 3: `NameAccessor`; positions never look up mapping keys

Review finding M8 from the foundation review.

**Files:**
- Modify: `tableformatter/model.py`
- Test: `tests/v2/test_model.py`

**Interfaces:**
- Produces: `NameAccessor(name: str)`, a frozen dataclass. `get(item)`:
  - If `item` is a `Mapping`: `item[name]` when the key is present, otherwise `MISSING`. The value is never called. Keys win over the mapping's own methods, so a key named `"items"` gives its value.
  - Otherwise `getattr(item, name)`. `AttributeError`, including one raised inside a property, means `MISSING`; any other exception propagates.
  - A callable attribute value is called with no arguments and the result is used. This covers named methods, as 0.1.x's `attrib='get_field3'` did. The spec allows methods to be called only when the user names them, which this is.
- Changes `IndexAccessor.get`: a `Mapping` item returns `MISSING`, because positions are not keys.

- [ ] **Step 1: Write the failing tests** (append to `tests/v2/test_model.py`)

```python
import pytest

from tableformatter.model import NameAccessor


class _Obj:
    def __init__(self):
        self.plain = 1
        self.func_value = len

    def method(self):
        return "called"

    @property
    def prop(self):
        return "p"

    @property
    def missing_inside(self):
        raise AttributeError("nope")

    @property
    def broken(self):
        raise RuntimeError("boom")


def test_name_accessor_attributes_methods_and_properties():
    o = _Obj()
    assert NameAccessor("plain").get(o) == 1
    assert NameAccessor("method").get(o) == "called"
    assert NameAccessor("prop").get(o) == "p"
    assert NameAccessor("nothing").get(o) is MISSING


def test_name_accessor_property_errors():
    assert NameAccessor("missing_inside").get(_Obj()) is MISSING
    with pytest.raises(RuntimeError, match="boom"):
        NameAccessor("broken").get(_Obj())


def test_name_accessor_mapping_keys_win_and_are_not_called():
    row = {"items": "value", "f": len}
    assert NameAccessor("items").get(row) == "value"
    assert NameAccessor("f").get(row) is len
    assert NameAccessor("absent").get(row) is MISSING


def test_index_accessor_does_not_look_up_mapping_keys():
    assert IndexAccessor(0).get({0: "zero"}) is MISSING
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/v2/test_model.py -q`
Expected: FAIL with `ImportError: NameAccessor`.

- [ ] **Step 3: Implement the Interfaces block.**

- [ ] **Step 4: Run the whole suite and lint**

Run: `uv run pytest -q && uv run ruff check`
Expected: all pass; ruff clean.

- [ ] **Step 5: Commit**

```bash
git add tableformatter/model.py tests/v2/test_model.py
git commit -m "Add NameAccessor; positional accessors ignore mapping keys"
```

---

### Task 4: Colour palettes, selectable per renderer (#42)

**Files:**
- Modify: `tableformatter/colors.py`, `tableformatter/render/builtin/grids.py`, `tableformatter/render/builtin/renderer.py`, `tableformatter/__init__.py` (export `Palette`), `pyproject.toml` (add `colored` to the dev group)
- Test: `tests/v2/test_colors.py`

**Interfaces:**
- Produces:
  - `colors.Palette`: a frozen dataclass whose `str` fields all default to `''`: `text_white`, `text_yellow`, `text_red`, `text_green`, `text_blue`, `bg_row`, `bg_reset`, `bold`, `reset`.
    - `Palette.for_library(name: str) -> Palette` builds a palette for `'colored'`, `'colorama'` or `'none'`, using exactly the calls `TableColors.set_color_library` makes today.
    - An unknown name raises `ValueError`.
    - A library that isn't installed raises `ImportError` whose message names the library.
  - `TableColors.palette() -> Palette` (classmethod): a snapshot of the class's current attribute values, so direct attribute assignment is still honoured.
  - `TableColors.set_color_library` keeps its lenient 0.1.x behaviour, where any name other than the two libraries means no colour, and sets its attributes from `Palette.for_library`.
  - `Grid` gets the attribute `palette: Palette | None = None`, set in `Grid.__init__`. `AlternatingRowGrid`'s fallbacks for unset colours read `self.palette.bg_reset` and `self.palette.bg_row` when a palette is set, and otherwise the `TableColors` attributes, as now. Span method signatures do not change, so user `Grid` subclasses keep working.
  - `BuiltinRenderer(grid: Grid | None = None, palette: Palette | str | None = None)`:
    - A `str` palette means `Palette.for_library(palette)`.
    - `None` means `TableColors.palette()`, snapshotted once per `render()` call.
    - At render time the renderer draws with `copy.copy(grid)` with `palette` set on the copy; the caller's grid object is never modified.
    - The header bold, header reset and row-colour reset come from the palette.

- [ ] **Step 1: Write the failing tests** in `tests/v2/test_colors.py`

```python
import sys

import pytest

import tableformatter as tf
from tableformatter import Palette
from tableformatter.model import Style


def test_palette_for_library_colorama():
    colorama = pytest.importorskip("colorama")
    p = Palette.for_library("colorama")
    assert p.text_yellow == colorama.Fore.LIGHTYELLOW_EX and p.bg_row == colorama.Back.LIGHTBLACK_EX
    assert p.reset == colorama.Style.NORMAL + colorama.Fore.RESET + colorama.Back.RESET


def test_palette_for_library_colored():
    colored = pytest.importorskip("colored")
    colored.set_tty_aware(False)  # colored emits nothing when output is not a terminal
    try:
        p = Palette.for_library("colored")
    finally:
        colored.set_tty_aware(True)
    assert (p.text_yellow, p.bg_row, p.bold, p.reset) == ("\x1b[38;5;226m", "\x1b[48;5;244m", "\x1b[1m", "\x1b[0m")


def test_palette_none_and_unknown():
    assert Palette.for_library("none") == Palette()
    with pytest.raises(ValueError):
        Palette.for_library("rainbow")


def test_palette_for_missing_library_raises(monkeypatch):
    monkeypatch.setitem(sys.modules, "colored", None)
    with pytest.raises(ImportError, match="colored"):
        Palette.for_library("colored")


def test_renderer_palette_is_per_renderer_and_leaves_globals_and_grid_alone():
    grid = tf.AlternatingRowGrid()
    t = tf.ingest([("a",), ("b",)], columns=["H"])
    t.rows[0].style = Style(text_color="<C>")
    out = t.render(tf.BuiltinRenderer(grid=grid, palette=Palette(bold="<B>", reset="<R>", bg_row="<ALT>", bg_reset="<BR>")))
    assert "<B>H" in out and "<C>a <R>" in out and "<ALT>" in out
    assert tf.TableColors.BOLD == "" and grid.palette is None


def test_table_colors_global_still_works():
    colorama = pytest.importorskip("colorama")
    try:
        tf.TableColors.set_color_library("colorama")
        assert tf.TableColors.TEXT_COLOR_YELLOW == colorama.Fore.LIGHTYELLOW_EX
        assert tf.TableColors.palette() == Palette.for_library("colorama")
        assert colorama.Style.BRIGHT in tf.ingest([("a",)], columns=["H"]).render()
    finally:
        tf.TableColors.set_color_library("none")
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv sync && uv run pytest tests/v2/test_colors.py -q`
Expected: FAIL with `ImportError: Palette`.

- [ ] **Step 3: Implement the Interfaces block.**

- [ ] **Step 4: Run the whole suite and lint**

Run: `uv run pytest -q && uv run ruff check`
Expected: all pass, including `test_performance.py`; ruff clean.

- [ ] **Step 5: Commit**

```bash
git add tableformatter pyproject.toml uv.lock tests/v2/test_colors.py
git commit -m "Add colour palettes selectable per renderer (#42); colored 2.x in dev deps"
```

---

### Task 5: Compatibility layer and differential parity with 0.1.x

**Files:**
- Create: `tableformatter/compat.py`
- Create: `tests/conftest.py` (differential check of every `tf.generate_table` call in the existing suite)
- Test: `tests/v2/test_compat.py`, `tests/v2/test_compat_fuzz.py`

**Interfaces:**
- Consumes:
  - from Task 2: the handlers
  - from Task 3: `NameAccessor`, `IndexAccessor`
  - from the model: `CallableAccessor`, `Style`
- Produces, in `tableformatter.compat`:
  - The 0.1.x option keys as module constants with the same string values:
    - `COL_OPT_WIDTH`, `COL_OPT_WRAP_MODE`, `COL_OPT_WRAP_INDENT_PREFIX`
    - `COL_OPT_FIELD_FORMATTER`, `COL_OPT_OBJECT_FORMATTER`
    - `COL_OPT_HEADER_HALIGN`, `COL_OPT_HEADER_VALIGN`, `COL_OPT_CELL_HALIGN`, `COL_OPT_CELL_VALIGN`
    - `COL_OPT_CELL_PADDING`, `COL_OPT_ATTRIB_NAME`
    - `ROW_OPT_TEXT_COLOR`, `ROW_OPT_TEXT_BACKGROUND`
  - `column_from_spec(spec: Any, position: int, *, use_attribs: bool) -> Column`
    - `spec` is a `str`, a `(name, options_dict)` tuple, or any other object (header `str(spec)`).
    - Option mapping: width → `max_width`; cell padding → `padding`; wrap mode, wrap prefix and the four alignments → the `Style` fields of the same names; field formatter → `Column.formatter`.
    - Accessor: `CallableAccessor(obj_formatter)` if there is an object formatter; else `NameAccessor(attrib)` when `use_attribs` and an attribute name is given; else `IndexAccessor(position)`.
    - Unknown option keys are ignored.
  - `legacy_table(rows, columns=None, *, row_tagger=None, show_header=True, use_attribs=None, cell_padding=1, max_column_width=0, default_header_horiz_align=AlignLeft, default_header_vert_align=AlignBottom, default_cell_horiz_align=AlignLeft, default_cell_vert_align=AlignTop) -> Table`
    - It reproduces `_legacy.generate_table`'s preprocessing (dict → keys and `itertools.zip_longest`, recarray names, DataFrame → `.values`, no columns → hidden header with `str(i)` columns for the longest row, and `use_attribs` auto-detection when `None`) together with the non-transposed entry parsing of `_legacy.TableFormatter.generate_table`.
    - `use_attribs=True` with a column that has neither an attribute nor an object formatter raises the same `ValueError` text as 0.1.x.
    - **Attribute path:** a `dict` entry, or a non-iterable entry, is the row object. A `Sequence` of length 2 whose second element is a `dict` is `(object, options)`.
    - **Positional path:** the item is `tuple(entry)`. If its length is the column count plus one and the last element is a `dict`, that element holds the options and is dropped.
    - `row_tagger(row_object)` returning `None` means no options. Explicit row options override the tagger's.
    - A row's options set `Row.style.text_color` from the text-colour option key. The background option is ignored, as in 0.1.x.
    - `Table.style` takes the constructor defaults.
- Rule: `legacy_table` does not handle transpose; slice 4 adds it.

- [ ] **Step 1: Write the differential conftest** in `tests/conftest.py`

An autouse fixture monkeypatches `tableformatter.generate_table` with a wrapper. The wrapper calls `_legacy.generate_table(*args, **kwargs)` and keeps its result. Unless `transpose` is true, it also computes:

```python
BuiltinRenderer(grid=grid_style).render(legacy_table(rows, columns, row_tagger=row_tagger))
```

It asserts that the two strings are equal, with a message naming both, and returns the legacy result.

Two rules for the wrapper:
- It binds its arguments with `inspect.signature(_legacy.generate_table).bind(...)`, because callers may pass `grid_style` and the other options positionally.
- When `rows` is an `Iterator`, it calls `list(rows)` first and passes the list to both calls, because a generator can be read only once. The module docstring says the fixture is removed in slice 5, when `generate_table` itself runs on v2.

- [ ] **Step 2: Write the failing unit tests** in `tests/v2/test_compat.py`

```python
import tableformatter as tf
from tableformatter import compat
from tableformatter.model import ColumnAlignment, NameAccessor, WrapMode


def test_column_from_spec_maps_options():
    spec = tf.Column("A", width=5, wrap_mode=WrapMode.TRUNCATE_END, cell_padding=2,
                     cell_halign=ColumnAlignment.AlignRight, attrib="x", formatter=str)
    col = compat.column_from_spec(spec, 0, use_attribs=True)
    assert col.header == "A" and col.accessor == NameAccessor("x") and col.formatter is str
    assert (col.style.max_width, col.style.wrap_mode, col.style.padding, col.style.cell_halign) == \
        (5, WrapMode.TRUNCATE_END, 2, ColumnAlignment.AlignRight)


def test_option_keys_match_0_1_x():
    for name in ("COL_OPT_WIDTH", "COL_OPT_ATTRIB_NAME", "COL_OPT_OBJECT_FORMATTER", "ROW_OPT_TEXT_COLOR"):
        assert getattr(compat, name) == getattr(tf.TableFormatter, name)


def test_row_tagger_returning_none_means_no_options():
    t = compat.legacy_table([("a",), ("b",)], ["H"], row_tagger=lambda row: None if row[0] == "a" else {
        compat.ROW_OPT_TEXT_COLOR: "<C>"})
    assert t.rows[0].style.text_color is None and t.rows[1].style.text_color == "<C>"


def test_compat_pads_unequal_dict_columns():
    out = tf.BuiltinRenderer(grid=tf.FancyGrid()).render(compat.legacy_table({"a": [1, 2], "b": [3]}))
    assert "a" in out and len({len(line) for line in out.splitlines()}) == 1


def test_use_attribs_without_attribute_raises_0_1_x_error():
    import pytest
    with pytest.raises(ValueError, match="Attribute name or Object formatter is required for B"):
        compat.legacy_table([], [tf.Column("A", attrib="a"), "B"], use_attribs=True)
```

- [ ] **Step 3: Write the fuzz test** in `tests/v2/test_compat_fuzz.py`

Use `random.Random(20261211)` and generate 300 cases. Each case has 1–6 columns and 0–8 rows. Cell values are drawn from: short and long ASCII words, text with `\n`, CJK, a tab, `None`, ints, and an occasional short row.
- **Columns:** each column is a `tf.Column(...)` with a random subset of `width` (0–12), `wrap_mode` (any), `cell_padding` (0–3), the four alignments, and `formatter` (`None` or `tf.FormatCommas()` on int-only columns).
- **Rows:** some are wrapped in `tf.Row(..., text_color='<C>')`.
- **Rendering:** each case renders with one of `FancyGrid`, `SparseGrid` or `AlternatingRowGrid('', '')`.
- **Constructor options:** half of the cases also pass `cell_padding`, `max_column_width` and default alignments through `_legacy.TableFormatter(columns, grid_style=..., **opts).generate_table(rows)` versus `legacy_table(rows, columns, **opts)`.

For every case, assert the v2 output equals the 0.1.x output. On failure, the message includes the case index and its inputs.

Run it once with `TableColors.set_color_library('none')`, and once with `'colorama'` when colorama is installed (restoring `'none'` in a `finally`).

- [ ] **Step 4: Run to verify they fail**

Run: `uv run pytest -q`
Expected: FAIL. The conftest and the new tests error with `ImportError: tableformatter.compat`.

- [ ] **Step 5: Implement `compat.py`.** Then run the whole suite and lint.

Run: `uv run pytest -q && uv run ruff check`
Expected: all pass. Every existing test now also checks that v2 matches. Ruff is clean.

- [ ] **Step 6: Commit and close the card**

```bash
git add tableformatter/compat.py tests/conftest.py tests/v2/test_compat.py tests/v2/test_compat_fuzz.py
git commit -m "Add the 0.1.x compatibility layer; prove v2 parity differentially"
tackdown edit TF-5 --state done --as claude --note "Handlers for dict of columns, DataFrame, numpy; NameAccessor; palettes (#42); compat.legacy_table with differential parity over the whole suite and a fuzz test."
```
