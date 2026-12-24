# TestSuite

Exact candidate:

- Specification r1: `A:Specification:T3-1-core-20261224-132325`, SHA-256 `8ab2091ddb47c6247c5cb438dfe7cbc07061825b933aef0c71322d90cee00125`
- ChangeSet r2: `A:ChangeSet:T3-1-core-20261224-132325`, SHA-256 `c70ca52fb020bc30fc3278bf2fd0b613ed55984911a33e33fa9f756f4f1d19c3`
- Base SHA: `b46b4a4e394b9468e8969b07c27c88fc6f44c41d`

Selected existing tests:

- `astropy/visualization/tests/test_interval.py`
- `astropy/visualization/tests/test_stretch.py`
- `astropy/visualization/tests/test_lupton_rgb.py`

Verifier-created focused suite:

- `/tmp/core_v1_verifier_tests.py`
- Covers RGB mapping, validation, non-mutation, interval preprocessing, ZScale fallback/sampling, stretch preparation, clipping, destinations, and composite ordering.
