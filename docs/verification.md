# Verification and evidence

This document describes what **puzzle-verifier v0.3.0** establishes, what remains unverified, and how to reproduce or challenge its results.

The strongest claim the tool makes about an accepted level is narrow: **exactly one complete assignment of mirror orientations reaches the target under the implemented puzzle rules.** That claim can be checked exhaustively from the level layout alone. It does not require trusting the generator, the recorded seed, or the stored proof.

There are three increasingly independent ways to check a result:

1. Run the verifier again on the saved layout.
2. Regenerate the level or pack from its recorded inputs and compare the outputs.
3. Implement a separate solver from the puzzle rules and compare its results with those of puzzle-verifier.

The distinction matters. Repeating a calculation can expose corrupted data or inconsistent claims, but it cannot reliably expose a rules error shared by both calculations.

All commands below assume a checkout of v0.3.0 and execution from the repository root. Python 3.10 or newer is required; the implementation uses only the standard library. See the [README](../README.md) for installation and the [guide](guide.md) for ordinary usage.

## 1. Claims map

| Claim | Evidence | How to reproduce | Scope and limits |
|---|---|---|---|
| A generated level has exactly one solution. | Exhaustive acceptance check in [`generate_level()`](../puzzle_verifier/core.py); saved layout and proof summary. | Run `verify`, call `solve()`, or implement a separate checker. | Uniqueness of complete orientation assignments under the implemented rules. |
| A pack's stored claims agree with its levels. | Structural validation and exhaustive reanalysis by `verify_pack()`. | Run `verify-pack --full` and inspect the per-level results. | Checks reproducible claims and applicable constraints, not generation history or authorship. |
| The benchmark produced 800/800 uniquely solvable levels. | [BENCHMARK.md](../BENCHMARK.md), 2026-12-22: four configurations, 200 levels each, 272,000 assignments in a separate verification pass. | Repeat the seed schedule and solve every accepted layout again. | Finite sample; the second pass used the same solver implementation. |
| Generation throughput ranged from 9,706 to 174 levels/s across the measured configurations. | [BENCHMARK.md](../BENCHMARK.md), Python 3.12.3, Linux x86_64, 2026-12-22. | Repeat the generation benchmark with matching parameters. | Local measurements, not performance guarantees. |
| Generated levels exhibited the reported difficulty distribution. | [BENCHMARK.md](../BENCHMARK.md), 2026-12-24: seed `20261224`, 50 levels per configuration, 250 total. | Generate batches, call `analyze_level()`, and aggregate bands, scores, and near misses. | Structural heuristic; the published difficulty table does not specify every generation parameter. |
| A separate offline game suite had 648/648 puzzle levels machine-verified solvable. | [DEVLOG.md](../DEVLOG.md): four puzzle titles within an eight-title suite being built. | Requires the suite's artifacts, rules, and separate verification harness. | Solvability, not uniqueness. The 648 levels belong to the separate suite; this tool's uniqueness benchmark is the 800-level run below. |
| The Python test suite passed. | [README.md](../README.md): 320 tests passing on Python 3.12.3, Linux x86_64, measured 2026-12-24. | Run `python3 -m unittest discover`. | Evidence for the tested behavior and environment, not a proof of implementation correctness. |

The benchmark, difficulty experiment, unit tests, and game-suite verification are different bodies of evidence. Their counts should not be combined into a single success rate.

## 2. What exhaustive verification proves

### Solvability and uniqueness are different claims

A level contains a fixed emitter, target, walls, and mirror positions. Each mirror has two possible orientations: `/` and `\`.

For a level with `n` mirrors, there are exactly `2**n` complete orientation assignments.

Let `S` be the set of assignments whose beam reaches the target. Then:

| Condition | Interpretation |
|---|---|
| `len(S) == 0` | Unsolvable |
| `len(S) >= 1` | Solvable |
| `len(S) == 1` | Uniquely solvable |
| `len(S) > 1` | Solvable, but not unique |

Finding a working assignment establishes solvability. Establishing uniqueness additionally requires ruling out every alternative.

The generator constructs a feasible route through the requested mirrors, places walls outside that route, and submits the resulting candidate to the exhaustive solver. It accepts the candidate only when the solution count is exactly one and the minimum-bend requirement is satisfied.

The constructive route is not a substitute for the exhaustive check.

### Why the decision procedure is complete

The solver enumerates assignments using:

```python
from itertools import product

