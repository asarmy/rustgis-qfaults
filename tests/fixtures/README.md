# Test fixtures

Real records from the U.S. Geological Survey Quaternary Fault and Fold Database for the Nation
(<https://doi.org/10.5066/P9BCVRCK>), accessed December 31, 2026, as the service returns them,
and the USGS web map trimmed to the three fault layers. A partial sample, not for analysis.

They hold at least one record for every class in each layer, and some OBJECTIDs that repeat
between layers.

`dataset-v1.json` is what the pipeline builds from them, with version `fixture`. It is also the
sample of format 1 that the plugin must always be able to read.

To remake:

```sh
pixi run python -m pipeline download
PYTHONPATH=. pixi run python tests/fixtures/make_fixtures.py build/raw
PYTHONPATH=. pixi run python -m pipeline build --raw-dir tests/fixtures --version fixture
cp build/fixture/dataset-v1.json tests/fixtures/
```
