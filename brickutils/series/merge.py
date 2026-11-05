import pandas
from brickutils.series._sample import sample_ts

def handle(s1:pandas.Series, s2:pandas.Series) -> pandas.Series:
    '''
    Merges two series: the values of `s1`, with the gaps filled from `s2`.

    The result has every index entry of either series. Where `s1` has a value it wins; where
    `s1` has no row, or holds NaN, the value comes from `s2`. Use it, for example, to put two
    timeseries with different ids into one. Both series should have the same index levels,
    such as (timestamp, id, field).

    Args:
        s1 (pandas.Series): The first series, whose values take precedence.
        s2 (pandas.Series): The second series, which fills the gaps of the first.

    Returns:
        pandas.Series: The merged series, indexed by the union of both indexes, sorted.
    '''
    s1, s2 = s1.align(s2)
    s = s1.combine_first(s2)
    return s


_sample = sample_ts()
_ids = _sample.index.get_level_values('id')
input_fixtures = dict(s1=_sample[_ids != 'IBM'], s2=_sample[_ids == 'IBM'])