product(("/", "\\"), repeat=len(level.mirrors))
```

Every possible orientation sequence occurs exactly once. For each sequence, the beam follows deterministic movement and reflection rules until it reaches a target, wall, edge, or repeated traversal state.

Each trace terminates because the board is finite and there are only four possible travel directions at each cell. Revisiting the same cell with the same incoming direction would repeat the subsequent behavior indefinitely, so the implementation stops that trace as a loop.

Consequently, a completed exhaustive solve classifies every assignment. There is no sampling, timeout-based inference, or early acceptance after finding a solution.

A level with zero mirrors still has one assignment: the empty sequence. A straight beam reaching the target is therefore uniquely solvable.

### Assignments, not geometric paths

Two assignments can produce the same beam path. They still count as two solutions.

For example, if a successful beam never visits a particular mirror, changing that mirror's orientation cannot change the outcome. That immediately establishes a second solution.

A captured solver result for a level with an off-path mirror illustrates this:

```python
{
    'solution_count': 2,
    'solutions': [('/',), ('\\',)],
    'first_solution': ('/',),
    'bends': 0,
    'states_checked': 2
}
```

The distinction also explains why `solve(level, limit=1)` does not establish uniqueness merely by returning one entry in `solutions`. The limit controls how many assignments are retained, not how many are examined.

Even with `limit=0`, the same level produces:

```python
{
    'solution_count': 2,
    'solutions': [],
    'first_solution': ('/',),
    'bends': 0,
    'states_checked': 2
}
```

Always inspect `solution_count`.

### The proof dictionary is not a certificate

For example, generating a 6×6 level with four mirrors, three walls, and seed `7` produces this proof summary:

```python
{
    'solution_count': 1,
    'bends': 4,
    'attempts': 2,
    'states_checked': 16
}
```

These fields describe the generator's result. `states_checked` concerns the accepted layout, not the work spent on rejected candidates. `attempts` includes the successful attempt and any earlier unsuccessful attempts.

Nothing prevents someone from editing this dictionary. It does not contain independently checkable evidence for every rejected orientation assignment.

**The check is to reconstruct the layout and run the solver again.** For packs, use `verify_pack()` to compare the recomputed results with the stored claims.

See [Algorithms](algorithms.md) for the detailed construction, traversal, and enumeration procedures.

## 3. Verify a single level

### Command line

Run the solver against the bundled example:

```console
$ python3 -m puzzle_verifier verify examples/level-003.json
{"solution_count": 1, "unique": true, "bends": 8, "states_checked": 256, "first_solution": ["\\", "/", "\\", "\\", "/", "/", "/", "/"]}
```

This is the recorded v0.3.0 output. The level has eight mirrors, so a complete check examines `2**8 = 256` assignments.

To inspect the additional analysis metrics:

```console
$ python3 -m puzzle_verifier analyze examples/level-003.json
{"solution_count": 1, "unique": true, "mirrors": 8, "states_checked": 256, "solution_path_length": 21, "bends": 8, "near_miss_count": 0, "decoy_ratio": 0.0, "difficulty_score": 33.33, "difficulty_band": "medium"}
```

Both commands compute their results from the layout. A wrapped level object containing a `proof` does not cause `verify` to trust or compare that proof.

The `generate` command emits a JSON array, even when generating one level. Extract an individual record before passing it to a single-level command. The [guide](guide.md) covers this workflow.

### Library check

The following check accepts either a bare level object or a wrapped level record:

```python
import json
from pathlib import Path

from puzzle_verifier import Level, solve

data = json.loads(
    Path("examples/level-003.json").read_text(encoding="utf-8")
)
level = Level.from_dict(data.get("level", data))

result = solve(level, limit=0)

if result["states_checked"] != 2 ** len(level.mirrors):
    raise RuntimeError("Incomplete enumeration")

if result["solution_count"] != 1:
    raise RuntimeError(
        f"Expected one solution, found {result['solution_count']}"
    )

