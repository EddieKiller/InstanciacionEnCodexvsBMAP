# Traza legible · revision

Generada desde `revision.jsonl.gz`. Cada entrada indica la línea de ese archivo. El razonamiento interno del modelo no figura en el registro. Las horas están en UTC.

| Hilo | Entrada | De ella, caché | Salida | Total |
|---|---:|---:|---:|---:|
| H1 | 300728 | 263431 | 3692 | 304420 |

### Línea 9 · 2026-12-24T22:25:38 · Inicio de sesión

Modelo pedido: el de la configuración. Instrucciones por developerInstructions: ninguna.

### Línea 20 · 2026-12-24T22:25:43 · H1 · Entrada recibida

```
Read the plan at `/testbed/_bmad-output/plan-restore-rgb-image-mapping.md` and inspect the implementation diff represented by these changed files:

- `/testbed/astropy/visualization/basic_rgb.py`
- `/testbed/astropy/visualization/interval.py`
- `/testbed/astropy/visualization/stretch.py`
- `/testbed/astropy/visualization/lupton_rgb.py`

Report unmet requirements, broken rules, and bugs as a Markdown list of findings only. Review by inspection only; do not modify code, run tests, or invoke skills. For each finding include location, failure, and evidence against surrounding code.
```

### Línea 66 · 2026-12-24T22:25:45 · H1 · Mensaje del agente

```
I’ll read the plan and the four changed files, then compare the implementation against the stated requirements and surrounding code. I’ll report only concrete findings, with locations and evidence, without modifying files or running tests.
```

### Línea 69 · 2026-12-24T22:25:48 · H1 · Comando, salida 0

```sh
/bin/sh -lc "sed -n '1,240p' /testbed/_bmad-output/plan-restore-rgb-image-mapping.md && sed -n '1,280p' /testbed/astropy/visualization/basic_rgb.py && sed -n '1,320p' /testbed/astropy/visualization/interval.py && sed -n '1,320p' /testbed/astropy/visualization/stretch.py && sed -n '1,360p' /testbed/astropy/visualization/lupton_rgb.py"
```

```
---
title: 'Restore RGB image mapping and conversion'
type: bugfix
ticket: ''
created: '2026-12-24'
status: in-review
baseline_revision: '4f50582af24c990cd8eeb0d112b5abd0f5c2823a'
route: full
route_source: auto
risk: medium
review: quick
review_source: pinned
lenses_ran: []
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** The visualization RGB mapping pipeline is missing its constructor and conversion logic, and supporting interval/stretch primitives are incomplete. This prevents channel-wise normalization, shared stretching, and reliable normalized or uint8 RGB output.

**Approach:** Restore the existing Astropy-style interval preprocessing, zscale fitting/rejection fallback, stretch buffer semantics, composite stretch ordering, and `RGBImageMapping` channel validation/mapping while preserving public interfaces and input arrays.

## Boundaries & Constraints

**Always:** Use one interval for all channels when a single interval is supplied; require exactly three interval objects for array-like input; use one configured stretch for all channels; normalize and clip each channel independently; preserve inputs; support only `
[... 37809 caracteres omitidos; completo en la línea 69 ...]
mage2=None, image3=None, Q=8, pedestal=None):
        if image2 is None or image3 is None:
            if not (image2 is None and image3 is None):
                raise ValueError(
                    "please specify either a single image or three images."
                )
            image = [image1]
        else:
            image = [image1, image2, image3]

        if pedestal is not None:
            try:
                len(pedestal)
            except TypeError:
                pedestal = 3 * [pedestal]

            if len(pedestal) != 3:
                raise ValueError("please provide 1 or 3 pedestals.")

            image = list(image)  # needs to be mutable
            for i, im in enumerate(image):
                if pedestal[i] != 0.0:
                    image[i] = im - pedestal[i]  # n.b. a copy
        else:
            pedestal = len(image) * [0.0]

        image = compute_intensity(*image)

        zscale_limits = ZScaleInterval().get_limits(image)
        zscale = LinearMapping(*zscale_limits, image=image)
        # zscale.minimum is always a triple
        stretch = zscale.maximum - zscale.minimum[0]
        minimum = zscale.minimum

        for i, level in enumerate(pedestal):
            minimum[i] += level
