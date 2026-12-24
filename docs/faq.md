# Frequently asked questions — puzzle-verifier v0.3.0

`puzzle-verifier` is a seeded generator and exhaustive uniqueness solver for laser-mirror puzzles. It requires Python 3.10 or newer and uses only the Python standard library.

For more detail, see the [usage guide](guide.md), [Python API reference](api.md), [algorithms](algorithms.md), [pack format](pack-format.md), [verification guarantees](verification.md), and [example gallery](../examples/gallery.md).

## Puzzle rules and uniqueness

### What does “uniquely solvable” mean here?

Exactly one complete assignment of mirror orientations causes the laser to reach the target.

Each mirror has two possible orientations: `/` and `\`. An assignment specifies an orientation for every mirror, including mirrors the beam never reaches.

The solver counts successful assignments, not distinct geometric paths. If a successful beam never visits a particular mirror, flipping that mirror produces another successful assignment. The level is therefore not uniquely solvable, even if both assignments produce identical beam paths.

A solvable level has at least one solution. A uniquely solvable level has exactly one.

### How is uniqueness proven?

For a level with `n` mirrors, `solve()` enumerates all `2^n` complete orientation assignments.

For each assignment, it traces the beam until one of four outcomes occurs:

- `target` — the beam reaches the target.
- `wall` — the beam encounters a blocking wall.
- `edge` — the beam leaves the board.
- `loop` — the beam repeats a previously visited cell-and-direction state.

Only `target` counts as success. After examining every assignment, the solver knows the exact solution count under the implemented puzzle rules.

The generator constructs a feasible route first, then uses this exhaustive check to establish uniqueness. Constructing a working route alone would establish only solvability.

See [Algorithms](algorithms.md) for the traversal and enumeration details.

### Does `solve(level, limit=1)` stop after finding one solution?

No. `limit` controls how many successful assignments are retained in the returned `solutions` list, not how many assignments are examined.

For a level with two solutions, `solve(level, limit=1)` still reports `solution_count == 2`. Even `limit=0` preserves `first_solution`, `bends`, and the complete solution count while returning an empty `solutions` list.

Always check `solution_count == 1` when testing uniqueness.

### Why cap the number of mirrors at 18?

Exhaustive verification grows exponentially:

| Mirrors | Assignments per exhaustive check |
|---:|---:|
| 4 | 16 |
| 6 | 64 |
| 8 | 256 |
| 10 | 1,024 |
| 12 | 4,096 |
| 16 | 65,536 |
| 18 | 262,144 |

Each additional mirror doubles the search space. The 18-mirror cap keeps exhaustive checks bounded while preserving the complete uniqueness guarantee.

The cap applies to both generated and hand-authored layouts. Increasing the board dimensions does not increase the mirror limit.

### Can a level with no mirrors be uniquely solvable?

Yes. With zero mirrors, there is exactly one assignment: the empty assignment.

If the emitter points directly toward an unobstructed target, that assignment succeeds and the level is uniquely solvable. Otherwise, the level is unsolvable.

The solver checks one state in either case.

### Why does `bends` always equal `mirrors` in generated levels?

The generator constructs a route through every requested mirror, with each mirror serving as a distinct turning stop. Each reflection changes the beam's direction by 90 degrees.

The resulting intended solution therefore has exactly one bend per mirror. Since accepted levels have exactly one solution, their reported solution bend count equals their mirror count.

This is a construction property, not a general rule for arbitrary layouts or unsuccessful assignments. Hand-authored solutions can have different bend counts.

### Are generated levels uniformly random among all uniquely solvable levels?

No. Generation is seeded and randomized, but it is not uniform sampling over the space of unique layouts.

The generator:

1. Places an inward-facing emitter on a board edge.
2. Grows a feasible route through successive turning stops.
3. Uses the final stop as the target.
4. Shuffles the stored mirror order.
5. Places walls outside the constructed route.
6. Rejects candidates that fail the acceptance criteria.

This favors layouts reachable through that construction process. Some valid hand-authored layouts, such as those with an interior emitter, are outside the generator's output distribution.

## Difficulty and analysis

### Is the difficulty score calibrated against human players?

No. It is a structural heuristic, not a measured model of human solving time, error rates, or perceived difficulty.

For uniquely solvable levels, the score is:

```text
100 × (0.75 × mirrors + 0.25 × log₂(1 + near_miss_count)) / 18
```

The result is rounded to two decimal places. Mirror count represents the logarithmic size of the assignment space. Near misses provide a smaller, logarithmic adjustment for misleading alternatives.

| Band | Score |
|---|---:|
| `easy` | 0 ≤ score < 25 |
| `medium` | 25 ≤ score < 50 |
| `hard` | 50 ≤ score < 75 |
| `expert` | 75 ≤ score ≤ 100 |

The score does not directly incorporate generation attempts, wall count, board dimensions, or solution path length.

See [BENCHMARK.md](../BENCHMARK.md) for measured score distributions.

### What is a near miss in plain terms?

A near miss is an incorrect assignment that produces a beam path at least as long as the reference solution's path.

It represents an alternative that lets the beam travel at least as far as the reference solution without solving the puzzle; there is no absolute distance requirement. The beam does not have to pass physically close to the target. Equal-length failures qualify, and looping assignments are eligible.

For levels with multiple solutions, analysis uses the first solution in enumeration order as its reference.

### What is the decoy ratio?

The decoy ratio is the fraction of unsuccessful assignments classified as near misses:

```text
decoy_ratio = near_miss_count / (states_checked - solution_count)
```

For example, `examples/level-004.json` has three mirrors, eight assignments, one solution, and one near miss. Its decoy ratio is therefore `1 / 7`, approximately `0.142857`.

The ratio is `0.0` when there are no unsuccessful assignments. An unsolvable level also receives zero near misses and a zero decoy ratio because it has no reference solution.

### How is solution path length measured?

Path length counts recorded beam visits, including mirror cells, the target, and repeated visits to a cell from different directions.

It excludes the initial emitter position, a blocking wall, an out-of-bounds step, and the repeated traversal state that terminates a loop.

It is not the number of distinct cells, straight-line segments, or visible `*` characters in a rendering.

### How do I generate harder or easier levels?

Adjust mirror count first. It is the main contributor to the difficulty score.

For example:

```bash
# Smaller search space
python3 -m puzzle_verifier generate \
  --seed 7 --width 6 --height 6 --mirrors 4 --walls 3

