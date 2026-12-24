# TestSuite r1

The Verifier executed `/tmp/verifier_groupby_sample.py` with `PYTHONPATH=/testbed`. It covered:

- exact `GroupBy.sample` signature;
- SeriesGroupBy and DataFrameGroupBy return types;
- default, `n`, `frac`, replacement, group order, and duplicate original labels;
- empty-object early return before invalid `n`, `frac`, weights, and random state;
- weight alignment, NaN, negative, infinite, zero-sum, and probability validation;
- accepted random-state forms and rejection of Python lists;
- advancement of one Generator across groups;
- existing DataFrame and Series sampling compatibility.

The exact temporary test source was `/tmp/verifier_groupby_sample.py` and was not added to the repository or publication artifacts.
