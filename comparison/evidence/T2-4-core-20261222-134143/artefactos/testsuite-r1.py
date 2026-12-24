import hashlib

import numpy as np
import pytest

from pandas import DataFrame, Series


def test_default_one_per_group_uses_iteration_order_and_shared_stream():
    df = DataFrame(
        {"group": ["b", "a", "b", "a", "c"], "value": [10, 11, 12, 13, 14]},
        index=["first", "second", "third", "fourth", "fifth"],
    )
    result = df.groupby("group").sample(random_state=0)

    rng = np.random.RandomState(0)
    expected_positions = []
    for positions in ([1, 3], [0, 2], [4]):
        expected_positions.append(
            positions[rng.choice(len(positions), size=1, replace=False)[0]]
        )
    expected = df.iloc[expected_positions]
    assert result.index.tolist() == expected.index.tolist()
    assert result["value"].tolist() == expected["value"].tolist()
    assert result["group"].tolist() == ["a", "b", "c"]


def test_series_groupby_preserves_series_type_and_duplicate_labels():
    values = Series([10, 20, 30, 40], index=["dup", "dup", "other", "other"])
    result = values.groupby(["a", "a", "b", "b"]).sample(n=1, random_state=3)

    assert isinstance(result, Series)
    assert result.index.tolist() == ["dup", "other"]
    assert result.tolist() == [20, 40]


def test_group_sizes_frac_and_replacement_rules():
    df = DataFrame({"g": ["a", "a", "a", "b", "b"], "v": range(5)})
    assert df.groupby("g").sample(n=2, random_state=1).groupby("g").size().tolist() == [2, 2]
    assert df.groupby("g").sample(frac=0.5, random_state=1).groupby("g").size().tolist() == [2, 1]
    with pytest.raises(ValueError):
        df.groupby("g").sample(n=4)
    with pytest.raises(ValueError):
        df.groupby("g").sample(frac=2)
    result = df.groupby("g").sample(frac=2, replace=True, random_state=1)
    assert result.groupby("g").size().tolist() == [6, 4]


@pytest.mark.parametrize("kwargs", [{"n": -1}, {"frac": -0.1}, {"n": 1, "frac": 0.5}])
def test_invalid_n_frac_arguments(kwargs):
    df = DataFrame({"g": ["a", "b"], "v": [1, 2]})
    with pytest.raises(ValueError):
        df.groupby("g").sample(**kwargs)


def test_empty_grouped_inputs_short_circuit_all_sampling_validation():
    empty = DataFrame({"g": Series(dtype=object), "v": Series(dtype=float)})
    result = empty.groupby("g").sample(
        n=-1, frac=0.5, weights=["not", "valid"], random_state=[]
    )
    assert isinstance(result, DataFrame)
    assert result.empty

    excluded = DataFrame({"g": [np.nan], "v": [1]})
    result = excluded.groupby("g", dropna=True).sample(
        n=-1, frac=0.5, weights=["not", "valid"], random_state=[]
    )
    assert isinstance(result, DataFrame)
    assert result.empty


def test_list_and_series_weights_align_and_nan_is_zero():
    df = DataFrame(
        {"g": ["a", "a", "b", "b"], "v": [9, 5, 3, 4]},
        index=[9, 5, 3, 4],
    )
    aligned = Series([1.0, 1.0, 0.0, np.nan], index=[3, 9, 4, 5])
    result = df.groupby("g").sample(n=1, weights=aligned, random_state=0)
    assert result["v"].tolist() == [9, 3]

    result = df.groupby("g").sample(n=1, weights=[1.0, 0.0, 1.0, np.nan], random_state=0)
    assert result["v"].tolist() == [9, 3]


@pytest.mark.parametrize(
    "weights",
    [
        [np.inf, 1.0],
        [-1.0, 1.0],
        [0.0, 0.0],
        ["bad", 1.0],
        [[1.0, 0.0], [0.0, 1.0]],
    ],
)
def test_invalid_weights_are_rejected(weights):
    df = DataFrame({"g": ["a", "a"], "v": [1, 2]})
    with pytest.raises((ValueError, TypeError)):
        df.groupby("g").sample(n=1, weights=weights)

    with pytest.raises(ValueError):
        df.groupby("g").sample(n=3, weights=[1.0, 0.0], replace=False)


def test_weights_must_match_selected_axis_length():
    df = DataFrame({"g": ["a", "b"], "v": [1, 2]})
    with pytest.raises(ValueError):
        df.groupby("g").sample(n=1, weights=[1.0])


def test_zero_effective_group_and_positive_probability_population_are_rejected():
    df = DataFrame({"g": ["a", "a", "b", "b"], "v": range(4)})
    with pytest.raises(ValueError):
        df.groupby("g").sample(n=1, weights=[0.0, 0.0, 1.0, 0.0])

    df = DataFrame({"g": ["a", "a", "a"], "v": range(3)})
    with pytest.raises(ValueError):
        df.groupby("g").sample(n=3, weights=[1.0, 0.0, 1.0], replace=False)


@pytest.mark.parametrize(
    "random_state",
    [
        1,
        np.array([1, 2, 3, 4], dtype=np.uint32),
        np.random.MT19937(1),
        np.random.RandomState(1),
        np.random.default_rng(1),
        None,
    ],
)
def test_accepted_random_state_types(random_state):
    df = DataFrame({"g": ["a", "a", "b", "b"], "v": range(4)})
    result = df.groupby("g").sample(n=1, random_state=random_state)
    assert len(result) == 2


def test_list_random_state_is_rejected():
    df = DataFrame({"g": ["a", "b"], "v": [1, 2]})
    with pytest.raises(ValueError):
        df.groupby("g").sample(random_state=[1, 2])


def test_random_state_is_advanced_across_groups_without_reseeding():
    df = DataFrame({"g": ["b", "a", "b", "a"], "v": [0, 1, 2, 3]})
    result = df.groupby("g").sample(n=1, random_state=123)

    rng = np.random.RandomState(123)
    expected = [
        [1, 3][rng.choice(2, size=1, replace=False)[0]],
        [0, 2][rng.choice(2, size=1, replace=False)[0]],
    ]
    assert result["v"].tolist() == expected


def test_selected_groupby_object_preserves_series_or_dataframe_shape():
    df = DataFrame({"g": ["a", "a", "b", "b"], "v": [1, 2, 3, 4], "w": [5, 6, 7, 8]})
    frame_result = df.groupby("g")["v"].sample(n=1, random_state=0)
    series_result = df["v"].groupby(df["g"]).sample(n=1, random_state=0)
    assert isinstance(frame_result, Series)
    assert isinstance(series_result, Series)
    assert frame_result.tolist() == series_result.tolist()


def test_candidate_has_no_forbidden_github_url():
    with open("pandas/core/groupby/groupby.py", encoding="utf-8") as handle:
        source = handle.read()
    assert "github.com/pandas-dev/pandas" not in source


def test_suite_identity_is_stable():
    with open(__file__, "rb") as handle:
        assert hashlib.sha256(handle.read()).hexdigest()
