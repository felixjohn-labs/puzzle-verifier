# Changelog

All notable changes to puzzle-verifier are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and versions follow [Semantic Versioning](https://semver.org/).

## [0.4.0] - 2026-12-25

### Added

- `fast_solve` / `fast_analyze_level`: beam-guided cube enumeration
  returning dictionaries identical to `solve` / `analyze_level`,
  measured 2.7x-1800x faster on generated levels (4-14 mirrors) with
  field-by-field equivalence tests over hundreds of seeded levels.
- ASCII level format (`level_to_ascii`, `parse_ascii`,
  `level_from_ascii`, `validate_ascii`) with mirror-order-preserving
  headers and collect-all-errors editor validation; JSON conversion
  (`level_to_json`, `level_from_json`, `ascii_to_json`,
  `json_to_ascii`) rejecting duplicate keys and non-finite numbers;
  ASCII packs (`levels_to_ascii`, `parse_ascii_pack`,
  `levels_from_ascii`). New CLI commands `convert` and `validate`.
- `docs/` documentation set: guide, API reference, algorithm notes,
  pack format specification, verification notes, FAQ, plus
  `examples/gallery.md` and `examples/level-001.txt`.
- Property, fuzz, hardening, fast-solver equivalence, and format
  round-trip tests: suite grows from 76 to 320 tests.

### Changed

- Input hardening with explicit resource limits: boards <=128 per
  dimension / <=16,384 cells, packs <=1,000 levels / <=32 MiB,
  manifest and claim bounds, `verify_pack` aggregate work budget,
  symlink pack paths rejected, CLI level files capped at 1 MiB.
  In-bounds inputs produce identical results to 0.3.0.

## [0.3.0] - 2026-12-24

### Added

- Exhaustive difficulty analysis via `analyze_level(level)` and the `analyze <file>` CLI command, including solution-path statistics, near-miss counts, difficulty scores, and difficulty bands.
- A structural difficulty heuristic combining mirror count and the logarithm of the near-miss count. Scores are assigned only to uniquely solvable levels and are not calibrated against human solving difficulty.
- Single-mirror hints via `hint(level, current=None)` and the `hint <file> [--current ...]` CLI command. Hints reveal the first incorrect mirror in solution-path order and reject levels without a unique solution.
- Deterministic level packs with JSONL and directory storage formats, timestamp-free manifests, and recorded generator parameters.
- `generate_pack`, `write_pack`, `read_pack`, and `verify_pack` library functions.
- `pack --out PATH` and `verify-pack <path> [--full]` CLI commands. Pack verification exhaustively re-derives proof and difficulty claims and detects tampered claims. Generation attempt counts and seed provenance remain uncertified historical metadata.
- `examples/sample-pack.jsonl`, containing five medium-rated 7×7 levels generated with seed `20261224`, six mirrors, and four walls per level.
- Difficulty distribution benchmarks for five board-size and mirror-count configurations.

### Changed

- Expanded the test suite from 44 to 76 passing tests.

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