```

### Línea 76 · 2026-12-24T22:25:53 · H1 · Comando, salida 127

```sh
/bin/sh -lc 'rg -n "class ZScale|def get_limits|class CompositeStretch|def __call__|class .*Stretch" /testbed/astropy/visualization/interval.py /testbed/astropy/visualization/stretch.py /testbed/astropy/visualization/basic_rgb.py /testbed/astropy/visualization/lupton_rgb.py'
```

```
/bin/sh: 1: rg: not found
```

### Línea 83 · 2026-12-24T22:25:58 · H1 · Comando, salida 0

```sh
/bin/sh -lc "grep -nE 'class ZScale|def get_limits|class CompositeStretch|def __call__|class .*Stretch' /testbed/astropy/visualization/interval.py /testbed/astropy/visualization/stretch.py /testbed/astropy/visualization/basic_rgb.py /testbed/astropy/visualization/lupton_rgb.py"
```

```
/testbed/astropy/visualization/interval.py:35:    def get_limits(self, values):
/testbed/astropy/visualization/interval.py:86:    def __call__(self, values, clip=True, out=None):
/testbed/astropy/visualization/interval.py:157:    def get_limits(self, values):
/testbed/astropy/visualization/interval.py:175:    def get_limits(self, values):
/testbed/astropy/visualization/interval.py:209:    def get_limits(self, values):
/testbed/astropy/visualization/interval.py:265:    def get_limits(self, values):
/testbed/astropy/visualization/interval.py:276:class ZScaleInterval(BaseInterval):
/testbed/astropy/visualization/interval.py:330:    def get_limits(self, values):
/testbed/astropy/visualization/stretch.py:73:class BaseStretch(BaseTransform):
/testbed/astropy/visualization/stretch.py:87:    def __call__(self, values, clip=True, out=None):
/testbed/astropy/visualization/stretch.py:114:class LinearStretch(BaseStretch):
/testbed/astropy/visualization/stretch.py:164:    def __call__(self, values, clip=True, out=None):
/testbed/astropy/visualization/stretch.py:182:class SqrtStretch(BaseStretch):
/testbed/astropy/visualization/stretch.py:219:    def __call__(self, values, clip=True, out=None, invalid=None):
/testbed/astropy/visualization/stret
[... 1328 caracteres omitidos; completo en la línea 83 ...]
out=None):
/testbed/astropy/visualization/stretch.py:808:class HistEqStretch(BaseStretch):
/testbed/astropy/visualization/stretch.py:835:    def __call__(self, values, clip=True, out=None):
/testbed/astropy/visualization/stretch.py:846:class InvertedHistEqStretch(BaseStretch):
/testbed/astropy/visualization/stretch.py:866:    def __call__(self, values, clip=True, out=None):
/testbed/astropy/visualization/stretch.py:877:class ContrastBiasStretch(BaseStretch):
/testbed/astropy/visualization/stretch.py:929:    def __call__(self, values, clip=True, out=None):
/testbed/astropy/visualization/stretch.py:949:class InvertedContrastBiasStretch(BaseStretch):
/testbed/astropy/visualization/stretch.py:975:    def __call__(self, values, clip=True, out=None):
/testbed/astropy/visualization/stretch.py:994:class CompositeStretch(CompositeTransform, BaseStretch):
/testbed/astropy/visualization/stretch.py:1006:    def __call__(self, values, clip=True, out=None):
/testbed/astropy/visualization/lupton_rgb.py:365:class LuptonAsinhStretch(BaseStretch):
/testbed/astropy/visualization/lupton_rgb.py:449:    def __call__(self, values, clip=False, out=None):
/testbed/astropy/visualization/lupton_rgb.py:457:class LuptonAsinhZscaleStretch(LuptonAsinhStretch):
```

### Línea 88 · 2026-12-24T22:26:04 · H1 · Comando, salida 0

```sh
/bin/sh -lc "sed -n '276,430p' /testbed/astropy/visualization/interval.py; sed -n '300,370p' /testbed/astropy/visualization/stretch.py; sed -n '500,620p' /testbed/astropy/visualization/stretch.py; sed -n '980,1045p' /testbed/astropy/visualization/stretch.py; sed -n '350,490p' /testbed/astropy/visualization/lupton_rgb.py; grep -R -nE 'RGBImageMapping|make_rgb_image|CompositeStretch|ZScaleInterval' /testbed/astropy/visualization/tests | head -100"
```

```
class ZScaleInterval(BaseInterval):
    """
    Interval based on IRAF's zscale.

    Original implementation:
    https://github.com/spacetelescope/stsci.numdisplay/blob/master/lib/stsci/numdisplay/zscale.py

    Licensed under a 3-clause BSD style license (see AURA_LICENSE.rst).

    Parameters
    ----------
    n_samples : int, optional
        The number of points in the array to sample for determining
        scaling factors.  Defaults to 1000.

        .. versionchanged:: 7.0
            ``nsamples`` parameter is removed.

    contrast : float, optional
        The scaling factor (between 0 and 1) for determining the minimum
        and maximum value.  Larger values decrease the difference
        between the minimum and maximum values used for display.
        Defaults to 0.25.
    max_reject : float, optional
        If more than ``max_reject * npixels`` pixels are rejected, then
        the returned values are the minimum and maximum of the data.
        Defaults to 0.5.
    min_npixels : int, optional
        If there are less than ``min_npixels`` pixels remaining after
        the pixel rejection, then the returned values are the minimum
        and maximum of the data.  Defaults to 5.
    krej : float, optional
      
[... 15112 caracteres omitidos; completo en la línea 88 ...]
lupton_rgb.py:181:        rgb_image = map_.make_rgb_image(self.image_r, self.image_g, self.image_b)
/testbed/astropy/visualization/tests/test_lupton_rgb.py:189:        map_ = lupton_rgb.RGBImageMappingLupton(
/testbed/astropy/visualization/tests/test_lupton_rgb.py:196:        rgb_image = map_.make_rgb_image(self.image_r, self.image_r, self.image_r)
/testbed/astropy/visualization/tests/test_lupton_rgb.py:205:        map_ = lupton_rgb.RGBImageMappingLupton(
/testbed/astropy/visualization/tests/test_lupton_rgb.py:213:        rgb_image = map_.make_rgb_image(self.image_r, self.image_g, self.image_b)
/testbed/astropy/visualization/tests/test_lupton_rgb.py:223:        map_ = lupton_rgb.RGBImageMappingLupton(
/testbed/astropy/visualization/tests/test_lupton_rgb.py:231:        rgb_image = map_.make_rgb_image(self.image_r, self.image_g, self.image_b)
/testbed/astropy/visualization/tests/test_lupton_rgb.py:308:        map_ = lupton_rgb.RGBImageMappingLupton(
/testbed/astropy/visualization/tests/test_lupton_rgb.py:312:        rgb_image = map_.make_rgb_image(self.image_r, self.image_g, self.image_b)
/testbed/astropy/visualization/tests/test_lupton_rgb.py:339:        rgb_image = asinhMap.make_rgb_image(self.image_r, self.image_g, self.image_b)
```

### Línea 95 · 2026-12-24T22:26:09 · H1 · Comando, salida 0

```sh
/bin/sh -lc 'git -C /testbed diff -- astropy/visualization/basic_rgb.py astropy/visualization/interval.py astropy/visualization/stretch.py astropy/visualization/lupton_rgb.py'
```

```
diff --git a/astropy/visualization/basic_rgb.py b/astropy/visualization/basic_rgb.py
index cd8257e..0ed426f 100644
--- a/astropy/visualization/basic_rgb.py
+++ b/astropy/visualization/basic_rgb.py
@@ -33,6 +33,47 @@ class RGBImageMapping:
 
     """
 