# Larger search space
python3 -m puzzle_verifier generate \
  --seed 7 --width 10 --height 10 --mirrors 12 --walls 8
```

For finer selection, generate more accepted levels than you need and filter them using analysis metrics:

```python
from puzzle_verifier import generate_pack

pack = generate_pack(seed=20261224, count=50, mirrors=6)

selected = [
    record for record in pack["levels"]
    if record["difficulty"]["near_miss_count"] >= 2
    and record["difficulty"]["solution_path_length"] >= 15
]
```

There are no CLI options for directly requesting a difficulty band, near-miss count, or path-length range. Filtering is a separate step.

These criteria provide structural variation, not a guarantee about player experience.

### Can I increase `min_bends` to make levels harder?

Not independently of mirror count.

Because generated solutions have exactly one bend per mirror, any nonnegative `min_bends` value at or below `mirrors` permits the same bend count.

Setting `min_bends` above `mirrors` makes acceptance impossible, even when the board has plenty of space. For `mirrors < min_bends <= 72` the generator exhausts its attempt budget; `min_bends > 72` is rejected immediately with `ValueError`.

Remember that the default minimum is two bends. When requesting one mirror, also specify `--min-bends 1`; for zero mirrors, specify `--min-bends 0`.

## Installation and basic usage

### Which Python versions and dependencies are required?

Python 3.10 or newer is required. There are no third-party runtime dependencies.

The package uses the Python standard library for generation, solving, analysis, JSON serialization, filesystem operations, and the command-line interface.

### How do I install it?

Install from a repository clone:

```bash
git clone https://github.com/felixjohn-labs/puzzle-verifier
cd puzzle-verifier
python3 -m pip install .
```

The documented installation method uses the local checkout. It does not require a published PyPI package.

### Can I run it without installing it?

Yes. From the repository root:

```bash
python3 -m puzzle_verifier --help
python3 -m puzzle_verifier generate --seed 7
python3 -m puzzle_verifier verify examples/level-003.json
```

You can also run the test suite directly:

```bash
python3 -m unittest discover
```

### What is the difference between `puzzle-verifier` and `python3 -m puzzle_verifier`?

They invoke the same CLI.

After installation, use the console script from any working directory:

```bash
puzzle-verifier analyze examples/level-003.json
```

Without installation, use module execution from the repository root:

```bash
python3 -m puzzle_verifier analyze examples/level-003.json
```

The command name contains a hyphen; the Python module name contains an underscore. Relative file paths are resolved from your current working directory in either form.

### What are the default generation settings?

| Parameter | Default |
|---|---:|
| Seed | `1` |
| Width | `7` |
| Height | `7` |
| Mirrors | `6` |
| Walls | `4` |
| Minimum bends | `2` |
| Maximum attempts per level | `2000` |

`generate` and `pack` default to one level. `benchmark` defaults to 50.

The Python API exposes `max_attempts`; the CLI does not provide a `--max-attempts` option.

## Seeds and reproducibility

### How do I reproduce a particular level from a seed?

Use the same seed and generation parameters with the same generator implementation and Python environment.

```python
import random
from puzzle_verifier import generate_level