print(result["first_solution"])
```

Using `limit=0` avoids retaining the list of successful assignments while preserving the exhaustive count and first-solution metadata.

The state-count check is useful for detecting incomplete enumeration. By itself, it does not demonstrate that assignments were enumerated correctly or that the beam simulation is correct.

## 4. Verify a level pack

A pack contains a manifest and an ordered collection of records. Each record contains a layout, a proof summary, and difficulty analysis.

The two supported storage representations are JSONL and a directory of JSON files. Their schemas and encoding requirements are documented in [Pack format](pack-format.md).

### Run the exhaustive check

```console
$ python3 -m puzzle_verifier verify-pack examples/sample-pack.jsonl
{"count": 5, "states_checked": 320, "all_unique": true, "ok": true, "failures": []}
```

The sample contains five levels with six mirrors each. The reported total is consistent with five exhaustive checks of 64 assignments each.

For individual results:

```bash
python3 -m puzzle_verifier verify-pack --full examples/sample-pack.jsonl
```

`--full` changes the amount of output, not the depth of verification.

For example, the following is the recorded result for the sample pack's record at zero-based index `2`, formatted for readability:

```json
{
  "index": 2,
  "solution_count": 1,
  "unique": true,
  "mirrors": 6,
  "states_checked": 64,
  "solution_path_length": 21,
  "bends": 6,
  "near_miss_count": 3,
  "decoy_ratio": 0.047619047619047616,
  "difficulty_score": 27.78,
  "difficulty_band": "medium",
  "ok": true,
  "errors": []
}
```

### What the verifier checks

Structural validation and exhaustive verification are separate operations.

`read_pack()` checks the format, required fields, types, ranges, record counts, and layouts. Successfully reading a pack does not establish that its claims are true.

`verify_pack()` additionally reconstructs and exhaustively analyzes every layout, subject to a whole-pack verification budget: at most 2^23 assignments in total and at most 2^33 estimated beam steps (`sum(2**n * (1 + (4*n + 1) * max(width, height)))`). An over-budget pack raises `ValueError` before any level is analyzed; split it into smaller packs to verify it.

| Stored information | Verification performed |
|---|---|
| Format version and record structure | Validates the supported format and exact required field sets. |
| Manifest count | Compares with the actual number of records. |
| Width, height, mirror count, wall count | Compares the actual layout with the manifest's effective generator parameters. |
| Minimum bends | Checks the recomputed bend count against `min_bends` when defined. |
| `proof.solution_count` | Recomputes and compares; independently requires exactly one solution. |
| `proof.bends` | Recomputes and compares. |
| `proof.states_checked` | Recomputes and compares. |
| `proof.attempts` | Requires a positive integer no greater than `max_attempts`; does not reconstruct the actual attempt history. |
| `difficulty` | Recomputes and compares all ten analysis fields. |
| `seed` | Validates the integer field; does not regenerate the pack. |
| `created_by` | Requires a nonblank string; does not authenticate its contents. |

Malformed packs raise an error before exhaustive record verification. Structurally valid records whose recomputed claims or checked constraints mismatch instead receive indexed errors, and verification continues through later records. Historical metadata that cannot be recomputed (exact attempt counts within range, seed, `created_by`) is not certified either way.

### Library check

```python
from puzzle_verifier import verify_pack

report = verify_pack("examples/sample-pack.jsonl")

for result in report["results"]:
    if not result["ok"]:
        print(result["index"], result["errors"])

if not report["ok"]:
    raise SystemExit(1)

if report["count"] == 0:
    raise SystemExit("A nonempty pack is required")
```

`verify_pack()` also accepts a directory path or an in-memory pack dictionary.

The distinction between the two summary flags is important:

- `all_unique` means every layout has exactly one solution.
- `ok` means every layout is unique **and** all checked claims and constraints agree.

An empty pack is valid. Its recorded verification result is:

```python
{
    'count': 0,
    'states_checked': 0,
    'all_unique': True,
    'ok': True,
    'failures': [],
    'results': []
}
```

If your application requires a nonempty pack or a specific number of levels, enforce that separately.

### Negative test: change a proof without changing the puzzle

A useful verifier should reject a false claim even when the layout, number of records, and JSON structure remain valid.

Run this against an in-memory pack:

```python
from puzzle_verifier import generate_pack, verify_pack

pack = generate_pack(
    seed=42,
    count=3,
    width=6,
    height=6,
    mirrors=4,
    walls=3,
)

if not verify_pack(pack)["ok"]:
    raise RuntimeError("Untampered pack failed verification")

pack["levels"][0]["proof"]["bends"] = 5

