# Code style

## Design

- Readable before clever. Keep each function to one job.
- DRY to a reasonable extent: each USGS fact and each plugin name is written down once.
- Encapsulate what varies. Symbol kinds are small dataclasses; the three source layers differ
  only by data, so they are records, not classes with their own behaviour.
- Program to an interface where there is a real second implementation, such as RustGIS and its
  test stand-in. No interfaces for things with one implementation.
- Functions over classes, unless there is state or behaviour that belongs together.

## Python

- Run commands with `pixi run`.
- Ruff, line length 99: `pixi run lint`.
- Pre-commit hooks run Ruff and basic file checks on each commit (`.pre-commit-config.yaml`). They
  skip `data/` and `tests/fixtures/`.
- Type hints on public functions.
- Keyword arguments when calling our own functions with more than one argument.
- Short NumPy-style docstrings. Comments explain intent, assumptions and workarounds.
- `pipeline/__main__.py` has the long "Use this when" docstring and the `main()` / `cli()` split.
  The plugin starts with `serve(handle)`.
- Validate USGS data and dataset files at the boundary. Fail clearly.
- Add tests with new behaviour.

## Template files

`plugin/rustgis_plugin.py`, `scripts/package.py`, `scripts/smoke.py`, `tests/fake_rustgis.py`,
`tests/test_sdk.py` and `tests/test_plugin.py` keep the RustGIS
template's style (160 columns, Google docstrings). Leave `rustgis_plugin.py` unedited.
