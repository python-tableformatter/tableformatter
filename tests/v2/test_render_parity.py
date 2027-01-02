"""The v2 pipeline (ingest -> Table -> BuiltinRenderer) must draw exactly what 0.1.x draws.

Each expected string is copied verbatim from the 0.1.x test named in the docstring. The 0.1.x column tests use
objects with named attributes; here the same values are tuples, with the column options translated to v2.
"""
import tableformatter as tfmt
from tableformatter import BuiltinRenderer
from tableformatter.model import CallableAccessor, Column, Style
from tableformatter.model import ColumnAlignment as A
from tableformatter.model import WrapMode as W

GRID = tfmt.AlternatingRowGrid('', '')
ROWS = [('A1', 'A2', 'A3', 'A4'), ('B1', 'B2\nB2\nB2', 'B3', 'B4'), ('C1', 'C2', 'C3', 'C4'), ('D1', 'D2', 'D3', 'D4')]
COLS = ['Col1', 'Col2', 'Col3', 'Col4']
OPT_ROWS = [('Longer text that will trigger the column wrapping', 'A2', 5, 56),
            ('B1', 'B2\nB2\nB2', 23, 8), ('C1', 'C2', 4, 9), ('D1', 'D2', 7, 5)]
MULT = Column('Multiplied', accessor=CallableAccessor(lambda r: str(r[2] * r[3])))


def int2word(num):
    """The subset of tests/test_columns.py::int2word these values need."""
    return {5: 'Five', 8: 'Eight', 9: 'Nine', 56: 'Fifty-six'}[num]


def render(rows, columns=None, grid=GRID):
    table = tfmt.ingest(rows, columns=columns)
    table.default_formatters = False  # these pin what 0.1.x drew: str() of every value, numbers not aligned
    return table.render(BuiltinRenderer(grid=grid))


def test_basic_table():
    """tests/test_simple.py::test_basic_table"""
    expected = '''
╔════╤════╤════╤════╗
║ A1 │ A2 │ A3 │ A4 ║
║ B1 │ B2 │ B3 │ B4 ║
║    │ B2 │    │    ║
║    │ B2 │    │    ║
║ C1 │ C2 │ C3 │ C4 ║
║ D1 │ D2 │ D3 │ D4 ║
╚════╧════╧════╧════╝
'''.lstrip('\n')
    assert render(ROWS) == expected


def test_basic_fancy_grid():
    """tests/test_simple.py::test_basic_fancy_grid"""
    expected = '''
╔════╤════╤════╤════╗
║ A1 │ A2 │ A3 │ A4 ║
╟────┼────┼────┼────╢
║ B1 │ B2 │ B3 │ B4 ║
║    │ B2 │    │    ║
║    │ B2 │    │    ║
╟────┼────┼────┼────╢
║ C1 │ C2 │ C3 │ C4 ║
╟────┼────┼────┼────╢
║ D1 │ D2 │ D3 │ D4 ║
╚════╧════╧════╧════╝
'''.lstrip('\n')
    assert render(ROWS, grid=tfmt.FancyGrid()) == expected


def test_basic_sparse_grid():
    """tests/test_simple.py::test_basic_sparse_grid"""
    expected = (' A1  A2  A3  A4 \n'
                ' B1  B2  B3  B4 \n'
                '     B2         \n'
                '     B2         \n'
                ' C1  C2  C3  C4 \n'
                ' D1  D2  D3  D4 \n'
                '                \n')
    assert render(ROWS, grid=tfmt.SparseGrid()) == expected


def test_table_with_header():
    """tests/test_simple.py::test_table_with_header"""
    expected = '''
╔══════╤══════╤══════╤══════╗
║ Col1 │ Col2 │ Col3 │ Col4 ║
╠══════╪══════╪══════╪══════╣
║ A1   │ A2   │ A3   │ A4   ║
║ B1   │ B2   │ B3   │ B4   ║
║      │ B2   │      │      ║
║      │ B2   │      │      ║
║ C1   │ C2   │ C3   │ C4   ║
║ D1   │ D2   │ D3   │ D4   ║
╚══════╧══════╧══════╧══════╝
'''.lstrip('\n')
    assert render(ROWS, COLS) == expected