report = verify_pack(pack)
print({k: v for k, v in report.items() if k != "results"})
print(report["results"][0]["errors"])
```

Recorded output:

```text
{'count': 3, 'states_checked': 48, 'all_unique': True, 'ok': False, 'failures': [0]}
['proof.bends: stored 5, recomputed 4']
```

The layouts remain unique. The pack fails because its metadata is false.

This test exercises a specific property: the verifier recomputes and compares the bend count rather than merely checking that the stored value looks like an integer.

### Exit codes and CI

| Command | Exit status | Meaning |
|---|---:|---|
| `verify`, `analyze` | `0` | Computation completed successfully; inspect the returned solution count. |
| `verify-pack` | `0` | Pack verification passed. |
| `verify-pack` | `1` | Pack verification completed but one or more checks failed. |
| CLI commands | `2` | Operational, input, or argument error. |

Do not use the exit status of `verify` alone as a uniqueness gate. A successfully computed nonunique result is still a successful computation.

For pack verification, a straightforward CI step is:

```bash
python3 -m puzzle_verifier verify-pack --full examples/sample-pack.jsonl
```

For a single-level CI gate, use the explicit library check above or parse the JSON and require `solution_count == 1`.

## 5. Check seed reproducibility separately

Solving an existing layout cannot establish which random process produced it.

To check consistency with the recorded generator inputs, regenerate the complete pack and compare it with the saved data:

```python
from puzzle_verifier import generate_pack, read_pack

saved = read_pack("examples/sample-pack.jsonl")
manifest = saved["manifest"]

regenerated = generate_pack(
    seed=manifest["seed"],
    count=manifest["count"],
    created_by=manifest["created_by"],
    **manifest["generator_params"],
)

if regenerated != saved:
    raise RuntimeError("Pack differs from regenerated output")
```

The bundled sample pack can also be regenerated from the command line without overwriting the original:

```bash
python3 -m puzzle_verifier pack \
  --out regenerated.jsonl \
  --seed 20261224 \
  --count 5 \
  --width 7 --height 7 \
  --mirrors 6 --walls 4
```

Compare the decoded packs with `read_pack()` to avoid confusing formatting differences with different puzzle content.

Generation uses one seeded random stream across the entire batch. Reproducing a later record generally requires reproducing the earlier generation work, including rejected attempts.

For meaningful comparisons, retain:

- The package version or exact source revision.
- The Python version and implementation.
- The seed, count, and all effective generator parameters.
- The original record order.

A successful comparison establishes consistency with those inputs and that implementation. It does not establish who generated the original file, when it was generated, or whether its recorded history is authentic.

In particular, copying `created_by` into the regeneration call tests data equality, not authorship. `verify_pack()` deliberately does not certify seed provenance.

## 6. Write an independent checker

Re-running the supplied solver removes the need to trust stored results. It does not remove the need to trust the solver itself.

For stronger evidence, implement a checker without importing `puzzle_verifier`, using the following layout and movement rules.

### Level schema

A bare level is a JSON object with these fields:

| Field | Required value |
|---|---|
| `width`, `height` | Positive integers, at most 128 per dimension and 16,384 cells in total. |
| `emitter` | Starting cell `[x, y]`. |
| `direction` | One of `"N"`, `"E"`, `"S"`, `"W"`. |
| `target` | Destination cell `[x, y]`. |
| `walls` | Array of blocking cells. |
| `mirrors` | Ordered array of mirror cells. |

Coordinates are zero-based, with the origin at the top left. `x` increases rightward and `y` increases downward.

Require integer coordinates within the board, no overlapping occupied cells, no duplicate cells, and at most 18 mirrors. Mirror array order determines orientation assignment order; it need not match the order in which the beam encounters mirrors.

A small example layout is:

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

For this layout the recorded solver result is:

```python
{
    'solution_count': 1,
    'solutions': [('/',)],
    'first_solution': ('/',),
    'bends': 1,
    'states_checked': 2
}
```

### Reflection rules

Directions describe travel, not the side of the mirror being struck.

| Incoming direction | Step `(dx, dy)` | After `/` | After `\` |
|---|---|---|---|
| N | `(0, -1)` | E | W |
| E | `(1, 0)` | N | S |
| S | `(0, 1)` | W | E |
| W | `(-1, 0)` | S | N |

The beam starts at the emitter, facing its specified direction. Initialize the visited-state set with that starting cell and direction.

For each step:

1. Advance one cell.
2. Stop unsuccessfully if outside the board.
3. Stop unsuccessfully if the cell contains a wall.
4. Stop unsuccessfully if the cell and incoming direction have already been visited.
5. Record the traversal state and path visit.
6. Stop successfully if the cell is the target.
7. If the cell contains a mirror, reflect the direction and increment the bend count.

Crossing a previously visited cell from a different direction is not a loop.

Path length includes the target and repeated visits with different traversal states. It excludes the initial emitter position, blocking wall, out-of-bounds step, and repeated state that terminates a loop.

### A minimal separate implementation

This reference checker uses direction-vector transformations rather than the project's reflection lookup table. It assumes an already validated bare layout and checks solution counts only.

```python
from itertools import product


