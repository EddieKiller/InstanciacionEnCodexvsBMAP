import numpy as np
import pytest

from astropy.visualization.basic_rgb import RGBImageMapping
from astropy.visualization.interval import BaseInterval, ManualInterval, ZScaleInterval
from astropy.visualization.stretch import CompositeStretch, LinearStretch, PowerStretch, SqrtStretch, _prepare


class RecordingInterval(BaseInterval):
    def __init__(self, lo, hi):
        self.lo, self.hi = lo, hi
        self.calls = []

    def get_limits(self, values):
        self.calls.append(np.array(values, copy=True))
        return self.lo, self.hi


def test_rgb_mapping_constructor_cardinality_shape_dtype_order_and_immutability():
    intervals = [ManualInterval(0, 10), ManualInterval(10, 20), ManualInterval(20, 30)]
    mapping = RGBImageMapping(intervals, LinearStretch())
    r = np.array([[0, 5], [10, 99]], dtype=np.int16)
    g = np.array([[10, 15], [20, -9]], dtype=np.int16)
    b = np.array([[20, 25], [30, 100]], dtype=np.int16)
    originals = [x.copy() for x in (r, g, b)]
    rgb = mapping.make_rgb_image(r, g, b, output_dtype=float)
    np.testing.assert_allclose(rgb, [[[0, 0, 0], [.5, .5, .5]], [[1, 1, 1], [1, 0, 1]]])
    assert rgb.shape == (2, 2, 3)
    assert rgb.dtype == np.dtype(float)
    assert all(np.array_equal(x, y) for x, y in zip((r, g, b), originals))
    np.testing.assert_array_equal(mapping.make_rgb_image(r, g, b), (rgb * 255).astype(np.uint8))
    assert len(RGBImageMapping(ManualInterval(0, 1)).intervals) == 3
    for bad in ([ManualInterval()], [ManualInterval(), ManualInterval()], [ManualInterval()] * 4, []):
        with pytest.raises(ValueError):
            RGBImageMapping(bad)
    with pytest.raises(ValueError):
        mapping.make_rgb_image(r, g, b[:, :1], output_dtype=float)
    for dtype in (np.float32, np.int16, object):
        with pytest.raises(ValueError):
            mapping.make_rgb_image(r, g, b, output_dtype=dtype)


def test_rgb_mapping_reuses_interval_and_stretch_per_channel():
    intervals = [RecordingInterval(0, 1), RecordingInterval(10, 20), RecordingInterval(100, 200)]
    mapping = RGBImageMapping(intervals, LinearStretch(slope=2))
    data = [np.array([[x]], dtype=float) for x in (0, 15, 150)]
    out = mapping.make_rgb_image(*data, output_dtype=float)
    np.testing.assert_allclose(out, [[[0, 1, 1]]])
    assert [len(interval.calls) for interval in intervals] == [1, 1, 1]


def test_interval_processing_is_flattened_finite_and_unmasked():
    values = np.ma.array([[1, np.nan], [np.inf, 4]], mask=[[False, False], [True, False]])
    result = ManualInterval()._process_values(values)
    np.testing.assert_array_equal(result, [1, 4])
    assert result.ndim == 1 and np.isfinite(result).all()


def test_zscale_controls_and_fallbacks():
    linear_values = np.arange(100.0)
    assert ZScaleInterval(n_samples=5).get_limits(linear_values) == (0.0, 80.0)
    values = np.random.default_rng(3).normal(10, 2, 1000)
    lo1, hi1 = ZScaleInterval(contrast=.25).get_limits(values)
    lo2, hi2 = ZScaleInterval(contrast=.5).get_limits(values)
    assert (lo1, hi1) != (lo2, hi2)
    assert ZScaleInterval(min_npixels=101).get_limits(linear_values) == (0.0, 99.0)
    assert ZScaleInterval(max_iterations=0).get_limits(linear_values) == (0.0, 99.0)
    contaminated = np.r_[np.arange(100.0), 1e6]
    assert ZScaleInterval(max_reject=0).get_limits(contaminated) == (0.0, 1e6)
    assert ZScaleInterval(krej=0.01).get_limits(linear_values) == (0.0, 99.0)


def test_prepare_clip_out_and_independent_writable_semantics():
    source = np.array([-1., .25, 2.])
    prepared = _prepare(source, clip=True)
    assert prepared.flags.writeable and not np.shares_memory(prepared, source)
    np.testing.assert_allclose(prepared, [0, .25, 1])
    out = np.empty(3, dtype=float)
    assert _prepare(source, clip=False, out=out) is out
    np.testing.assert_allclose(out, source)
    with pytest.raises(TypeError):
        _prepare(source, out=np.empty(3, dtype=int))


def test_composite_stretch_order_and_out_buffer_semantics():
    composite = CompositeStretch(LinearStretch(slope=2), LinearStretch(intercept=.25))
    source = np.array([.25, .5, .75])
    np.testing.assert_allclose(composite(source, clip=False), source * 2 + .25)
    out = np.empty(3, dtype=float)
    assert composite(np.array([-1., .25, 2.]), clip=True, out=out) is out
    np.testing.assert_allclose(out, [0.25, .75, 1])
    reverse = CompositeStretch(LinearStretch(intercept=.25), LinearStretch(slope=2))
    assert not np.allclose(reverse(source, clip=False), composite(source, clip=False))