level, proof = generate_level(
    random.Random(7),
    width=6,
    height=6,
    mirrors=4,
    walls=3,
)

print(proof)
```

The reference result is:

```python
{'solution_count': 1, 'bends': 4, 'attempts': 2, 'states_checked': 16}
```

`generate_level()` advances the supplied random generator. To reproduce the first level, initialize a fresh `random.Random(7)` rather than reusing an already-advanced instance.

### How do I reproduce a complete pack?

Reuse its seed, count, and effective generator parameters — and its `created_by` string if it was customized — with the same implementation version. For example, the bundled sample pack can be reproduced with:

```bash
python3 -m puzzle_verifier pack \
  --out reproduced.jsonl \
  --seed 20261224 --count 5 \
  --width 7 --height 7 --mirrors 6 --walls 4
```

The manifest records the seed, count, generator parameters including defaults, format version, and creator string. Generated packs contain no timestamps or benchmark timings.

Batch and pack generation use one seeded random stream across all requested levels. To reproduce a later level in a batch, regenerate the preceding sequence rather than restarting the seed for each level.

### Will the same seed produce the same output with different parameters or versions?

Not necessarily.

Changing board dimensions, mirror count, or wall count can change the choices made and how much randomness each attempt consumes; acceptance conditions (`min_bends`, `max_attempts`) affect only whether a candidate is kept and how many attempts are tried. Generator changes can also affect subsequent levels in the stream.

Python's `random` methods used by the generator, including `choice()`, `shuffle()`, and `sample()`, should not be treated as a version-independent serialization format.

For reproducible builds, retain the seed, count, effective parameters, package version, and Python version and implementation. Archive the generated layouts or pack when exact long-term reproduction matters.

## Level files, rendering, and hints

### How do I verify a hand-authored level?

Save a UTF-8 JSON object containing the seven layout fields. For example, save this as `tiny.json`:

```json
{
  "width": 4,
  "height": 4,
  "emitter": [0, 2],
  "direction": "E",
  "target": [2, 0],
  "walls": [[3, 3]],
  "mirrors": [[2, 2]]
}
```

Then run:

```bash
python3 -m puzzle_verifier verify tiny.json
```

This layout has one solution, `/`, with one bend and two assignments checked.

Coordinates are zero-based, with `[0, 0]` at the top left. Increasing `x` moves right; increasing `y` moves down. The emitter direction must be `N`, `E`, `S`, or `W`.

For Python integration, use `Level.from_dict()` followed by `solve()`. See the [API reference](api.md).

### Where is wrapped `{"level": ...}` JSON accepted?

The single-level CLI commands `verify`, `render`, `analyze`, and `hint` accept either a bare layout or an object containing a `level` object.

This means an individual generated record or directory-pack level file can be used directly. Additional wrapper fields such as `proof` and `difficulty` are ignored by these commands.

`Level.from_dict()` expects the layout dictionary itself; unwrap it first in Python. Pack readers use a stricter schema and require complete pack records.

### Why can't I pass the output of `generate` directly to `verify`?

`generate` always emits a JSON array, even with `--count 1`. Single-level commands expect a JSON object.

Extract one record first:

```bash
python3 -m puzzle_verifier generate --seed 7 > batch.json