def independent_count(layout):
    w, h = layout["width"], layout["height"]
    start = tuple(layout["emitter"])
    target = tuple(layout["target"])
    walls = set(map(tuple, layout["walls"]))
    mirrors = list(map(tuple, layout["mirrors"]))

    initial = {
        "N": (0, -1),
        "E": (1, 0),
        "S": (0, 1),
        "W": (-1, 0),
    }[layout["direction"]]

    def reaches_target(assignment):
        settings = dict(zip(mirrors, assignment))
        x, y = start
        dx, dy = initial
        seen = {(x, y, dx, dy)}

        while True:
            x, y = x + dx, y + dy
            cell = (x, y)

            if not (0 <= x < w and 0 <= y < h):
                return False
            if cell in walls:
                return False

            state = (x, y, dx, dy)
            if state in seen:
                return False
            seen.add(state)

            if cell == target:
                return True

            mirror = settings.get(cell)
            if mirror == "/":
                dx, dy = -dy, -dx
            elif mirror == "\\":
                dx, dy = dy, dx

    return sum(
        reaches_target(a)
        for a in product(("/", "\\"), repeat=len(mirrors))
    )
```

Apply it directly to the example file:

```python
import json

with open("examples/level-003.json", encoding="utf-8") as stream:
    data = json.load(stream)

layout = data.get("level", data)
print(independent_count(layout))
```

The expected count is `1`.

This is a suggested independent implementation, not a claim that the published benchmark was checked with it. For a stronger audit, write your own implementation from the rules, preferably with a different representation or traversal strategy.

Useful negative cases include unreachable targets, a successful direct beam with an off-path mirror, invalid coordinates, overlapping cells, and paths crossing a cell from another direction.

For the full public contracts and pack schema, consult [API reference](api.md) and [Pack format](pack-format.md).

## 7. Reproduce the benchmark

### Uniqueness and throughput experiment

The reference experiment in [BENCHMARK.md](../BENCHMARK.md) was measured on **2026-12-22**, using Python 3.12.3 on Linux x86_64.

| Seed | Grid | Mirrors | Walls | Levels | States/level | Unique | Generation levels/s |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1000 | 6×6 | 4 | 3 | 200 | 16 | 200/200 | 9,706 |
| 1001 | 7×7 | 6 | 4 | 200 | 64 | 200/200 | 3,008 |
| 1002 | 8×8 | 8 | 6 | 200 | 256 | 200/200 | 775 |
| 1003 | 9×9 | 10 | 8 | 200 | 1,024 | 200/200 | 174 |

Generation took a reported total of 1.4948 seconds. A separate exhaustive verification pass took 1.0946 seconds and examined 272,000 assignments:

```text
200 × (16 + 64 + 256 + 1024) = 272000
```

Generation time includes candidate acceptance checks. The additional verification time concerns the accepted layouts only.

Start by recording the environment and running the tests:

```bash
python3 --version
python3 -m unittest discover
```

The CLI can measure generation for an individual configuration:

```bash
python3 -m puzzle_verifier benchmark \
  --seed 1000 --count 200 \
  --width 6 --height 6 --mirrors 4 --walls 3
```

The `benchmark` command times batch generation. It does **not** perform the separate re-verification pass reported in the benchmark document.

To repeat both stages across the schedule:

```python
from time import perf_counter

from puzzle_verifier import Level, generate_batch, solve

schedule = [
    (1000, 6, 4, 3),
    (1001, 7, 6, 4),
    (1002, 8, 8, 6),
    (1003, 9, 10, 8),
]

total_unique = 0
total_states = 0

