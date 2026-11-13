import unittest
import pandas as pd
from .filter_single import handle as filter_single_handle
from ._sample import sample_ts

class TestFilterSingle(unittest.TestCase):

    def test_handle_with_matching_value(self):
        s = pd.Series([10, 20, 30, 40, 50], index=pd.MultiIndex.from_tuples(
            [('a', 'x'), ('a', 'y'), ('b', 'x'), ('b', 'y'), ('c', 'x')], names=['first', 'second']))
        index = 'first'
        value = 'a'
        expected = pd.Series([10, 20], index=pd.MultiIndex.from_tuples(
            [('a', 'x'), ('a', 'y')], names=['first', 'second']))
        result = filter_single_handle(s, index, value)
        pd.testing.assert_series_equal(result, expected)

    def test_handle_with_no_matching_value(self):
        s = pd.Series([10, 20, 30, 40, 50], index=pd.MultiIndex.from_tuples(
            [('a', 'x'), ('a', 'y'), ('b', 'x'), ('b', 'y'), ('c', 'x')], names=['first', 'second']))
        index = 'first'
        value = 'd'
        # int64, as the brick returns: dtype=int is int32 in Pyodide (wasm32)
        expected = pd.Series([], dtype='int64', index=pd.MultiIndex.from_tuples(
            [], names=['first', 'second']))
        result = filter_single_handle(s, index, value)
        pd.testing.assert_series_equal(result, expected, check_index_type=False)

    def test_handle_with_empty_series(self):
        s = pd.Series([], dtype=int, index=pd.MultiIndex.from_tuples(
            [], names=['first', 'second']))
        index = 'first'
        value = 'a'
        expected = pd.Series([], dtype=int, index=pd.MultiIndex.from_tuples(
            [], names=['first', 'second']))
        result = filter_single_handle(s, index, value)
        pd.testing.assert_series_equal(result, expected)

    def test_handle_with_partial_matching_value(self):
        s = pd.Series([10, 20, 30, 40, 50], index=pd.MultiIndex.from_tuples(
            [('a', 'x'), ('a', 'y'), ('b', 'x'), ('b', 'y'), ('c', 'x')], names=['first', 'second']))
        index = 'first'
        value = 'b'
        expected = pd.Series([30, 40], index=pd.MultiIndex.from_tuples(
            [('b', 'x'), ('b', 'y')], names=['first', 'second']))
        result = filter_single_handle(s, index, value)
        pd.testing.assert_series_equal(result, expected)

    def test_timeseries_ragged_id(self):
        s = sample_ts()
        result = filter_single_handle(s, 'id', 'MSFT')
        self.assertEqual(result.index.get_level_values('id').unique().tolist(), ['MSFT'])
        close = result.xs('close', level='field')
        self.assertTrue(pd.isna(close.iloc[0]))
        self.assertEqual(close.iloc[1:].tolist(), [201.0, 202.0, 203.0])
        self.assertEqual(list(result.index.names), ['timestamp', 'id', 'field'])
        pd.testing.assert_series_equal(s, sample_ts())

    def test_timeseries_by_field(self):
        result = filter_single_handle(sample_ts(), 'field', 'open')
        self.assertEqual(result.xs('IBM', level='id').tolist(), [299.5, 300.5, 301.5, 302.5])