# tableformatter 2.0 Foundation (slices 1–2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the single-module 0.1.x library into a modern package, then build the v2 table model, the first ingestion handler (list of lists) and the built-in renderer, drawing tables identical to 0.1.x, while the public 0.1.x API keeps running on the old code.

**Architecture:** The old module moves unchanged to `tableformatter/_legacy.py`. Shared value types (enums, colours, grids, text utilities, formatters) move out of it into their v2 homes and the old code imports them back, so there is one copy of each. The new pipeline is `ingest(data) -> Table -> BuiltinRenderer.render(table) -> str`. It is reachable as `tf.ingest` and `Table.render`; `tf.generate_table` and `tf.TableFormatter` stay on the old code until slice 5 (a later plan).

**Tech Stack:** Python ≥3.10, `wcwidth`, hatchling + hatch-vcs, uv, pytest, ruff, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-08-v2-design.md`. Later plans cover slices 3–10.

## Global Constraints

- `requires-python = ">=3.10"`.
- Required runtime dependency: `wcwidth` only. numpy, pandas, colorama, colored and rich are never required.
- Version comes from git tags via hatch-vcs (latest tag `0.1.6`).
- Optional extra `rich = ["rich>=13"]` is declared now; nothing uses it until slice 9.
- Every existing test under `tests/` (46 tests, all passing on 3.12 today) passes unmodified at every commit.
- The 0.1.x public names keep their behaviour: `generate_table`, `TableFormatter`, `Column`, `Row` stay the legacy implementations in this plan.
- `ingest` never mutates `Column` objects the caller passed in.
- New tests live under `tests/v2/`. `tests/v2/conftest.py` calls `tf.TableColors.set_color_library('none')` at import, as the existing tests do.
- Tackdown: set TF-3 `state=active` when starting Task 1 and `state=done` after it; set TF-4 active at Task 2 and done after Task 6. Use `tackdown edit TF-n --state ... --as claude`.
- Commit messages end with the session's attribution lines.

## Review Focus

1. **Ragged rows** (`[(1, 2, 3), (4,)]`): columns are the union of positions; missing cells render blank, not `None` and not a crash. Tests: Task 4 `test_ragged_rows_union_positions`, Task 6 `test_ragged_rows_render_blank`.
2. **Empty input** (`[]`, `[()]`): `ingest` returns a table with no rows (or no columns) and rendering it returns `''` or a header-only grid, never raises. Tests: Task 4 `test_empty_input`, Task 6 `test_empty_tables`.
3. **One-shot iterables** (generators): consumed exactly once, all rows present. Test: Task 4 `test_generator_consumed_once`.
4. **Wide and coloured text** (CJK, ANSI escapes): widths are display widths, so borders line up. Test: Task 6 `test_wide_and_ansi_text_aligns`.
5. **A string or dict passed as the whole input**: never turned into one column per character or key. In this plan both raise `TypeError` (the dict and single-object handlers arrive in later slices). Test: Task 4 `test_strings_and_mappings_are_not_row_sequences`.

---

### Task 1: Package skeleton and modern tooling (slice 1, card TF-3)

**Files:**
- Move: `tableformatter.py` → `tableformatter/_legacy.py` (`git mv`, no content change)
- Move: `py.typed` → `tableformatter/py.typed`
- Create: `tableformatter/__init__.py`, `pyproject.toml`, `.github/workflows/ci.yml`, `tests/test_package.py`
- Delete: `setup.py`, `setup.cfg`, `Pipfile`, `tox.ini`, `MANIFEST.in`, `.travis.yml`, `.appveyor.yml`, `azure-pipelines.yml`, `tasks.py` (all assume setup.py, pipenv or retired CI; uv replaces them)

**Interfaces:**
- Produces: package `tableformatter` exporting exactly the 0.1.x names: `generate_table`, `TableFormatter`, `Column`, `Row`, `ColumnAlignment`, `WrapMode`, `Grid`, `SparseGrid`, `FancyGrid`, `AlternatingRowGrid`, `DEFAULT_GRID`, `set_default_grid`, `TableColors`, `FormatBytes`, `FormatCommas`, `ELLIPSIS`, `TAB_WIDTH`, `ANSI_ESCAPE_RE`, plus the private names the tests use: `_text_wrap`, `_translate_tabs`, `_printable_width`, `_wcswidth`, `_pad_columns`, `_TableTextWrapper`. `__version__` comes from package metadata. `DEFAULT_GRID` is served by a module `__getattr__` so it reflects `set_default_grid`.

- [ ] **Step 1: Write the failing tests** in `tests/test_package.py`

```python
import importlib.metadata
import importlib.resources