for seed, size, mirrors, walls in schedule:
    start = perf_counter()
    batch = generate_batch(
        seed, 200,
        width=size, height=size,
        mirrors=mirrors, walls=walls,
    )
    generation_time = perf_counter() - start

    start = perf_counter()
    results = [
        solve(Level.from_dict(item["level"]), limit=0)
        for item in batch
    ]
    verification_time = perf_counter() - start

    unique = sum(r["solution_count"] == 1 for r in results)
    states = sum(r["states_checked"] for r in results)

    if unique != 200 or states != 200 * 2**mirrors:
        raise RuntimeError(f"Unexpected result for seed {seed}")

    total_unique += unique
    total_states += states

    print(seed, unique, states, generation_time, verification_time)

print("Total unique:", total_unique)
print("Total states:", total_states)
```

The target invariants are 800 unique levels and 272,000 assignments in the second pass. Elapsed times should be measured locally, not compared for exact equality.

This reproduction uses the same solver for both stages. Replace the second-stage count with an independently implemented checker to investigate common-mode errors.

### Difficulty distribution experiment

The separate v0.3.0 difficulty experiment was recorded on **2026-12-24**, using seed `20261224` and 50 generated levels per configuration.

| Board | Mirrors | Easy | Medium | Hard | Expert | Score range | Total near misses |
|---|---:|---:|---:|---:|---:|---|---:|
| 6×6 | 4 | 50 | 0 | 0 | 0 | 16.67–20.26 | 30 |
| 7×7 | 6 | 0 | 50 | 0 | 0 | 25.00–29.98 | 50 |
| 8×8 | 8 | 0 | 50 | 0 | 0 | 33.33–40.15 | 88 |
| 9×9 | 10 | 0 | 50 | 0 | 0 | 41.67–47.22 | 93 |
| 10×10 | 12 | 0 | 0 | 50 | 0 | 50.00–54.17 | 80 |

A near miss is a failed assignment with a recorded path at least as long as the reference solution's path. It need not pass particularly close to the target.

For uniquely solvable levels, the score is:

```text
round(100 × (0.75 × mirrors + 0.25 × log₂(1 + near_misses)) / 18, 2)
```

The rounded score determines the band: easy below 25, medium from 25, hard from 50, and expert from 75. Nonunique or unsolvable levels receive no difficulty score or band.

The following reproduces the aggregation procedure with a fresh seeded batch per configuration:

```python
from collections import Counter

from puzzle_verifier import Level, analyze_level, generate_batch


def measure(size, mirrors, **params):
    batch = generate_batch(
        20261224, 50,
        width=size, height=size,
        mirrors=mirrors,
        **params,
    )
    results = [
        analyze_level(Level.from_dict(item["level"]))
        for item in batch
    ]

    if not all(r["unique"] for r in results):
        raise RuntimeError("Unexpected nonunique level")

    scores = [r["difficulty_score"] for r in results]

    return {
        "bands": dict(Counter(r["difficulty_band"] for r in results)),
        "score_range": (min(scores), max(scores)),
        "near_misses": sum(r["near_miss_count"] for r in results),
    }


for size, mirrors in [(6, 4), (7, 6), (8, 8), (9, 10), (10, 12)]:
    print(size, mirrors, measure(size, mirrors))
