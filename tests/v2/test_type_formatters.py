import datetime
import decimal

import pytest

import tableformatter as tfmt
from tableformatter import compat
from tableformatter.formatting import find_formatter

GRID = tfmt.BuiltinRenderer(grid=tfmt.FancyGrid())


class Base:
    pass


class Child(Base):
    pass


@pytest.fixture
def registered():
    added = []

    def register(kind, formatter):
        tfmt.register_formatter(kind, formatter)
        added.append(kind)

    yield register
    for kind in added:
        tfmt.unregister_formatter(kind)


def test_global_type_formatter_applies_in_any_column(registered):
    registered(datetime.date, lambda d: d.strftime("%d %b %Y"))
    out = GRID.render(tfmt.ingest([{"when": datetime.date(2026, 12, 25), "n": 1}]))
    assert "25 Dec 2026" in out


def test_lookup_walks_the_mro_most_specific_first(registered):
    registered(Base, lambda v: "base")
    assert find_formatter(Child)(Child()) == "base"
    registered(Child, lambda v: "child")
    assert find_formatter(Child)(Child()) == "child" and find_formatter(Base)(Base()) == "base"
    assert find_formatter(int, defaults=False) is None and find_formatter(int) is not None  # built in: AlignDecimal


def test_table_formatter_beats_global_and_column_formatter_beats_both(registered):
    registered(decimal.Decimal, lambda d: "global")
    rows = [(decimal.Decimal("1.5"), decimal.Decimal("2.5"))]
    table = tfmt.ingest(rows, columns=["A", tfmt.Column("B", formatter=lambda v: "column")])
    assert "global" in GRID.render(table) and "column" in GRID.render(table)
    table.formatters[decimal.Decimal] = lambda d: "table"
    out = GRID.render(table)
    assert "table" in out and "global" not in out and "column" in out


def test_type_formatter_for_none_and_bool(registered):
    registered(type(None), lambda v: "-")
    registered(bool, lambda v: "yes" if v else "no")
    out = GRID.render(tfmt.ingest([(None, True, False, 1)]))
    assert out.splitlines()[1] == "║ - │ yes │ no │ 1 ║"


def test_unregister_unknown_type_raises():
    with pytest.raises(KeyError):
        tfmt.unregister_formatter(complex)


def test_bundled_formatters_still_work_as_column_formatters():
    out = GRID.render(tfmt.ingest([(2048, 1234567)], columns=[tfmt.Column("B", formatter=tfmt.FormatBytes()),
                                                             tfmt.Column("C", formatter=tfmt.FormatCommas())]))
    assert "2.00 KB" in out and "1,234,567" in out


def test_generate_table_uses_type_formatters(registered):
    registered(float, lambda f: f"{f:.1f}")
    out = compat.generate_table([(3.14159,)], ["Pi"])  # not tfmt.generate_table: the test suite compares that with 0.1.x
    assert "3.1" in out and "3.14" not in out