python3 -c 'import json; print(json.dumps(json.load(open("batch.json"))[0]))' \
  > level.json

python3 -m puzzle_verifier verify level.json
```

Alternatively, generate a directory pack and use its individual `level-001.json` file.

See the [usage guide](guide.md) for more workflows.

### How do I read the ASCII rendering?

```bash
python3 -m puzzle_verifier render --solution examples/level-001.json
```

```text
/ * \ # # #
T . * . . .
/ * / . . .
* . . . . .
* . . . . .
^ . . . . .
```

| Symbol | Meaning |
|---|---|
| `^`, `>`, `v`, `<` | Emitter and firing direction |
| `T` | Target |
| `#` | Wall |
| `?` | Mirror without a displayed orientation |
| `/`, `\` | Mirror orientations |
| `*` | Otherwise empty cell visited by the beam |
| `.` | Empty cell outside the displayed beam |

Without `--solution`, the CLI shows unoriented mirrors and no beam overlay. With `--solution`, it overlays the first solution, which need not be unique.

See the [example gallery](../examples/gallery.md) for additional boards.

### Why doesn't mirror index order match the order the beam visits mirrors?

Mirror indices refer to positions in `level.mirrors`, starting at zero. All orientation sequences use that stored order.

The generator deliberately shuffles mirror storage order after constructing the route. Consequently, the first mirror encountered by the beam might have index `3`, not `0`.

When applying a hint, update `current[result["mirror_index"]]`. Do not interpret the index as a position along the beam path or reorder mirrors by their coordinates without also remapping the orientation sequence.

### How do I request hints in a game loop?

Pass the immutable layout and the player's complete current assignment to `hint()`:

```python
from puzzle_verifier import hint

current = list("////")  # For a four-mirror level
suggestion = hint(level, current)

if not suggestion["all_correct"]:
    index = suggestion["mirror_index"]
    current[index] = suggestion["orientation"]
```

The function reveals at most one correct orientation. It selects the first incorrectly oriented mirror along the **correct solution's path**, not the player's current beam path.

With `current` supplied, `wrong_count` reports all incorrect orientations. Without it, the function reveals the first solution-path mirror and returns `wrong_count=None`.

When the assignment is correct, or a uniquely solvable level has no mirrors, `all_correct` is true and the suggestion fields are `None`.

Hints require exactly one solution. Every call performs an exhaustive solve, so request hints on demand rather than every frame.

### How do I quote backslashes in `--current` and JSON?

In a POSIX shell, single-quote the complete orientation string:

```bash
python3 -m puzzle_verifier hint \
  --current '//\/' examples/level-001.json
