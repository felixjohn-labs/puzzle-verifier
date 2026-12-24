# puzzle-verifier

[![tests](https://github.com/felixjohn-labs/puzzle-verifier/actions/workflows/tests.yml/badge.svg)](https://github.com/felixjohn-labs/puzzle-verifier/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A seeded generator and exhaustive solver for laser-mirror puzzles, written in Python using only the standard library. **[Try the interactive demo](https://felixjohn.top/demo.html)** — it runs the same generate-and-prove-unique loop in your browser.

Each level contains an emitter, a target, walls, and rotatable mirrors. The player must orient each mirror (`/` or `\`) so the laser reaches the target.

The generator constructs a random beam route, then exhaustively checks every possible mirror configuration. It accepts a level only if exactly one configuration solves it.

Part of an offline game suite with 8 titles and 648 puzzle levels machine-verified for solvability. Background: [DEVLOG.md](DEVLOG.md). Numbers: [BENCHMARK.md](BENCHMARK.md).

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

## Tests

```bash
python3 -m unittest discover
```

**44 tests passing** on Python 3.12.3, Linux x86_64, measured 2026-12-24. CI runs the same suite on every push and pull request.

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
