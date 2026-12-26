# tableformatter 2.0 Slices 4–5: Transpose on the Model; Public API on the New Core — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** `Table.transpose()` works on the model with options travelling with their axis (#30, #33), and
`tf.generate_table`, `tf.TableFormatter`, `tf.Column` and `tf.Row` run on the new core. The 0.1.x module leaves
the package.

**Architecture:** Transposing builds a new ordinary `Table`: each original column becomes a row whose style is
the column's style, each original row becomes a column whose style is the row's style, and each cell carries its
original column's formatter. The layout honours per-cell maximum widths, which is what makes a width set on a
(now) row constrain the display. `compat.py` keeps translating 0.1.x arguments; `TableFormatter` is rebuilt
on `legacy_table`. The 0.1.x module moves to `tests/legacy_0_1_x.py` as a test-only oracle, so the differential
tests and the speed guard keep a baseline.

**Tech Stack:** as before. **Spec:** `docs/superpowers/specs/2026-12-08-v2-design.md`.

## Global Constraints

- Python ≥3.10; `wcwidth` is the only runtime dependency; numpy/pandas never imported by the package.
- Every existing test under `tests/` passes unmodified at every commit (import-path changes excepted).
- A 0.1.x call with explicit columns draws the same table, except transposed tables with column options or row
  colours, which change on purpose (#30, #33).
- Speed guard: no more than 1.25× the 0.1.x time.
- All work stays on `v2`. Tackdown: TF-6 for Tasks 1–2, TF-7 for Task 3.

## Review Focus

1. **Transposing a table whose rows have colours:** the colour follows the data (a display column), not the
   display row. Test: Task 1 `test_transpose_row_colour_follows_the_data`.
2. **Transposing with a column width:** the width wraps that column's values wherever they are shown.
   Test: Task 1 `test_transpose_width_wraps_values`.
3. **Formatters after a transpose:** each value is still formatted by its original column's formatter, and the
   header cells are not. Test: Task 1 `test_transpose_keeps_formatters`.
4. **`tf.Row('abc')` in a one-column table:** one value, not three characters. Test: Task 3
   `test_row_single_string_value`.
5. **`TableFormatter` setters by column name and index, and an unknown name:** `ValueError('Invalid column
   name: x')` as in 0.1.x. Test: Task 3 `test_tableformatter_setters`.

---

### Task 1: `Table.transpose()` and per-cell widths (TF-6)

**Files:** `tableformatter/model.py`, `tableformatter/formatting.py`, `tableformatter/render/builtin/layout.py`;
tests `tests/v2/test_transpose.py`.

**Interfaces — produces:**
- `Cell(value=MISSING, style=None, formatter=None)`; `Cell.formatter` wins over the column's formatter in
  `cell_text`.
- Layout: a cell's maximum width is its resolved style's `max_width` (cell > row > column > table). A column is
  as wide as its widest cell after each is limited by its own maximum; `min_width` likewise from any cell. Tables
  with no row or cell styles keep the existing fast path.
- `Table.transpose() -> Table`:
  - new rows: one per original column, `item` = the original `Column`, `style` = a copy of its style;
  - new columns: if the header is visible, first a header column (cells = header text, right- and top-aligned,
    never formatted) and `row_header=True`; then one per original row with `style` = a copy of the row's style;
  - cells keep raw values, any cell style, and `formatter` = the original column's formatter;
  - if the original has `row_header`, the first original column becomes the header row: its texts are the new
    column headers and `show_header=True`; otherwise headers are `None` and `show_header=False`;
  - table style is copied; the original table is not modified.

- [ ] Step 1: tests — the three Review Focus tests plus `test_transpose_basic_shape`,
  `test_transpose_leaves_original_alone`, `test_row_max_width_limits_only_its_cells` (non-transposed).
- [ ] Step 2: run, expect FAIL (`Table has no attribute transpose`).
- [ ] Step 3: implement. Step 4: `uv run pytest -q && uv run ruff check`. Step 5: commit.

### Task 2: 0.1.x transposed tables through compat (TF-6)

**Files:** `tableformatter/compat.py`, `tests/conftest.py`, `tests/v2/test_compat.py`, `tests/v2/test_compat_fuzz.py`.

**Interfaces — produces:** `legacy_table(..., transpose=False, row_show_header=False)`: sets
`table.row_header = row_show_header`, then returns `table.transpose()` when `transpose`. The conftest wrapper now
compares transposed calls too. The fuzz test transposes about one case in ten among those with no column options
and no row colours (the cases where 0.1.x had no bug to fix), and also exercises `row_show_header`.

- [ ] Steps: tests first (`test_transposed_matches_0_1_x`, `test_row_show_header_matches_0_1_x`), fail,
  implement, suite + lint, commit, close TF-6.

### Task 3: Public API on the new core; 0.1.x module becomes a test oracle (TF-7)

**Files:** `tableformatter/model.py`, `tableformatter/compat.py`, `tableformatter/__init__.py`,
`tableformatter/ingest/*`, move `tableformatter/_legacy.py` → `tests/legacy_0_1_x.py`, `tests/conftest.py`,
`tests/v2/*`, `pyproject.toml` (ruff exclude).

**Interfaces — produces:**
- `Column(header=None, width=None, attrib=None, wrap_mode=None, wrap_prefix=None, cell_padding=None,
  header_halign=None, header_valign=None, cell_halign=None, cell_valign=None, formatter=None,
  obj_formatter=None, *, accessor=None, style=None, min_width=None)` — the 0.1.x argument order, then
  keyword-only model arguments. Attributes: `header, accessor, formatter, style, attrib, obj_formatter`.
  `Column.copy()`. Identity hash.
- `Row(*values, text_color=None, style=None)`: `values` tuple; `item` is the single value, or the tuple when
  there are several. `Row.of(item, cells=None, style=None)` builds one from an item directly.
- `ingest`: a `Row` among the data is unwrapped (its `item` and a copy of its style). An unbound `Column` gets
  `CallableAccessor(obj_formatter)`, else `NameAccessor(attrib)`, else `IndexAccessor(position)`. Handler-supplied
  columns are copied. `Extracted` is exported from `tableformatter.ingest`. `StructuredArrayHandler` requires
  `ndim == 1`.
- `compat`: specs may be `Column` objects and rows may be `Row` objects (positional path uses `row.values`).
  `compat.generate_table(rows, columns=None, grid_style=None, transpose=False, row_tagger=None, *,
  renderer=None) -> str`. `compat.TableFormatter` with the 0.1.x constructor, constants, the five setters and
  `generate_table(entries, force_transpose=False)`; `use_attribs` defaults to `False` there, as in 0.1.x.
- `tableformatter/__init__.py` exports these; the `_text_wrap`-style private aliases stay because the existing
  tests use them.
- `tests/legacy_0_1_x.py` is the frozen 0.1.x implementation. The conftest wrapper calls the real
  `tf.generate_table` and compares with the oracle, translating `Column`/`Row` objects to 0.1.x specs.

- [ ] Steps: tests first (`tests/v2/test_public_api.py`: the two Review Focus tests, `test_column_accepts_0_1_x_arguments`,
  `test_generate_table_renderer_option`, `test_ingest_accepts_row_objects`), fail, implement, suite + lint +
  `git grep _legacy tableformatter` is empty, commit, close TF-7.
