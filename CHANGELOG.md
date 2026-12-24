# Changelog

All notable changes to puzzle-verifier are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and versions follow [Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-12-24

### Added

- `render_level()` in the library and a `render` CLI subcommand that draws a
  level as ASCII art, with `--solution` overlaying the first solution's
  mirror orientations and beam path.
- `pyproject.toml`: the package now installs with `pip install .` and
  provides a `puzzle-verifier` console command.
- Three more generated example levels (`examples/level-002.json` to
  `level-004.json`, 5×5 to 8×8); the test suite re-verifies every example
  in `examples/` for a unique solution.
- 14 new tests (44 total): rendering, example levels, solver/CLI edge
  cases, and a check that `__version__` matches `pyproject.toml`.
- `CONTRIBUTING.md`, this changelog, and a `.gitignore`.

### Fixed

- README test command (`python3 -m unittest discover`) silently ran
  0 tests because `tests/` was not a package; added `tests/__init__.py`
  so the documented command runs the full suite.
- README link to `../BENCHMARK.md` pointed outside the repository;
  corrected to `BENCHMARK.md`, and sample output replaced with real
  command output.

## [0.1.0] - 2026-12-22

### Added

- Initial release: seeded constructive generation of laser-mirror
  puzzles with exhaustive `2^n` uniqueness proof (`generate_level`,
  `generate_batch`), exhaustive solver (`solve`, `trace_beam`),
  throughput `benchmark`, and a `generate` / `verify` / `benchmark` CLI.
- 30 unit tests, one example level, benchmark report (800/800 levels
  re-verified unique) and devlog.
