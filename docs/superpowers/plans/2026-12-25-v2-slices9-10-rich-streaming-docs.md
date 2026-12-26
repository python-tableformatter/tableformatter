# tableformatter 2.0 Slices 9–10 plus Streaming: Rich Renderer, Width Fitting, Streaming, README and Examples — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Rich can draw any `Table`; a table can be fitted to a width; rows can be streamed; and the README,
changelog and examples show the whole 2.0 library around "hand it anything".

**Spec:** `docs/superpowers/specs/2026-12-08-v2-design.md` (Rendering, Public API, Compatibility break) and
`docs/superpowers/specs/2026-12-25-v2-streaming-addendum.md`.

## Global Constraints

- Rich is optional: `import tableformatter` never imports it; `tableformatter.render.rich` raises an
  `ImportError` naming the `rich` extra when Rich is missing.
- Streamed chunks joined together equal the non-streamed render with the same `sample`.
- Every example program runs with only the dev dependencies and its output is saved under `examples/output/`.
- Speed guard holds. All work on `v2`. Tackdown: TF-11 (Task 1), TF-12 (Task 4); Tasks 2–3 get a new card.

## Review Focus

1. **Rich with ANSI-coloured cell text and row colours:** escape codes become Rich styles, not literal
   characters, and widths stay right. Test: Task 1 `test_ansi_text_becomes_styles`.
2. **A table narrower than its limit, and one that cannot fit** (more columns than characters): the first is
   untouched; the second never loops or crashes. Test: Task 2 `test_fit_edge_cases`.
3. **A stream shorter than the sample, an empty stream, and a consumer that stops early:** complete, closed
   tables in the first two cases; no error and nothing read past the stop in the third. Test: Task 3
   `test_stream_edges`.
4. **A streamed row with a key that was not in the sample, and a much wider value:** the key is ignored, the
   value wraps to the frozen width. Test: Task 3 `test_stream_equals_sampled_render`.
5. **Examples under a dumb terminal or a pipe:** no example needs a terminal; colour examples say when a
   library prints nothing because output is not a terminal. Test: Task 4 `test_examples_run`.

---

### Task 1: Rich renderer (TF-11)

**Files:** create `tableformatter/render/rich.py`; modify `tableformatter/__init__.py` (lazy `RichRenderer`,
`to_rich`); tests `tests/v2/test_rich.py`.

**Interfaces — produces:** `to_rich(table, *, box=None, **rich_table_options) -> rich.table.Table`;
`RichRenderer(*, width=None, box=None, color=False, **rich_table_options)` with `render(table) -> str`.
Mapped: header text, horizontal and vertical alignment (per cell where it differs), `max_width`/`min_width`,
wrap versus truncate (`TRUNCATE_END` → ellipsis, `TRUNCATE_HARD` → crop), padding, row colours and ANSI in
cell text (through `Text.from_ansi`), nested tables (as Rich tables), row header (bold first column),
`__rich__`/`__rich_repr__` values when no formatter applies. Ignored, and listed in the module docstring:
custom `Grid` classes, wrap prefix, front and middle truncation, `sample`.

### Task 2: Fit a table to a width

**Files:** `tableformatter/model.py`, `tableformatter/render/builtin/{layout,renderer}.py`; tests
`tests/v2/test_fit_width.py`.

**Interfaces — produces:** `Table.max_table_width: int | None`; `BuiltinRenderer(grid=None, palette=None,
width=None)` where `width` is an `int` or `"terminal"`; `layout.fit_widths(widths, minimums, available) ->
list[int]`; `compute_layout(..., frame=0)` narrows columns per the addendum.

### Task 3: Streaming

**Files:** create `tableformatter/stream.py`; modify `ingest/__init__.py` (row building shared),
`render/builtin/{layout,renderer}.py` (fixed widths; drawing in parts), `__init__.py`; tests
`tests/v2/test_stream.py`.

**Interfaces — produces:** `tf.stream(rows, columns=None, *, sample=20, grid_style=None, palette=None,
width=None, style=None, formatters=None, nesting_depth=0, properties=True, standard_signals=True,
annotations=True, handlers=(), inspectors=()) -> Iterator[str]`.

### Task 4: README, changelog and examples (TF-12)

**Files:** `README.md`, `CHANGELOG.md`, `examples/*.py` (new set; the 0.1.x examples move to
`examples/legacy_api/`), `examples/output/*.txt`, `examples/run_all.py`; tests `tests/v2/test_examples.py`.

- Examples, each a runnable program with comments explaining the API it shows: hand-it-anything tour; objects
  and classes; self-describing classes; columns and formatting; type formatters; nesting; the table model and
  transpose; grids and colours; widths, sampling and streaming; Rich; the 0.1.x API; edge cases.
- `CHANGELOG.md` carries the Compatibility break table and every deliberate difference recorded in the ledgers.
- `test_examples_run` runs every example and compares with the saved output.
