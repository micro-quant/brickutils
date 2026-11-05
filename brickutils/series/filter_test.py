import unittest
import pandas as pd
from .filter import handle as filter_handle
from ._sample import sample_ts

class TestSeriesFilter(unittest.TestCase):

    def test_handle_with_matching_values(self):
        s = pd.Series([10, 20, 30, 40, 50], index=pd.MultiIndex.from_tuples(
            [('a', 'x'), ('a', 'y'), ('b', 'x'), ('b', 'y'), ('c', 'x')], names=['first', 'second']))
        index = 'first'
        values = ['a', 'b']
        expected = pd.Series([10, 20, 30, 40], index=pd.MultiIndex.from_tuples(
            [('a', 'x'), ('a', 'y'), ('b', 'x'), ('b', 'y')], names=['first', 'second']))
        result = filter_handle(s, index, values)
        pd.testing.assert_series_equal(result, expected)

    def test_handle_with_no_matching_values(self):
        s = pd.Series([10, 20, 30, 40, 50], index=pd.MultiIndex.from_tuples(
            [('a', 'x'), ('a', 'y'), ('b', 'x'), ('b', 'y'), ('c', 'x')], names=['first', 'second']))
        index = 'first'
        values = ['d']
        # int64, as the brick returns: dtype=int is int32 in Pyodide (wasm32)
        expected = pd.Series([], dtype='int64', index=pd.MultiIndex.from_tuples(
            [], names=['first', 'second']))
        result = filter_handle(s, index, values)
        pd.testing.assert_series_equal(result, expected, check_index_type=False)

    def test_handle_with_empty_series(self):
        s = pd.Series([], dtype=int, index=pd.MultiIndex.from_tuples(
            [], names=['first', 'second']))
        index = 'first'
        values = ['a']
        expected = pd.Series([], dtype=int, index=pd.MultiIndex.from_tuples(
            [], names=['first', 'second']))
        result = filter_handle(s, index, values)
        pd.testing.assert_series_equal(result, expected)

    def test_handle_with_empty_values(self):
        s = pd.Series([10, 20, 30, 40, 50], index=pd.MultiIndex.from_tuples(
            [('a', 'x'), ('a', 'y'), ('b', 'x'), ('b', 'y'), ('c', 'x')], names=['first', 'second']))
        index = 'first'
        values = []
        # int64, as the brick returns: dtype=int is int32 in Pyodide (wasm32)
        expected = pd.Series([], dtype='int64', index=pd.MultiIndex.from_tuples(
            [], names=['first', 'second']))
        result = filter_handle(s, index, values)
        pd.testing.assert_series_equal(result, expected, check_index_type=False)

    def test_handle_with_partial_matching_values(self):
        s = pd.Series([10, 20, 30, 40, 50], index=pd.MultiIndex.from_tuples(
            [('a', 'x'), ('a', 'y'), ('b', 'x'), ('b', 'y'), ('c', 'x')], names=['first', 'second']))
        index = 'first'
        values = ['a', 'c']
        expected = pd.Series([10, 20, 50], index=pd.MultiIndex.from_tuples(
            [('a', 'x'), ('a', 'y'), ('c', 'x')], names=['first', 'second']))
        result = filter_handle(s, index, values)
        pd.testing.assert_series_equal(result, expected)

    def test_timeseries_by_id(self):
        s = sample_ts()
        result = filter_handle(s, 'id', ['MSFT', 'IBM'])
        self.assertEqual(result.index.get_level_values('id').unique().tolist(), ['MSFT', 'IBM'])
        self.assertEqual(len(result), 4 * 2 * 2)
        pd.testing.assert_series_equal(result.xs('IBM', level='id'), s.xs('IBM', level='id'))
        pd.testing.assert_series_equal(s, sample_ts())

    def test_timeseries_by_field(self):
        result = filter_handle(sample_ts(), 'field', ['close'])
        self.assertEqual(result.index.get_level_values('field').unique().tolist(), ['close'])
        self.assertEqual(result.xs('AAPL', level='id').tolist(), [100.0, 101.0, 102.0, 103.0])
        self.assertEqual(list(result.index.names), ['timestamp', 'id', 'field'])

    def test_unknown_level_name(self):
        with self.assertRaises(KeyError):
            filter_handle(sample_ts(), 'symbol', ['AAPL'])
