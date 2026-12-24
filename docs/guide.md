# puzzle-verifier v0.3.0 — Developer guide

`puzzle-verifier` is a seeded generator and exhaustive uniqueness solver for laser-mirror puzzles. You can use it to build reproducible puzzle collections, validate hand-authored layouts, generate hints, and check published level packs independently of the generator.

This guide takes you from a single puzzle on the command line to integrating verification into a Python application or content pipeline.

For a shorter introduction, see the [README](../README.md). To experiment with the puzzle mechanics before writing code, try the [interactive demo](https://felixjohn.top/demo.html).

## 1. Installation and first run

You need **Python 3.10 or newer**. The implementation uses only the Python standard library, with no third-party runtime dependencies.

From the repository root, install the package:

```bash
pip install .
```

This makes the `puzzle-verifier` console script available in your Python environment. You can then use it from any working directory.

Alternatively, skip installation and invoke the module directly from the repository root:

```bash
python3 -m puzzle_verifier --help
```

The examples in this guide use the module form. After installation, you can replace `python3 -m puzzle_verifier` with `puzzle-verifier`. The program name displayed in argparse usage messages is `puzzle_verifier`, with an underscore.

All commands below assume the repository root as the working directory. The Python examples are self-contained and assume either `pip install .` or a Python interpreter started from the repository root so that `import puzzle_verifier` works. Expected results appear as comments alongside runnable code.

### Verify an existing puzzle

Start with a bundled level:

```bash
python3 -m puzzle_verifier verify examples/level-003.json

# {"solution_count": 1, "unique": true, "bends": 8, "states_checked": 256, "first_solution": ["\\", "/", "\\", "\\", "/", "/", "/", "/"]}
```

The level has eight mirrors. Each has two possible orientations, so the solver examines all 256 assignments. Exactly one reaches the target.

The `first_solution` array tells you how to orient the mirrors in the order stored in the level file. It is not necessarily the order in which the beam encounters them.

## 2. Understanding the puzzle model

A level is a rectangular grid containing one emitter, one target, zero or more walls, and an ordered collection of rotatable mirrors.

### Coordinates and directions

Coordinates are zero-based `(x, y)` pairs. The top-left cell is `(0, 0)`. Increasing `x` moves right; increasing `y` moves down.

| Direction | Meaning | Change in coordinates | Emitter symbol |
|---|---|---|---|
| `N` | North | `(0, -1)` | `^` |
| `E` | East | `(1, 0)` | `>` |
| `S` | South | `(0, 1)` | `v` |
| `W` | West | `(-1, 0)` | `<` |

The emitter fires in its specified direction. The beam advances one cell at a time, continuing straight through unoccupied cells.

Each mirror has two possible orientations: `/` and `\`. A reflection changes the direction of travel by 90 degrees.

| Incoming direction of travel | Outgoing at `/` | Outgoing at `\` |
|---|---|---|
| `N` | `E` | `W` |
| `E` | `N` | `S` |
| `S` | `W` | `E` |
| `W` | `S` | `N` |

For example, a beam traveling east turns north at `/` and south at `\`.

### When the beam stops

Every trace ends with one of four reasons:

| Exit reason | Meaning | Solves the puzzle? |
|---|---|---|
| `target` | The beam enters the target cell. | Yes |
| `wall` | The next cell contains a wall. | No |
| `edge` | The next step leaves the grid. | No |
| `loop` | The beam repeats a previously visited cell-and-direction state. | No |

Visiting the same cell from a different direction does not by itself establish a loop. A beam can cross its own path.

A **bend** is counted each time the beam reflects at a mirror. The initial firing direction does not count as a bend.

### Mirror order is part of the data model

Suppose a level contains four mirrors. Orientation index `0` belongs to the first coordinate in `mirrors`, index `1` to the second, and so on.

This convention applies consistently to:

- Solutions returned by `solve()` and `verify`.
- Assignments passed to `trace_beam()` and `render_level()`.
- The string supplied to `hint --current`.
- The `mirror_index` returned by a hint.

Do not sort the mirrors when importing or exporting a level unless you also remap every associated orientation assignment. Wall order, in contrast, has no effect on play.

See [Algorithms](algorithms.md) for the route construction, traversal, and enumeration details.

## 3. Command-line workflow

The CLI has eight subcommands. All successful commands print JSON to standard output except `render`, which prints ASCII art.

| Command | Arguments | Purpose |
|---|---|---|
| `generate` | Generation options | Produce a JSON array of levels and proofs. |
| `verify` | `file` | Count solutions and return the first one. |
| `benchmark` | Generation options | Measure generation throughput and acceptance. |
| `render` | `file`, optional `--solution` | Draw a layout or overlay its first solution. |
| `analyze` | `file` | Compute solution and difficulty metrics. |
| `hint` | `file`, optional `--current STR` | Reveal at most one correct orientation. |
| `pack` | Required `--out PATH`, generation options | Generate and write a level pack. |
| `verify-pack` | `path`, optional `--full` | Recompute and check the claims in a pack. |

Use `-h` or `--help` on any subcommand to see its accepted arguments.

### Generation options and defaults

`generate`, `benchmark`, and `pack` share these integer options:

| Option | Default | Meaning |
|---|---:|---|
| `--seed` | `1` | Seed for the random number generator. |
| `--count` | `1`, or `50` for `benchmark` | Number of accepted levels requested. |
| `--width` | `7` | Board width in cells. |
| `--height` | `7` | Board height in cells. |
| `--mirrors` | `6` | Number of rotatable mirrors. |
| `--walls` | `4` | Number of blocking cells. |
| `--min-bends` | `2` | Minimum bends required in the unique solution. |

The CLI has no `--max-attempts` option. To change the default budget of 2,000 attempts per level, use the Python library.

### Generate a puzzle

Use a small board and a fixed seed for a reproducible first example:

```bash
python3 -m puzzle_verifier generate \
  --seed 7 --width 6 --height 6 --mirrors 4 --walls 3

# [{"level": {"width": 6, "height": 6, "emitter": [3, 5], "direction": "N", "target": [1, 5], "walls": [[1, 1], [2, 4], [5, 4]], "mirrors": [[2, 1], [2, 2], [3, 1], [1, 2]]}, "proof": {"solution_count": 1, "bends": 4, "attempts": 2, "states_checked": 16}}]
```

Notice that the outermost JSON value is an **array**, even when generating one puzzle. Each element contains a `level` object and a `proof` object.

The proof says that the generator accepted the second attempt and that the accepted layout had exactly one solution among 16 assignments.

### Save a generated level for other commands

The single-level commands `verify`, `render`, `analyze`, and `hint` accept either:

- A bare level object containing the layout fields.
- A wrapped object with a `level` field containing the layout, optionally accompanied by other fields such as `proof` or `difficulty`.

They do not accept the entire array returned by `generate`. Extract an element first:

```bash
python3 -m puzzle_verifier generate \
  --seed 7 --width 6 --height 6 --mirrors 4 --walls 3 |
  python3 -c 'import json, sys; json.dump(json.load(sys.stdin)[0], sys.stdout)' \
  > seed7-record.json

python3 -m puzzle_verifier render --solution seed7-record.json

# . . . . . .
# . # / \ . .
# . / / * . .
# . * . * . .
# . * # * . #
# . T . ^ . .
```

This creates `seed7-record.json` in the working directory. The single-level commands read its layout, not the stored proof. To check stored proof claims against recomputed results, use a pack and `verify-pack`.

### Render levels for debugging

Compare the unsolved and solved views of the same bundled example:

```bash
python3 -m puzzle_verifier render examples/level-001.json

# ? . ? # # #
# T . . . . .
# ? . ? . . .
# . . . . . .
# . . . . . .
# ^ . . . . .

python3 -m puzzle_verifier render --solution examples/level-001.json

# / * \ # # #
# T . * . . .
# / * / . . .
# * . . . . .
# * . . . . .
# ^ . . . . .
```

The renderer uses a space between cells.

| Symbol | Meaning |
|---|---|
| `^`, `>`, `v`, `<` | Emitter and firing direction |
| `T` | Target |
| `#` | Wall |
| `?` | Mirror without a supplied orientation |
| `/`, `\` | Oriented mirror |
| `*` | Beam passing through an otherwise empty cell |
| `.` | Empty, unmarked cell |

The solution overlay uses the first solution found, even if more than one exists. It raises an error if no solution exists. Rendering a solution is therefore useful for inspection but is not a substitute for checking uniqueness.

For more layouts to compare, see the [example gallery](../examples/gallery.md).

### Request a hint

Without a current assignment, `hint` identifies the first mirror encountered along the correct solution path:

```bash
python3 -m puzzle_verifier hint examples/level-001.json

# {"mirror_index": 3, "cell": [0, 2], "orientation": "/", "wrong_count": null, "all_correct": false}
```

The first mirror encountered is index `3`, illustrating why storage order and traversal order must be distinguished.

Supply the player's current assignment to find the first incorrect mirror instead:

```bash
python3 -m puzzle_verifier hint --current '////' examples/level-001.json

# {"mirror_index": 2, "cell": [2, 0], "orientation": "\\", "wrong_count": 1, "all_correct": false}
```

In a POSIX shell, use single quotes around orientation strings to preserve literal backslashes. For example, `'//\/'` supplies four characters, with a backslash at index `2`. JSON displays that same backslash as `"\\"` because JSON escapes it.

The string must contain exactly one `/` or `\` per mirror. Unknown orientations such as `?` are not accepted.

### Exit codes and automation

| Status | Meaning |
|---:|---|
| `0` | The command completed successfully. |
| `1` | `verify-pack` completed its checks but found verification failures. |
| `2` | Invalid arguments, invalid data, file errors, generation failure, or another command error. |

Runtime errors are printed to standard error with an `error: ` prefix. Argument-parsing failures also use standard error and include argparse usage information.

**A successful `verify` command is not necessarily a unique puzzle.** It returns status `0` when it successfully computes a result, including results with zero or multiple solutions. Inspect `unique` or `solution_count` in its JSON when enforcing uniqueness.

## 4. Working with levels in Python

The public functions are available directly from `puzzle_verifier`. The [API reference](api.md) documents their complete signatures and return values.

### Construct and serialize a hand-authored level

Start with a 4×4 board containing one mirror:

```python
import json

from puzzle_verifier import Level, render_level

tiny = Level(
    width=4,
    height=4,
    emitter=(0, 2),
    direction="E",
    target=(2, 0),
    walls=frozenset({(3, 3)}),
    mirrors=((2, 2),),
)

print(render_level(tiny))

# . . T .
# . . . .
# > . ? .
# . . . #

encoded = json.dumps(tiny.to_dict())
restored = Level.from_dict(json.loads(encoded))
print(restored == tiny)

# True
```

`Level` is immutable. Its constructor validates positive integer dimensions, the firing direction, cell coordinates, bounds, and disjoint placement. Walls are stored as a `frozenset`, while mirrors are stored as a tuple.

`to_dict()` produces JSON-compatible coordinate arrays, sorts the walls deterministically, and preserves mirror order. `from_dict()` reconstructs and validates the layout.

The seven required layout fields are `width`, `height`, `emitter`, `direction`, `target`, `walls`, and `mirrors`. Include empty collections when a level has no walls or mirrors.

### Solve and trace both assignments

With one mirror, there are only two assignments to examine. That makes this level convenient for checking beam behavior in a game engine.

```python
from puzzle_verifier import Level, render_level, solve, trace_beam

tiny = Level(4, 4, (0, 2), "E", (2, 0), frozenset({(3, 3)}), ((2, 2),))

result = solve(tiny)
print(result)

# {'solution_count': 1, 'solutions': [('/',)], 'first_solution': ('/',), 'bends': 1, 'states_checked': 2}

print(trace_beam(tiny, ("/",)))

# {'hit_target': True, 'path': [(1, 2), (2, 2), (2, 1), (2, 0)], 'bends': 1, 'loop': False, 'exit_reason': 'target'}

print(trace_beam(tiny, ("\\",)))

# {'hit_target': False, 'path': [(1, 2), (2, 2), (2, 3)], 'bends': 1, 'loop': False, 'exit_reason': 'edge'}

print(render_level(tiny, result["first_solution"]))

# . . T .
# . . * .
# > * / .
# . . . #
```

The correct orientation turns the eastbound beam north toward the target. The other orientation sends it south and off the board.

The recorded path excludes the initial emitter position, blocking walls, and out-of-bounds steps. It includes the target and can include repeated visits to a cell. Use `trace_beam()` rather than the ASCII overlay when your application needs the exact traversal sequence.

### Understand the solver's retention limit

`solve(level, limit=1000)` counts every solution but retains at most `limit` assignments in `solutions`.

- Use `limit=1` when you need a representative solution.
- Use `limit=0` when you only need counts and first-solution metadata.
- Increase the limit when inspecting many alternative solutions.

The limit does **not** terminate enumeration early. Even with `limit=0`, `first_solution` remains available if a solution exists.

For an unsolvable level, `first_solution` and `bends` are `None`. For a level with multiple solutions, `bends` describes the first solution in enumeration order.

### Recipe: embed verification in a level editor

Validate imported layouts at the boundary of your application. Reject malformed data separately from layouts that are valid but do not have exactly one solution — note both raise `ValueError` in this recipe, so distinguish them with separate `try` blocks or your own exception type if the distinction matters.

```python
from puzzle_verifier import Level, solve

def require_unique(layout):
    level = Level.from_dict(layout)
    result = solve(level, limit=0)

    if result["solution_count"] != 1:
        raise ValueError(
            f"Expected one solution, found {result['solution_count']}"
        )

    return level, result["first_solution"]

tiny = Level(4, 4, (0, 2), "E", (2, 0), frozenset({(3, 3)}), ((2, 2),))
level, solution = require_unique(tiny.to_dict())

print(solution)

# ('/',)
```

An off-path mirror is a common source of accidental non-uniqueness. If a successful beam never touches a particular mirror, flipping that mirror cannot change the successful trace. At least two assignments must therefore solve the level.

### Generate a level with a controlled random stream

Pass a `random.Random` instance to `generate_level()` rather than relying on module-global random state.

```python
import random

from puzzle_verifier import generate_level, render_level, solve

rng = random.Random(7)
level, proof = generate_level(
    rng,
    width=6,
    height=6,
    mirrors=4,
    walls=3,
)

print(proof)

# {'solution_count': 1, 'bends': 4, 'attempts': 2, 'states_checked': 16}

solution = solve(level, limit=1)["first_solution"]
print(render_level(level, solution))

# . . . . . .
# . # / \ . .
# . / / * . .
# . * . * . .
# . * # * . #
# . T . ^ . .
```

The returned proof contains four fields:

| Field | Interpretation |
|---|---|
| `solution_count` | Number of successful assignments; always `1` for an accepted level. |
| `bends` | Reflections along the unique solution. |
| `attempts` | Candidate attempts consumed before accepting this level. |
| `states_checked` | Assignments examined for the accepted layout. |

`states_checked` is not a cumulative count across rejected candidates.

### Generate a reproducible batch

`generate_batch()` creates one seeded random stream and uses it for the entire batch. It returns serialized records rather than `Level` instances.

```python
from puzzle_verifier import Level, generate_batch

options = dict(width=6, height=6, mirrors=4, walls=3)
batch = generate_batch(seed=7, count=2, **options)

print([record["proof"]["attempts"] for record in batch])

# [2, 1]

first = Level.from_dict(batch[0]["level"])
print(first.emitter)

# (3, 5)

print(batch == generate_batch(seed=7, count=2, **options))

# True
```

Reusing a single `Random` instance advances its state. Creating a fresh `Random(7)` for every level instead would repeatedly start at the same point.

For reproducible builds, retain the seed, count, effective generation parameters, and code version. Do not assume that future generator versions will consume randomness in exactly the same way.

## 5. Choosing generation parameters

The generator constructs a feasible route through every mirror, places walls outside that route, then exhaustively checks uniqueness. The parameters affect both candidate construction and the cost of checking candidates.

### Board dimensions and occupancy

A necessary condition for generation is:

`width × height ≥ mirrors + walls + 2`

The extra two cells are the emitter and target. This is a minimum occupancy check, not a guarantee that a suitable route can be constructed.

Larger boards provide more room for straight segments and alternative placements. Narrow boards or densely occupied layouts leave fewer options. If generation frequently exhausts its attempt budget, try increasing one dimension or reducing the mirror or wall count.

Walls cannot obstruct the constructed solution route. They can, however, change how incorrect assignments terminate and whether alternative solutions remain possible.

### Mirror count and exhaustive cost

Mirror count is usually the most important performance parameter.

| Mirrors | Assignments per exhaustive check |
|---:|---:|
| 4 | 16 |
| 6 | 64 |
| 8 | 256 |
| 10 | 1,024 |
| 12 | 4,096 |
| 16 | 65,536 |
| 18 | 262,144 |

Each additional mirror doubles the search space. The supported maximum is **18 mirrors**, applying to both generated and hand-authored levels.

Start with four to eight mirrors when developing an integration. Increase the count deliberately and benchmark the intended workload before committing to large batches.

### Minimum bends and attempt budgets

For generated levels, the unique solution follows the constructed route through every mirror. Consequently, **the bend count equals the requested mirror count**.

Setting `min_bends` below or equal to `mirrors` does not create a range of bend counts. Setting it above `mirrors` makes acceptance impossible.

For example, requesting four mirrors and five minimum bends on an otherwise feasible board exhausts the attempt budget and raises `RuntimeError`. With the default budget, the message is `No qualifying level found in 2000 attempts`.

Remember to lower `min_bends` when generating levels with fewer than two mirrors. To generate straight-line puzzles with no mirrors, request `mirrors=0` and `min_bends=0`.

The library exposes `max_attempts` so you can bound generation work per requested level. Raising it may help with difficult but feasible layouts; it cannot resolve contradictory constraints.

## 6. Difficulty analysis and content selection

`analyze_level()` exhaustively examines the same assignments as the solver while collecting path-length statistics.

```python
from puzzle_verifier import Level, analyze_level

tiny = Level(4, 4, (0, 2), "E", (2, 0), frozenset({(3, 3)}), ((2, 2),))

print(analyze_level(tiny))

# {'solution_count': 1, 'unique': True, 'mirrors': 1, 'states_checked': 2, 'solution_path_length': 4, 'bends': 1, 'near_miss_count': 0, 'decoy_ratio': 0.0, 'difficulty_score': 4.17, 'difficulty_band': 'easy'}
```

The corresponding CLI command is:

```bash
python3 -m puzzle_verifier analyze examples/level-003.json

# {"solution_count": 1, "unique": true, "mirrors": 8, "states_checked": 256, "solution_path_length": 21, "bends": 8, "near_miss_count": 0, "decoy_ratio": 0.0, "difficulty_score": 33.33, "difficulty_band": "medium"}
```

### Interpret the metrics

A **near miss** is an unsuccessful assignment whose recorded beam path is at least as long as the reference solution path. Looping assignments are eligible under the same length rule.

The `decoy_ratio` divides the number of near misses by the number of unsuccessful assignments. It is zero when there are no unsuccessful assignments.

For levels with multiple solutions, the reference path is the first solution in solver enumeration order. For unsolvable levels, solution path length and bends are `None`, and the near-miss metrics are zero.

Only uniquely solvable levels receive a difficulty score and band. The score is calculated as:

`100 × (0.75 × mirrors + 0.25 × log₂(1 + near_miss_count)) / 18`

The result is rounded to two decimal places before classification.

| Band | Score interval |
|---|---|
| `easy` | 0 ≤ score < 25 |
| `medium` | 25 ≤ score < 50 |
| `hard` | 50 ≤ score < 75 |
| `expert` | 75 ≤ score ≤ 100 |

This is a **structural heuristic**, not a human-calibrated difficulty rating. Two levels can have the same score while differing considerably in visual layout or perceived difficulty.

### Recipe: filter generated levels by band and near misses

Use the sample pack's generation parameters to find medium puzzles with at least one misleading alternative:

```python
from puzzle_verifier import Level, analyze_level, generate_batch

batch = generate_batch(
    seed=20261224,
    count=5,
    width=7,
    height=7,
    mirrors=6,
    walls=4,
)

selected = []

for index, record in enumerate(batch):
    level = Level.from_dict(record["level"])
    metrics = analyze_level(level)

    if (
        metrics["difficulty_band"] == "medium"
        and metrics["near_miss_count"] > 0
    ):
        selected.append((index, metrics["near_miss_count"]))

print(selected)

# [(2, 3)]
```

All five levels fall into the medium band, but only the third has near misses. Its solution path length is 25 cells, and three of its 63 unsuccessful assignments meet the near-miss threshold.

For larger content pipelines, generate more candidates than you need and select a subset using multiple metrics. Path length, near misses, and layout variety provide distinctions that bend count alone cannot capture.

## 7. Integrating hints into a game UI

`hint()` requires a uniquely solvable level. It selects mirrors in the order encountered along the **correct solution path**, not along the player's potentially incorrect beam.

```python
from puzzle_verifier import Level, hint

tiny = Level(4, 4, (0, 2), "E", (2, 0), frozenset({(3, 3)}), ((2, 2),))

print(hint(tiny))

# {'mirror_index': 0, 'cell': (2, 2), 'orientation': '/', 'wrong_count': None, 'all_correct': False}

print(hint(tiny, current=("\\",)))

# {'mirror_index': 0, 'cell': (2, 2), 'orientation': '/', 'wrong_count': 1, 'all_correct': False}

print(hint(tiny, current=("/",)))

# {'mirror_index': None, 'cell': None, 'orientation': None, 'wrong_count': 0, 'all_correct': True}
```

When no current assignment is supplied, `wrong_count` is unknown. When one is supplied, it counts all incorrectly oriented mirrors, even though the response reveals at most one correction.

If every orientation is correct, or the unique level has no mirrors, the three mirror-specific fields are `None` and `all_correct` is `True`.

### Recipe: implement a progressive hint loop

The following example applies one correction at a time. In a game, you would normally run one iteration per player hint request.

```python
import json
from pathlib import Path

from puzzle_verifier import Level, hint, trace_beam

data = json.loads(Path("examples/level-001.json").read_text(encoding="utf-8"))
level = Level.from_dict(data.get("level", data))
current = ["/"] * len(level.mirrors)

while True:
    suggestion = hint(level, current)

    if suggestion["all_correct"]:
        break

    index = suggestion["mirror_index"]
    print(index, suggestion["cell"], suggestion["wrong_count"])
    current[index] = suggestion["orientation"]

print(trace_beam(level, tuple(current))["hit_target"])

# 2 (2, 0) 1
# True
```

Use `cell` to highlight a grid position and `mirror_index` to update the corresponding entry in the player's state.

Each call to `hint()` solves the level exhaustively. For an interactive application with many mirrors, avoid calling it on every animation frame. Use `trace_beam()` to evaluate ordinary player moves and request hints only when needed.

## 8. Level packs and independent verification

A pack combines a manifest with ordered level records. Each record contains the layout, generation proof, and independently calculated difficulty metrics.

Use packs when you need to distribute puzzles, preserve generation settings, or check content in CI.

### Choose a storage format

| Destination | Representation | Existing destination policy |
|---|---|---|
| Path whose suffix is `.jsonl` (case-insensitive) | Manifest on line one, then one complete record per line. | An existing regular file may be replaced. |
| Other path | `manifest.json` plus `level-001.json`, `level-002.json`, and so on. | Directory must be new or empty. |

Symlinked destinations are rejected (`FileExistsError`); a JSONL destination that is a directory raises `IsADirectoryError`. Packs are also subject to resource limits (at most 1,000 levels, serialized-size caps, and a whole-pack verification budget) — see the [API reference](api.md#resource-limits).

Directory packs are convenient for inspecting individual records with `render` or `analyze`. JSONL is convenient for transporting a collection as one file.

The [pack format specification](pack-format.md) covers canonical serialization, field requirements, filenames, and validation rules.

### Recipe: generate and verify a pack in CI

A minimal POSIX shell job can rely on command exit codes:

```bash
set -eu

python3 -m puzzle_verifier pack \
  --out /tmp/docs-cli-pack.jsonl \
  --seed 42 --count 3 \
  --width 6 --height 6 --mirrors 4 --walls 3

# {"out": "/tmp/docs-cli-pack.jsonl", "count": 3, "seed": 42, "difficulty_bands": {"easy": 3}}

python3 -m puzzle_verifier verify-pack /tmp/docs-cli-pack.jsonl

# {"count": 3, "states_checked": 48, "all_unique": true, "ok": true, "failures": []}
```

The `pack` summary reports `out`, `count`, `seed`, and a `difficulty_bands` histogram. The pack itself is written to the requested destination rather than printed to stdout.

Here, verification examines three layouts with 16 assignments each. With `set -e`, either a failed verification or an operational error stops the job.

For diagnostics, run `verify-pack --full`. It adds a `results` array containing each zero-based record index, recomputed analysis metrics, an `ok` flag, and an `errors` list.

In automated checks, distinguish these summary fields:

- `all_unique` means every stored layout has exactly one solution.
- `ok` additionally requires all checked claims and generator constraints to agree.
- `failures` identifies records that failed any check.

A pack can have `all_unique: true` and `ok: false` if, for example, a stored proof has an incorrect bend count.

### Recipe: reproduce the bundled sample pack

The following command recreates the five-level sample using its documented seed. It replaces the existing JSONL file, so use another output path if you want to preserve a local modification.

```bash
python3 -m puzzle_verifier pack \
  --out examples/sample-pack.jsonl \
  --seed 20261224 --count 5 \
  --width 7 --height 7 --mirrors 6 --walls 4

# {"out": "examples/sample-pack.jsonl", "count": 5, "seed": 20261224, "difficulty_bands": {"medium": 5}}

python3 -m puzzle_verifier verify-pack examples/sample-pack.jsonl

# {"count": 5, "states_checked": 320, "all_unique": true, "ok": true, "failures": []}
```

The 320 assignments are five complete checks of six-mirror layouts. The manifest records the effective generator parameters, including defaults that were not explicitly supplied.

### Generate, write, read, and verify in Python

The library uses a JSON-compatible dictionary with two top-level keys: `manifest` and `levels`.

```python
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from puzzle_verifier import generate_pack, read_pack, verify_pack, write_pack

pack = generate_pack(
    seed=42,
    count=3,
    width=6,
    height=6,
    mirrors=4,
    walls=3,
)

print(json.dumps(pack["manifest"], sort_keys=True))

# {"count": 3, "created_by": "puzzle-verifier/0.3.0", "format_version": 1, "generator_params": {"height": 6, "max_attempts": 2000, "min_bends": 2, "mirrors": 4, "walls": 3, "width": 6}, "seed": 42}

with TemporaryDirectory() as temporary:
    root = Path(temporary)
    jsonl = root / "levels.jsonl"
    directory = root / "levels"

    write_pack(pack, jsonl)
    write_pack(pack, directory)

    print(read_pack(jsonl) == pack)
    print(read_pack(directory) == pack)

    # True
    # True

    report = verify_pack(jsonl)
    print({k: v for k, v in report.items() if k != "results"})

    # {'count': 3, 'states_checked': 48, 'all_unique': True, 'ok': True, 'failures': []}
```

`generate_pack()` uses the same seeded stream as `generate_batch()` and adds difficulty analysis. No timestamps or benchmark timings are included.

`write_pack()` and `read_pack()` validate structure. They do not establish that stored claims are true. `verify_pack()` accepts a dictionary, JSONL path, or directory path and performs the exhaustive checks.

### Inspect a verification failure

Changing a well-formed proof value demonstrates the distinction between structural validity and correctness:

```python
from puzzle_verifier import generate_pack, verify_pack

pack = generate_pack(
    seed=42, count=3, width=6, height=6, mirrors=4, walls=3
)
pack["levels"][0]["proof"]["bends"] = 5

report = verify_pack(pack)

print({k: v for k, v in report.items() if k != "results"})

# {'count': 3, 'states_checked': 48, 'all_unique': True, 'ok': False, 'failures': [0]}

print(report["results"][0]["errors"])

# ['proof.bends: stored 5, recomputed 4']
```

Verification recomputes solution and difficulty claims and checks relevant manifest constraints. It also checks that recorded attempt counts fall within the allowed range.

It does not establish that the recorded seed actually produced the layout or reconstruct the exact historical number of generation attempts. For the precise scope of these guarantees, see [Verification](verification.md).

An empty pack is valid and verifies successfully. If your pipeline requires a nonempty collection, enforce that requirement separately.

## 9. Benchmarking generation

Benchmark the parameters you intend to use rather than extrapolating from a different mirror count.

```bash
python3 -m puzzle_verifier benchmark \
  --seed 1 --count 20 \
  --width 6 --height 6 --mirrors 4 --walls 3

# One captured run, 2026-12-24:
# {"count": 20, "total_attempts": 20, "acceptance_rate": 1.0, "bends_distribution": {"4": 20}, "mean_bends": 4.0, "elapsed_seconds": 0.002231021000000055, "levels_per_second": 8964.505488742376}
```

**Timings vary by machine, Python environment, and system load.** The captured timing fields illustrate the output format, not a performance guarantee.

The equivalent library function returns a dictionary:

```python
from puzzle_verifier import benchmark

stats = benchmark(
    seed=1, count=20,
    width=6, height=6, mirrors=4, walls=3,
)

print({
    key: value
    for key, value in stats.items()
    if key not in ("elapsed_seconds", "levels_per_second")
})

# {'count': 20, 'total_attempts': 20, 'acceptance_rate': 1.0, 'bends_distribution': {4: 20}, 'mean_bends': 4.0}
```

| Field | Meaning |
|---|---|
| `count` | Number of accepted levels generated. |
| `total_attempts` | Sum of generation attempts across accepted levels. |
| `acceptance_rate` | Accepted levels divided by total attempts, or zero without attempts. |
| `bends_distribution` | Histogram mapping bend counts to level counts. |
| `mean_bends` | Average solution bend count. |
| `elapsed_seconds` | Measured time spent generating the batch. |
| `levels_per_second` | Accepted levels per second of measured generation time. |

Python histogram keys are integers; JSON object keys are strings.

A low acceptance rate suggests that candidate construction or uniqueness rejection is consuming additional attempts. A high acceptance rate with low throughput can instead indicate that exhaustive enumeration is expensive for the selected mirror count.

Benchmarking measures batch generation, not the additional difficulty analysis, serialization, or independent verification performed in a pack workflow.

## 10. Common errors and recovery

The CLI converts runtime exceptions into diagnostics on standard error and returns status `2`. In Python, catch the relevant exception type rather than parsing its text.

| Problem | Example diagnostic | Recommended action |
|---|---|---|
| File not found | `error: [Errno 2] No such file or directory: 'examples/does-not-exist.json'` | Check the working directory and filename. |
| Wrong `--current` length | `error: --current must contain exactly 4 characters (one per mirror), got 3.` | Count mirrors and check shell quoting. |
| Invalid orientation | `ValueError: Mirror orientations must be '/' or '\'` | Supply only literal slash or backslash characters. |
| Hint on an unsolvable layout | `ValueError: Cannot provide a hint: the level is unsolvable` | Run `solve()` and repair the layout. |
| Hint on a non-unique layout | `ValueError: Cannot provide a hint: the level has 2 solutions; exactly one is required` | Eliminate alternative solutions before requesting hints. |
| Existing nonempty pack directory | `FileExistsError: Pack directory must be new or empty: /tmp/docs-demo-packdir` | Choose a fresh directory or use a replaceable JSONL file. |
| Too many occupied cells | `RuntimeError: Not enough cells for the requested layout` | Increase board area or reduce mirror and wall counts. |
| Missing level field | `ValueError: Missing level field: walls` | Supply all seven required fields, including empty collections. |
| Overlapping objects | `ValueError: Overlapping cells: (0, 0)` | Assign distinct cells to the emitter, target, walls, and mirrors. |
| Invalid direction | `ValueError: Direction must be N, E, S, or W` | Use an uppercase cardinal direction. |
| Excessive mirror count | `ValueError: At most 18 mirrors are allowed` | Reduce the number of mirrors in the layout. |
| Unsupported pack version | `ValueError: Unsupported pack format version 2; expected 1` | Use a compatible format or explicitly migrate the pack. |

For malformed level JSON, check both syntax and structure. Coordinates must be integer pairs within the board; dimensions must be positive integers. A complete `generate` array is not a single level object.

Generation and validation can report related problems through different exception types. For instance, `generate_level()` raises `RuntimeError` for insufficient board capacity, while pack manifest validation rejects impossible occupancy with `ValueError` before generation starts.

When building an importer, handle both `OSError` and `ValueError`: missing pack files and symlinked pack sources raise `ValueError`, while a nonexistent `.jsonl` path propagates `FileNotFoundError`. `ValueError` also covers resource-limit violations, which do not imply malformed data. Handle `RuntimeError` separately around generation so that an exhausted attempt budget can trigger a deliberate retry or parameter adjustment.

## 11. Further reading

- [API reference](api.md) — function signatures, return structures, and exceptions.
- [Algorithms](algorithms.md) — candidate construction, beam traversal, and exhaustive solving.
- [Pack format](pack-format.md) — storage representations and validation requirements.
- [Verification](verification.md) — what uniqueness proofs and pack checks establish.
- [FAQ](faq.md) — practical questions and implementation limits.
- [Example gallery](../examples/gallery.md) — layouts for visual inspection and experimentation.
- [README](../README.md) — project overview and quickstart.

## Author and contact

**Felix Fortuna** — independent developer

- Website: [felixjohn.top](https://felixjohn.top)
- Interactive demo: [felixjohn.top/demo.html](https://felixjohn.top/demo.html)
- Contact: [founder@felixjohn.top](mailto:founder@felixjohn.top)
