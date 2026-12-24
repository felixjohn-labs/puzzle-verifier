# puzzle-verifier

[![tests](https://github.com/felixjohn-labs/puzzle-verifier/actions/workflows/tests.yml/badge.svg)](https://github.com/felixjohn-labs/puzzle-verifier/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A seeded generator and exhaustive solver for laser-mirror puzzles, written in Python using only the standard library. **[Try the interactive demo](https://felixjohn.top/demo.html)** — it runs the same generate-and-prove-unique loop in your browser.

Each level contains an emitter, a target, walls, and rotatable mirrors. The player must orient each mirror (`/` or `\`) so the laser reaches the target.

The generator constructs a random beam route, then exhaustively checks every possible mirror configuration. It accepts a level only if exactly one configuration solves it.

Part of an offline game suite with 8 titles and 648 puzzle levels machine-verified for solvability. Background: [DEVLOG.md](DEVLOG.md). Numbers: [BENCHMARK.md](BENCHMARK.md).

Full documentation lives in [docs/](docs/index.md): a
[guide](docs/guide.md), [API reference](docs/api.md),
[algorithm notes](docs/algorithms.md), the
[pack format specification](docs/pack-format.md), and an
[example gallery](examples/gallery.md).

## Install

Requires Python 3.10+. No third-party dependencies.

```bash
git clone https://github.com/felixjohn-labs/puzzle-verifier
cd puzzle-verifier
pip install .
```

Or skip installation and run from the repository root with `python3 -m puzzle_verifier ...` — the examples below use that form; after `pip install .` the same commands work as `puzzle-verifier ...` from anywhere.

## Quickstart

```bash
# Generate a uniquely solvable puzzle (JSON on stdout)
python3 -m puzzle_verifier generate --seed 7 --width 6 --height 6 --mirrors 4 --walls 3

# Verify a puzzle file: count solutions exhaustively
python3 -m puzzle_verifier verify examples/level-003.json

# Draw a puzzle as ASCII art, optionally with the solution beam overlaid
python3 -m puzzle_verifier render --solution examples/level-001.json

# Benchmark generation throughput
python3 -m puzzle_verifier benchmark --count 50

# Difficulty analysis, hints, and level packs (see below)
python3 -m puzzle_verifier analyze examples/level-003.json
python3 -m puzzle_verifier verify-pack examples/sample-pack.jsonl
```

Use `--help` with any subcommand for its arguments and options.

### Sample output

Real output from the commands above (2026-12-24):

```console
$ python3 -m puzzle_verifier verify examples/level-003.json
{"solution_count": 1, "unique": true, "bends": 8, "states_checked": 256, "first_solution": ["\\", "/", "\\", "\\", "/", "/", "/", "/"]}

$ python3 -m puzzle_verifier render --solution examples/level-001.json
/ * \ # # #
T . * . . .
/ * / . . .
* . . . . .
* . . . . .
^ . . . . .
```

The emitter is an arrow in its firing direction, `T` is the target, `#` a wall, `/` and `\` the solved mirror orientations, and `*` the beam path. Without `--solution`, mirrors are drawn as `?`.

Benchmark results from the December 2026 run (800 levels, all re-verified unique):

```text
6x6    4 mirrors    200/200 unique    9706 levels/s
7x7    6 mirrors    200/200 unique    3008 levels/s
8x8    8 mirrors    200/200 unique     775 levels/s
9x9   10 mirrors    200/200 unique     174 levels/s
```

See [BENCHMARK.md](BENCHMARK.md) for methodology, timings, and limitations.

## Difficulty analysis

Use `analyze` to exhaustively evaluate a level's mirror assignments and report its structural difficulty.

```console
$ python3 -m puzzle_verifier analyze examples/level-003.json
{"solution_count": 1, "unique": true, "mirrors": 8, "states_checked": 256, "solution_path_length": 21, "bends": 8, "near_miss_count": 0, "decoy_ratio": 0.0, "difficulty_score": 33.33, "difficulty_band": "medium"}
```

The equivalent library function is `analyze_level(level)`.

A **near miss** is a non-solving mirror assignment whose beam path is at least as long as the solution path. Near misses capture assignments that produce long beam paths without solving the puzzle.

For uniquely solvable levels, the difficulty score is calculated as:

```text
difficulty_score = 100 * (0.75 * mirrors + 0.25 * log2(1 + near_miss_count)) / 18
```

The score maps to one of four difficulty bands:

| Band | Score |
|---|---:|
| Easy | 0 ≤ score < 25 |
| Medium | 25 ≤ score < 50 |
| Hard | 50 ≤ score < 75 |
| Expert | 75 ≤ score ≤ 100 |

Levels without exactly one solution receive a `null` difficulty score.

**Difficulty is a structural heuristic, not a human-calibrated rating.** Mirror count is the main contributor to the score, with near misses providing a logarithmic adjustment. See [BENCHMARK.md](BENCHMARK.md) for measured score distributions across generated levels.

## Hints

Use `hint` to reveal one correct mirror orientation without returning the entire solution.

```console
$ python3 -m puzzle_verifier hint --current '////' examples/level-001.json
{"mirror_index": 2, "cell": [2, 0], "orientation": "\\", "wrong_count": 1, "all_correct": false}
```

The optional `--current` argument supplies the current mirror orientations as a string of `/` and `\` characters. Quote the string to preserve backslashes in your shell.

The hint identifies the first incorrectly oriented mirror in solution-path order. In the example above, the mirror at `[2, 0]` should be oriented `\` (represented as `"\\"` in JSON).

The equivalent library function is `hint(level, current=None)`.

Hints require a uniquely solvable level. For an unsolvable level or a level with multiple solutions, the library raises `ValueError` and the CLI exits with status `2`.

## Level packs

Generate, store, and independently verify collections of levels using level packs.

### Generate a pack

```console
$ python3 -m puzzle_verifier pack --out examples/sample-pack.jsonl --seed 20261224 --count 5 --width 7 --height 7 --mirrors 6 --walls 4
{"out": "examples/sample-pack.jsonl", "count": 5, "seed": 20261224, "difficulty_bands": {"medium": 5}}
```

This reproduces the included [sample pack](examples/sample-pack.jsonl): five 7×7 levels, each with six mirrors and four walls, all rated medium.

The `pack --out PATH` command supports two storage formats:

| Format | Layout |
|---|---|
| JSONL | A single file with the manifest on the first line, followed by level records. |
| Directory | A `manifest.json` file and individual `level-XXX.json` files. |

The manifest records `format_version`, `seed`, `count`, the effective generator parameters, and `created_by`. Pack generation is deterministic, and manifests contain no timestamps.

### Verify a pack

```console
$ python3 -m puzzle_verifier verify-pack examples/sample-pack.jsonl
{"count": 5, "states_checked": 320, "all_unique": true, "ok": true, "failures": []}
```

```text
python3 -m puzzle_verifier verify-pack <path> [--full]
```

Verification exhaustively re-derives every proof and difficulty claim from the stored levels and flags claims that do not match the computed results.

**Verification scope:** Generation attempt counts and seed provenance are historical metadata. Verification does not certify that a level was generated with the recorded seed or in the recorded number of attempts.

| Exit status | Meaning |
|---:|---|
| `0` | Verification passed |
| `1` | Verification failed |
| `2` | An error occurred |

The corresponding library functions are `generate_pack`, `write_pack`, `read_pack`, and `verify_pack`.

## Library use

```python
import random
from puzzle_verifier import generate_level, render_level, solve

level, proof = generate_level(random.Random(7), width=6, height=6, mirrors=4, walls=3)
print(proof)            # {'solution_count': 1, 'bends': 4, 'attempts': 2, 'states_checked': 16}
print(render_level(level, tuple(solve(level)["first_solution"])))
```

`Level.to_dict()` / `Level.from_dict()` round-trip a level through JSON; see `examples/` for four generated levels (5×5 to 8×8), each verified unique by the test suite.

## Level JSON schema

| Field | Type | Description |
|---|---|---|
| `width`, `height` | int | Board dimensions in cells. |
| `emitter` | `[x, y]` | Beam origin. |
| `direction` | `"N"`/`"E"`/`"S"`/`"W"` | Initial direction of travel. |
| `target` | `[x, y]` | Cell the beam must reach. |
| `walls` | `[[x, y], ...]` | Cells that block the beam. |
| `mirrors` | `[[x, y], ...]` | Cells containing rotatable mirrors; order defines orientation order in solutions. |

Coordinates are zero-based, `x` rightward, `y` downward. `verify` and `render` also accept a wrapped object of the form `{"level": {...}, "proof": {...}}` as produced by `generate`.

## How the uniqueness proof works

1. **Construct a route.** Use a seeded random generator to build a beam path from the emitter to the target through every mirror.
2. **Enumerate orientations.** For `n` mirrors, enumerate all `2^n` possible orientation assignments.
3. **Simulate each assignment.** Trace the beam and determine whether it reaches the target.
4. **Count solutions.** Accept the level only if exactly one assignment succeeds. Otherwise, generate another candidate.

Constructing a valid route establishes solvability. Exhaustive enumeration establishes uniqueness under the implemented puzzle rules.

The distinction matters: finding one working configuration does not rule out a second solution.

## Fast solver

`fast_solve(level)` and `fast_analyze_level(level)` return exactly the
same dictionaries as `solve` / `analyze_level`, computed by beam-guided
cube enumeration: the beam only branches when it first reaches an
undecided mirror, so one partial assignment accounts for a whole cube of
equivalent complete assignments (counted with weight). On generated
levels this measured 2.7x faster at 4 mirrors up to about 1800x at
14 mirrors; equivalence is asserted field-by-field against the
exhaustive solver over hundreds of seeded levels in the test suite.
Worst-case cost remains exponential in principle; see
[BENCHMARK.md](BENCHMARK.md) for methodology and full numbers.
`states_checked` counts assignments accounted for, not assignments
individually traced.

## ASCII format and validation

Levels round-trip through a human-editable ASCII format
(`level_to_ascii` / `level_from_ascii` / `parse_ascii`), with a header
preserving mirror order. `validate_ascii(text)` collects every problem
(code, line, column, cell) instead of failing on the first one, and
`level_to_json` / `level_from_json` / `ascii_to_json` /
`json_to_ascii` convert between formats, rejecting duplicate JSON keys
and non-finite numbers. ASCII packs separate levels with `===` lines.
The CLI exposes this as `convert` and `validate`:

```bash
python3 -m puzzle_verifier convert examples/level-001.json --to ascii
python3 -m puzzle_verifier validate level.txt --solve
```

## Input hardening

Untrusted input is bounded everywhere: boards at most 128 per dimension
and 16,384 cells, packs at most 1,000 levels / 32 MiB, a single level
file at most 1 MiB, and `verify_pack` refuses work beyond an aggregate
assignment/step budget before analyzing anything. Malformed input raises
`ValueError`/`TypeError` with a specific message; in-bounds inputs
behave exactly as before. Property and fuzz tests cover malformed
dicts, packs, and raw bytes.

## Tests

```bash
python3 -m unittest discover
```

**320 tests passing** on Python 3.12.3, Linux x86_64, measured 2026-12-24. CI runs the same suite on every push and pull request.

## Design notes and limits

- **Deterministic generation:** seeded randomness supports reproducible generation; the same seed always produces the same batch.
- **Bends are fixed by construction:** the generated route passes through every mirror, so the bend count always equals the mirror count. Path length and generation attempts provide more useful variation.
- **Exponential verification cost:** each additional mirror doubles the number of orientation assignments.
- **Practical cap:** 18 mirrors, corresponding to 262,144 assignments per exhaustive check.

The solver prioritizes a complete uniqueness proof over scaling to large mirror counts.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Changes are tracked in [CHANGELOG.md](CHANGELOG.md).

## License

MIT — see [LICENSE](LICENSE).

## Contact

Felix Fortuna (Felix John) — independent developer

- [founder@felixjohn.top](mailto:founder@felixjohn.top)
- [felixjohn.top](https://felixjohn.top)
- [GitHub organization](https://github.com/felixjohn-labs)
