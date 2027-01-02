import dataclasses

import pytest

import tableformatter as tfmt

GRID = tfmt.BuiltinRenderer(grid=tfmt.FancyGrid())


@dataclasses.dataclass
class Address:
    city: str
    zip: str


@dataclasses.dataclass
class Person:
    name: str
    address: Address
    tags: list


PEOPLE = [Person("Ann", Address("Oslo", "0150"), ["a", "b"]), Person("Bo", Address("Rome", "00100"), [])]


def headers(table):
    return [c.header for c in table.columns]


def test_default_is_str():
    assert "Address(city='Oslo', zip='0150')" in GRID.render(tfmt.ingest(PEOPLE))


def test_flatten_at_ingest():
    t = tfmt.ingest(PEOPLE, columns=["name", tfmt.Column("address", nesting="flatten")])
    assert headers(t) == ["name", "address.city", "address.zip"]
    assert GRID.render(t) == ("╔══════╤══════════════╤═════════════╗\n"
                              "║ name │ address.city │ address.zip ║\n"
                              "╠══════╪══════════════╪═════════════╣\n"
                              "║ Ann  │ Oslo         │ 0150        ║\n"
                              "╟──────┼──────────────┼─────────────╢\n"
                              "║ Bo   │ Rome         │ 00100       ║\n"
                              "╚══════╧══════════════╧═════════════╝\n")


def test_flatten_after_ingest_and_one_level_per_call():
    t = tfmt.ingest([{"id": 1, "a": {"b": {"c": 5}, "d": 2}}])
    children = t.flatten(t.columns[1])
    assert headers(t) == ["id", "a.b", "a.d"] and children == t.columns[1:]
    t.flatten(t.columns[1])
    assert headers(t) == ["id", "a.b.c", "a.d"]
    assert [t.rows[0].cell(c).value for c in t.columns] == [1, 5, 2]


def test_flatten_leaves_sequences_scalars_and_formatted_columns_alone():
    t = tfmt.ingest(PEOPLE)
    assert t.flatten(t.columns[2]) == [t.columns[2]] and t.flatten(t.columns[0]) == [t.columns[0]]
    t.formatters[Address] = lambda a: a.city
    assert t.flatten(t.columns[1]) == [t.columns[1]] and headers(t) == ["name", "address", "tags"]


def test_flatten_with_missing_and_none_values():
    t = tfmt.ingest([{"k": {"x": 1}}, {"k": None}, {"other": 2}])
    t.flatten(t.columns[0])
    assert headers(t) == ["k.x", "other"]
    assert GRID.render(t).count("║ 1   │") == 1


def test_flatten_from_a_class_annotation():
    @dataclasses.dataclass
    class Order:
        ident: int
        ship_to: Address = dataclasses.field(metadata={"tableformatter": {"nesting": "flatten", "header": "to"}})

    assert headers(tfmt.ingest([Order(1, Address("Oslo", "0150"))])) == ["ident", "to.city", "to.zip"]


def test_nested_column_draws_a_table_in_the_cell():
    t = tfmt.ingest(PEOPLE, columns=["name", tfmt.Column("address", nesting=tfmt.Nesting.NESTED), "tags"])
    assert GRID.render(t) == ("╔══════╤══════════════╤════════════╗\n"
                              "║ name │ address      │ tags       ║\n"
                              "╠══════╪══════════════╪════════════╣\n"
                              "║ Ann  │ city │ zip   │ ['a', 'b'] ║\n"
                              "║      │ ─────┼─────  │            ║\n"
                              "║      │ Oslo │ 0150  │            ║\n"
                              "╟──────┼──────────────┼────────────╢\n"
                              "║ Bo   │ city │ zip   │ []         ║\n"
                              "║      │ ─────┼────── │            ║\n"
                              "║      │ Rome │ 00100 │            ║\n"
                              "╚══════╧══════════════╧════════════╝\n")


def test_nesting_depth_applies_to_containers_but_not_lists_of_scalars():
    t = tfmt.ingest([{"id": 1, "items": [{"sku": "x", "n": 2}, {"sku": "y", "n": 1}], "tags": ["a", "b"]}])
    t.nesting_depth = 1
    out = GRID.render(t)
    assert "sku │ n" in out and "x   │ 2" in out and "['a', 'b']" in out


def test_nested_depth_is_bounded():
    loop = {"name": "root"}
    loop["self"] = loop
    t = tfmt.ingest([loop])
    t.nesting_depth = 3
    out = GRID.render(t)
    assert out.count("root") == 3 and "{'name': 'root', 'self': {...}}" in out
    deep = {"a": {"b": {"c": {"d": 1}}}}
    t = tfmt.ingest([deep])
    t.nesting_depth = 1
    # One nested table: the keys of a dict of dicts are its rows and the inner keys its columns; below that, text.
    assert "b ║ {'d': 1}" in GRID.render(t)


def test_formatter_wins_over_nesting():
    t = tfmt.ingest(PEOPLE)
    t.nesting_depth = 2
    t.formatters[Address] = lambda a: f"{a.city} ({a.zip})"
    assert "Oslo (0150)" in GRID.render(t) and "city" not in GRID.render(t)


def test_nested_tables_use_the_parent_formatters_and_survive_transpose():
    t = tfmt.ingest([{"p": {"amount": 1234567}}])
    t.nesting_depth = 1
    t.formatters[int] = tfmt.FormatCommas()
    assert "1,234,567" in GRID.render(t)
    assert "1,234,567" in GRID.render(t.transpose())


def test_nesting_values_and_bad_mode():
    assert tfmt.Column("x", nesting="nested").nesting is tfmt.Nesting.NESTED
    with pytest.raises(ValueError):
        tfmt.Column("x", nesting="sideways")


def test_inner_grid_alone():
    out = tfmt.BuiltinRenderer(grid=tfmt.InnerGrid()).render(tfmt.ingest([(1, 22)], columns=["A", "B"]))
    assert out == " A │ B  \n───┼────\n 1 │ 22 \n"


def test_generate_table_honours_column_nesting():
    from tableformatter import compat

    flat = compat.generate_table(PEOPLE, ["name", tfmt.Column("address", nesting="flatten")], grid_style=tfmt.FancyGrid())
    assert flat.splitlines()[1] == "║ name │ address.city │ address.zip ║"
    nested = compat.generate_table(PEOPLE, ["name", tfmt.Column("address", nesting="nested")], grid_style=tfmt.FancyGrid())
    assert "║ Ann  │ city │ zip   ║" in nested
    dicts = compat.generate_table([{"id": 1, "geo": {"lat": 59.9}}, {"id": 2, "geo": None}, {"id": 3}],
                                  ["id", tfmt.Column("geo", nesting="flatten")], grid_style=tfmt.FancyGrid())
    assert dicts.splitlines()[1] == "║ id │ geo.lat ║"