```

**Reproduction limit:** the published difficulty section does not specify wall counts or whether the random stream was reset between configurations. This example uses the generator default of four walls and resets the seed for each batch. Pass explicit `walls` values to `measure()` when reproducing a known configuration.

The code therefore provides a controlled comparison, not a guarantee of matching every published aggregate. Exact replication requires the original effective parameters and random-stream schedule.

The measured bands describe this sample. They do not establish a relationship between scores and human solving time.

## 8. Testing approach and engineering evidence

The [README](../README.md) reports **76 passing unit tests**, measured on 2026-12-24 with Python 3.12.3 on Linux x86_64. It also reports that CI runs the suite on every push and pull request.

The test file is [`tests/test_puzzle_verifier.py`](../tests/test_puzzle_verifier.py). Run it through standard-library discovery:

```bash
python3 -m unittest discover
```

The README specifically states that the four bundled example levels are verified unique by the test suite. Their captured analysis results are:

| Example | Mirrors | Assignments checked | Solutions |
|---|---:|---:|---:|
| `level-001.json` | 4 | 16 | 1 |
| `level-002.json` | 6 | 64 | 1 |
| `level-003.json` | 8 | 256 | 1 |
| `level-004.json` | 3 | 8 | 1 |

When auditing test coverage, inspect the test file against the implementation's main responsibilities: layout validation and serialization, beam tracing, exhaustive counting, seeded generation, analysis, hints, pack validation, and verification failure handling. The passing-test count alone does not establish coverage of every branch or edge case.

The earlier benchmark document records 30 passing tests in its reference environment. That is an earlier measurement, distinct from the README's 2026-12-24 result.

### Lessons from the separate game-suite harness

[DEVLOG.md](../DEVLOG.md) describes verification failures encountered while building a separate suite of eight offline games. Its reported results distinguish three layers:

| Layer | Reported result |
|---|---|
| Static validation | 57/57 checks passed |
| Puzzle solvability | 648/648 levels across four puzzle titles machine-verified solvable |
| Runtime verification | Zero-error gates passed at 390×844 and 360×780 |

Those results belong to the separate harness. Running puzzle-verifier's tests or benchmark does not reproduce them.

Several lessons apply directly to auditing this tool:

- **Check the property, not a convenient proxy.** Correct counts can coexist with misplaced items, invalid syntax, or incorrect filenames.
- **Use negative tests.** Deliberately introduce an error while preserving unrelated properties, as in the modified-bend-count example.
- **Recheck the complete collection.** Local success after a content change does not establish that earlier levels or shared assumptions remain valid.
- **Keep missing evidence explicit.** The DEVLOG's budget-accounting example treats missing API usage records as unknown, not zero. This is an engineering practice, not a solver result.
- **Test the actual delivery environment.** A headless browser reporting zero errors at phone-sized viewports did not establish that a game would run when opened through a phone's static file preview.

The last point is particularly relevant to exported puzzle content: a correct solution count says nothing about whether another application loads, displays, or interprets the layout correctly.

## 9. Threats to validity and remaining limitations

The following limitations should accompany any interpretation of the results.

**Common-mode rules errors.** Generation acceptance, solving, analysis, and pack verification share the beam traversal implementation. A reflection-table or termination bug could make all of them agree on an incorrect result. Independent reimplementation and targeted negative tests provide stronger evidence than repeated execution alone.

**Finite samples.** The 800-level uniqueness benchmark and 250-level difficulty experiment cover particular seeds and configurations. They do not characterize every possible input or generation outcome.

**Single-machine timings.** Throughput depends on hardware, Python implementation, system load, and the cost of individual beam traces. The reference benchmark did not time configurations above ten mirrors.

**Construction bias.** The generator constructs a route before placing walls. It does not claim uniform sampling of valid layouts. Generated solution bend counts equal mirror counts by construction, so bends are not an independent difficulty measure for generated levels.

**Exponential verification cost.** Each additional mirror doubles the assignment count. The implementation caps layouts at 18 mirrors, corresponding to 262,144 assignments per exhaustive check. The cap is not a claim that larger puzzles are mathematically unverifiable.

**Version-dependent determinism.** Reproducibility assumes matching generator behavior, parameters, and random-number behavior. There is no guarantee that future Python or package versions will produce identical batches from an old seed.

**Structural difficulty only.** The difficulty score measures mirror count and near-miss behavior. It does not establish player enjoyment, perceived difficulty, balance, error rates, or expected solving time.

**No provenance guarantee.** A passing pack does not authenticate `created_by`, establish the historical seed or exact number of attempts, or demonstrate that the pack has never been modified.

**No guarantee about other software.** Verification establishes properties of the supplied layouts under this implementation's rules. It does not establish the correctness of a renderer, game engine, browser implementation, or the separate offline game suite.

See the [FAQ](faq.md) for common interpretation and troubleshooting questions.

## 10. Reporting a discrepancy

A reproducible counterexample is more useful than a general report that verification appears wrong.

Contact **Felix Fortuna**, independent developer, at [founder@felixjohn.top](mailto:founder@felixjohn.top).

Include, where applicable:

- The exact level JSON or a minimal failing pack.
- The seed, count, and effective generator parameters.
- The puzzle-verifier version or source revision.
- The Python version, operating system, and architecture.
- The exact command or minimal Python program used.
- The complete output, error message, and exit status.
- The expected result and why you believe it should differ.

For a disputed uniqueness result, include any alternative successful orientation assignment in stored mirror order. For a disputed traversal result, include the assignment, expected beam path, and first cell where the implementations disagree.

For a benchmark discrepancy, separate differences in generated content or solution counts from differences in elapsed time.

Project: [felixjohn.top](https://felixjohn.top) · [Interactive demo](https://felixjohn.top/demo.html) · [Repository README](../README.md)