import tableformatter as tf


def test_version_comes_from_package_metadata():
    assert tf.__version__ == importlib.metadata.version("tableformatter")


def test_default_grid_attribute_tracks_set_default_grid():
    old = tf.DEFAULT_GRID
    grid = tf.SparseGrid()
    try:
        tf.set_default_grid(grid)
        assert tf.DEFAULT_GRID is grid
    finally:
        tf.set_default_grid(old)


def test_py_typed_ships_in_package():
    assert importlib.resources.files("tableformatter").joinpath("py.typed").is_file()
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run --no-project --with wcwidth --with pytest python -m pytest tests/test_package.py -q`
Expected: FAIL (`__version__` is the hard-coded `'0.1.4'` or metadata not found; `py.typed` not in a package).

- [ ] **Step 3: Move the module and write `tableformatter/__init__.py`**

`git mv tableformatter.py tableformatter/_legacy.py` and `git mv py.typed tableformatter/py.typed`. `__init__.py` imports the names listed under Interfaces from `._legacy` explicitly (no `import *`, which would drop the underscore names), sets `__version__ = importlib.metadata.version("tableformatter")`, and defines `__getattr__(name)` returning `_legacy.DEFAULT_GRID` for `"DEFAULT_GRID"` and raising `AttributeError` otherwise. Do not import `DEFAULT_GRID` as a plain name.

- [ ] **Step 4: Write `pyproject.toml`**

- Build backend: hatchling with hatch-vcs; `dynamic = ["version"]`; `[tool.hatch.version] source = "vcs"`; wheel packages `["tableformatter"]`.
- Project metadata: carry over the name, description, author, URL, licence and keywords from `setup.py`. Classifiers list Python 3.10–3.14 only.
- Dependencies: `dependencies = ["wcwidth"]`; `[project.optional-dependencies] rich = ["rich>=13"]`.
- `[dependency-groups] dev = ["pytest", "pytest-cov", "ruff", "numpy", "pandas", "colorama"]`. Leave out `colored`: its 2.x API differs from what `TableColors` calls, and it is dealt with in slice 3.
- `[tool.pytest.ini_options] testpaths = ["tests"]`.
- `[tool.ruff]`: `line-length = 127`, `extend-exclude = ["tableformatter/_legacy.py", "examples"]`. The legacy file is excluded until slice 5 deletes it.

- [ ] **Step 5: Write `.github/workflows/ci.yml`**

Three jobs on push and pull_request, all using `astral-sh/setup-uv`:
- `test`: matrix over Python `3.10`–`3.14`; runs `uv sync --python ${{ matrix.python }}` then `uv run pytest --cov=tableformatter`.
- `minimal`: Python 3.12; runs `uv sync --no-dev` then `uv run --with pytest pytest`. This proves numpy and pandas are optional: their tests are skipped by the existing `try: import` guards.
- `lint`: runs `uv run ruff check`.

- [ ] **Step 6: Delete the retired files listed above; run the whole suite**

Run: `uv sync && uv run pytest -q && uv run ruff check && uv build`
Expected: `49 passed`; ruff reports no errors; `dist/` contains a wheel, and `unzip -l dist/*.whl | grep py.typed` shows `tableformatter/py.typed`.

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "Convert to a package with pyproject.toml, uv and GitHub Actions"
```

---

### Task 2: Move shared types to their v2 modules (card TF-4)

These definitions move unchanged, apart from the renames given. `_legacy.py` imports them back, so there is exactly one class object for each public type.

**Files:**
- Create: `tableformatter/model.py` (`ColumnAlignment`, `WrapMode`; Task 3 adds the model classes)
- Create: `tableformatter/colors.py` (`TableColors`)
- Create: `tableformatter/formatting.py` (`FormatBytes`, `FormatCommas`)
- Create: `tableformatter/render/__init__.py`, `tableformatter/render/builtin/__init__.py`
- Create: `tableformatter/render/builtin/text.py`: `ANSI_ESCAPE_RE`, `TAB_WIDTH`, `ELLIPSIS`, and the renames `_text_wrap`→`text_wrap`, `_wcswidth`→`ansi_wcswidth`, `_TableTextWrapper`→`TableTextWrapper`, `_translate_tabs`→`translate_tabs`, `_printable_width`→`display_width`, `_pad_columns`→`pad_to_width`
- Create: `tableformatter/render/builtin/grids.py`: `Grid`, `SparseGrid`, `FancyGrid`, `AlternatingRowGrid`, plus the default-grid global with `set_default_grid(grid)` and new `get_default_grid() -> Grid`
- Modify: `tableformatter/_legacy.py` (delete the moved definitions; import them; read the default grid through `grids.get_default_grid()` in `TableFormatter.__init__` and `generate_table`)
- Modify: `tableformatter/__init__.py` (import public names from their new homes; keep the old underscore names as aliases of the renamed functions; `__getattr__("DEFAULT_GRID")` returns `grids.get_default_grid()`)
- Test: `tests/test_shared_types.py`

**Interfaces:**
- Produces, used by Tasks 3–6:
  - `text.display_width(text: str) -> int`
  - `text.text_wrap(text: str, width: int = 70) -> list[str]`
  - `text.TableTextWrapper(width, initial_indent='', subsequent_indent='')`
  - `text.pad_to_width(text: str, pad_char: str, align: ColumnAlignment | str, width: int) -> str`
  - `text.ELLIPSIS`
  - `grids.get_default_grid() -> Grid`
  - `colors.TableColors`
  - `model.ColumnAlignment`, `model.WrapMode`

- [ ] **Step 1: Write the failing test** in `tests/test_shared_types.py`

```python
import tableformatter as tf
from tableformatter import colors, formatting, model
from tableformatter.render.builtin import grids, text


def test_public_types_are_the_v2_objects():
    assert tf.WrapMode is model.WrapMode
    assert tf.ColumnAlignment is model.ColumnAlignment
    assert tf.TableColors is colors.TableColors
    assert tf.FormatBytes is formatting.FormatBytes
    assert tf.FormatCommas is formatting.FormatCommas
    for name in ("Grid", "SparseGrid", "FancyGrid", "AlternatingRowGrid"):
        assert getattr(tf, name) is getattr(grids, name)


def test_legacy_private_aliases_point_at_renamed_functions():
    assert tf._text_wrap is text.text_wrap
    assert tf._printable_width is text.display_width
    assert tf._translate_tabs is text.translate_tabs
    assert tf._pad_columns is text.pad_to_width


def test_set_default_grid_is_seen_by_legacy_code():
    old = grids.get_default_grid()
    try:
        tf.set_default_grid(tf.SparseGrid())
        assert tf.DEFAULT_GRID is grids.get_default_grid()
        assert "║" not in tf.generate_table([("a", "b")])
    finally:
        tf.set_default_grid(old)
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_shared_types.py -q`
Expected: FAIL with `ImportError` (no `tableformatter.colors`).

- [ ] **Step 3: Create the modules, move the definitions, and rewire `_legacy.py` and `__init__.py`**

Text bodies move byte for byte. `AlternatingRowGrid` imports `TableColors` from `tableformatter.colors`. The `typing.Collection` fallback shim in `_legacy.py` is deleted; use `collections.abc.Collection`.

- [ ] **Step 4: Run the whole suite**

Run: `uv run pytest -q && uv run ruff check`
Expected: `52 passed`; ruff clean. The new modules are linted.

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "Move shared types into their v2 modules; legacy code imports them"
```

---

### Task 3: Table model

**Files:**
- Modify: `tableformatter/model.py`
- Create: `tableformatter/render/base.py`
- Test: `tests/v2/conftest.py`, `tests/v2/test_model.py`

**Interfaces:**
- Consumes: `ColumnAlignment` and `WrapMode` (Task 2).
- Produces, in `tableformatter.model`:
  - `MISSING`: a singleton marking an absent value; falsy; `repr` is `'MISSING'`.
  - `Accessor`: a Protocol with `get(self, item: Any) -> Any`, which returns `MISSING` when the item has no such value.
  - `IndexAccessor(index: int)`: a frozen dataclass. `get` returns `item[index]`, or `MISSING` on `IndexError`, `KeyError` or `TypeError`.
  - `CallableAccessor(func: Callable[[Any], Any])`: a frozen dataclass. `get` returns `func(item)`, and exceptions propagate.
  - `Style`: a dataclass, `kw_only`, every field defaulting to `None`, where `None` means "inherit":
    - `max_width: int | None` (0 = unlimited)
    - `min_width: int | None`
    - `padding: int | None`
    - `wrap_mode: WrapMode | None`
    - `wrap_prefix: str | None`
    - `header_halign`, `header_valign`, `cell_halign`, `cell_valign`: `ColumnAlignment | None`
    - `text_color: str | None` (an escape prefix; `''` means none)
  - `Style.merge(*layers: Style) -> Style`: classmethod; later layers' non-`None` fields win.
  - `DEFAULT_STYLE: Style` = `max_width=0, min_width=0, padding=1, wrap_mode=WrapMode.WRAP, wrap_prefix=' » ', header_halign=AlignLeft, header_valign=AlignBottom, cell_halign=AlignLeft, cell_valign=AlignTop, text_color=''` (the 0.1.x `TableFormatter` defaults).
  - `Column`: dataclass, `eq=False`; fields `header: str | None = None`, `accessor: Accessor | None = None`, `formatter: Callable[[Any], str] | None = None`, `style: Style = Style()` (fresh per instance).
  - `Cell`: `value: Any = MISSING`, `style: Style`.
  - `Row`: `item: Any`, `cells: list[Cell]`, `style: Style`.
  - `Table`: `columns: list[Column]`, `rows: list[Row]`, `style: Style`, `show_header: bool | None = None`, `row_header: bool = False`.
    - `Table.header_visible() -> bool`: `show_header` if it is not `None`; otherwise whether any column's `header` is not `None`.
    - `Table.resolve_style(column_index: int, row_index: int | None = None) -> Style`: merges `DEFAULT_STYLE`, `table.style`, the column's style, then (when `row_index` is given) the row's and the cell's styles.
    - `Table.render(renderer: Renderer | None = None) -> str`: delegates to `renderer.render(self)`, defaulting to `BuiltinRenderer()` (Task 6) imported inside the method.
- Produces, in `tableformatter.render.base`: `Renderer`, a Protocol with `render(self, table: Table) -> str`.
- Rule recorded for Tasks 5–6: column width, min width and padding are column-level. The renderer resolves them with `row_index=None`, so a row or cell setting of those fields is ignored until transpose (slice 4). Alignment, wrap mode, wrap prefix and text colour resolve per cell.

- [ ] **Step 1: Write `tests/v2/conftest.py` and the failing tests** in `tests/v2/test_model.py`

```python
from tableformatter.model import (DEFAULT_STYLE, MISSING, CallableAccessor, Cell, Column, ColumnAlignment,
                                  IndexAccessor, Row, Style, Table, WrapMode)


def test_index_accessor_returns_missing_when_absent():
    assert IndexAccessor(1).get(("a", "b")) == "b"
    assert IndexAccessor(5).get(("a",)) is MISSING
    assert IndexAccessor(0).get(42) is MISSING
    assert not MISSING and repr(MISSING) == "MISSING"


def test_accessors_compare_by_value():
    assert IndexAccessor(2) == IndexAccessor(2)
    assert len({IndexAccessor(2), IndexAccessor(2)}) == 1


def test_callable_accessor_calls_with_item():
    assert CallableAccessor(lambda r: r[0] * 2).get((21,)) == 42


def test_style_merge_later_non_none_wins():
    merged = Style.merge(Style(padding=1, max_width=5), Style(max_width=9), Style(padding=None))
    assert (merged.padding, merged.max_width) == (1, 9)


def _table():
    cols = [Column("A", style=Style(cell_halign=ColumnAlignment.AlignRight)), Column("B")]
    rows = [Row(item=None, cells=[Cell(1), Cell(2, style=Style(cell_halign=ColumnAlignment.AlignCenter))],
                style=Style(text_color="X"))]
    return Table(columns=cols, rows=rows, style=Style(padding=3))


def test_resolve_style_precedence_cell_row_column_table_default():
    t = _table()
    assert t.resolve_style(0).cell_halign is ColumnAlignment.AlignRight
    assert t.resolve_style(0).padding == 3
    assert t.resolve_style(0).wrap_mode is WrapMode.WRAP
    assert t.resolve_style(1, 0).cell_halign is ColumnAlignment.AlignCenter
    assert t.resolve_style(1, 0).text_color == "X"
    assert t.resolve_style(1).text_color == ""


def test_default_style_matches_0_1_defaults():
    assert DEFAULT_STYLE.wrap_prefix == " » "
    assert DEFAULT_STYLE.header_valign is ColumnAlignment.AlignBottom
    assert DEFAULT_STYLE.cell_valign is ColumnAlignment.AlignTop


def test_header_visible_auto():
    assert Table(columns=[Column(None)], rows=[]).header_visible() is False
    assert Table(columns=[Column(None), Column("x")], rows=[]).header_visible() is True
    assert Table(columns=[Column("x")], rows=[], show_header=False).header_visible() is False


def test_columns_do_not_share_style_instances():
    assert Column("a").style is not Column("b").style
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/v2/test_model.py -q`
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement the Interfaces block in `model.py` and `render/base.py`**

Use `from __future__ import annotations`. Import `Renderer` under `TYPE_CHECKING` to avoid a cycle.

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest -q && uv run ruff check`
Expected: all pass; ruff clean.

- [ ] **Step 5: Commit**

```bash
git add tableformatter/model.py tableformatter/render/base.py tests/v2
git commit -m "Add the v2 table model: Table, Column, Row, Cell, Style, accessors"
```

---

### Task 4: Ingestion registry and the list-of-lists path

**Files:**
- Create: `tableformatter/ingest/__init__.py` (exports `ingest`, `register_handler`, `register_inspector`, `ContainerHandler`, `ItemInspector`)
- Create: `tableformatter/ingest/registry.py`, `tableformatter/ingest/handlers.py`, `tableformatter/ingest/inspectors.py`
- Modify: `tableformatter/__init__.py` (export `ingest`, `Table`, `Style`)
- Test: `tests/v2/test_ingest.py`

**Interfaces:**
- Consumes: the `model` classes (Task 3).
- Produces:
  - `ContainerHandler` Protocol: `matches(self, data: Any) -> bool`; `items(self, data: Any) -> list[Any]`.
  - `ItemInspector` Protocol: `matches(self, item: Any) -> bool`; `columns(self, item: Any) -> list[Column]`.
  - `register_handler(handler: ContainerHandler, *, first: bool = True) -> None` and `register_inspector(inspector: ItemInspector, *, first: bool = True) -> None`. With `first=True` the new one goes before the built-ins.
  - Built-ins:
    - `IterableHandler`: matches any `Iterable` that is not `str`, `bytes`, `bytearray` or `Mapping`; `items` returns `list(data)`.
    - `SequenceInspector`: matches any `Sequence` that is not `str` or `bytes`; returns `[Column(None, IndexAccessor(i)) for i in range(len(item))]`.
  - `ingest(data: Any, columns: Sequence[str | Column] | None = None, *, handlers: Sequence[ContainerHandler] = (), inspectors: Sequence[ItemInspector] = ()) -> Table`
    1. The handler is the first of `[*handlers, *registered]` whose `matches(data)` is true. If none matches, raise `TypeError(f"tableformatter cannot ingest {type(data).__name__}")`.
    2. **Columns given:** a `str` becomes `Column(header=s)`; a `Column` is copied with `dataclasses.replace`. A copy whose `accessor` is `None` gets `IndexAccessor(position)`. (Name matching for mapping and object rows replaces this rule in slice 6.)
    3. **No columns given:** for each item, use the first matching inspector of `[*inspectors, *registered]`. If none matches, raise `TypeError(f"no inspector for row item of type {type(item).__name__}")`. The columns are the union of the inspectors' columns, deduplicated by accessor equality, in first-seen order.
    4. Rows: `Row(item, [Cell(col.accessor.get(item)) for col in columns])`. `show_header` is left `None`, so header visibility is automatic.

- [ ] **Step 1: Write the failing tests** in `tests/v2/test_ingest.py`

```python
import pytest

import tableformatter as tf
from tableformatter.ingest import register_handler
from tableformatter.model import MISSING, CallableAccessor, Column, IndexAccessor


def values(table):
    return [[c.value for c in r.cells] for r in table.rows]


def test_list_of_tuples_positional_columns_no_header():
    t = tf.ingest([("a", 1), ("b", 2)])
    assert [c.accessor for c in t.columns] == [IndexAccessor(0), IndexAccessor(1)]
    assert values(t) == [["a", 1], ["b", 2]]
    assert t.header_visible() is False


def test_ragged_rows_union_positions():
    t = tf.ingest([(1, 2, 3), (4,)])
    assert len(t.columns) == 3
    assert values(t)[1] == [4, MISSING, MISSING]


def test_empty_input():
    assert tf.ingest([]).columns == [] and tf.ingest([]).rows == []
    t = tf.ingest([()])
    assert t.columns == [] and len(t.rows) == 1


def test_generator_consumed_once():
    calls = []
    def gen():
        for i in range(3):
            calls.append(i)
            yield (i,)
    assert values(tf.ingest(gen())) == [[0], [1], [2]]
    assert calls == [0, 1, 2]


def test_strings_and_mappings_are_not_row_sequences():
    with pytest.raises(TypeError, match="cannot ingest str"):
        tf.ingest("abc")
    with pytest.raises(TypeError, match="cannot ingest dict"):
        tf.ingest({"a": [1]})
    with pytest.raises(TypeError, match="no inspector for row item of type str"):
        tf.ingest(["ab", "cd"])


def test_explicit_columns_bind_positionally_and_are_not_mutated():
    mult = Column("M", accessor=CallableAccessor(lambda r: r[0] * r[1]))
    given = ["X", Column("Y"), mult]
    t = tf.ingest([(2, 3)], columns=given)
    assert [c.header for c in t.columns] == ["X", "Y", "M"]
    assert values(t) == [[2, 3, 6]]
    assert given[1].accessor is None
    assert t.header_visible() is True


def test_per_call_and_registered_handlers_take_precedence():
    class Pairs:
        def matches(self, data): return isinstance(data, range)
        def items(self, data): return [(i, i * i) for i in data]
    assert values(tf.ingest(range(2), handlers=[Pairs()])) == [[0, 0], [1, 1]]
    register_handler(Pairs())
    try:
        assert values(tf.ingest(range(2))) == [[0, 0], [1, 1]]
    finally:
        from tableformatter.ingest import registry
        registry.HANDLERS.pop(0)
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/v2/test_ingest.py -q`
Expected: FAIL (`tf.ingest` missing).

- [ ] **Step 3: Implement the Interfaces block**

`registry.py` holds module-level lists `HANDLERS` and `INSPECTORS`, seeded with the built-ins, together with the two `register_*` functions.

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest -q && uv run ruff check`
Expected: all pass; ruff clean.

- [ ] **Step 5: Commit**

```bash
git add tableformatter/ingest tableformatter/__init__.py tests/v2/test_ingest.py
git commit -m "Add ingest() with handler and inspector registries; list-of-lists path"
```

---

### Task 5: Layout (display text, measure, wrap)

**Files:**
- Modify: `tableformatter/formatting.py` (add `cell_text`)
- Create: `tableformatter/render/builtin/layout.py`
- Test: `tests/v2/test_layout.py`

**Interfaces:**
- Consumes: `Table.resolve_style`, `MISSING` (Task 3); `display_width`, `text_wrap`, `TableTextWrapper`, `ELLIPSIS` (Task 2).
- Produces:
  - `formatting.cell_text(column: Column, cell: Cell) -> str`:
    - `MISSING` → `''`, without calling the formatter.
    - Otherwise, if the column has a formatter, `column.formatter(value)`; it is called even for `None` (`FormatBytes` relies on this).
    - Otherwise `None` → `''`, a `str` as is, anything else `str(value)`.
  - `layout.Layout`: a dataclass with these fields:
    - `widths: list[int]`: content width per column, excluding padding
    - `paddings: list[int]`
    - `header: list[list[str]] | None`: wrapped header lines per column; `None` when the header is hidden
    - `header_height: int`
    - `cells: list[list[list[str]]]`: `[row][column]` → wrapped lines
    - `row_heights: list[int]`
  - `layout.compute_layout(table: Table, show_header: bool) -> Layout`

**Algorithm.** Port from `TableFormatter.generate_table` in `_legacy.py`: the measuring loop, the block "trim all of the col_widths back to col_max_width", the header wrap, and the block "wrap all fields that exceed col_width". The transpose block is not ported. In the port:
- The text is `cell_text(...).splitlines()`.
- A column's natural width is the widest of its header (only when `show_header`) and every line of every cell.
- If `0 < max_width < natural`, the width becomes `max_width`; then `width = max(width, min_width)`.
- Wrap and truncate decisions compare each line with the column's `max_width` (as 0.1.x does, not with the final width), using the cell's resolved `wrap_mode` and `wrap_prefix`. Keep the 0.1.x truncation slicing, including its character-index arithmetic.
- `row_heights[i] = max(1, longest cell)`. `header_height = max(1, longest header)` when shown, else 0.

- [ ] **Step 1: Write the failing tests** in `tests/v2/test_layout.py`

```python
import tableformatter as tf
from tableformatter.formatting import cell_text
from tableformatter.model import MISSING, Cell, Column, Style, WrapMode
from tableformatter.render.builtin.layout import compute_layout


def test_cell_text_rules():
    col = Column("c")
    assert cell_text(col, Cell(MISSING)) == ""
    assert cell_text(col, Cell(None)) == ""
    assert cell_text(col, Cell(12)) == "12"
    seen = []
    fmt = Column("c", formatter=lambda v: seen.append(v) or "f")
    assert cell_text(fmt, Cell(None)) == "f" and seen == [None]
    assert cell_text(fmt, Cell(MISSING)) == "" and seen == [None]


def test_widths_include_header_and_widest_line():
    t = tf.ingest([("ab", "x\nlonger")], columns=["Header", "B"])
    lay = compute_layout(t, show_header=True)
    assert lay.widths == [6, 6] and lay.paddings == [1, 1]
    assert lay.cells[0][1] == ["x", "longer"] and lay.row_heights == [2]


def test_max_width_wraps_cell_and_header():
    t = tf.ingest([("aaa bbb ccc",)], columns=[Column("Num 1", style=Style(max_width=3))])
    lay = compute_layout(t, show_header=True)
    assert lay.widths == [3]
    assert lay.header == [["Num", "1"]] and lay.header_height == 2
    assert lay.cells[0][0] == ["aaa", "bbb", "ccc"]


def test_truncate_end_and_min_width():
    cols = [Column("A", style=Style(max_width=5, wrap_mode=WrapMode.TRUNCATE_END)),
            Column("B", style=Style(min_width=4))]
    lay = compute_layout(tf.ingest([("abcdefgh", "x")], columns=cols), show_header=True)
    assert lay.cells[0][0] == ["abcd…"]
    assert lay.widths == [5, 4]


def test_hidden_header_not_measured():
    lay = compute_layout(tf.ingest([("a",)], columns=["Long header"]), show_header=False)
    assert lay.widths == [1] and lay.header is None and lay.header_height == 0
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/v2/test_layout.py -q`
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement `cell_text`, `Layout` and `compute_layout`** as specified.

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest -q && uv run ruff check`
Expected: all pass; ruff clean.

- [ ] **Step 5: Commit**

```bash
git add tableformatter/formatting.py tableformatter/render/builtin/layout.py tests/v2/test_layout.py
git commit -m "Add the built-in renderer's layout stage"
```

---

### Task 6: Built-in renderer and parity with 0.1.x

**Files:**
- Create: `tableformatter/render/builtin/renderer.py`
- Modify: `tableformatter/render/builtin/__init__.py` (export `BuiltinRenderer` and the grid classes)
- Modify: `tableformatter/__init__.py` (export `BuiltinRenderer`)
- Test: `tests/v2/test_render_parity.py`, `tests/v2/test_render_edges.py`

**Interfaces:**
- Consumes: `compute_layout` (Task 5); `get_default_grid`, `TableColors`, `pad_to_width` (Task 2); `Table` (Task 3).
- Produces: `BuiltinRenderer(grid: Grid | None = None)`, whose `render(self, table: Table) -> str` satisfies `Renderer`. When `grid` is `None`, it uses `get_default_grid()` at render time. `Table.render()` with no argument uses it.

**Algorithm.** Port the drawing half of `TableFormatter.generate_table`, from `# ======= build column headers ========` through `# close table`, reading the `Layout` instead of the parallel lists. The rules:
- `show_header = table.header_visible() and grid.show_header`.
- `show_row_header = table.row_header`: it selects the `*_header_col_divider` characters between columns 0 and 1.
- Header and cell vertical and horizontal alignment come from `table.resolve_style`: per column for the header, per cell for cells.
- Header lines are wrapped as `TableColors.BOLD + padded + TableColors.RESET`.
- A cell line whose stripped text is non-empty, and whose resolved `text_color` is non-empty, is drawn as `text_color + padded + pad_string + TableColors.RESET`.
- Grid span methods receive the row index for data rows and `None` for the header.
- Border fills use `'{0:{pad}<{width}}'.format('', pad=span_char, width=...)`, so an empty span character fills with spaces. `test_basic_sparse_grid` pins this.
- A table with no columns renders as `''`.

**Translating 0.1.x options to v2**, for the parity tests and reused by slice 3's compatibility layer:

| 0.1.x argument | v2 equivalent |
|---|---|
| `width=n` | `Style(max_width=n)` |
| `cell_padding` | `Style(padding)` |
| `wrap_mode`, `wrap_prefix` | the `Style` fields of the same name |
| `header_halign`, `header_valign`, `cell_halign`, `cell_valign` | the `Style` fields of the same name |
| `formatter` | `Column.formatter` |
| `obj_formatter=f` | `accessor=CallableAccessor(f)` |
| `attrib='name'` (tuple rows in these tests) | the field's position |

- [ ] **Step 1: Write the failing parity tests** in `tests/v2/test_render_parity.py`

Each expected string is copied verbatim from the named 0.1.x test, and the docstring names its source. Use `GRID = tf.AlternatingRowGrid('', '')`, and pass `BuiltinRenderer(grid=...)` explicitly rather than relying on the global default.

```python
import tableformatter as tf
from tableformatter import BuiltinRenderer
from tableformatter.model import CallableAccessor, Column, ColumnAlignment as A, Style, WrapMode as W

GRID = tf.AlternatingRowGrid('', '')
ROWS = [('A1', 'A2', 'A3', 'A4'), ('B1', 'B2\nB2\nB2', 'B3', 'B4'), ('C1', 'C2', 'C3', 'C4'), ('D1', 'D2', 'D3', 'D4')]
COLS = ['Col1', 'Col2', 'Col3', 'Col4']
OPT_ROWS = [('Longer text that will trigger the column wrapping', 'A2', 5, 56),
            ('B1', 'B2\nB2\nB2', 23, 8), ('C1', 'C2', 4, 9), ('D1', 'D2', 7, 5)]
MULT = Column('Multiplied', accessor=CallableAccessor(lambda r: str(r[2] * r[3])))


def render(rows, columns=None, grid=GRID):
    return tf.ingest(rows, columns=columns).render(BuiltinRenderer(grid=grid))


def test_basic_table():
    """tests/test_simple.py::test_basic_table"""
    assert render(ROWS) == EXPECTED_BASIC

# Also, each with its expected string copied from the named source test:
#   test_basic_fancy_grid        render(ROWS, grid=tf.FancyGrid())
#   test_basic_sparse_grid       render(ROWS, grid=tf.SparseGrid())
#   test_table_with_header       render(ROWS, COLS)
#   test_object_table_fancy_grid render(ROWS, COLS, grid=tf.FancyGrid())   (tests/test_simple.py)
# and the seven tests in tests/test_columns.py, rendered from OPT_ROWS with
# columns translated by the table above, e.g. test_truncate_end_custom_padding:
#   [Column('First', style=Style(max_width=20, wrap_mode=W.TRUNCATE_END)),
#    Column('Second', style=Style(padding=3)),
#    Column('Num 1', style=Style(max_width=3)),
#    Column('Num 2'),
#    MULT]
```

- [ ] **Step 2: Write the failing edge tests** in `tests/v2/test_render_edges.py`

```python
import tableformatter as tf
from tableformatter import BuiltinRenderer
from tableformatter.model import Style

R = BuiltinRenderer(grid=tf.FancyGrid())


def test_ragged_rows_render_blank():
    out = tf.ingest([(1, 2, 3), (4,)]).render(R)
    assert "None" not in out and "MISSING" not in out
    lines = out.splitlines()
    assert len({len(l) for l in lines}) == 1


def test_empty_tables():
    assert tf.ingest([]).render(R) == ""
    header_only = tf.ingest([], columns=["A", "B"]).render(R)
    assert "A" in header_only and header_only.count("\n") == 4


def test_wide_and_ansi_text_aligns():
    red, reset = "\x1b[31m", "\x1b[0m"
    out = tf.ingest([("日本語", red + "x" + reset), ("ab", "y")], columns=["W", "C"]).render(R)
    from tableformatter.render.builtin.text import display_width
    assert len({display_width(l) for l in out.splitlines()}) == 1


def test_row_text_color_wraps_line_with_reset(monkeypatch):
    monkeypatch.setattr(tf.TableColors, "RESET", "<R>")
    t = tf.ingest([("a",)], columns=["A"])
    t.rows[0].style = Style(text_color="<C>")
    assert " <C>a <R>" in t.render(R)  # leading pad, colour, text, trailing pad, reset (0.1.x order)


def test_default_renderer_uses_default_grid():
    old = tf.DEFAULT_GRID
    try:
        tf.set_default_grid(tf.SparseGrid())
        assert "║" not in tf.ingest([("a",)]).render()
    finally:
        tf.set_default_grid(old)
```

- [ ] **Step 3: Run to verify they fail**

Run: `uv run pytest tests/v2/test_render_parity.py tests/v2/test_render_edges.py -q`
Expected: FAIL (`BuiltinRenderer` missing).

- [ ] **Step 4: Implement `BuiltinRenderer`** as specified.

- [ ] **Step 5: Run the whole suite**

Run: `uv run pytest -q && uv run ruff check`
Expected: all pass, including all 46 original tests, unmodified; ruff clean.

- [ ] **Step 6: Commit and close the card**

```bash
git add tableformatter tests/v2
git commit -m "Add BuiltinRenderer; v2 pipeline draws tables identical to 0.1.x"
tackdown edit TF-4 --state done --as claude --note "Model, ingest (list of lists) and built-in renderer at parity with 0.1.x."
```