```

That argument contains four literal characters: `/`, `/`, `\`, `/`.

JSON escapes a literal backslash as `"\\"`. The same assignment represented as a JSON array is:

```json
["/", "/", "\\", "/"]
```

The two backslashes in the JSON text encode one orientation, not two mirrors. Shell quoting and JSON escaping are separate concerns.

## Packs and continuous integration

### Should I use a JSONL pack or a directory pack?

Choose JSONL for a single portable file and a directory when you want individually accessible level records.

| Format | Contents | Destination policy |
|---|---|---|
| `.jsonl` | Bare manifest on line one, then one complete record per line | Existing regular files may be replaced |
| Directory | `manifest.json`, `level-001.json`, `level-002.json`, and so on | Must be new or empty |

Both representations contain the same logical data and work with `verify-pack`. A `.jsonl` suffix selects JSONL output, case-insensitively; other output paths select directory mode.

See the [pack format specification](pack-format.md) for field requirements and resource limits.

### Does reading a pack prove that its levels are unique?

No. `read_pack()` performs structural validation: format version, required fields, types, ranges, layout validity, and record counts.

`verify_pack()` additionally reanalyzes every layout exhaustively, checks uniqueness, compares reproducible proof and difficulty fields, and checks applicable generator constraints.

It does not certify seed provenance or the exact historical number of generation attempts. Attempt counts are range-checked and compared with `max_attempts`, not reconstructed.

### Which `verify-pack` exit codes should CI handle?

```bash
python3 -m puzzle_verifier verify-pack examples/sample-pack.jsonl
```

```json
{"count": 5, "states_checked": 320, "all_unique": true, "ok": true, "failures": []}
```

| Exit code | Meaning | CI action |
|---:|---|---|
| `0` | All verification checks passed | Accept, subject to your delivery requirements |
| `1` | A structurally valid pack failed verification | Inspect the failing records |
| `2` | An argument, input, validation, resource-limit, or operational error occurred | Correct the input or environment |

An empty pack is valid and returns `ok=true`, `all_unique=true`, and `count=0`. If delivery requires actual levels, enforce a separate count check.

Single-level `verify` behaves differently: it exits `0` after successfully computing a result, even when the level is unsolvable or non-unique. Inspect its `unique` or `solution_count` field.

See [Verification](verification.md) for the complete scope of these checks.

## Troubleshooting

### Why do I get “No qualifying level found in 2000 attempts”?

**Symptom:**

```text
RuntimeError: No qualifying level found in 2000 attempts
```

**Cause:** No attempt produced an acceptable level within the configured budget. Possible causes include `min_bends > mirrors`, insufficient room to construct a route on a dense board, or repeated rejection of non-unique candidates.

**Fix:** Check the minimum bend count first. Then enlarge the board, reduce walls or mirrors, or try another seed. For feasible but difficult settings, increase `max_attempts` through the Python API.

The default budget is 2,000 attempts per level. The allowed range is 1–1,000,000. Increasing the budget cannot satisfy an impossible bend requirement.

The CLI prints the exception message prefixed with `error:` and exits `2`.

### Why do I get “Not enough cells for the requested layout”?

**Symptom:**

```text
RuntimeError: Not enough cells for the requested layout
```

**Cause:** Direct generation requires distinct cells for the emitter, target, mirrors, and walls:

```text
mirrors + walls + 2 <= width × height
```

**Fix:** Increase the board dimensions or reduce the requested object counts. Meeting this inequality is necessary, but it does not guarantee successful route construction.

Pack parameter validation raises `ValueError` with the same message. Both CLI cases exit `2`.

### Why are my mirror count or generation parameters rejected?

**Symptom:** Depending on the entry point, you may see:

```text
ValueError: At most 18 mirrors are allowed
```

```text
ValueError: Invalid mirror, wall, or minimum bend count
```

```text
ValueError: Generation parameters must be integers
```

**Cause:** `Level` construction and pack parameter validation explicitly enforce the mirror cap. Direct generation uses the second message for invalid mirror counts, negative walls, or negative minimum bends. Non-integer generation parameters produce the third message.

**Fix:** Use integer parameters, between 0 and 18 mirrors, and nonnegative wall and minimum bend counts. Board dimensions must be positive integers no larger than 128 per dimension, with at most 16,384 cells overall.

### Why does `hint()` raise `ValueError`?

**Symptom:**

```text
ValueError: Cannot provide a hint: the level is unsolvable
```

Or, for a level with two solutions:

```text
ValueError: Cannot provide a hint: the level has 2 solutions; exactly one is required
```

**Cause:** Hints require a unique reference assignment. An unreachable target produces zero solutions; an off-path mirror can produce multiple solutions.

**Fix:** Run `verify`, inspect `solution_count`, and revise the layout until exactly one assignment succeeds. The CLI exits `2` for either hint error.

### Why does `--current` reject my orientation string?

**Symptom:** For a four-mirror level supplied with only three characters:

```text
error: --current must contain exactly 4 characters (one per mirror), got 3.
```

Invalid characters produce:

```text
error: --current must contain only '/' and '\' characters.
```

**Cause:** The string has the wrong length, contains unsupported symbols such as `?`, or lost backslashes during shell processing.

**Fix:** Supply one literal orientation per mirror in stored order and quote the argument. Partial assignments are not supported. Both CLI errors exit `2`.

The Python API uses `ValueError: Expected one orientation per mirror` for an incorrect sequence length.

### Why does pack generation refuse my output directory?

**Symptom:**

```text
FileExistsError: Pack directory must be new or empty: /tmp/docs-demo-packdir
```

**Cause:** The destination is nonempty, is not a directory, or is a symlink. Directory output does not overwrite an existing collection.

**Fix:** Choose a new directory, use an existing empty directory, or select a regular `.jsonl` destination if replacement is intended. The CLI exits `2` on this error.

### Why is my pack's format version unsupported?

**Symptom:**

```text
ValueError: Unsupported pack format version 2; expected 1
```

**Cause:** Version 0.3.0 supports pack format version `1`. The pack format version is separate from the package version recorded in `created_by`.

**Fix:** Supply a version-1 pack or convert the data to the documented version-1 schema. Changing the version number alone does not establish compatibility. Automatic format migration is not supported.

### Why do I get unexpected or missing field errors?

**Symptom:** Examples include:

```text
ValueError: levels[0]: record has unexpected field(s): 'extra'
```

```text
ValueError: levels[0]: record is missing field(s): difficulty
```

```text
ValueError: Missing level field: walls
```

**Cause:** Pack objects require exact field sets. A batch record contains `level` and `proof`, whereas a pack record also requires `difficulty`. Standalone layouts require all seven layout fields, even when a collection is empty.

**Fix:** Follow the [pack format](pack-format.md), remove unsupported fields, and restore missing required fields. Use `"walls": []` for a layout without walls.

Standalone `Level.from_dict()` ignores extra layout keys, but pack validation does not. Structural errors produce CLI exit `2`.

### Why does `verify-pack` report `ok=false` even though `all_unique=true`?

**Symptom:** A verification summary can look like this:

```json
{"count": 3, "states_checked": 48, "all_unique": true, "ok": false, "failures": [0]}
```

**Cause:** Every layout may be unique while a stored proof, difficulty claim, or generator constraint disagrees with the recomputed result.

**Fix:** Request the per-record diagnostics:

```bash
python3 -m puzzle_verifier verify-pack --full my-pack.jsonl
```

Inspect `results[0]["errors"]` for failure index `0`. The failure indices are zero-based; directory filenames are one-based, so index `0` corresponds to `level-001.json`.

Correct the inconsistent record or regenerate the pack, then verify again. `--full` changes the report, not the depth of verification.

A completed verification with failed checks exits `1`. Malformed or out-of-range claims can instead fail structural validation with exit `2`.

### Why does verification reject a large pack before analyzing it?

**Symptom:** The error reports that the required orientation assignments exceed the limit of `8388608` and asks you to split the pack.

**Cause:** Pack verification has an aggregate budget of `2^23` assignments, calculated from the actual mirror counts of the stored layouts.

**Fix:** Split the collection into smaller, structurally valid packs and verify each separately. For example, 32 levels with 18 mirrors each exactly consume the assignment budget.

The separate reader limits are 1,000 levels, 64 KiB for the manifest, 1 MiB per record, and 32 MiB per pack.

### Why does a command report “No such file or directory”?

**Symptom:**

```text
error: [Errno 2] No such file or directory: 'examples/does-not-exist.json'
```

**Cause:** The specified file does not exist at the resolved path.

**Fix:** Check the filename and current working directory. Run repository examples from the checkout root or supply an absolute path. The CLI exits `2`.

### Why is generation slow at high mirror counts?

**Symptom:** Increasing mirror count substantially reduces throughput.

**Cause:** Every completed candidate solve checks `2^n` assignments, and rejected candidates add work. Pack generation also performs a separate exhaustive difficulty analysis for each accepted level.

The documented local benchmark measured:

| Grid | Mirrors | Generation throughput |
|---|---:|---:|
| 6×6 | 4 | 9,706 levels/s |
| 7×7 | 6 | 3,008 levels/s |
| 8×8 | 8 | 775 levels/s |
| 9×9 | 10 | 174 levels/s |

**Fix:** Reduce mirror count, generate content ahead of time, or benchmark the intended configuration on your deployment hardware.

These are single-machine measurements using Python 3.12.3 on Linux x86_64, with 200 levels per configuration. Board dimensions and wall counts also varied. Configurations above ten mirrors were not timed in this throughput benchmark. See [BENCHMARK.md](../BENCHMARK.md).

### Why are `difficulty_score` and `difficulty_band` null?

**Symptom:** `analyze` reports both difficulty fields as `null`.

**Cause:** The level has zero or multiple solutions. Only uniquely solvable levels receive a difficulty rating.

**Fix:** Inspect `solution_count`. For a multi-solution level, analysis still reports the first solution's path length and bends, along with near-miss metrics. Revise the layout if a difficulty rating is required.

### Why is `first_solution` null?

**Symptom:** `verify` reports `solution_count: 0`, `first_solution: null`, and `bends: null`.

**Cause:** No assignment reaches the target.

**Fix:** Inspect the emitter direction, walls, target position, and mirror placement. Use `trace_beam()` to investigate individual assignments.

Trying to render a solution for this level produces:

```text
error: Level has no solution to overlay.
```

`render --solution` exits `2` in this case. A successful `verify` computation still exits `0`.

### Why are `bends_distribution` keys strings in benchmark JSON?

**Symptom:** Python returns `{4: 20}`, but CLI JSON contains `{"4": 20}`.

**Cause:** JSON object keys are strings. Python's JSON encoder converts integer dictionary keys during serialization.

**Fix:** Access the JSON key as `"4"` or convert keys back to integers after decoding. The counts have not changed.

### Why does `Level` reject overlapping, out-of-bounds, or duplicate cells?

**Symptom:** Examples include:

```text
ValueError: Overlapping cells: (0, 0)
ValueError: Cell out of bounds: (3, 0)
ValueError: Duplicate wall cells
```

**Cause:** Layout objects must occupy disjoint, valid board cells. `Level.from_dict()` explicitly rejects duplicate wall entries.

**Fix:** Ensure every coordinate contains genuine integers satisfying `0 <= x < width` and `0 <= y < height`. Remove duplicate walls and repeated mirror coordinates, and keep the emitter, target, walls, and mirrors separate.

The direct `Level` constructor normalizes walls into a `frozenset`, which collapses duplicate wall entries. Use `Level.from_dict()` when importing JSON and you want duplicate input entries detected.

## Integration and project information

### Can I use puzzle-verifier in my own game?

Yes. The project is distributed under the [MIT License](../LICENSE). You can integrate the Python library or use it as an offline content-generation and verification tool, subject to the license terms.

The package has no third-party runtime dependencies, bundled GUI, or network features. Its interfaces are the Python API and CLI, with ASCII rendering available for inspection.

### Should I verify levels at build time or runtime?

For a fixed collection, build-time generation and exhaustive verification usually make the most sense. Store the accepted layouts and run `verify-pack` as part of your content pipeline.

At runtime, `trace_beam()` checks a single player assignment without enumerating alternatives. This is appropriate for evaluating moves.

`solve()`, `analyze_level()`, and `hint()` perform exhaustive enumeration. Budget their cost separately, especially near the mirror cap. For repeated hints, an application can retain a previously verified solution and implement its own hint-selection logic.

### Can I use the library from multiple threads or parallel workers?

The solving, tracing, rendering, and analysis functions use per-call working data and immutable `Level` layouts. The module defines constants and lookup tables rather than maintaining shared solver or generator progress.

`generate_level()` advances the caller-supplied random generator. `generate_batch()` and `generate_pack()` create their own seeded `Random` instances.

For independent workers, use separate RNG instances and explicitly assigned seeds. If you share one `Random` instance, coordinating access and preserving deterministic draw order are your responsibility. Concurrent scheduling can change which worker receives which random values.

There is no built-in parallel generation or verification option.

### Is there an interactive demo?

Yes. [Try the browser demo](https://felixjohn.top/demo.html). It runs the same generate-and-prove-unique loop in your browser.

For static examples with solved beam paths and analysis metrics, see the [example gallery](../examples/gallery.md).

### What does the number 648 refer to?

Felix Fortuna is building a separate offline game suite containing eight titles, four of them puzzle games. Its 648 puzzle levels have been machine-verified for **solvability**.

That is not a claim that all 648 levels have unique solutions. They were not generated by this tool and are not shipped with `puzzle-verifier`.

The separate companion-tool benchmark generated and re-verified 800 laser-mirror levels, all of which had exactly one solution. The second verification pass used the same solver implementation.

See [DEVLOG.md](../DEVLOG.md) for the game-suite background and [BENCHMARK.md](../BENCHMARK.md) for the generator measurements.

### Where can I contribute or check release changes?

See [CONTRIBUTING.md](../CONTRIBUTING.md) for contribution information and [CHANGELOG.md](../CHANGELOG.md) for release changes.

### Who maintains the project?

`puzzle-verifier` is developed by Felix Fortuna, an independent developer.

- Website: [felixjohn.top](https://felixjohn.top)
- Contact: [founder@felixjohn.top](mailto:founder@felixjohn.top)
