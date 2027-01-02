import pytest

import tableformatter as tfmt


def values(table):
    return [[r.cell(c).value for c in table.columns] for r in table.rows]


def test_dict_of_columns():
    t = tfmt.ingest({"col1": [1, 5], "col2": (2, 6)})
    assert [c.header for c in t.columns] == ["col1", "col2"]
    assert values(t) == [[1, 2], [5, 6]]


def test_empty_dict_is_an_empty_table():
    t = tfmt.ingest({})
    assert t.columns == [] and t.rows == [] and t.render() == ""


def test_unequal_dict_of_columns_is_a_row_per_key():
    t = tfmt.ingest({"a": [1, 2], "b": [3]})
    assert [r.cell(t.columns[0]).value for r in t.rows] == ["a", "b"]


def test_dataframe_labels_are_strings_and_index_is_dropped():
    pd = pytest.importorskip("pandas")
    df = pd.DataFrame({1: [10, 20], ("x", "y"): ["a", "b"]}, index=["r1", "r2"])
    t = tfmt.ingest(df)
    assert [c.header for c in t.columns] == ["1", "('x', 'y')"]
    assert [[str(v) for v in row] for row in values(t)] == [["10", "a"], ["20", "b"]]


def test_structured_and_record_arrays():
    np = pytest.importorskip("numpy")
    rec = np.rec.array([(1, 2.0, "Hello"), (2, 3.0, "World")], dtype=[("foo", "i4"), ("bar", "f4"), ("baz", "U10")])
    for data in (rec, np.array(rec)):
        t = tfmt.ingest(data)
        assert [c.header for c in t.columns] == ["foo", "bar", "baz"]
        assert [[str(v) for v in row] for row in values(t)] == [["1", "2.0", "Hello"], ["2", "3.0", "World"]]


def test_numpy_2d_array_rows_are_positional():
    np = pytest.importorskip("numpy")
    t = tfmt.ingest(np.array([[1, 2], [3, 4]]))
    assert t.header_visible() is False
    assert [[int(v) for v in row] for row in values(t)] == [[1, 2], [3, 4]]


def test_numpy_and_pandas_are_not_imported_by_ingest():
    import subprocess
    import sys
    code = ("import sys, tableformatter as tfmt; tfmt.ingest([(1,)]); tfmt.ingest({'a': [1]}); "
            "print('numpy' in sys.modules, 'pandas' in sys.modules)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.strip() == "False False"
