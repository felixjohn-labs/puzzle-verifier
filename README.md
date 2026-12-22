# puzzle-verifier

A seeded generator and exhaustive solver for laser-mirror puzzles, written in Python using only the standard library.

Each level contains an emitter, a target, walls, and rotatable mirrors. The player must orient each mirror (`/` or `\`) so the laser reaches the target.

The generator constructs a random beam route, then exhaustively checks every possible mirror configuration. It accepts a level only if exactly one configuration solves it.

Part of an offline game suite with 8 titles and 648 puzzle levels machine-verified for solvability.

## Quickstart

Run from the `puzzle-verifier` directory. No third-party dependencies are required.

```bash
# Generate a puzzle
python3 -m puzzle_verifier generate

# Verify a puzzle
python3 -m puzzle_verifier verify

# Run the benchmark
python3 -m puzzle_verifier benchmark
```

Use `--help` with any subcommand for its arguments and options.

### Sample output

Illustrative summary of a generated and verified level:

```text
Grid:          6x6
Mirrors:       4
Walls:         3
Bends:         4
States tested: 16
Solutions:     1
Result:        UNIQUE
```

Benchmark results from the December 2026 run:

```text
6x6    4 mirrors    200/200 unique    9706 levels/s
7x7    6 mirrors    200/200 unique    3008 levels/s
8x8    8 mirrors    200/200 unique     775 levels/s
9x9   10 mirrors    200/200 unique     174 levels/s
```

See [BENCHMARK.md](../BENCHMARK.md) for methodology, timings, and limitations.

## Level JSON schema

The logical structure of a level is shown below. Field names and types describe the data model rather than a formal JSON Schema specification.

| Field | Logical type | Description |
|---|---|---|
| Grid dimensions | Two integers | Width and height of the board. |
| Emitter | Position and direction | Beam origin and initial direction of travel. |
| Target | Position | Cell the beam must reach. |
| Walls | Array of positions | Cells that block the beam. |
| Mirrors | Array of positions | Cells containing rotatable mirrors. |
| Mirror orientations | Array of binary choices | Each mirror can take either `/` or `\`. |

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

**30 tests passing** on Python 3.12.3, Linux x86_64, measured 2026-12-22.

## Design notes and limits

- **Deterministic generation:** seeded randomness supports reproducible generation.
- **Bends are fixed by construction:** the generated route passes through every mirror, so the bend count always equals the mirror count. Path length and generation attempts provide more useful variation.
- **Exponential verification cost:** each additional mirror doubles the number of orientation assignments.
- **Practical cap:** 18 mirrors, corresponding to 262,144 assignments per exhaustive check.

The solver prioritizes a complete uniqueness proof over scaling to large mirror counts.

## License

MIT

## Contact

Felix Fortuna (Felix John) — independent developer

- [founder@felixjohn.top](mailto:founder@felixjohn.top)
- [felixjohn.top](https://felixjohn.top)
- [GitHub organization](https://github.com/felixjohn-labs)