def test_object_table_fancy_grid():
    """tests/test_simple.py::test_object_table_fancy_grid"""
    expected = '''
╔══════╤══════╤══════╤══════╗
║ Col1 │ Col2 │ Col3 │ Col4 ║
╠══════╪══════╪══════╪══════╣
║ A1   │ A2   │ A3   │ A4   ║
╟──────┼──────┼──────┼──────╢
║ B1   │ B2   │ B3   │ B4   ║
║      │ B2   │      │      ║
║      │ B2   │      │      ║
╟──────┼──────┼──────┼──────╢
║ C1   │ C2   │ C3   │ C4   ║
╟──────┼──────┼──────┼──────╢
║ D1   │ D2   │ D3   │ D4   ║
╚══════╧══════╧══════╧══════╝
'''.lstrip('\n')
    assert render(ROWS, COLS, grid=tfmt.FancyGrid()) == expected


def test_wrapped_object_formatter():
    """tests/test_columns.py::test_wrapped_object_formatter"""
    expected = '''
╔══════════════════════╤════════╤═════╤═══════╤════════════╗
║                      │        │ Num │       │            ║
║ First                │ Second │ 1   │ Num 2 │ Multiplied ║
╠══════════════════════╪════════╪═════╪═══════╪════════════╣
║ Longer text that     │ A2     │ 5   │ 56    │ 280        ║
║ will trigger the     │        │     │       │            ║
║ column wrapping      │        │     │       │            ║
║ B1                   │ B2     │ 23  │ 8     │ 184        ║
║                      │ B2     │     │       │            ║
║                      │ B2     │     │       │            ║
║ C1                   │ C2     │ 4   │ 9     │ 36         ║
║ D1                   │ D2     │ 7   │ 5     │ 35         ║
╚══════════════════════╧════════╧═════╧═══════╧════════════╝
'''.lstrip('\n')
    assert render(OPT_ROWS, [
        Column('First', style=Style(max_width=20)),
        Column('Second'),
        Column('Num 1', style=Style(max_width=3)),
        Column('Num 2'),
        MULT,
    ]) == expected


def test_wrapped_indent_center_header():
    """tests/test_columns.py::test_wrapped_indent_center_header"""
    expected = '''
╔══════════════════════╤════════╤═════╤═══════╤════════════╗
║                      │        │ Num │       │            ║
║ First                │ Second │  1  │ Num 2 │ Multiplied ║
╠══════════════════════╪════════╪═════╪═══════╪════════════╣
║ Longer text that     │ A2     │ 5   │ 56    │ 280        ║
║  » will trigger the  │        │     │       │            ║
║  » column wrapping   │        │     │       │            ║
║ B1                   │ B2     │ 23  │ 8     │ 184        ║
║                      │ B2     │     │       │            ║
║                      │ B2     │     │       │            ║
║ C1                   │ C2     │ 4   │ 9     │ 36         ║
║ D1                   │ D2     │ 7   │ 5     │ 35         ║
╚══════════════════════╧════════╧═════╧═══════╧════════════╝
'''.lstrip('\n')
    assert render(OPT_ROWS, [
        Column('First', style=Style(max_width=20, wrap_mode=W.WRAP_WITH_INDENT)),
        Column('Second'),
        Column('Num 1', style=Style(max_width=3, header_halign=A.AlignCenter)),
        Column('Num 2'),
        MULT,
    ]) == expected


def test_wrapped_custom_indent_header_right_header_top():
    """tests/test_columns.py::test_wrapped_custom_indent_header_right_header_top"""
    expected = '''
╔══════════════════════╤════════╤═════╤═══════╤════════════╗
║                      │        │ Num │ Num 2 │            ║
║ First                │ Second │   1 │       │ Multiplied ║
╠══════════════════════╪════════╪═════╪═══════╪════════════╣
║ Longer text that     │   A2   │ 5   │ 56    │ 280        ║
║ >>> will trigger the │        │     │       │            ║
║ >>> column wrapping  │        │     │       │            ║
║ B1                   │   B2   │ 23  │ 8     │ 184        ║
║                      │   B2   │     │       │            ║
║                      │   B2   │     │       │            ║
║ C1                   │   C2   │ 4   │ 9     │ 36         ║
║ D1                   │   D2   │ 7   │ 5     │ 35         ║
╚══════════════════════╧════════╧═════╧═══════╧════════════╝
'''.lstrip('\n')
    assert render(OPT_ROWS, [
        Column('First', style=Style(max_width=20, wrap_mode=W.WRAP_WITH_INDENT, wrap_prefix='>>> ')),
        Column('Second', style=Style(cell_halign=A.AlignCenter)),
        Column('Num 1', style=Style(max_width=3, header_halign=A.AlignRight)),
        Column('Num 2', style=Style(header_valign=A.AlignTop)),
        MULT,
    ]) == expected