+    def __init__(
+        self,
+        interval=ManualInterval(vmin=0, vmax=None),
+        stretch=LinearStretch(),
+    ):
+        try:
+            len(interval)
+        except TypeError:
+            interval = [interval] * 3
+        else:
+            if len(interval) != 3:
+                raise ValueError("interval must be a single interval or a sequence of 3 intervals")
+            interval = list(interval)
+        self.intervals = interval
+        self.stretch = stretch
+
+    def apply_mappings(self, image_r, image_g, image_b):
+        images = (image_r, image_g, image_b)
+        return np.asarray(
+            [self.stretch(self.intervals[i](images[i])) for i in range(3)]
+        )
+
+    def make_rgb_image(self, image_r, image_g, image_b, output_dtype=np.uint8):
+        if output_dtype not in _OUTPUT_IMAGE_FORMATS:
+            raise ValueError("output_dtype must be float, np.float64, or np.uint8")
+
+        images = tuple(np.asarray(image) for image in (im
[... 3740 caracteres omitidos; completo en la línea 95 ...]
stropy.visualization.stretch import BaseStretch, _stretch_prepare
 
 
 from .basic_rgb import RGBImageMapping
diff --git a/astropy/visualization/stretch.py b/astropy/visualization/stretch.py
index 502dfb8..d5e1738 100644
--- a/astropy/visualization/stretch.py
+++ b/astropy/visualization/stretch.py
@@ -37,6 +37,24 @@ def _logn(n, x, out=None):
         return out
 
 
+def _prepare(values, clip=True, out=None):
+    """Make a writable floating-point working array for a stretch."""
+    if out is None:
+        values = np.array(values, dtype=float, copy=True)
+    else:
+        if out.dtype.kind != "f":
+            raise TypeError("Can only do in-place stretching for floating-point arrays")
+        np.copyto(out, values)
+        values = out
+    if clip:
+        np.clip(values, 0.0, 1.0, out=values)
+    return values
+
+
+# Private compatibility name used by the Lupton-specific stretch classes.
+_stretch_prepare = _prepare
+
+
 
 
 
@@ -985,3 +1003,7 @@ class CompositeStretch(CompositeTransform, BaseStretch):
         The second stretch to apply.
     """
 
+    def __call__(self, values, clip=True, out=None):
+        values = self.transform_1(values, clip=clip)
+        return self.transform_2(values, clip=clip, out=out)
+
```

### Línea 102 · 2026-12-24T22:26:15 · H1 · Comando, salida 0

```sh
/bin/sh -lc "sed -n '1,240p' /testbed/astropy/visualization/tests/test_interval.py; sed -n '1,260p' /testbed/astropy/visualization/tests/test_stretch.py; sed -n '1,180p' /testbed/astropy/visualization/transform.py; sed -n '180,280p' /testbed/astropy/visualization/transform.py; grep -R -n 'output_dtype' /testbed/astropy/visualization/tests /testbed/astropy/visualization | head -80"
```

```
# Licensed under a 3-clause BSD style license - see LICENSE.rst

import numpy as np
import pytest
from numpy.testing import assert_allclose

from astropy.utils import NumpyRNGContext
from astropy.utils.masked import Masked
from astropy.visualization.interval import (
    AsymmetricPercentileInterval,
    ManualInterval,
    MinMaxInterval,
    PercentileInterval,
    SymmetricInterval,
    ZScaleInterval,
)


class TestInterval:
    data = np.linspace(-20.0, 60.0, 100)

    def test_manual(self):
        interval = ManualInterval(-10.0, +15.0)
        vmin, vmax = interval.get_limits(self.data)
        assert_allclose(vmin, -10.0)
        assert_allclose(vmax, +15.0)

    def test_manual_defaults(self):
        interval = ManualInterval(vmin=-10.0)
        vmin, vmax = interval.get_limits(self.data)
        assert_allclose(vmin, -10.0)
        assert_allclose(vmax, np.max(self.data))

        interval = ManualInterval(vmax=15.0)
        vmin, vmax = interval.get_limits(self.data)
        assert_allclose(vmin, np.min(self.data))
        assert_allclose(vmax, 15.0)

    def test_manual_zero_limit(self):
        # Regression test for a bug that caused ManualInterval to compute the
        # limit (min or max) if it was set to zero.
 
[... 11727 caracteres omitidos; completo en la línea 102 ...]
le matches
grep: /testbed/astropy/visualization/__pycache__/basic_rgb.cpython-311.pyc: binary file matches
/testbed/astropy/visualization/lupton_rgb.py:677:    output_dtype=np.uint8,
/testbed/astropy/visualization/lupton_rgb.py:717:    output_dtype : numpy scalar type, optional
/testbed/astropy/visualization/lupton_rgb.py:751:    rgb = lup_map.make_rgb_image(image_r, image_g, image_b, output_dtype=output_dtype)
/testbed/astropy/visualization/basic_rgb.py:58:    def make_rgb_image(self, image_r, image_g, image_b, output_dtype=np.uint8):
/testbed/astropy/visualization/basic_rgb.py:59:        if output_dtype not in _OUTPUT_IMAGE_FORMATS:
/testbed/astropy/visualization/basic_rgb.py:60:            raise ValueError("output_dtype must be float, np.float64, or np.uint8")
/testbed/astropy/visualization/basic_rgb.py:71:        if output_dtype is np.uint8:
/testbed/astropy/visualization/basic_rgb.py:74:            rgb = rgb.astype(output_dtype)
/testbed/astropy/visualization/basic_rgb.py:204:    output_dtype=np.uint8,
/testbed/astropy/visualization/basic_rgb.py:234:    output_dtype : numpy scalar type, optional
/testbed/astropy/visualization/basic_rgb.py:251:    rgb = map_.make_rgb_image(image_r, image_g, image_b, output_dtype=output_dtype)
```

### Línea 109 · 2026-12-24T22:26:22 · H1 · Comando, salida 0

```sh
/bin/sh -lc "grep -R -n 'def get_data_and_mask' /testbed/astropy/utils/masked.py; sed -n '1,130p' /testbed/astropy/utils/masked.py; sed -n '990,1025p' /testbed/astropy/visualization/stretch.py; sed -n '1,100p' /testbed/astropy/visualization/basic_rgb.py"
```

```
grep: /testbed/astropy/utils/masked.py: No such file or directory
sed: can't read /testbed/astropy/utils/masked.py: No such file or directory
        """A stretch object that performs the inverse operation."""
        return ContrastBiasStretch(self.contrast, self.bias)


class CompositeStretch(CompositeTransform, BaseStretch):
    """
    A combination of two stretches.

    Parameters
    ----------
    stretch_1 : :class:`astropy.visualization.BaseStretch`
        The first stretch to apply.
    stretch_2 : :class:`astropy.visualization.BaseStretch`
        The second stretch to apply.
    """

    def __call__(self, values, clip=True, out=None):
        values = self.transform_1(values, clip=clip)
        return self.transform_2(values, clip=clip, out=out)

# Licensed under a 3-clause BSD style license - see LICENSE.rst
"""
Combine 3 images to produce properly-scaled RGB images with arbitrary scaling.

The three images must be aligned and have the same pixel scale and size.
"""

import numpy as np

from astropy.visualization.interval import ManualInterval
from astropy.visualization.stretch import LinearStretch

_OUTPUT_IMAGE_FORMATS = [float, np.float64, np.uint8]

__all__ = ["make_rgb"]


class RGBImageMapping:
    """
    Cl
[... 951 caracteres omitidos; completo en la línea 109 ...]
:
                raise ValueError("interval must be a single interval or a sequence of 3 intervals")
            interval = list(interval)
        self.intervals = interval
        self.stretch = stretch

    def apply_mappings(self, image_r, image_g, image_b):
        images = (image_r, image_g, image_b)
        return np.asarray(
            [self.stretch(self.intervals[i](images[i])) for i in range(3)]
        )

    def make_rgb_image(self, image_r, image_g, image_b, output_dtype=np.uint8):
        if output_dtype not in _OUTPUT_IMAGE_FORMATS:
            raise ValueError("output_dtype must be float, np.float64, or np.uint8")

        images = tuple(np.asarray(image) for image in (image_r, image_g, image_b))
        if not (images[0].shape == images[1].shape == images[2].shape):
            raise ValueError(
                "The image shapes must match. r: {}, g: {} b: {}".format(
                    images[0].shape, images[1].shape, images[2].shape
                )
            )

        rgb = np.moveaxis(self.apply_mappings(*images), 0, -1)
        if output_dtype is np.uint8:
            rgb = (rgb * 255).astype(np.uint8)
        else:
            rgb = rgb.astype(output_dtype)
        return rgb
```

### Línea 118 · 2026-12-24T22:26:27 · H1 · Comando, salida 0

```sh
/bin/sh -lc "find /testbed/astropy/utils -iname '*mask*' -maxdepth 3 -type f -print | head; grep -R -n 'def get_data_and_mask' /testbed/astropy | head; grep -R -n 'class Masked' /testbed/astropy/utils | head"
```

```
/testbed/astropy/utils/masked/tests/test_masked.py
/testbed/astropy/utils/masked/core.py:52:def get_data_and_mask(array):
/testbed/astropy/utils/masked/tests/test_functions.py:32:class MaskedUfuncTests(MaskedArraySetup):
/testbed/astropy/utils/masked/tests/test_masked.py:179:        class MaskedList(Masked, list, base_cls=list, data_cls=list):
/testbed/astropy/utils/masked/tests/test_masked.py:447:class MaskedArraySetup(ArraySetup):
/testbed/astropy/utils/masked/tests/test_masked.py:622:class MaskedItemTests(MaskedArraySetup):
/testbed/astropy/utils/masked/tests/test_masked.py:731:class MaskedOperatorTests(MaskedArraySetup):
/testbed/astropy/utils/masked/tests/test_table.py:19:class MaskedArrayTableSetup:
/testbed/astropy/utils/masked/tests/test_table.py:33:class MaskedQuantityTableSetup(MaskedArrayTableSetup):
/testbed/astropy/utils/masked/core.py:147:class Masked(NDArrayShapeMethods):
/testbed/astropy/utils/masked/core.py:418:class MaskedInfoBase:
/testbed/astropy/utils/masked/core.py:437:class MaskedNDArrayInfo(MaskedInfoBase, ParentDtypeInfo):
```

### Línea 123 · 2026-12-24T22:26:31 · H1 · Comando, salida 0

```sh
/bin/sh -lc "sed -n '45,85p' /testbed/astropy/utils/masked/core.py; sed -n '450,500p' /testbed/astropy/visualization/tests/test_lupton_rgb.py; sed -n '620,770p' /testbed/astropy/visualization/lupton_rgb.py"
```

```
get__doc__ = """Masked version of {0.__name__}.

Except for the ability to pass in a ``mask``, parameters are
as for `{0.__module__}.{0.__name__}`.
""".format


def get_data_and_mask(array):
    """Split possibly masked array into unmasked and mask.

    Parameters
    ----------
    array : array-like
        Possibly masked item, judged by whether it has a ``mask`` attribute.
        If so, checks for having an ``unmasked`` attribute (as expected for
        instances of `~astropy.utils.masked.Masked`), or uses the ``_data``
        attribute if the inpuit is an instance of `~numpy.ma.MaskedArray`.

    Returns
    -------
    unmasked, mask : array-like
        If the input array had no mask, this will be ``array, None``.

    Raises
    ------
    AttributeError
        If ``array`` has a ``mask`` but not an ``unmasked`` attribute, and
        is not an instance of `~numpy.ma.MaskedArray`.
    ValueError
        If ``array`` is ``np.ma.masked`` (since it has no data).

    """
    mask = getattr(array, "mask", None)
    if mask is None:
        return array, None

    try:
        return array.unmasked, mask
    except AttributeError as exc:
        if not isinstance(array, np.ma.MaskedArray):
            raise AttributeError(
[... 3747 caracteres omitidos; completo en la línea 123 ...]
lar type, optional
        Image output data type. Default is np.uint8.

    Returns
    -------
    rgb : ndarray
        RGB color image as an NxNx3 numpy array, with the specified
        data type format

    """
    if stretch_object is None:
        stretch_object = LuptonAsinhStretch(stretch=stretch, Q=Q)

    if interval is None:
        # Only use minimum if interval is not specified:
        if minimum is not None:
            # Backwards compatibility:
            try:
                len(minimum)
            except TypeError:
                minimum = 3 * [minimum]
            if len(minimum) != 3:
                raise ValueError("please provide 1 or 3 values for minimum.")
            interval = []
            for i in range(3):
                interval.append(ManualInterval(vmin=minimum[i], vmax=None))
        else:
            # Default option:
            interval = ManualInterval(vmin=0, vmax=None)

    lup_map = RGBImageMappingLupton(
        interval=interval,
        stretch=stretch_object,
    )
    rgb = lup_map.make_rgb_image(image_r, image_g, image_b, output_dtype=output_dtype)

    if filename:
        import matplotlib.image

        matplotlib.image.imsave(filename, rgb, origin="lower")

    return rgb
```

### Línea 130 · 2026-12-24T22:26:36 · H1 · Comando, salida 0

```sh
/bin/sh -lc "grep -n 'class RGBImageMappingLupton' /testbed/astropy/visualization/lupton_rgb.py; sed -n '510,630p' /testbed/astropy/visualization/lupton_rgb.py; sed -n '85,130p' /testbed/astropy/utils/masked/core.py"
```

```
532:class RGBImageMappingLupton(RGBImageMapping):
                len(pedestal)
            except TypeError:
                pedestal = 3 * [pedestal]

            if len(pedestal) != 3:
                raise ValueError(
                    "pedestal must be 1 or 3 values, matching the image input."
                )
            for i, im in enumerate(image):
                if pedestal[i] != 0.0:
                    image[i] = im - pedestal[i]  # n.b. a copy

        image = compute_intensity(*image)
        zscale_limits = ZScaleInterval().get_limits(image)

        _stretch = zscale_limits[1] - zscale_limits[0]

        self._image = image

        super().__init__(stretch=_stretch, Q=Q)


class RGBImageMappingLupton(RGBImageMapping):
    """
    Class to map red, blue, green images into either a normalized float or
    an 8-bit image, by performing optional clipping and applying
    a scaling function to each band in non-independent manner that depends
    on the other bands, following the scaling scheme presented in
    Lupton et al. 2004.

    Parameters
    ----------
    interval : `~astropy.visualization.BaseInterval` subclass instance or array-like, optional
        The interval object to apply to the data (either a sin
[... 3711 caracteres omitidos; completo en la línea 130 ...]
Column
    # overrides the normal ".data".
    return array._data, mask


def combine_masks(masks, *, out=None, where=True, copy=True):
    """Combine masks, possibly storing it in some output.

    Parameters
    ----------
    masks : tuple of array of bool or False or None
        Input masks.  Any that are `None` or `False` are ignored.
        Should broadcast to each other.  For structured dtype,
        an element is considered masked if any of the fields is.
    out : array, optional
        Possible output array to hold the result.
    where : array of bool, optional
        Which elements of the output array to fill.
    copy : bool optional
        Whether to ensure a copy is made. Only relevant if just a
        single input mask is not `None`, and ``out`` is not given.

    Returns
    -------
    mask : array
        Combined mask.
    """
    # Simplify masks, by removing empty ones and combining possible fields.
    masks = [
        m if m.dtype.names is None else (m != np.zeros((), dtype=m.dtype))
        for m in masks
        if m is not None and m is not False
    ]
    if not masks:
        if out is None:
            return False
        else:
            # Use copyto to deal with broadcasting with `where`.
```

### Línea 620 · 2026-12-24T22:27:15 · H1 · Mensaje del agente

```
- `astropy/visualization/interval.py:349-375` — `ZScaleInterval.get_limits` can return an unusable fitted interval instead of falling back to sampled limits. After rejection leaves identical good values, `sigma == 0` merely breaks the loop; the subsequent fit can produce `z1 == z2` (for example, many zeros plus one outlier), returning `(0, 0)` rather than the sampled `(vmin, vmax)`. This violates INT-02’s fallback requirement.

- `astropy/visualization/interval.py:49-58` — `_process_values` mishandles an unmasked `numpy.ma.MaskedArray` whose mask is scalar `False`. It flattens the data to length `N` but flattens the mask to length `1`, then applies it as a boolean index, causing a shape mismatch. The surrounding `get_data_and_mask` contract permits scalar masks, so finite/unmasked preprocessing is not robust for all masked inputs.

- `astropy/visualization/interval.py:369-375` — The z-scale implementation does not validate the fitted slope, intercept, or resulting limits for finiteness or ordering. It only checks `sigma`; `np.polyfit` results can therefore escape as nonfinite or reversed limits, contrary to INT-02’s requirement that no invalid fitted limits escape and that fallback limits be used when the fit is unusable.

- `astropy/visualization/basic_rgb.py:59-60` — Output dtype validation uses membership/equality against `[float, np.float64, np.uint8]`, so equivalent NumPy dtype objects such as `np.dtype("float64")` or `np.dtype("uint8")` are rejected even though the public parameter is documented as a NumPy scalar type and the acceptance requirement is based on supported output dtypes rather than object identity.

- `astropy/visualization/basic_rgb.py:69-72` — `np.moveaxis(self.apply_mappings(...), 0, -1)` assumes all mapped channel results stack into a regular rank-`N+1` array. The method validates only input shapes, not the shape/dtype contract of custom interval/stretch results; a custom mapping returning incompatible shapes can fail with an internal NumPy error instead of the promised shape validation `ValueError`.
```

### Línea 625 · 2026-12-24T22:27:16 · H1 · Fin del turno

Estado: completed. Duración: 97 s.