def test_truncate_end_custom_padding():
    """tests/test_columns.py::test_truncate_end_custom_padding"""
    expected = '''
╔══════════════════════╤════════════╤═════╤═══════╤════════════╗
║                      │            │ Num │       │            ║
║ First                │   Second   │ 1   │ Num 2 │ Multiplied ║
╠══════════════════════╪════════════╪═════╪═══════╪════════════╣
║ Longer text that wi… │   A2       │ 5   │ 56    │ 280        ║
║ B1                   │   B2       │ 23  │ 8     │ 184        ║
║                      │   B2       │     │       │            ║
║                      │   B2       │     │       │            ║
║ C1                   │   C2       │ 4   │ 9     │ 36         ║
║ D1                   │   D2       │ 7   │ 5     │ 35         ║
╚══════════════════════╧════════════╧═════╧═══════╧════════════╝
'''.lstrip('\n')
    assert render(OPT_ROWS, [
        Column('First', style=Style(max_width=20, wrap_mode=W.TRUNCATE_END)),
        Column('Second', style=Style(padding=3)),
        Column('Num 1', style=Style(max_width=3)),
        Column('Num 2'),
        MULT,
    ]) == expected


def test_truncate_front_custom_padding_cell_align_right():
    """tests/test_columns.py::test_truncate_front_custom_padding_cell_align_right"""
    expected = '''
╔══════════════════════╤════════════════╤═══════╤═══════╤════════════╗
║ First                │     Second     │ Num 1 │ Num 2 │ Multiplied ║
╠══════════════════════╪════════════════╪═══════╪═══════╪════════════╣
║ …the column wrapping │         A2     │ 5     │ 56    │ 280        ║
║ B1                   │         B2     │ 23    │ 8     │ 184        ║
║                      │         B2     │       │       │            ║
║                      │         B2     │       │       │            ║
║ C1                   │         C2     │ 4     │ 9     │ 36         ║
║ D1                   │         D2     │ 7     │ 5     │ 35         ║
╚══════════════════════╧════════════════╧═══════╧═══════╧════════════╝
'''.lstrip('\n')
    assert render(OPT_ROWS, [
        Column('First', style=Style(max_width=20, wrap_mode=W.TRUNCATE_FRONT)),
        Column('Second', style=Style(padding=5, cell_halign=A.AlignRight)),
        Column('Num 1'),
        Column('Num 2'),
        MULT,
    ]) == expected


def test_truncate_middle_cell_align_bottom():
    """tests/test_columns.py::test_truncate_middle_cell_align_bottom"""
    expected = '''
╔══════════════════════╤════════╤═══════╤═══════╤════════════╗
║ First                │ Second │ Num 1 │ Num 2 │ Multiplied ║
╠══════════════════════╪════════╪═══════╪═══════╪════════════╣
║ Longer t … wrapping  │ A2     │ 5     │ 56    │ 280        ║
║ B1                   │ B2     │ 23    │       │ 184        ║
║                      │ B2     │       │       │            ║
║                      │ B2     │       │ 8     │            ║
║ C1                   │ C2     │ 4     │ 9     │ 36         ║
║ D1                   │ D2     │ 7     │ 5     │ 35         ║
╚══════════════════════╧════════╧═══════╧═══════╧════════════╝
'''.lstrip('\n')
    assert render(OPT_ROWS, [
        Column('First', style=Style(max_width=20, wrap_mode=W.TRUNCATE_MIDDLE)),
        Column('Second'),
        Column('Num 1'),
        Column('Num 2', style=Style(cell_valign=A.AlignBottom)),
        MULT,
    ]) == expected


def test_truncate_hard_field_formatter():
    """tests/test_columns.py::test_truncate_hard_field_formatter"""
    expected = '''
╔══════════════════════╤════════╤═══════╤═══════════╤════════════╗
║ First                │ Second │ Num 1 │ Num 2     │ Multiplied ║
╠══════════════════════╪════════╪═══════╪═══════════╪════════════╣
║ Longer text that wil │ A2     │ 5     │ Fifty-six │ 280        ║
║ B1                   │ B2     │ 23    │ Eight     │ 184        ║
║                      │ B2     │       │           │            ║
║                      │ B2     │       │           │            ║
║ C1                   │ C2     │ 4     │ Nine      │ 36         ║
║ D1                   │ D2     │ 7     │ Five      │ 35         ║
╚══════════════════════╧════════╧═══════╧═══════════╧════════════╝
'''.lstrip('\n')
    assert render(OPT_ROWS, [
        Column('First', style=Style(max_width=20, wrap_mode=W.TRUNCATE_HARD)),
        Column('Second'),
        Column('Num 1'),
        Column('Num 2', formatter=int2word),
        MULT,
    ]) == expected
