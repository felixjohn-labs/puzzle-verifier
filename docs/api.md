# API reference

**puzzle-verifier v0.3.0** is a seeded generator and exhaustive uniqueness solver for laser-mirror puzzles. It requires **Python 3.10 or later** and uses only the Python standard library.

A puzzle consists of a rectangular board, a directional emitter, a target, walls, and rotatable mirrors. An orientation assignment solves the puzzle if the emitted beam reaches the target. A puzzle is uniquely solvable if exactly one assignment succeeds.

The library separates the immutable puzzle layout from its mirror orientations. This lets you trace different assignments, count solutions, and render alternative configurations without modifying the original level.

- [User guide](guide.md) — installation, usage, and common workflows.
- [Algorithms](algorithms.md) — beam simulation, exhaustive search, and generation.
- [Pack format](pack-format.md) — serialized level collections and verification.
- [Example gallery](../examples/gallery.md) — example puzzles and their solutions.

Developed by Felix Fortuna, independent developer — [felixjohn.top](https://felixjohn.top) · [founder@felixjohn.top](mailto:founder@felixjohn.top).

## Module conventions

### Imports and version

Import public classes and functions directly from `puzzle_verifier`:

```python
from puzzle_verifier import Level, trace_beam, solve, render_level
```

The package exposes the following names through `__all__`, in this order:

```python
__all__ = [
    "Level",
    "trace_beam",
    "solve",
    "generate_level",
    "generate_batch",
    "benchmark",
    "render_level",
    "analyze_level",
    "hint",
    "generate_pack",
    "write_pack",
    "read_pack",
    "verify_pack",
]
```

The package version is available as `puzzle_verifier.__version__`. It is a string and is not included in `__all__`.

```python
import puzzle_verifier

print(puzzle_verifier.__version__)
```

```text
0.3.0
```

### Type aliases

The implementation uses two type aliases in its annotations:

```python
Cell = tuple[int, int]
Orientations = tuple[str, ...]
```

These aliases describe Python values used throughout the API. They are defined in `puzzle_verifier.core` but are not exported through the package's `__all__`.

### Coordinates and directions

A cell is a zero-based `(x, y)` coordinate:

- `(0, 0)` is the top-left cell.
- `x` increases to the right.
- `y` increases downward.
- Valid coordinates satisfy `0 <= x < width` and `0 <= y < height`.

Directions are case-sensitive, one-character strings.

| Direction | Meaning | Step `(dx, dy)` | Emitter glyph |
|---|---|---|---|
| `"N"` | North | `(0, -1)` | `^` |
| `"E"` | East | `(1, 0)` | `>` |
| `"S"` | South | `(0, 1)` | `v` |
| `"W"` | West | `(-1, 0)` | `<` |

### Mirror orientations and ordering

Every mirror has two possible orientations:

| Mirror | Python string literal | Value length |
|---|---|---:|
| `/` | `"/"` | 1 |
| `\` | `"\\"` | 1 |

The backslash must be escaped in ordinary Python string literals. The resulting string contains a single backslash character.

An orientation assignment provides exactly one orientation for each mirror. **The order of `level.mirrors` determines the order of the assignment.** It is not determined by spatial position, rendering order, or the order in which the beam encounters mirrors.

For example, given:

```python
mirrors = ((4, 1), (2, 3), (1, 0))
orientations = ("/", "\\", "/")
```

the mirror at `(4, 1)` receives `/`, the mirror at `(2, 3)` receives `\`, and the mirror at `(1, 0)` receives `/`.

For a single mirror, remember the trailing comma in the tuple:

```python
orientations = ("/",)
```

For a level without mirrors, the complete assignment is `()`.

### Return values and errors

Functions that report multiple results generally return ordinary Python dictionaries. Access individual results by key, for example:

```python
result = solve(level)

if result["solution_count"] == 1:
    solution = result["first_solution"]
```

The library uses native Python values, including tuples for coordinates and assignments, `bool` for flags, and `None` for unavailable results. [`Level.to_dict()`](#levelto_dict) explicitly converts a layout into a JSON-compatible representation.

The principal exception conventions are:

| Exception | Typical use |
|---|---|
| `ValueError` | Invalid dimensions, coordinates, orientations, argument values, or serialized data. |
| `TypeError` | Explicit rejection of an unsupported object type by functions that perform such checks, or an underlying Python operation receiving an incompatible value. |
| `RuntimeError` | Generation cannot satisfy the requested constraints, or an internal consistency check fails. |

Functions taking a level (`trace_beam`, `solve`, `render_level`, `analyze_level`, `hint`) explicitly check `isinstance(level, Level)` and raise `TypeError: level must be a Level instance` otherwise.

An unsuccessful beam trace or an unsolvable level is not itself an exception. Inspect the returned dictionary to distinguish these outcomes.

### Determinism and complexity notation

Tracing, solving, converting, and rendering an existing level do not consume random numbers. For the same valid inputs, they produce the same results.

The complexity notes below use:

| Symbol | Meaning |
|---|---|
| `n` | Number of mirrors. |
| `w` | Number of walls. |
| `A` | Board area, `width * height`. |
| `P` | Number of beam steps examined during a trace, including its terminating step. |

Dictionary and set lookups are assumed to take constant time on average.

## Level

An immutable puzzle layout. A `Level` stores the geometry and initial firing direction, but does not store an orientation assignment or a solution.

### Signature

```python
@dataclass(frozen=True)
class Level:
    width: int
    height: int
    emitter: Cell
    direction: str
    target: Cell
    walls: frozenset[Cell]
    mirrors: tuple[Cell, ...]
```

The dataclass-generated constructor has the following parameters:

```python
Level(
    width: int,
    height: int,
    emitter: Cell,
    direction: str,
    target: Cell,
    walls: frozenset[Cell],
    mirrors: tuple[Cell, ...],
)
```

### Parameters and fields

All seven fields are required. Constructor arguments may be supplied positionally or by keyword.

| Name | Type | Default | Meaning and constraints |
|---|---|---|---|
| `width` | `int` | Required | Board width in cells. Must be a positive integer. |
| `height` | `int` | Required | Board height in cells. Must be a positive integer. |
| `emitter` | `Cell` | Required | Starting position of the beam. Must be in bounds. |
| `direction` | `str` | Required | Initial direction: `"N"`, `"E"`, `"S"`, or `"W"`. |
| `target` | `Cell` | Required | Cell the beam must reach. Must be in bounds and distinct from the emitter. |
| `walls` | `frozenset[Cell]` | Required | Cells that block the beam. May be empty. |
| `mirrors` | `tuple[Cell, ...]` | Required | Ordered mirror positions. Between 0 and 18 mirrors inclusive. |

All occupied cells must be mutually disjoint. Empty boards without walls or mirrors still require distinct emitter and target cells.

### Return value

Construction returns a validated `Level` instance. Its fields are accessible directly, for example `level.width` and `level.mirrors`.

Construction validates the layout, **not** its solvability or uniqueness. Use [`solve`](#solve) to establish those properties.

### Validation and normalization

`Level.__post_init__()` runs immediately after field initialization.

It first validates the dimensions and direction, then normalizes the two collections:

```python
walls = frozenset(walls)
mirrors = tuple(mirrors)
```

Consequently, the direct constructor accepts suitable iterables of coordinate tuples for these fields, even though their annotations describe the stored immutable types. A caller's subsequent changes to an original list or set do not change the level.

The conversion does not normalize individual coordinate pairs. Direct construction requires each cell to be a tuple of length two. Use [`Level.from_dict()`](#levelfrom_dict) when working with JSON-style coordinate lists.

After normalization, the constructor checks the mirror count and validates cells in the following order:

1. Emitter.
2. Target.
3. Walls.
4. Mirrors, in their stored order.

Each cell must contain two integers, lie within the board, and not occupy a previously checked position.

Duplicate wall positions supplied directly to the constructor are collapsed by `frozenset` conversion. Duplicate mirrors remain in the tuple and fail the overlap check. `Level.from_dict()` additionally rejects duplicate walls explicitly.

### Exceptions

The following validation failures raise `ValueError`.

| Condition | Message |
|---|---|
| Either dimension is not exactly an `int`, or is less than or equal to zero. | `Width and height must be positive integers` |
| Direction is not a string or is not one of the four supported directions. | `Direction must be N, E, S, or W` |
| More than 18 mirrors remain after tuple conversion. | `At most 18 mirrors are allowed` |
| A cell is not a tuple of length two. | `Each cell must be a coordinate pair` |
| Either coordinate is not exactly an `int`. | `Coordinates must be integers` |
| A coordinate falls outside the board. | `Cell out of bounds: (x, y)` |
| A cell overlaps a previously occupied position. | `Overlapping cells: (x, y)` |

The last two messages include the actual offending coordinate.

Dimensions and coordinate components are checked using `type(value) is int`, not `isinstance(value, int)`. This rejects `True`, `False`, floating-point numbers such as `4.0`, and subclasses of `int`.

Collection conversion can also raise a native `TypeError`, for example when a collection is not iterable or a wall entry is unhashable. These failures can occur before the explicit cell checks.

### Immutability, equality, and hashing

`Level` is a frozen dataclass. Reassigning or deleting a field raises `dataclasses.FrozenInstanceError`. Its standard field values are immutable, so a level can be used as a dictionary key or stored in a set.

Equality uses the dataclass-generated comparison of all seven fields:

- Wall order does not affect equality because walls are stored as a `frozenset`.
- Mirror order affects equality because mirrors are stored as a tuple.
- Two layouts with identical occupied positions but different mirror orders are different `Level` values, even if they look identical when rendered without orientations.

This distinction preserves the meaning of orientation indices.

Construction and validation take `O(w + n)` expected time and space for ordinary collection inputs. They do not enumerate board cells or orientation assignments.

### Example: a 4 × 4 level

The following `tiny` layout is reused throughout this reference.

```python
from puzzle_verifier import Level

tiny = Level(
    width=4,
    height=4,
    emitter=(0, 2),
    direction="E",
    target=(2, 0),
    walls=frozenset({(3, 3)}),
    mirrors=((2, 2),),
)

print(tiny.width, tiny.height)
print(tiny.mirrors)
```

```text
4 4
((2, 2),)
```

The emitter fires east toward the single mirror. A `/` orientation turns the beam north toward the target.

### Example: invalid layouts

```python
from puzzle_verifier import Level

invalid_layouts = [
    (3, 3, (0, 0), "E", (0, 0), frozenset(), ()),
    (3, 3, (0, 0), "X", (2, 0), frozenset(), ()),
    (3, 3, (0, 0), "E", (3, 0), frozenset(), ()),
    (
        7, 3, (0, 0), "E", (1, 0), frozenset(),
        tuple((i % 7, i // 7) for i in range(2, 21)),
    ),
]

for args in invalid_layouts:
    try:
        Level(*args)
    except ValueError as exc:
        print(f"ValueError: {exc}")
```

```text
ValueError: Overlapping cells: (0, 0)
ValueError: Direction must be N, E, S, or W
ValueError: Cell out of bounds: (3, 0)
ValueError: At most 18 mirrors are allowed
```

### Level.to_dict

```python
def to_dict(self) -> dict:
```

Return a deterministic, JSON-compatible representation of the layout.

#### Parameters

| Name | Type | Default | Meaning and constraints |
|---|---|---|---|
| `self` | `Level` | Bound instance | The validated layout to serialize. |

No additional arguments are accepted.

#### Return value

A new `dict` containing exactly these seven keys:

| Key | Type | Meaning |
|---|---|---|
| `width` | `int` | Board width. |
| `height` | `int` | Board height. |
| `emitter` | `list[int]` | Emitter position as `[x, y]`. |
| `direction` | `str` | Initial firing direction. |
| `target` | `list[int]` | Target position as `[x, y]`. |
| `walls` | `list[list[int]]` | Wall coordinates, sorted lexicographically by `x` and then `y`. |
| `mirrors` | `list[list[int]]` | Mirror coordinates in their original order. |

Every coordinate is represented by a list rather than a tuple. The outer wall and mirror collections are also lists. No solution, proof, or difficulty information is included.

The returned dictionary and coordinate lists can be modified without changing the original level.

#### Exceptions and complexity

There are no explicit validation exceptions for a valid `Level`.

Sorting the walls makes serialization deterministic regardless of their original iteration order. The method takes `O(w log w + n)` time and `O(w + n)` output space.

#### Example

Using the `tiny` level defined above:

```python
import json

print(json.dumps(tiny.to_dict(), indent=2))
```

```json
{
  "width": 4,
  "height": 4,
  "emitter": [
    0,
    2
  ],
  "direction": "E",
  "target": [
    2,
    0
  ],
  "walls": [
    [
      3,
      3
    ]
  ],
  "mirrors": [
    [
      2,
      2
    ]
  ]
}
```

### Level.from_dict

```python
@classmethod
def from_dict(cls, d: dict) -> Level:
```

Deserialize a layout dictionary, normalize its coordinates, and construct a validated `Level`. This is the counterpart to `Level.to_dict()`.

#### Parameters

| Name | Type | Default | Meaning and constraints |
|---|---|---|---|
| `cls` | `type[Level]` | Bound class | Class used to construct the result. |
| `d` | `dict` | Required | Layout dictionary containing all seven required fields. |

The required fields are `width`, `height`, `emitter`, `direction`, `target`, `walls`, and `mirrors`.

The method accepts the following input representations:

| Input | Accepted representation |
|---|---|
| Individual coordinate | `list` or `tuple` of exactly two integers. |
| `walls` | `list`, `tuple`, `set`, or `frozenset` of coordinates. |
| `mirrors` | `list` or `tuple` of coordinates, preserving order. |
| Dimensions and direction | Values satisfying the ordinary `Level` constructor checks. |

Coordinate components must be exact integers; booleans are rejected. The method converts coordinates to tuples before constructing the level.

Duplicate wall coordinates are rejected rather than silently merged. Mirror duplicates fail the constructor's overlap validation.

**Additional dictionary keys are ignored.** This method checks that the required layout fields exist but does not require an exact set of keys. Pack-record validation is stricter; see the [pack format](pack-format.md).

The method does not automatically unwrap a dictionary containing a nested `"level"` field. For a generated record, pass `record["level"]`.

#### Return value

A new, validated `Level` instance with immutable collections and the supplied mirror order.

#### Exceptions

The following failures raise `ValueError` before or during deserialization:

| Condition | Message |
|---|---|
| `d` is not a dictionary. | `Level must be a dictionary` |
| A required field is missing. | `Missing level field: <field>` |
| `walls` is not one of the accepted collection types. | `Walls must be a collection of cells` |
| `mirrors` is not a list or tuple. | `Mirrors must be an ordered sequence of cells` |
| An individual coordinate is not a list or tuple of length two. | `Expected a coordinate pair` |
| A coordinate component is not exactly an `int`. | `Coordinates must be integers` |
| The wall collection contains duplicate coordinates. | `Duplicate wall cells` |

The missing-field message substitutes the actual key name. The method checks `walls` and `mirrors` before reading the remaining constructor fields, so the first reported missing key need not be the first field in constructor order.

All applicable [`Level` validation errors](#exceptions) also propagate, including invalid dimensions, invalid directions, out-of-bounds cells, overlapping cells, and excessive mirror counts.

Deserialization takes `O(w + n)` expected time and space for valid input. It does not sort mirrors or solve the resulting puzzle.

#### Example: JSON round trip

```python
import json
from puzzle_verifier import Level

encoded = json.dumps(tiny.to_dict())
restored = Level.from_dict(json.loads(encoded))

print(restored == tiny)
```

```text
True
```

#### Example: missing field

```python
data = tiny.to_dict()
del data["walls"]

try:
    Level.from_dict(data)
except ValueError as exc:
    print(f"ValueError: {exc}")
```

```text
ValueError: Missing level field: walls
```

## trace_beam

```python
def trace_beam(level: Level, orientations: Orientations) -> dict:
```

Simulate one complete mirror assignment. The beam travels in a straight line until it encounters a mirror, reaches the target, hits a wall, leaves the board, or repeats a previously visited beam state.

Use this function to inspect a particular assignment without enumerating alternatives.

### Parameters

| Name | Type | Default | Meaning and constraints |
|---|---|---|---|
| `level` | `Level` | Required | Validated puzzle layout. |
| `orientations` | `Orientations` | Required | One `"/"` or `"\\"` string per mirror, in `level.mirrors` order. |

The implementation checks assignment length and individual orientation values. The annotated representation is a tuple; validation does not explicitly require the outer object to be a tuple.

### Return value

A `dict` containing exactly five keys:

| Key | Type | Meaning |
|---|---|---|
| `hit_target` | `bool` | `True` if and only if the beam reached the target. |
| `path` | `list[Cell]` | Ordered sequence of recorded beam visits. |
| `bends` | `int` | Number of mirror reflections performed. |
| `loop` | `bool` | `True` if and only if a beam state repeated. |
| `exit_reason` | `str` | One of `"target"`, `"wall"`, `"edge"`, or `"loop"`. |

The exit reason distinguishes all four termination conditions:

| `exit_reason` | Termination condition | `hit_target` | `loop` |
|---|---|---|---|
| `"target"` | Beam reaches the target cell. | `True` | `False` |
| `"wall"` | The next cell is a wall. | `False` | `False` |
| `"edge"` | The next step leaves the board. | `False` | `False` |
| `"loop"` | The beam enters a previously seen state. | `False` | `True` |

### Reflection rules

The incoming direction determines the outgoing direction at each mirror:

| Incoming direction | `/` outgoing | `\` outgoing |
|---|---|---|
| `N` | `E` | `W` |
| `E` | `N` | `S` |
| `S` | `W` | `E` |
| `W` | `S` | `N` |

Every processed mirror encounter increments `bends` by one, including revisits to a mirror from another direction. The count is not necessarily the number of distinct mirrors visited.

### Path and loop semantics

The trace starts at `level.emitter` in `level.direction`. The starting state is marked as seen, but the initial emitter position is not appended to `path`.

For each subsequent step, the simulation:

1. Advances one cell in the current direction.
2. Stops with `"edge"` if the new position is outside the board.
3. Stops with `"wall"` if the new position contains a wall.
4. Checks whether `(cell, direction)` has already been seen. If so, it stops with `"loop"`.
5. Records the new state and appends the cell to `path`.
6. Stops with `"target"` if the cell is the target.
7. Reflects the beam and increments `bends` if the cell contains a mirror.

These rules have several consequences:

- The initial emitter position is excluded.
- Blocking walls and out-of-bounds steps are excluded.
- The target and processed mirror cells are included.
- A cell can appear more than once when approached in different directions.
- The emitter can appear later in the path if revisited in a previously unseen direction.
- The cell that would repeat an already seen state is not appended again.

Loop detection uses the **incoming direction**, before any reflection at the newly entered cell. Recording a coordinate alone would incorrectly classify some crossing paths as loops.

### Exceptions

Both explicit validation failures raise `ValueError`. Length is checked first.

| Condition | Message |
|---|---|
| Assignment length differs from `len(level.mirrors)`. | `Expected one orientation per mirror` |
| An orientation is neither `/` nor `\`. | `Mirror orientations must be '/' or '\'` |

`orientations` must be an ordered sequence (a tuple, list, or string of `/` and `\` characters); non-sequences such as generators and sets raise `ValueError: orientations must be an ordered sequence` before the length and element checks.

A wall collision, board exit, or loop is a normal trace result, not an error.

### Determinism and complexity

Tracing is deterministic. Building the mirror-index lookup takes `O(n)` time. The simulation takes `O(P)` expected time, for an overall expected cost of `O(n + P)`.

The mirror lookup, visited-state set, and recorded path require `O(n + P)` space.

There are at most four directional states per board cell. Repeated-state detection therefore guarantees termination, with `P = O(A)` even when the beam would otherwise circulate indefinitely.

### Example: both orientations on the tiny level

```python
from puzzle_verifier import trace_beam

print(trace_beam(tiny, ("/",)))
print(trace_beam(tiny, ("\\",)))
```

```text
{'hit_target': True, 'path': [(1, 2), (2, 2), (2, 1), (2, 0)], 'bends': 1, 'loop': False, 'exit_reason': 'target'}
{'hit_target': False, 'path': [(1, 2), (2, 2), (2, 3)], 'bends': 1, 'loop': False, 'exit_reason': 'edge'}
```

The `/` orientation reflects the eastbound beam north. The `\` orientation reflects it south, where it leaves the board after visiting `(2, 3)`.

### Example: wall collision and repeated cell visits

The following 6 × 6 layout was generated with seed `0`. Different assignments demonstrate a blocking wall and a successful path that crosses itself.

```python
from puzzle_verifier import Level, trace_beam

seed0 = Level(
    6, 6,
    (5, 3), "W", (0, 2),
    frozenset({(0, 5), (2, 1), (4, 4)}),
    ((4, 3), (5, 2), (4, 0), (5, 0)),
)

print(trace_beam(seed0, ("/", "/", "/", "/")))
print(trace_beam(seed0, ("\\", "/", "/", "\\")))
```

```text
{'hit_target': False, 'path': [(4, 3)], 'bends': 1, 'loop': False, 'exit_reason': 'wall'}
{'hit_target': True, 'path': [(4, 3), (4, 2), (4, 1), (4, 0), (5, 0), (5, 1), (5, 2), (4, 2), (3, 2), (2, 2), (1, 2), (0, 2)], 'bends': 4, 'loop': False, 'exit_reason': 'target'}
```

In the first trace, the wall at `(4, 4)` is not included in the path. In the second, `(4, 2)` appears twice because the beam first travels north through that cell and later travels west through it.

### Example: a closed loop

```python
from puzzle_verifier import Level, trace_beam

loop_level = Level(
    6, 6,
    (2, 1), "E", (5, 5),
    frozenset(),
    ((4, 1), (4, 4), (1, 4), (1, 1)),
)

print(trace_beam(loop_level, ("\\", "/", "\\", "/")))
```

```text
{'hit_target': False, 'path': [(3, 1), (4, 1), (4, 2), (4, 3), (4, 4), (3, 4), (2, 4), (1, 4), (1, 3), (1, 2), (1, 1)], 'bends': 4, 'loop': True, 'exit_reason': 'loop'}
```

After the fourth reflection, the beam moves east from `(1, 1)` toward `(2, 1)`. That position and direction match the initial emitter state. The trace stops before appending `(2, 1)`.

### Example: invalid assignments

```python
for assignment in (("X",), ()):
    try:
        trace_beam(tiny, assignment)
    except ValueError as exc:
        print(f"ValueError: {exc}")
```

```text
ValueError: Mirror orientations must be '/' or '\'
ValueError: Expected one orientation per mirror
```

## solve

```python
def solve(level: Level, limit: int = 1000) -> dict:
```

Exhaustively enumerate all mirror assignments, count every solution, and retain up to `limit` successful assignments.

This is the library's complete solvability and uniqueness check. It does not stop after finding one solution or after filling the retained solution list.

### Parameters

| Name | Type | Default | Meaning and constraints |
|---|---|---|---|
| `level` | `Level` | Required | Validated puzzle layout to solve. |
| `limit` | `int` | `1000` | Maximum number of successful assignments retained in `solutions`. Must be a nonnegative integer. |

The `limit` parameter controls result storage, not search depth or enumeration cost.

### Return value

A `dict` containing exactly five keys:

| Key | Type | Meaning |
|---|---|---|
| `solution_count` | `int` | Exact number of assignments that reach the target, regardless of `limit`. |
| `solutions` | `list[Orientations]` | First successful assignments in enumeration order, capped at `limit`. |
| `first_solution` | `Orientations \| None` | First successful assignment, or `None` if no solution exists. |
| `bends` | `int \| None` | Number of reflections in `first_solution`, or `None` if no solution exists. |
| `states_checked` | `int` | Total assignments examined, always `2 ** len(level.mirrors)`. |

Interpret `solution_count` as follows:

| Value | Interpretation |
|---:|---|
| `0` | Unsolvable. |
| `1` | Uniquely solvable. |
| `2` or greater | Multiple solutions. |

There is no separate `unique` key in the result of `solve()`. Test `result["solution_count"] == 1`.

The following relationship always holds for valid inputs:

```python
len(result["solutions"]) == min(limit, result["solution_count"])
```

`first_solution` and `bends` are maintained independently of the retained list. Both remain available when `limit=0`, provided a solution exists.

### Enumeration order

For `n` mirrors, the solver enumerates assignments using:

```python
from itertools import product

product(("/", "\\"), repeat=n)
```

At each mirror index, `/` precedes `\`. The last mirror varies fastest.

For two mirrors, the enumeration order is:

```python
("/", "/")
("/", "\\")
("\\", "/")
("\\", "\\")
```

The first assignment that reaches the target becomes `first_solution`. Retained solutions follow the same order.

The solver counts complete assignments, not distinct beam paths. If a successful beam never visits a particular mirror, changing that mirror's orientation produces another successful assignment, even when the beam follows exactly the same route.

### Zero mirrors

A level with no mirrors has exactly one possible assignment: the empty tuple `()`.

The solver therefore checks one state, not zero. If the unobstructed initial beam reaches the target, `solution_count` is `1`, `first_solution` is `()`, and `bends` is `0`. Otherwise, `solution_count` is `0` and both `first_solution` and `bends` are `None`.

When testing for a solution, use `first_solution is not None` rather than relying on tuple truthiness. An empty assignment is a valid solution on a mirror-free level.

### Exceptions

`ValueError` is raised when `type(limit) is not int` or `limit < 0`:

```text
ValueError: limit must be a nonnegative integer
```

This rejects negative numbers, booleans, floating-point values, and integer subclasses. Zero is valid.

An unsolvable level or a level with multiple solutions returns a normal result dictionary.

### Determinism and complexity

The enumeration order is fixed and consumes no randomness. Repeated calls on the same level with the same limit return equal results.

For `n` mirrors, the solver checks exactly `2**n` assignments. The exhaustive simulation cost is `O(2**n * P)` in terms of per-assignment beam traversal, with additional assignment construction and initial mirror-index setup costs.

The solver reuses its mirror-index lookup and does not retain the beam path for each assignment. It maintains a visited-state set for the current simulation and stores only the requested successful assignments, plus the first solution.

Reducing `limit` decreases retained solution storage but does not reduce `states_checked`. At the supported maximum of 18 mirrors, every call examines 262,144 assignments.

See [Algorithms](algorithms.md) for the distinction between finding a solution and proving uniqueness.

### Example: uniquely solvable level

```python
from puzzle_verifier import solve

print(solve(tiny))
```

```text
{'solution_count': 1, 'solutions': [('/',)], 'first_solution': ('/',), 'bends': 1, 'states_checked': 2}
```

The solver examines both orientations of the single mirror. Exactly one reaches the target.

### Example: unsolvable level without mirrors

```python
from puzzle_verifier import Level, solve

unsolvable = Level(
    4, 4,
    (0, 2), "E", (2, 0),
    frozenset(),
    (),
)

print(solve(unsolvable))
```

```text
{'solution_count': 0, 'solutions': [], 'first_solution': None, 'bends': None, 'states_checked': 1}
```

The beam travels east along row `2`. With no mirrors available, it cannot reach the target in row `0`.

### Example: multiple solutions and retention limits

The following level places a mirror outside the beam's direct route to the target. Both orientations solve the puzzle.

```python
from puzzle_verifier import Level, solve

multi = Level(
    4, 4,
    (0, 0), "E", (3, 0),
    frozenset(),
    ((1, 2),),
)

print(solve(multi))
print(solve(multi, limit=1))
print(solve(multi, limit=0))
```

```text
{'solution_count': 2, 'solutions': [('/',), ('\\',)], 'first_solution': ('/',), 'bends': 0, 'states_checked': 2}
{'solution_count': 2, 'solutions': [('/',)], 'first_solution': ('/',), 'bends': 0, 'states_checked': 2}
{'solution_count': 2, 'solutions': [], 'first_solution': ('/',), 'bends': 0, 'states_checked': 2}
```

All three calls establish that the level has two solutions. Only the retained `solutions` list changes.

For a uniqueness check that does not require a list of solutions, `solve(level, limit=0)` is sufficient. The exact count and first successful assignment are still returned.

## render_level

```python
def render_level(
    level: Level, orientations: Orientations | None = None
) -> str:
```

Render a puzzle as a rectangular ASCII board. With no assignment, the renderer shows the unsolved layout. With an assignment, it shows the oriented mirrors and overlays the corresponding beam path.

The function returns a string; it does not print the board or solve the puzzle automatically.

### Parameters

| Name | Type | Default | Meaning and constraints |
|---|---|---|---|
| `level` | `Level` | Required | Validated layout to render. |
| `orientations` | `Orientations \| None` | `None` | Complete mirror assignment in `level.mirrors` order, or `None` to hide orientations and omit the beam. |

When `orientations` is supplied, its length must equal the mirror count and every element must be `/` or `\`.

An assignment does not need to solve the level. The renderer also displays unsuccessful traces, including those that terminate at walls, board edges, or loops.

`None` and `()` have different meanings. On a mirror-free level, `None` draws only the layout, whereas `()` requests a trace of the single empty assignment.

### Return value

A `str` containing exactly `level.height` rows, each with `level.width` single-character cell glyphs.

- Cells are separated by one ASCII space.
- Rows are separated by `\n`.
- Rows are ordered by increasing `y`, starting at the top.
- Cells within each row are ordered by increasing `x`, starting at the left.
- There is no trailing space at the end of a row and no trailing newline in the returned string.

Use `print(render_level(level))` to display the board with a final newline supplied by `print()`.

### Symbol legend

| Symbol | Meaning |
|---|---|
| `^` | Emitter facing north. |
| `>` | Emitter facing east. |
| `v` | Emitter facing south. |
| `<` | Emitter facing west. |
| `T` | Target. |
| `#` | Wall. |
| `/` | Mirror oriented `/`. |
| `\` | Mirror oriented `\`. |
| `?` | Mirror with no orientation supplied. |
| `*` | Otherwise empty cell visited by the beam. |
| `.` | Empty cell without a visible beam. |

### Beam overlay and precedence

When `orientations` is not `None`, the renderer obtains the path from [`trace_beam`](#trace_beam) and converts it to a set of visited cells.

The glyph selection order is:

1. Emitter arrow.
2. Target.
3. Wall.
4. Mirror, oriented or unknown.
5. Beam marker.
6. Empty cell.

A beam passing through a mirror does not replace its mirror glyph with `*`. The target remains `T`, and a revisited emitter remains an arrow. Repeated visits to an otherwise empty cell produce a single `*`.

The rendering does not encode traversal order, direction of travel through empty cells, or the number of visits. Use `trace_beam()` when those details are needed.

### Exceptions

When an assignment is supplied, validation uses the same conditions and messages as `trace_beam()`:

| Condition | Exception and message |
|---|---|
| Assignment length differs from the mirror count. | `ValueError: Expected one orientation per mirror` |
| An orientation is neither `/` nor `\`. | `ValueError: Mirror orientations must be '/' or '\'` |

Length is checked before orientation values. Passing `None` skips orientation validation and beam tracing.

### Determinism and complexity

Rendering is deterministic and does not modify its inputs.

Without orientations, rendering takes `O(A + n)` expected time. With orientations, it additionally traces the beam and builds a set of visited cells, giving `O(A + n + P)` expected time.

The returned board requires `O(A)` space. A supplied assignment additionally requires temporary tracing and beam-overlay storage proportional to the path and mirror lookup.

### Example: tiny level without orientations

```python
from puzzle_verifier import render_level

print(render_level(tiny))
```

```text
. . T .
. . . .
> . ? .
. . . #
```

The mirror is shown as `?`, and no beam is drawn.

### Example: tiny level with its solution

```python
from puzzle_verifier import render_level, solve

solution = solve(tiny)["first_solution"]
print(render_level(tiny, solution))
```

```text
. . T .
. . * .
> * / .
. . . #
```

The mirror retains its `/` glyph, while the two otherwise empty cells on the route are marked with `*`. The emitter and target remain visible.

### Example: `examples/level-001.json`

Run the following example from the repository root. It loads the existing level, accepting either a bare layout dictionary or a record containing a `"level"` field.

```python
import json
from pathlib import Path

from puzzle_verifier import Level, render_level, solve

data = json.loads(
    Path("examples/level-001.json").read_text(encoding="utf-8")
)
level = Level.from_dict(data.get("level", data))

print(render_level(level))
```

```text
? . ? # # #
T . . . . .
? . ? . . .
. . . . . .
. . . . . .
^ . . . . .
```

Solve the same layout and pass its first solution to the renderer:

```python
result = solve(level)

if result["solution_count"] == 1:
    print(render_level(level, result["first_solution"]))
```

```text
/ * \ # # #
T . * . . .
/ * / . . .
* . . . . .
* . . . . .
^ . . . . .
```
## `generate_level`

```python
def generate_level(
    rng: random.Random,
    width: int = 7,
    height: int = 7,
    mirrors: int = 6,
    walls: int = 4,
    min_bends: int = 2,
    max_attempts: int = 2000,
) -> tuple[Level, dict]:
```

Generate a randomly placed, uniquely solvable puzzle and return its layout together with a summary of the exhaustive uniqueness check.

The generator constructs a feasible beam route before placing walls. It then calls `solve(level, limit=1)` on each successfully constructed candidate. A candidate is accepted only when **both** of the following conditions hold:

- `solution_count == 1`
- `bends >= min_bends`

The retention limit of one does not shorten the exhaustive search. Every possible orientation assignment is checked before a candidate can be accepted.

### Parameters

| Parameter | Type | Default | Description |
|---|---|---:|---|
| `rng` | `random.Random` | Required | Caller-supplied pseudorandom number generator. Its state advances during generation. |
| `width` | `int` | `7` | Board width in cells. Must be positive. |
| `height` | `int` | `7` | Board height in cells. Must be positive. |
| `mirrors` | `int` | `6` | Exact number of mirrors to place. Supported range: `0` through `18`, inclusive. |
| `walls` | `int` | `4` | Exact number of walls to place. Must be nonnegative. |
| `min_bends` | `int` | `2` | Minimum number of reflections required along the unique solution path. Must be nonnegative. |
| `max_attempts` | `int` | `2000` | Maximum number of construction attempts for this level. A nonpositive integer results in immediate attempt exhaustion after parameter validation. |

All six numeric parameters require an exact Python `int`. The implementation checks `type(n) is not int`, so booleans, floats such as `7.0`, and subclasses of `int` are rejected.

Supply a `random.Random` instance rather than an integer seed. For an interface that constructs its own generator from a seed, use [`generate_batch`](#generate_batch).

### Construction guarantees

Each attempt begins by selecting a feasible firing direction and placing the emitter on the corresponding border, pointing into the board. For example, an eastward emitter starts at `x = 0`, and a northward emitter starts at `y = height - 1`.

The generator then:

1. Grows a route consisting of `mirrors + 1` successive stops.
2. Alternates between horizontal and vertical movement, reserving enough space for the remaining stops and walls.
3. Uses the final stop as the target and the preceding stops as mirror cells.
4. Shuffles the mirror cells to establish their stored order.
5. Samples wall cells exclusively from cells outside the constructed route.

The route may cross previously traversed intermediate cells, but its turning stops are distinct. Stored mirror order need not match the order in which the solution beam visits them.

A successfully constructed candidate is therefore **solvable by construction**. It is not necessarily unique: other assignments may also reach the target. Exhaustive solving distinguishes these cases.

The constructed route turns at every requested mirror exactly once. Because an accepted level has only one solution, that solution must be the constructed one. Consequently, for levels returned by this function:

```python
proof["bends"] == len(level.mirrors) == mirrors
```

This has two practical consequences:

- Any nonnegative `min_bends <= mirrors` is satisfied by the unique solution of an otherwise acceptable candidate.
- `mirrors < min_bends <= 72` makes acceptance impossible; generation exhausts its attempt budget and raises `RuntimeError`. `min_bends > 72` is rejected during parameter validation with `ValueError: min_bends must be at most 72, the most bends any solution can have` (72 = 4 × 18 mirrors, the most bends any beam can make before loop detection stops it).

For example, generating a zero-mirror puzzle requires `min_bends=0`. The default minimum of two would prevent acceptance.

These are properties of the generator, not restrictions on arbitrary `Level` instances. See [Algorithms](algorithms.md) for the construction and uniqueness arguments.

### Return value

Returns a two-element tuple `(level, proof)`:

| Element | Type | Description |
|---|---|---|
| `level` | `Level` | The accepted immutable puzzle layout. |
| `proof` | `dict` | Generation statistics and the result of the exhaustive uniqueness check. |

The proof contains exactly four keys:

| Key | Type | Meaning |
|---|---|---|
| `solution_count` | `int` | Total number of solving assignments. Always `1` on success. |
| `bends` | `int` | Number of reflections in the unique solution. Equal to `mirrors` for generated levels. |
| `attempts` | `int` | One-based number of the successful construction attempt, including all preceding failed and rejected attempts. |
| `states_checked` | `int` | Number of complete assignments examined for the accepted candidate: exactly `2**mirrors`. |

An attempt counts even if route construction fails before producing a `Level`. Internally, `_candidate()` can return `None`; the generator then continues to the next attempt without calling `solve()`.

The distinction matters when interpreting the proof. An `attempts` value of `3` does not necessarily mean three exhaustive solves were performed. Likewise, `states_checked` describes only the accepted layout's check, not the cumulative work across all attempts.

The proof does not contain an orientation assignment. Call `solve(level)` if the solution itself is needed.

### Exceptions

Validation occurs before the first construction attempt, in the order shown below.

| Exception | Condition | Message |
|---|---|---|
| `ValueError` | Any numeric generation parameter is not an exact `int`. | `Generation parameters must be integers` |
| `ValueError` | `width <= 0` or `height <= 0`. | `Width and height must be positive integers` |
| `ValueError` | A dimension exceeds 128, or the board exceeds 16,384 cells. | `Board {width}x{height} exceeds the limit of 128 cells per dimension and 16384 cells in total` |
| `ValueError` | `min_bends > 72`. | `min_bends must be at most 72, the most bends any solution can have` |
| `ValueError` | `max_attempts` outside `1..1000000`. | `max_attempts must be between 1 and 1000000` |
| `ValueError` | `mirrors` is outside `0..18`, `walls < 0`, or `min_bends < 0`. | `Invalid mirror, wall, or minimum bend count` |
| `RuntimeError` | `mirrors + walls + 2 > width * height`. | `Not enough cells for the requested layout` |
| `RuntimeError` | No candidate satisfies the acceptance conditions within the attempt budget. | `No qualifying level found in {max_attempts} attempts` |

The two additional occupied cells in the capacity check are the emitter and target. Passing this check is necessary but does not guarantee that the requested geometry can be constructed or that a unique candidate will be found.

`max_attempts` must lie in `1..1000000`; zero, negative, and larger values raise `ValueError` before any construction attempt.

The function does not explicitly validate the type of `rng`. Objects that do not implement the required random-generator operations can raise errors when candidate construction calls those operations.

### Determinism and complexity

The caller owns the random stream. Reusing the same `Random` instance continues from its current state rather than restarting from its original seed. Failed construction attempts and rejected candidates can also advance that state.

Reproducing a sequence of levels requires the same initial random state, generation parameters, and sequence of calls, without intervening draws from the same generator. For reproducible builds, retain the Python and package versions as well; the implementation does not provide a version-independent random stream.

For `n` mirrors, each completed candidate check examines exactly `2**n` assignments. If a beam traversal takes up to `L` steps, the exhaustive portion costs `O(2**n × L)` per completed candidate, in addition to construction and placement work.

Increasing the mirror count by one doubles the assignment count. At the supported maximum of 18 mirrors, each completed candidate requires 262,144 assignments. Construction failures consume attempts but avoid this exhaustive check.

### Example: generate and render a solution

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
solution = solve(level, limit=1)["first_solution"]
print(render_level(level, solution))
```

Output:

```text
{'solution_count': 1, 'bends': 4, 'attempts': 2, 'states_checked': 16}
. . . . . .
. # / \ . .
. / / * . .
. * . * . .
. * # * . #
. T . ^ . .
```

The second construction attempt produced the accepted layout. Its four mirrors required 16 assignments to establish uniqueness.

## `generate_batch`

```python
def generate_batch(seed: int, count: int, **kw) -> list[dict]:
```

Generate an ordered, reproducible collection of serialized levels and their generation proofs.

Unlike `generate_level()`, this function accepts a seed rather than a caller-owned random generator. It creates one `random.Random(seed)` instance and uses that instance for every level in the batch.

### Parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `seed` | `int` | Required | Seed used to initialize the batch's pseudorandom stream. |
| `count` | `int` | Required | Number of accepted levels to generate. Must be a nonnegative exact integer. |
| `**kw` | Keyword arguments | `{}` | Arguments forwarded to each `generate_level()` call: `width`, `height`, `mirrors`, `walls`, `min_bends`, and `max_attempts`. Omitted arguments retain their generation defaults. |

An exact-`int` seed must fit in a signed 64-bit integer (`-2**63 .. 2**63 - 1`), or `ValueError: seed must fit in a signed 64-bit integer` is raised — including when `count=0`. Other seed types are delegated to `random.Random`. Use integer seeds for reproducible generation.

The attempt budget applies separately to each requested level, not to the batch as a whole.

### Return value

Returns a `list[dict]` containing exactly `count` records in generation order. Each record has two keys:

| Key | Type | Meaning |
|---|---|---|
| `level` | `dict` | JSON-compatible layout returned by `Level.to_dict()`. Mirror order is preserved. |
| `proof` | `dict` | The four-field generation proof described under [`generate_level`](#generate_level). |

The records contain dictionaries, not live `Level` instances. Reconstruct a layout before passing it to functions such as `solve()`, `analyze_level()`, or `hint()`:

```python
level = Level.from_dict(batch[0]["level"])
```

A batch contains neither a manifest nor difficulty analysis. For a persistent collection with generator metadata and per-level difficulty claims, see the [pack format](pack-format.md).

### Exceptions

| Exception | Condition | Message |
|---|---|---|
| `ValueError` | `count` is not an exact `int`, including `bool`, or is negative. | `count must be a nonnegative integer` |
| `ValueError` | `count > 10000`. | `count must be at most 10000` |
| `ValueError` | A forwarded generation parameter fails validation. | Same message as `generate_level()`. |
| `RuntimeError` | A requested layout cannot fit or a level exhausts its generation budget. | Same message as `generate_level()`. |
| `TypeError` | An unsupported keyword argument is forwarded to `generate_level()`, or `rng` is supplied twice. | Python's argument-binding error for the offending keyword. |

Errors raised by `random.Random(seed)` also propagate unchanged.

Generation stops at the first failure. No partial list is returned, even if earlier levels were successfully generated.

With `count=0`, the function still constructs the random generator but never calls `generate_level()`. Consequently, generation keywords are not validated in this case.

### Determinism and complexity

For the same integer seed, count, effective generator parameters, and implementation, repeated calls produce the same ordered list.

For a nonempty batch, its first record is equivalent to:

```python
level, proof = generate_level(random.Random(seed), **kw)
first_record = {"level": level.to_dict(), "proof": proof}
```

Subsequent records continue from the random state left by the previous generation call. Creating a fresh `Random(seed)` for every level would instead restart the sequence each time.

Runtime is the sum of the individual generation costs, plus conversion of each accepted layout to a dictionary. The complete list is retained in memory, so storage grows linearly with `count` for fixed layout parameters.

### Example: generate two levels

```python
from puzzle_verifier import Level, generate_batch

batch = generate_batch(
    seed=7,
    count=2,
    width=6,
    height=6,
    mirrors=4,
    walls=3,
)

print(len(batch))
print(list(batch[0]))
print(batch[0]["proof"])
print([item["proof"]["attempts"] for item in batch])

first = Level.from_dict(batch[0]["level"])
print(first.emitter)
```

Output:

```text
2
['level', 'proof']
{'solution_count': 1, 'bends': 4, 'attempts': 2, 'states_checked': 16}
[2, 1]
(3, 5)
```

The first proof matches the preceding single-level example. The second level was accepted on its first attempt.

An empty batch is valid:

```python
from puzzle_verifier import generate_batch

print(generate_batch(seed=7, count=0))
```

Output:

```text
[]
```

## `benchmark`

```python
def benchmark(seed: int = 1, count: int = 50, **kw) -> dict:
```

Measure batch-generation throughput, acceptance rate, and bend statistics. The function runs `generate_batch()` once and summarizes the resulting proofs.

Use this function to measure generation work, including the exhaustive checks required to accept or reject constructed candidates. It does not perform a separate verification pass over the accepted levels.

### Parameters

| Parameter | Type | Default | Description |
|---|---|---:|---|
| `seed` | `int` | `1` | Seed passed to `generate_batch()`. |
| `count` | `int` | `50` | Number of accepted levels to generate and measure. Must be a nonnegative exact integer. |
| `**kw` | Keyword arguments | `{}` | Generation parameters forwarded through `generate_batch()` to `generate_level()`. |

With no generation keywords, the benchmark uses the default 7×7 board, six mirrors, four walls, minimum of two bends, and 2,000 attempts per level.

### Return value

Returns a dictionary containing exactly seven keys:

| Key | Type | Meaning |
|---|---|---|
| `count` | `int` | Number of accepted levels generated. |
| `total_attempts` | `int` | Sum of `proof["attempts"]` across all accepted levels. |
| `acceptance_rate` | `float` | `count / total_attempts`, or `0.0` when there were no attempts. |
| `bends_distribution` | `dict[int, int]` | Sorted mapping from solution bend count to the number of accepted levels with that count. |
| `mean_bends` | `float` | Arithmetic mean of the accepted levels' bend counts, or `0.0` for an empty batch. |
| `elapsed_seconds` | `float` | Wall-clock duration of the `generate_batch()` call, measured using `time.perf_counter()`. |
| `levels_per_second` | `float` | `count / elapsed_seconds`, or `0.0` if the measured elapsed time is zero. |

The acceptance rate counts construction attempts, including attempts that produced no candidate. It is not the proportion of returned levels that are unique: every returned level has already passed the uniqueness check.

Because generated solution routes turn at every mirror, a nonempty batch with a fixed `mirrors=n` has:

```python
result["bends_distribution"] == {n: count}
result["mean_bends"] == float(n)
```

The distribution uses integer keys in the Python library. JSON object keys are strings, so the CLI represents a Python distribution of `{4: 20}` as `{"4": 20}`.

### Timing scope

The timer starts immediately before `generate_batch()` and stops immediately after it returns. The measurement includes:

- Random-generator initialization and candidate construction.
- Failed construction attempts.
- Exhaustive solving of accepted and rejected candidates.
- Conversion of accepted layouts with `Level.to_dict()`.
- Assembly of the batch list.

It excludes the subsequent calculation of summary statistics, JSON encoding, filesystem writes, difficulty analysis, and any separate verification pass.

The timing fields depend on the machine, Python implementation, system load, and other runtime conditions. They are measurements, not reproducible properties of the seed.

For dated measurements, configuration schedules, and limitations, see [BENCHMARK.md](../BENCHMARK.md). The generation and re-verification measurements dated 2026-12-22 and the difficulty-distribution experiment dated 2026-12-24 are separate experiments.

### Empty batches

For `count=0`, assuming the seed is accepted, the result has:

| Key | Value |
|---|---|
| `count` | `0` |
| `total_attempts` | `0` |
| `acceptance_rate` | `0.0` |
| `bends_distribution` | `{}` |
| `mean_bends` | `0.0` |
| `elapsed_seconds` | Measured duration of the empty batch call |
| `levels_per_second` | `0.0` |

The elapsed time need not be zero. The throughput calculation divides a zero count by the measured duration when that duration is nonzero, and explicitly returns `0.0` otherwise.

### Exceptions

`benchmark()` propagates exceptions from `generate_batch()` without changing their messages.

- An invalid `count` raises `ValueError: count must be a nonnegative integer`, or `count must be at most 10000` above the batch cap. With `count=0` the generation loop is empty, so invalid generation parameters and unknown generation keywords are never passed to `generate_level` and do not raise; count and seed validation still occur.
- Invalid generation parameters raise the corresponding `ValueError` from `generate_level()`.
- Insufficient space raises `RuntimeError: Not enough cells for the requested layout`.
- Attempt exhaustion raises `RuntimeError: No qualifying level found in {max_attempts} attempts`.

Seed and keyword-argument errors also propagate. A failed benchmark does not return partial statistics.

### Determinism and complexity

The five non-timing fields are deterministic under the same conditions as `generate_batch()`. `elapsed_seconds` and `levels_per_second` can vary between otherwise identical calls.

Generation dominates runtime. After generation, the function scans the batch to sum attempts, collect bend counts, and construct the histogram. It retains the batch in memory while calculating the statistics.

### Example: compare reproducible statistics

```python
from puzzle_verifier import benchmark

result = benchmark(
    seed=1,
    count=20,
    width=6,
    height=6,
    mirrors=4,
    walls=3,
)

timing_fields = {"elapsed_seconds", "levels_per_second"}
print({k: v for k, v in result.items() if k not in timing_fields})
```

Output, excluding the two varying timing fields:

```text
{'count': 20, 'total_attempts': 20, 'acceptance_rate': 1.0, 'bends_distribution': {4: 20}, 'mean_bends': 4.0}
```

All 20 levels in this batch were accepted on their first construction attempt. This result describes the specified seed and parameters; it is not a general acceptance-rate guarantee.

## `analyze_level`

```python
def analyze_level(level: Level) -> dict:
```

Exhaustively evaluate a puzzle's solution count, reference solution, unsuccessful assignments, and structural difficulty.

Unlike generation, analysis accepts any valid `Level`, including unsolvable layouts and layouts with multiple solutions. It returns descriptive metrics for these cases rather than rejecting them. Only uniquely solvable levels receive a difficulty score and band.

### Parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `level` | `Level` | Required | Validated puzzle layout to analyze. Pass a `Level` instance, not its serialized dictionary. |

### Return value

Returns a dictionary containing exactly ten keys:

| Key | Type | Meaning |
|---|---|---|
| `solution_count` | `int` | Total number of complete assignments that reach the target. |
| `unique` | `bool` | `True` exactly when `solution_count == 1`. |
| `mirrors` | `int` | Number of mirrors in the layout. |
| `states_checked` | `int` | Number of complete assignments examined: `2**mirrors`. |
| `solution_path_length` | `int` or `None` | Number of recorded cell visits in the reference solution, or `None` if unsolvable. |
| `bends` | `int` or `None` | Number of reflections in the reference solution, or `None` if unsolvable. |
| `near_miss_count` | `int` | Number of non-solving assignments whose recorded path length is at least the reference solution's path length. |
| `decoy_ratio` | `float` | Fraction of non-solving assignments classified as near misses. |
| `difficulty_score` | `float` or `None` | Structural difficulty score in `[0, 100]`, rounded to two decimal places; defined only for unique levels. |
| `difficulty_band` | `str` or `None` | `"easy"`, `"medium"`, `"hard"`, or `"expert"` for a unique level; otherwise `None`. |

### Reference solution and path length

The reference solution is the first successful assignment in the same enumeration order used by `solve()`:

```python
product(("/", "\\"), repeat=len(level.mirrors))
```

For a multi-solution level, this is not necessarily the shortest solution or the solution with the fewest bends. Both `solution_path_length` and `bends` refer to that first successful assignment.

Path length is the number of visits recorded during traversal, equivalent to `len(trace_beam(level, assignment)["path"])` for the reference assignment.

It includes:

- Traversed empty cells and mirror cells.
- The target cell.
- Repeated visits to the same coordinate with distinct traversal states.

It excludes:

- The initial emitter position.
- A blocking wall and an out-of-bounds step.
- The repeated traversal state that terminates a loop.

A later visit to the emitter from a different direction can be recorded. Path length is therefore neither a count of distinct coordinates nor a count of `*` characters in a rendered board.

### Near misses and decoy ratio

A **near miss** is a non-solving assignment whose recorded beam path is at least as long as the reference solution's path.

An equal-length failure qualifies. The beam need not approach the target geometrically. Assignments ending at a wall, at the board edge, or in a loop are all eligible under the same length comparison.

The denominator of `decoy_ratio` is the number of unsuccessful assignments, not the total search space:

```python
failures = states_checked - solution_count
decoy_ratio = near_miss_count / failures if failures else 0.0
```

The ratio is not rounded by the analysis function.

For example, a unique three-mirror level has eight assignments and seven failures. If one failure qualifies as a near miss, its decoy ratio is `1 / 7`, or `0.14285714285714285`.

### Unsolvable and multi-solution levels

| Metric | No solutions | Multiple solutions |
|---|---|---|
| `unique` | `False` | `False` |
| `solution_path_length` | `None` | First solution's path length |
| `bends` | `None` | First solution's bend count |
| `near_miss_count` | `0` | Compared against the first solution |
| `decoy_ratio` | `0.0` | Calculated over unsuccessful assignments, or `0.0` if none exist |
| `difficulty_score` | `None` | `None` |
| `difficulty_band` | `None` | `None` |

The assignment count and solution count remain available in both cases. With zero mirrors, the search space still contains one assignment: the empty tuple.

### Difficulty score

For a uniquely solvable level, let `n` be the mirror count and `m` the near-miss count. The implementation calculates:

```python
from math import log2

score = round(
    100.0 * (0.75 * n + 0.25 * log2(1 + m)) / 18,
    2,
)
```

The denominator is the supported mirror limit. The mirror term represents the logarithmic size of the assignment space. The near-miss term adds weight for unsuccessful assignments that produce sufficiently long paths, with logarithmic scaling to limit their influence.

The score lies in `[0, 100]`. A unique level with `n` mirrors has at most `2**n - 1` unsuccessful assignments, so:

```text
0 ≤ m ≤ 2**n - 1
0 ≤ log2(1 + m) ≤ n
0 ≤ 0.75 × n + 0.25 × log2(1 + m) ≤ n ≤ 18
```

The score is rounded to two decimal places **before** band selection.

| `difficulty_band` | Rounded score |
|---|---|
| `"easy"` | `0 <= score < 25` |
| `"medium"` | `25 <= score < 50` |
| `"hard"` | `50 <= score < 75` |
| `"expert"` | `75 <= score <= 100` |

For example, a six-mirror level with no near misses scores `25.0`, placing it in the medium band rather than the easy band.

**Difficulty is a structural heuristic, not a human-calibrated rating.** The formula uses only mirror count and near-miss count. Path length influences the comparison used to identify near misses, but path length, bends, and generation attempts do not contribute directly to the formula.

See [Algorithms](algorithms.md) for the analysis procedure and [BENCHMARK.md](../BENCHMARK.md) for measured score distributions.

### Exceptions

| Exception | Condition | Message |
|---|---|---|
| `TypeError` | `level` is not an instance of `Level`. | `level must be a Level instance` |

Having zero or multiple solutions is not an exception.

### Determinism and complexity

Analysis is deterministic and does not use a random generator. It performs one exhaustive pass over all `2**n` assignments, recording the first solution's metrics and accumulating a histogram of unsuccessful path lengths.

The histogram allows failures encountered before the first solution to be included in the final near-miss count. The implementation reuses a path buffer and does not retain all assignments or all individual paths.

For a maximum traversal length of `L`, traversal work is `O(2**n × L)`. Auxiliary storage includes the mirror-index mapping, the current traversal's path and visited states, and the histogram of distinct unsuccessful path lengths.

### Example: a unique one-mirror puzzle

```python
from puzzle_verifier import Level, analyze_level

tiny = Level(
    width=4,
    height=4,
    emitter=(0, 2),
    direction="E",
    target=(2, 0),
    walls=frozenset({(3, 3)}),
    mirrors=((2, 2),),
)

print(analyze_level(tiny))
```

Output:

```text
{'solution_count': 1, 'unique': True, 'mirrors': 1, 'states_checked': 2, 'solution_path_length': 4, 'bends': 1, 'near_miss_count': 0, 'decoy_ratio': 0.0, 'difficulty_score': 4.17, 'difficulty_band': 'easy'}
```

The successful assignment records four cells. The unsuccessful assignment records only three, so it does not qualify as a near miss.

### Example: analyze bundled levels

Run this example from the repository root:

```python
import json
from pathlib import Path

from puzzle_verifier import Level, analyze_level

for filename in ("level-003.json", "level-004.json"):
    data = json.loads(
        (Path("examples") / filename).read_text(encoding="utf-8")
    )
    level = Level.from_dict(data.get("level", data))
    print(analyze_level(level))
```

Output:

```text
{'solution_count': 1, 'unique': True, 'mirrors': 8, 'states_checked': 256, 'solution_path_length': 21, 'bends': 8, 'near_miss_count': 0, 'decoy_ratio': 0.0, 'difficulty_score': 33.33, 'difficulty_band': 'medium'}
{'solution_count': 1, 'unique': True, 'mirrors': 3, 'states_checked': 8, 'solution_path_length': 7, 'bends': 3, 'near_miss_count': 1, 'decoy_ratio': 0.14285714285714285, 'difficulty_score': 13.89, 'difficulty_band': 'easy'}
```

The first dictionary is the Python equivalent of the CLI result from `python3 -m puzzle_verifier analyze examples/level-003.json`. The second demonstrates a nonzero near-miss count and the seven-assignment denominator of its decoy ratio.

### Example: unsolvable and multi-solution layouts

```python
from puzzle_verifier import Level, analyze_level

unsolvable = Level(
    width=4,
    height=2,
    emitter=(0, 0),
    direction="E",
    target=(3, 1),
    walls=frozenset(),
    mirrors=(),
)

multi = Level(
    width=4,
    height=2,
    emitter=(0, 0),
    direction="E",
    target=(3, 0),
    walls=frozenset(),
    mirrors=((1, 1),),
)

print(analyze_level(unsolvable))
print(analyze_level(multi))
```

Output:

```text
{'solution_count': 0, 'unique': False, 'mirrors': 0, 'states_checked': 1, 'solution_path_length': None, 'bends': None, 'near_miss_count': 0, 'decoy_ratio': 0.0, 'difficulty_score': None, 'difficulty_band': None}
{'solution_count': 2, 'unique': False, 'mirrors': 1, 'states_checked': 2, 'solution_path_length': 3, 'bends': 0, 'near_miss_count': 0, 'decoy_ratio': 0.0, 'difficulty_score': None, 'difficulty_band': None}
```

In `multi`, the mirror lies outside the beam's route. Either orientation produces the same successful three-cell path, so both assignments count as solutions. Neither layout receives a difficulty rating.

## `hint`

```python
def hint(level: Level, current: Sequence[str] | None = None) -> dict:
```

Reveal at most one correct mirror orientation for a uniquely solvable level. When a current assignment is supplied, identify the first incorrect mirror encountered along the correct solution path and report the total number of incorrect orientations.

The function does not modify the level or the supplied assignment.

### Parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `level` | `Level` | Required | Puzzle layout. Must have exactly one solving assignment. |
| `current` | `Sequence[str]` or `None` | `None` | Complete current assignment in stored mirror order, or `None` to request the first orientation on the solution path. |

When supplied, `current` must be an instance of `collections.abc.Sequence`. The function converts it to a tuple and validates its length and contents before solving.

Each element must be exactly one of the two orientation characters: `"/"` or `"\\"` in Python source. There must be one element per mirror, including mirrors the current beam does not reach.

Tuples, lists, and strings are accepted. In particular, a Python string is a sequence of characters, so these calls are equivalent for a four-mirror level:

```python
hint(level, current="////")
hint(level, current=("/", "/", "/", "/"))
hint(level, current=["/", "/", "/", "/"])
```

A generator expression or set is not an ordered `Sequence` for this interface. Partial assignments and placeholder characters such as `"?"` are not supported.

### Return value

Returns a dictionary containing exactly five keys:

| Key | Type | Meaning |
|---|---|---|
| `mirror_index` | `int` or `None` | Zero-based index of the selected mirror in `level.mirrors`, or `None` when no suggestion is needed. |
| `cell` | `tuple[int, int]` or `None` | Coordinates of the selected mirror, or `None`. The CLI represents a coordinate as a JSON array. |
| `orientation` | `str` or `None` | Correct orientation character for the selected mirror, or `None`. |
| `wrong_count` | `int` or `None` | Total number of differences between `current` and the unique solution, or `None` when `current` was omitted. |
| `all_correct` | `bool` | `True` when the supplied assignment is correct or the unique level has no mirrors. |

When a suggestion is returned, `cell` equals `level.mirrors[mirror_index]`. The index is suitable for updating an assignment in stored mirror order.

### Selection rule

The function first establishes that the level has exactly one solution. If `current` was supplied, it compares every supplied orientation against that solution to calculate `wrong_count`.

It then traces the **correct solution**, not the potentially incorrect beam produced by `current`.

- Without `current`, it selects the first mirror visited by the solution beam.
- With `current`, it skips correctly oriented mirrors and selects the first incorrectly oriented mirror visited by the solution beam.
- If all supplied orientations are correct, no mirror is selected.

Selection follows path order rather than ascending mirror index. A hint can therefore identify mirror `3` before mirror `0`, even if both are incorrectly oriented.

A unique solution must visit every mirror. Otherwise, flipping an unvisited mirror would produce a second successful assignment without changing the beam path. This guarantees that an incorrect orientation can be found along the solution path.

### Omitted, correct, and empty assignments

The distinction between `None` and `0` in `wrong_count` indicates whether a comparison was performed.

| Situation | Suggestion fields | `wrong_count` | `all_correct` |
|---|---|---|---|
| At least one mirror; `current` omitted | First solution-path mirror | `None` | `False` |
| Supplied assignment contains errors | First incorrect solution-path mirror | Number of incorrect mirrors | `False` |
| Supplied assignment is correct | All `None` | `0` | `True` |
| Unique zero-mirror level; `current` omitted | All `None` | `None` | `True` |
| Unique zero-mirror level; `current=()` | All `None` | `0` | `True` |

The suggestion fields are `mirror_index`, `cell`, and `orientation`.

Omitting `current` does not mean that every mirror is wrong. It means that no comparison with a player's assignment was requested.

### Exceptions

Input validation occurs before the exhaustive uniqueness check.

| Exception | Condition | Message |
|---|---|---|
| `TypeError` | `level` is not a `Level` instance. | `level must be a Level instance` |
| `ValueError` | A non-`None` `current` is not a `Sequence`. | `current must be an ordered orientation sequence` |
| `ValueError` | The supplied sequence length differs from the mirror count. | `Expected one orientation per mirror` |
| `ValueError` | An element is not a valid orientation character. | `Mirror orientations must be '/' or '\'` |
| `ValueError` | No assignment solves the level. | `Cannot provide a hint: the level is unsolvable` |
| `ValueError` | More than one assignment solves the level. | `Cannot provide a hint: the level has {count} solutions; exactly one is required` |
| `RuntimeError` | An internal consistency check fails because a required mirror was not visited by a supposedly unique solution. | `Unique solution did not visit every required mirror` |

For example, the unsolvable and two-solution layouts in the preceding analysis example produce these respective exceptions:

```text
ValueError: Cannot provide a hint: the level is unsolvable
ValueError: Cannot provide a hint: the level has 2 solutions; exactly one is required
```

The final `RuntimeError` is a defensive consistency check, not an expected outcome for a valid uniquely solvable layout.

### Determinism and complexity

For the same level and current assignment, hint selection is deterministic.

Each call invokes `solve(level, limit=1)` and exhaustively checks all `2**n` assignments, even if the supplied assignment is already correct. When a suggestion is needed, the function additionally traces the unique solution and scans its path.

The exhaustive solve dominates the cost. Assignment comparison takes `O(n)` time, and the additional solution traversal and scan take time proportional to the solution path length.

The function does not cache solutions across calls. In an interactive application, repeated calls on the same layout repeat the exhaustive search. Account for this cost when deciding whether to request hints on demand or during frequent UI updates.

### Example: request, correct, and complete a hint

```python
from puzzle_verifier import Level, hint

tiny = Level(
    width=4,
    height=4,
    emitter=(0, 2),
    direction="E",
    target=(2, 0),
    walls=frozenset({(3, 3)}),
    mirrors=((2, 2),),
)

print(hint(tiny))
print(hint(tiny, current=("\\",)))
print(hint(tiny, current=("/",)))
```

Output:

```text
{'mirror_index': 0, 'cell': (2, 2), 'orientation': '/', 'wrong_count': None, 'all_correct': False}
{'mirror_index': 0, 'cell': (2, 2), 'orientation': '/', 'wrong_count': 1, 'all_correct': False}
{'mirror_index': None, 'cell': None, 'orientation': None, 'wrong_count': 0, 'all_correct': True}
```

The first call requests an orientation without providing a current assignment. The second identifies one incorrect mirror. The third confirms that no correction is needed.

### Example: solution-path order and string input

Run this example from the repository root:

```python
import json
from pathlib import Path

from puzzle_verifier import Level, hint

data = json.loads(
    Path("examples/level-001.json").read_text(encoding="utf-8")
)
level = Level.from_dict(data.get("level", data))

print(hint(level))
print(hint(level, current="////"))
```

Output:

```text
{'mirror_index': 3, 'cell': (0, 2), 'orientation': '/', 'wrong_count': None, 'all_correct': False}
{'mirror_index': 2, 'cell': (2, 0), 'orientation': '\\', 'wrong_count': 1, 'all_correct': False}
```

The first mirror encountered by the correct beam has stored index `3`. With all four mirrors initially set to `/`, that mirror is already correct. The hint instead identifies the incorrect mirror at `(2, 0)`, whose stored index is `2`.

The displayed `'\\'` is Python's representation of a single backslash character. The equivalent CLI result uses JSON escaping and represents the cell as `[2, 0]`.

For command-line usage and a workflow that applies hints progressively, see the [guide](guide.md).
## `generate_pack`

```python
def generate_pack(
    seed: int,
    count: int,
    *,
    created_by: str = "puzzle-verifier/0.3.0",
    **gen_kw,
) -> dict:
```

Generate a deterministic, JSON-compatible collection of uniquely solvable levels, each accompanied by its generation proof and difficulty analysis.

A pack extends the output of `generate_batch()` with a manifest and per-level difficulty metrics. It can be passed directly to `write_pack()` for storage or `verify_pack()` for exhaustive verification.

See [pack-format.md](pack-format.md) for the complete version-1 pack specification.

### Parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `seed` | `int` | Required | Seed used to initialize the pack's pseudorandom stream. |
| `count` | `int` | Required | Number of levels to generate. Must be nonnegative. |
| `created_by` | `str` | `"puzzle-verifier/0.3.0"` | Nonblank creator or generator identification string recorded in the manifest. Keyword-only. |
| `**gen_kw` | Keyword arguments | See below | Overrides for the effective `generate_level()` parameters. |

The supported generation keywords are:

| Keyword | Default | Constraint |
|---|---:|---|
| `width` | `7` | Integer ≥ 1 |
| `height` | `7` | Integer ≥ 1 |
| `mirrors` | `6` | Integer from 0 through 18 |
| `walls` | `4` | Integer ≥ 0 |
| `min_bends` | `2` | Integer ≥ 0 |
| `max_attempts` | `2000` | Integer ≥ 1, per requested level |

All integer parameters require actual Python integers. Booleans are rejected, even though `bool` is a subclass of `int`.

The requested layout must also satisfy:

```text
mirrors + walls + 2 <= width * height
```

The additional two cells accommodate the emitter and target. Satisfying this condition does not guarantee that generation will succeed.

### Returns

A dictionary containing exactly two top-level keys:

| Key | Type | Description |
|---|---|---|
| `manifest` | `dict` | Pack metadata and effective generation settings. |
| `levels` | `list[dict]` | Complete level records in generation order. |

#### Manifest

| Key | Type | Description |
|---|---|---|
| `format_version` | `int` | Pack format version, currently `1`. |
| `seed` | `int` | The supplied seed. |
| `count` | `int` | Requested number of levels. Equals `len(pack["levels"])` on success. |
| `generator_params` | `dict` | All six effective generation parameters, including defaults that were not explicitly supplied. |
| `created_by` | `str` | The supplied creator string or its default. |

The pack format version is independent of the package version. For example, puzzle-verifier `0.3.0` produces format-version `1` packs.

#### Level records

Each entry in `levels` contains exactly three dictionaries:

| Key | Contents |
|---|---|
| `level` | The result of `Level.to_dict()`, containing `width`, `height`, `emitter`, `direction`, `target`, `walls`, and `mirrors`. |
| `proof` | The generation proof containing `solution_count`, `bends`, `attempts`, and `states_checked`. |
| `difficulty` | The complete result of `analyze_level(level)`. |

The `difficulty` dictionary contains all ten analysis fields:

```text
solution_count
unique
mirrors
states_checked
solution_path_length
bends
near_miss_count
decoy_ratio
difficulty_score
difficulty_band
```

The proof's `attempts` field records the one-based successful generation attempt, including preceding unsuccessful attempts. Its `states_checked` field describes the exhaustive check of the accepted layout, not the total work spent generating it.

The difficulty analysis performs a separate exhaustive pass over the accepted layout. Before adding a record, `generate_pack()` checks that the proof and analysis agree on `solution_count`, `bends`, and `states_checked`.

### Determinism and side effects

Generation uses one `random.Random(seed)` instance for the entire pack. The generator advances that instance across successive levels rather than restarting it for each record.

With the same implementation, random-number behavior, seed, count, and generation parameters, the `level` and `proof` portions match the corresponding entries returned by `generate_batch()`. Difficulty analysis does not consume randomness.

No timestamps, elapsed times, or environment-dependent metadata are added. Changing `created_by` changes the manifest but does not change the generated layouts.

The function does not write files or modify the module-level random generator. It constructs and returns the complete pack in memory.

**An empty pack is valid.** When `count=0`, the function still validates the seed, creator, and effective generation parameters before returning a manifest and an empty `levels` list.

### Exceptions

Manifest validation takes place before any levels are generated, including when `count=0`.

| Exception | Condition | Message or message pattern |
|---|---|---|
| `ValueError` | Seed is not an integer | `manifest.seed must be an integer` |
| `ValueError` | Count is not an integer | `manifest.count must be an integer` |
| `ValueError` | Negative count | `manifest.count must be at least 0` |
| `ValueError` | Creator is not a string, is empty, or contains only whitespace | `manifest.created_by must be a nonempty string` |
| `ValueError` | Unknown generation keyword | `manifest.generator_params has unexpected field(s): 'name'` |
| `ValueError` | Generation parameter is not an integer | `generator_params.<name> must be an integer` |
| `ValueError` | Generation parameter is below its minimum | `generator_params.<name> must be at least <minimum>` |
| `ValueError` | More than 18 mirrors | `At most 18 mirrors are allowed` |
| `ValueError` | Insufficient board cells | `Not enough cells for the requested layout` |
| `RuntimeError` | A level exhausts its generation budget | `No qualifying level found in <max_attempts> attempts` |
| `RuntimeError` | Generation proof and analysis disagree | `Generation proof disagrees with level analysis` |

An unknown keyword is merged into the effective parameter dictionary and rejected by the manifest's exact-field validation. It is not silently ignored or forwarded to `generate_level()`.

The insufficient-cell exception differs from direct `generate_level()` calls: pack manifest validation raises `ValueError`, whereas direct generation raises `RuntimeError`.

A generation failure propagates to the caller. **No partial pack is returned.**

### Example

Generate three 6×6 levels with four mirrors and three walls:

```python
import json

from puzzle_verifier import generate_pack

pack = generate_pack(
    seed=42,
    count=3,
    width=6,
    height=6,
    mirrors=4,
    walls=3,
)

print(json.dumps(pack["manifest"], sort_keys=True))
```

Output:

```json
{"count": 3, "created_by": "puzzle-verifier/0.3.0", "format_version": 1, "generator_params": {"height": 6, "max_attempts": 2000, "min_bends": 2, "mirrors": 4, "walls": 3, "width": 6}, "seed": 42}
```

Notice that `min_bends` and `max_attempts` appear in the manifest even though neither was explicitly supplied.

Inspect the first record's structure:

```python
record = pack["levels"][0]

print({key: sorted(value) for key, value in record.items()})
```

Output:

```text
{'level': ['direction', 'emitter', 'height', 'mirrors', 'target', 'walls', 'width'], 'proof': ['attempts', 'bends', 'solution_count', 'states_checked'], 'difficulty': ['bends', 'decoy_ratio', 'difficulty_band', 'difficulty_score', 'mirrors', 'near_miss_count', 'solution_count', 'solution_path_length', 'states_checked', 'unique']}
```

The complete first record, formatted for readability:

```json
{
  "difficulty": {
    "bends": 4,
    "decoy_ratio": 0.0,
    "difficulty_band": "easy",
    "difficulty_score": 16.67,
    "mirrors": 4,
    "near_miss_count": 0,
    "solution_count": 1,
    "solution_path_length": 10,
    "states_checked": 16,
    "unique": true
  },
  "level": {
    "direction": "N",
    "emitter": [0, 5],
    "height": 6,
    "mirrors": [[0, 0], [2, 2], [2, 0], [0, 2]],
    "target": [0, 1],
    "walls": [[3, 0], [4, 0], [5, 0]],
    "width": 6
  },
  "proof": {
    "attempts": 1,
    "bends": 4,
    "solution_count": 1,
    "states_checked": 16
  }
}
```

An empty pack retains all effective defaults:

```python
print(generate_pack(seed=1, count=0))
```

```text
{'manifest': {'format_version': 1, 'seed': 1, 'count': 0, 'generator_params': {'width': 7, 'height': 7, 'mirrors': 6, 'walls': 4, 'min_bends': 2, 'max_attempts': 2000}, 'created_by': 'puzzle-verifier/0.3.0'}, 'levels': []}
```

## `write_pack`

```python
def write_pack(pack: dict, path: str | PathLike[str]) -> None:
```

Structurally validate a pack and write it as either a JSON Lines file or a directory of JSON files.

The destination's filename suffix determines the storage format. No separate format argument is required.

### Parameters

| Parameter | Type | Description |
|---|---|---|
| `pack` | `dict` | A complete version-1 pack, normally returned by `generate_pack()` or `read_pack()`. |
| `path` | `str` or `os.PathLike[str]` | Destination filename or directory, including `pathlib.Path` objects. |

### Storage format

| Destination | Format |
|---|---|
| Filename with a `.jsonl` suffix, case-insensitive | One JSONL file |
| Any other destination | Pack directory |

For example, `puzzles.jsonl` and `puzzles.JSONL` select JSONL output. Both `puzzles` and `puzzles.json` select directory output.

#### JSONL

The output contains:

1. The bare manifest object on line 1.
2. One complete level record per subsequent line, in generation order.

The file is not a single JSON serialization of the top-level pack dictionary. A pack containing three levels produces four lines; an empty pack produces one manifest line.

#### Directory

The destination contains a manifest and one file per record:

```text
pack/
├── manifest.json
├── level-001.json
├── level-002.json
└── level-003.json
```

Record filenames use one-based numbering with a minimum of three digits, from `level-001.json` to `level-1000.json`; a pack holds at most 1,000 levels, so `level-1000.json` is the last permitted record filename.

Each level file contains the complete record, including its proof and difficulty analysis, rather than just the layout.

Both formats use the same deterministic JSON encoding:

- UTF-8 text with non-ASCII characters escaped.
- Object keys sorted recursively.
- Compact separators without extra spaces.
- Non-finite JSON numeric values disallowed by the encoder.
- An LF (`\n`) terminator after every serialized object.

See [pack-format.md](pack-format.md) for the full encoding and layout rules.

### Validation and overwrite behavior

The entire pack undergoes structural validation before destination checks or filesystem writes. This includes manifest validation, record field checks, layout reconstruction, and validation of claim types and ranges.

**Writing does not establish uniqueness or verify the truth of stored claims.** A structurally valid but incorrect proof can be written successfully. Call `verify_pack()` before publication if those claims must be checked.

The overwrite policy depends on the destination:

| Destination state | Behavior |
|---|---|
| New JSONL filename | Create the file. |
| Existing regular JSONL file | Replace it, preserving its existing permission bits (`0o777` mask). |
| New directory destination | Create the pack directory. |
| Existing empty directory | Populate it with the staged files. |
| Existing nonempty directory | Reject the write. |
| Destination symlink | Reject the write. |
| Other incompatible destination | Reject the write. |

Missing parent directories are created as needed.

### Returns

`None` on success.

### Side effects and determinism

`write_pack()` creates a temporary staging directory in the destination's parent directory. It finishes serializing the pack there before publishing the staged content.

Publication uses `Path.replace()`:

- A JSONL file is published by replacing the destination with the completed staged file.
- A new pack directory is published by replacing the destination with the completed staged directory.
- An existing empty directory receives the staged files individually, without removing the destination directory itself.

The last case is not a single replacement operation. An interruption during publication into an existing empty directory can leave only some files present. Staging should not be interpreted as a general transaction or crash-durability guarantee.

For the same pack contents, serialization is deterministic. Temporary directory names do not appear in the stored data. The input dictionary is not modified.

### Exceptions

| Exception | Condition | Message or message pattern |
|---|---|---|
| `ValueError` | Structurally invalid pack | Corresponding manifest, record, layout, or claim validation message |
| `IsADirectoryError` | JSONL destination resolves to a directory | `JSONL destination is a directory: <path>` |
| `FileExistsError` | JSONL destination is a symlink or an existing non-regular file, unless the directory check applies first | `JSONL destination must be a regular file: <path>` |
| `FileExistsError` | Directory destination is a symlink, a non-directory, or a nonempty directory | `Pack directory must be new or empty: <path>` |
| `OSError` or subclass | Parent creation, staging, writing, permission changes, or replacement fails | Filesystem-dependent |

For JSONL destinations, the directory check runs before the symlink check. A symlink resolving to a directory therefore produces `IsADirectoryError`.

### Example

Using the seed-42 pack from the `generate_pack()` example:

```python
from pathlib import Path

from puzzle_verifier import write_pack

jsonl = Path("/tmp/docs-demo-pack.jsonl")
directory = Path("/tmp/docs-demo-packdir")

write_pack(pack, jsonl)
write_pack(pack, directory)

print(sorted(entry.name for entry in directory.iterdir()))
```

Output, assuming the directory was new or empty:

```text
['level-001.json', 'level-002.json', 'level-003.json', 'manifest.json']
```

Inspect the JSONL manifest line:

```python
with jsonl.open(encoding="utf-8") as stream:
    print(stream.readline().rstrip("\n"))
```

```json
{"count":3,"created_by":"puzzle-verifier/0.3.0","format_version":1,"generator_params":{"height":6,"max_attempts":2000,"min_bends":2,"mirrors":4,"walls":3,"width":6},"seed":42}
```

Writing to the same JSONL filename again is permitted. Writing to the now-populated directory is not:

```python
write_pack(pack, directory)
```

```text
FileExistsError: Pack directory must be new or empty: /tmp/docs-demo-packdir
```

## `read_pack`

```python
def read_pack(path: str | PathLike[str]) -> dict:
```

Read a JSONL or directory pack, validate its structure, and return its JSON-compatible dictionary representation.

Use this function when loading stored packs for inspection, editing, or subsequent verification.

### Parameters

| Parameter | Type | Description |
|---|---|---|
| `path` | `str` or `os.PathLike[str]` | Path to an existing pack directory or a regular file with a case-insensitive `.jsonl` suffix. |

An existing directory is recognized before the filename suffix is examined. Consequently, an existing directory named `collection.jsonl` is read in directory mode, even though `write_pack()` would treat that name as a JSONL destination.

### Returns

A dictionary with the same structure as `generate_pack()`:

```python
{
    "manifest": {
        "format_version": ...,
        "seed": ...,
        "count": ...,
        "generator_params": {
            "width": ...,
            "height": ...,
            "mirrors": ...,
            "walls": ...,
            "min_bends": ...,
            "max_attempts": ...,
        },
        "created_by": ...,
    },
    "levels": [
        {
            "level": ...,
            "proof": ...,
            "difficulty": ...,
        },
        # Additional records in pack order.
    ],
}
```

The nested dictionaries retain all the fields documented under `generate_pack()`. Layouts are reconstructed as `Level` instances internally for validation, but the returned `level` values remain dictionaries.

### Structural validation

`read_pack()` checks the following before returning:

- **Encoding and JSON:** input must be UTF-8, each required JSON value must be an object, duplicate object keys are rejected, and nonstandard numeric constants such as `NaN`, `Infinity`, and `-Infinity` are rejected.
- **Manifest:** `format_version` must be integer `1`; the seed, count, creator, and all six generator parameters must satisfy their validation rules.
- **Field sets:** the manifest, generator parameters, records, layouts, proofs, and difficulty objects must each contain exactly their defined fields. Unknown fields are not accepted.
- **Layouts:** coordinates and collections must have the required JSON array structure. `Level.from_dict()` then checks dimensions, direction, coordinate types, bounds, overlaps, duplicate walls, and the mirror limit.
- **Claims:** proof and difficulty values must have valid types and ranges. For example, `proof.attempts` must be at least `1`, `difficulty.unique` must be a boolean, and `difficulty.decoy_ratio` must be a finite number in `[0, 1]`.
- **Record count:** the number of records must equal `manifest.count`.

Additional checks depend on the storage format.

#### JSONL checks

The first line must contain a manifest object. Subsequent lines must each contain one record. Blank record lines and records beyond the declared count are rejected.

A file that ends before the declared number of records has been read fails the final count check.

#### Directory checks

The directory must contain a valid `manifest.json` and the expected one-based level filenames.

The reader counts entries whose names start with `level-` and end with `.json`, then checks for each required filename. It reads records in numeric order rather than lexicographic order, including in packs larger than 999 levels.

Required pack files must be regular files and must not themselves be symlinks. Unrelated directory entries outside the matching level filename pattern are generally ignored.

### What reading does not verify

Structural validity is distinct from correctness.

`read_pack()` does not solve the stored layouts, recalculate difficulty scores, or establish that the recorded generator settings describe the layouts. It accepts structurally valid claims without certifying them.

For example, changing a proof's `bends` value from `4` to `5` leaves a plausible nonnegative integer. That value passes structural validation but fails exhaustive verification.

Use `verify_pack()` to check reproducible claims.

### Side effects and determinism

The function reads files without modifying them, consuming randomness, or generating replacement levels.

For unchanged input files, the returned pack is deterministic. Both supported formats preserve record order, mirror order, and the values produced by `generate_pack()`.

### Exceptions

Malformed content generally raises `ValueError`. Error messages identify the relevant source, field, or record where available.

| Condition | Message or message pattern |
|---|---|
| Unsupported format version | `Unsupported pack format version <version>; expected 1` |
| Missing required field | `<label> is missing field(s): <names>` |
| Unexpected field | `<label> has unexpected field(s): <names>` |
| Malformed JSON | `<source>: invalid JSON: <details>` |
| Duplicate JSON key | `<source>: invalid JSON: Duplicate JSON key: '<key>'` |
| Nonstandard numeric constant | `<source>: invalid JSON: Invalid JSON numeric constant: <value>` |
| JSON value is not an object | `<source>: expected a JSON object` |
| Invalid text encoding | `<path>: expected UTF-8 text` |
| Missing JSONL manifest | `<path>: missing manifest on line 1` |
| Blank JSONL record | `<path>:<line>: blank JSONL record` |
| Excess JSONL records | `<path>:<line>: more records than declared in the manifest` |
| Final record-count mismatch | `Manifest declares <expected> levels, found <actual>` |
| Missing or invalid required directory file | `Missing or invalid pack file: <path>` |
| Directory level-file count mismatch | `<path>: manifest declares <expected> levels, found <actual> level files` |
| Incorrect numbered filename | `<path>: missing <filename>` |
| Non-directory source with an unsupported suffix | `Expected a pack directory or .jsonl file: <path>` |
| Source is a symlink (including to a directory, or dangling) | `Pack source must not be a symlink: <path>` |
| Existing non-directory source is not a regular file | `Pack source must be a regular file: <path>` |

JSONL decoding errors include a one-based line number in `<source>`. Record validation errors instead use the zero-based record index, such as `levels[0]: ...`. Manifest field validation errors may identify the field directly without a filename.

Missing paths have different outcomes depending on how they are classified:

- An existing directory without `manifest.json` raises `ValueError` with `Missing or invalid pack file: ...`.
- A nonexistent path ending in `.jsonl` reaches the file-open operation and raises `FileNotFoundError`.
- A nonexistent path without the `.jsonl` suffix raises `ValueError` because it is neither an existing directory nor a recognized JSONL filename.

Other filesystem errors, including `PermissionError`, may propagate.

### Example

Read both representations written in the preceding example:

```python
from puzzle_verifier import read_pack

from_jsonl = read_pack(jsonl)
from_directory = read_pack(directory)

print(from_jsonl == pack)
print(from_directory == pack)
```

Output:

```text
True
True
```

Both round trips preserve the complete pack, including the manifest, generation proofs, and difficulty metrics.

## `verify_pack`

```python
def verify_pack(path_or_pack: str | PathLike[str] | dict) -> dict:
```

Exhaustively verify every level in a pack and compare its stored claims against recomputed results.

Unlike `read_pack()`, this function performs exhaustive analysis of the layouts. It does not rely on the recorded solution counts or difficulty metrics to establish correctness.

### Parameters

| Parameter | Type | Description |
|---|---|---|
| `path_or_pack` | `dict`, `str`, or `os.PathLike[str]` | An in-memory pack dictionary, a JSONL filename, or a pack directory. |

An in-memory dictionary undergoes the same structural validation as a pack loaded from disk.

### Returns

A dictionary containing six top-level keys:

| Key | Type | Description |
|---|---|---|
| `count` | `int` | Number of levels verified. |
| `states_checked` | `int` | Total number of orientation assignments actually examined across all levels. |
| `all_unique` | `bool` | `True` if every layout has exactly one solution. |
| `ok` | `bool` | `True` if every layout is unique and every checked claim and constraint agrees. |
| `failures` | `list[int]` | Zero-based indices of records that failed one or more checks. |
| `results` | `list[dict]` | Per-level verification results in pack order. |

`all_unique` and `ok` answer different questions. A pack can contain only uniquely solvable levels while still failing verification because a stored proof, difficulty value, or generator constraint is incorrect.

#### Per-level results

Each entry in `results` includes all ten **recomputed** `analyze_level()` fields, plus `index`, `ok`, and `errors`.

| Key | Type | Description |
|---|---|---|
| `index` | `int` | Zero-based position in the pack. |
| `solution_count` | `int` | Actual number of solving assignments. |
| `unique` | `bool` | Whether the layout has exactly one solution. |
| `mirrors` | `int` | Actual mirror count. |
| `states_checked` | `int` | Number of assignments examined for this layout. |
| `solution_path_length` | `int` or `None` | Recorded path length of the reference solution, if one exists. |
| `bends` | `int` or `None` | Reference solution's reflection count, if one exists. |
| `near_miss_count` | `int` | Number of non-solving assignments meeting the near-miss criterion. |
| `decoy_ratio` | `float` | Fraction of non-solving assignments classified as near misses, or `0.0` when there are no failures. |
| `difficulty_score` | `float` or `None` | Recomputed structural score, defined only for unique levels. |
| `difficulty_band` | `str` or `None` | Recomputed difficulty classification, defined only for unique levels. |
| `ok` | `bool` | Whether this record passed every check. |
| `errors` | `list[str]` | Individual verification failures; empty on success. |

The returned analysis fields describe the actual layout even when stored values are wrong. The original record is not rewritten.

### Verification checks

After validating the complete pack structure, `verify_pack()` calls `analyze_level()` once for each reconstructed layout.

It then performs the following checks:

| Check | Requirement |
|---|---|
| Uniqueness | The recomputed `solution_count` must equal `1`. |
| Board dimensions | Actual `width` and `height` must equal the manifest's generator parameters. |
| Layout counts | Actual mirror and wall counts must equal `generator_params.mirrors` and `generator_params.walls`. |
| Minimum bends | When a solution exists, its recomputed bends must be at least `generator_params.min_bends`. |
| Attempt budget | `proof.attempts` must not exceed `generator_params.max_attempts`; structural validation already requires at least `1`. |
| Generation proof | Stored `solution_count`, `bends`, and `states_checked` must equal the recomputed values. |
| Difficulty | Every one of the ten stored difficulty fields must equal its recomputed counterpart. |

Difficulty comparisons use direct equality, including for `decoy_ratio` and `difficulty_score`. There is no floating-point tolerance. The writer's canonical JSON representation round-trips the calculated floating-point values without requiring an approximate comparison.

This is numeric equality, not a requirement that the original JSON token have a particular textual spelling.

### Verification scope

Verification establishes properties of the **stored layouts** under the implemented puzzle rules. It does not regenerate the pack from the manifest.

In particular, it does not certify:

- That the recorded seed produced the stored levels.
- That a level was accepted on exactly the recorded generation attempt.
- That `created_by` truthfully identifies the software or person that generated the pack.

Generation attempts are historical metadata. Their permitted range is checked, but solving a finished layout cannot reconstruct the history of rejected candidates.

### Failure reporting

Malformed packs and incorrect claims are handled differently:

- **Malformed structure:** raise an exception before the exhaustive verification loop.
- **Well-formed but incorrect claims:** append diagnostic messages to the affected record's `errors`, mark it as failed, and continue checking subsequent levels.

A record can accumulate multiple errors. Typical messages include:

```text
Expected exactly one solution, found <count>
generator_params.<name>: expected <expected>, found <observed>
Minimum bends not met: expected at least <minimum>, found <actual>
proof.attempts exceeds max_attempts: <attempts> > <maximum>
proof.<name>: stored <value>, recomputed <value>
difficulty.<name>: stored <value>, recomputed <value>
```

Each failing record appears only once in `failures`, regardless of the number of individual errors.

### Cost, determinism, and side effects

For a pack of `k` levels with actual mirror counts `n₀` through `nₖ₋₁`, the total number of assignments examined is:

```text
states_checked = sum(2**n_i for each level i)
```

For example, three four-mirror levels require `3 × 16 = 48` assignments. A level at the 18-mirror limit requires 262,144 assignments.

The search does not stop after finding a solution, discovering non-uniqueness, or encountering an incorrect stored claim. Each structurally valid layout receives a complete analysis.

Verification is deterministic for unchanged input. It neither consumes randomness nor modifies the pack dictionary or its files.

### Exceptions

| Exception | Condition | Message |
|---|---|---|
| `TypeError` | Argument is neither a dictionary nor a supported filesystem path | `Expected a pack dictionary or filesystem path` |
| `ValueError` | Invalid pack structure, unsupported version, malformed record, invalid layout, or invalid claim type/range | Same structural validation diagnostics as `read_pack()` |
| `OSError` or subclass | A path-based verification encounters a filesystem error | Filesystem-dependent |

A false but structurally valid claim does not itself raise an exception; it produces a failed verification report.

### Example: successful verification

Verify the seed-42 pack in memory:

```python
from puzzle_verifier import verify_pack

report = verify_pack(pack)

summary = {
    key: value
    for key, value in report.items()
    if key != "results"
}

print(summary)
print(report["results"][0])
```

Output:

```text
{'count': 3, 'states_checked': 48, 'all_unique': True, 'ok': True, 'failures': []}
{'index': 0, 'solution_count': 1, 'unique': True, 'mirrors': 4, 'states_checked': 16, 'solution_path_length': 10, 'bends': 4, 'near_miss_count': 0, 'decoy_ratio': 0.0, 'difficulty_score': 16.67, 'difficulty_band': 'easy', 'ok': True, 'errors': []}
```

The equivalent path-based calls are:

```python
jsonl_report = verify_pack(jsonl)
directory_report = verify_pack(directory)
```

Calling `read_pack()` first is unnecessary when only the verification report is needed.

### Example: incorrect proof

Change the first record's stored bend count without changing its layout:

```python
from copy import deepcopy

tampered = deepcopy(pack)
tampered["levels"][0]["proof"]["bends"] = 5

report = verify_pack(tampered)

print({k: v for k, v in report.items() if k != "results"})
print(report["results"][0]["errors"])
```

Output:

```text
{'count': 3, 'states_checked': 48, 'all_unique': True, 'ok': False, 'failures': [0]}
['proof.bends: stored 5, recomputed 4']
```

All three layouts remain uniquely solvable, so `all_unique` is still `True`. The incorrect proof makes `ok` false. The total of 48 checked assignments confirms that verification continued through all three records.

### Example: malformed packs

An unsupported format version raises immediately:

```python
bad_version = deepcopy(pack)
bad_version["manifest"]["format_version"] = 2

verify_pack(bad_version)
```

```text
ValueError: Unsupported pack format version 2; expected 1
```

An unexpected record field also fails structural validation:

```python
extra_field = deepcopy(pack)
extra_field["levels"][0]["extra"] = True

verify_pack(extra_field)
```

```text
ValueError: levels[0]: record has unexpected field(s): 'extra'
```

### Example: empty pack

```python
empty = generate_pack(seed=1, count=0)
print(verify_pack(empty))
```

Output:

```text
{'count': 0, 'states_checked': 0, 'all_unique': True, 'ok': True, 'failures': [], 'results': []}
```

Empty packs pass verification because there are no failing records. Applications requiring a nonempty collection should additionally check `report["count"] > 0`.

## Errors at a glance

The library raises Python exceptions for invalid arguments, malformed data, generation failures, and filesystem problems. Incorrect but structurally valid pack claims are reported through `verify_pack()` results instead.

| Exception | Raised by | Typical causes |
|---|---|---|
| `ValueError` | `Level`, `Level.from_dict()` | Invalid dimensions, directions, coordinates, overlapping cells, missing fields, duplicate wall cells in serialized input, or more than 18 mirrors. |
| `ValueError` | `trace_beam()`, `render_level()` | Incorrect orientation count or an orientation other than `/` or `\`. |
| `ValueError` | `solve()` | Negative or non-integer solution-retention limit. |
| `ValueError` | `generate_level()`, `generate_batch()`, `benchmark()` | Invalid generation parameters or batch count, including errors propagated from generation. |
| `ValueError` | `hint()` | Invalid current assignment, an unsolvable level, or a level with multiple solutions. |
| `ValueError` | `generate_pack()` | Invalid seed, count, creator, effective parameters, unknown generator keyword, or insufficient board cells. |
| `ValueError` | `write_pack()`, `read_pack()`, `verify_pack()` | Invalid pack structure, unsupported format version, invalid claims or layouts; malformed stored input when reading. |
| `TypeError` | `analyze_level()`, `hint()` | The supplied level is not a `Level` instance. |
| `TypeError` | `verify_pack()` | The argument is neither a pack dictionary nor a filesystem path. |
| `RuntimeError` | `generate_level()`, and callers that propagate its failures | Insufficient cells during direct generation or exhaustion of the generation attempt budget. |
| `RuntimeError` | `generate_pack()`, `hint()` | Internal consistency failure, such as disagreement between generation proof and analysis. |
| `FileExistsError` | `write_pack()` | Nonempty or incompatible directory destination, destination symlink, or incompatible JSONL destination. |
| `IsADirectoryError` | `write_pack()` | JSONL destination resolves to a directory. |
| `OSError` subclasses | `write_pack()`, `read_pack()`, path-based `verify_pack()` | Missing JSONL files, denied permissions, inaccessible paths, or filesystem operation failures. |

Some exceptions propagate through higher-level functions. For example, `benchmark()` calls `generate_batch()`, which calls `generate_level()` for each requested level.

The CLI catches operational exceptions, prints `error: <message>` to standard error, and exits with status `2`. Argument parsing errors also return `2`, using `argparse` diagnostics. A completed `verify-pack` operation that finds incorrect claims or non-unique layouts returns status `1` instead.

## Resource limits

The library bounds work on untrusted input (level dicts and shared packs) with generous caps; violations raise `ValueError` naming the limit, before the expensive work is done. Legitimate boards and packs are far below these values.

| Limit | Value | Applies to |
|---|---:|---|
| Board dimension | 128 cells per dimension, 16,384 cells total | `Level`, `Level.from_dict`, generation, pack manifests |
| Mirrors per level | 18 | everywhere |
| Bends in a stored claim | 72 (= 4 × 18) | pack proof/difficulty records, `min_bends` |
| Batch count | 10,000 | `generate_batch`, `benchmark` |
| Pack levels | 1,000 | pack manifest `count` |
| Generation attempts | 1,000,000 | `max_attempts` |
| Seed | signed 64-bit integer | `generate_batch`, `benchmark`, pack manifest |
| `created_by` length | 200 characters | pack manifest |
| Serialized pack size | manifest 64 KiB, record 1 MiB, whole pack 32 MiB | `write_pack`, `read_pack` |
| Pack directory entries | 1,064 | `read_pack` directory mode |
| Stored claim counts | solution/state/near-miss counts ≤ 262,144; attempts ≤ 1,000,000; path length ≤ 65,536 | pack records (structural validation) |
| Verification budget | 2^23 assignments and 2^33 estimated beam steps per pack | `verify_pack` |

The verification budget is checked after structural validation and before any level is analyzed: a pack whose levels would require more than 8,388,608 orientation assignments in total (for example 33 levels at the 18-mirror cap), or whose estimated beam work `sum(2**n * (1 + (4*n + 1) * max(width, height)))` exceeds 2^33, raises `ValueError` instead of returning a report. Through the CLI this exits with status `2`, not `1`. Completed verifications still examine exactly `sum(2**n_i)` assignments.

## CLI reference summary

Run the command-line interface from the repository root:

```bash
python3 -m puzzle_verifier <subcommand> [arguments]
```

After installation, the equivalent console command is:

```bash
puzzle-verifier <subcommand> [arguments]
```

Use `--help` globally or with an individual subcommand to display its accepted arguments. See [guide.md](guide.md) for step-by-step workflows.

### Subcommands

| Subcommand | Purpose | Library equivalent | Standard output | Exit codes |
|---|---|---|---|---|
| `generate` | Generate uniquely solvable levels. | `generate_batch()` | JSON array of level/proof records | `0`, `2` |
| `verify FILE` | Count solutions for one layout. | `Level.from_dict()` + `solve()` | JSON object with solution summary | `0`, `2` |
| `benchmark` | Measure batch generation throughput and acceptance statistics. | `benchmark()` | JSON object | `0`, `2` |
| `render FILE` | Draw a level, optionally overlaying its first solution. | `render_level()`; optionally `solve(limit=1)` | ASCII text | `0`, `2` |
| `analyze FILE` | Calculate exhaustive solution and difficulty metrics. | `analyze_level()` | JSON object | `0`, `2` |
| `hint FILE` | Reveal at most one correct orientation for a unique level. | `hint()` | JSON object | `0`, `2` |
| `pack --out PATH` | Generate and store a level pack. | `generate_pack()` + `write_pack()` | JSON summary object | `0`, `2` |
| `verify-pack PATH` | Exhaustively verify a stored pack. | `verify_pack()` | JSON summary or full report | `0`, `1`, `2` |

Exit status meanings:

| Status | Meaning |
|---:|---|
| `0` | Command completed successfully. For `verify-pack`, every verification check passed. |
| `1` | `verify-pack` completed but at least one record failed verification. |
| `2` | Invalid arguments, invalid input, generation failure, filesystem error, or another operational exception. |

Unlike `verify-pack`, the single-level `verify` command does not use status `1`. A successful solution count returns `0` even when the level has zero or multiple solutions. Inspect its `unique` or `solution_count` field when enforcing uniqueness.

### Shared generation flags

The `generate`, `benchmark`, and `pack` subcommands accept the following integer options:

| Flag | Default | Library parameter |
|---|---:|---|
| `--seed` | `1` | `seed` |
| `--count` | `1` for `generate` and `pack`; `50` for `benchmark` | `count` |
| `--width` | `7` | `width` |
| `--height` | `7` | `height` |
| `--mirrors` | `6` | `mirrors` |
| `--walls` | `4` | `walls` |
| `--min-bends` | `2` | `min_bends` |

There is **no `--max-attempts` CLI flag** in v0.3.0. The generator uses its default budget of 2,000 attempts per requested level. Use the Python API to supply a different budget.

The CLI also does not expose `created_by`; `pack` uses the library default.

### Single-level JSON input

The `verify`, `render`, `analyze`, and `hint` commands accept a UTF-8 JSON file containing either:

- A bare level object with the seven layout fields.
- A wrapped object containing a `level` dictionary, such as `{"level": {...}, "proof": {...}}`.

A directory pack's individual `level-001.json` file is therefore usable with these commands. The single-level loader extracts the layout and ignores any accompanying proof or difficulty claims.

`generate` always emits a JSON array, even with `--count 1`. Extract one element before passing generated output to a single-level command.

For example:

```console
$ python3 -m puzzle_verifier verify examples/level-003.json
{"solution_count": 1, "unique": true, "bends": 8, "states_checked": 256, "first_solution": ["\\", "/", "\\", "\\", "/", "/", "/", "/"]}
```

The CLI's `verify` output contains `solution_count`, `unique`, `bends`, `states_checked`, and `first_solution`. It does not include the library solver's retained `solutions` list.

### Rendering and hints

`render --solution FILE` overlays the orientations and beam path of the first solution:

```console
$ python3 -m puzzle_verifier render --solution examples/level-001.json
/ * \ # # #
T . * . . .
/ * / . . .
* . . . . .
* . . . . .
^ . . . . .
```

The overlay does not require uniqueness. An unsolvable level produces `error: Level has no solution to overlay.` and exit status `2`.

`hint --current STR FILE` accepts one `/` or `\` character per mirror, in stored mirror order. Quote the string appropriately to preserve backslashes in your shell.

```console
$ python3 -m puzzle_verifier hint --current '////' examples/level-001.json
{"mirror_index": 2, "cell": [2, 0], "orientation": "\\", "wrong_count": 1, "all_correct": false}
```

The CLI checks the string length and permitted characters before calling `hint()`. An incorrect length produces a diagnostic on standard error:

```console
$ python3 -m puzzle_verifier hint --current '///' examples/level-001.json
error: --current must contain exactly 4 characters (one per mirror), got 3.
```

This command exits with status `2`. Omitting `--current` requests a hint without supplying an existing assignment.

### Pack generation and verification

`pack` requires `--out PATH`. It uses the same suffix selection and overwrite rules as `write_pack()`.

```console
$ python3 -m puzzle_verifier pack --out /tmp/docs-cli-pack.jsonl --seed 42 --count 3 --width 6 --height 6 --mirrors 4 --walls 3
{"out": "/tmp/docs-cli-pack.jsonl", "count": 3, "seed": 42, "difficulty_bands": {"easy": 3}}
```

The command writes the complete pack to the destination. Its standard output is a summary containing:

| Key | Description |
|---|---|
| `out` | Supplied destination path. |
| `count` | Number of written levels. |
| `seed` | Generation seed. |
| `difficulty_bands` | Counts grouped by the difficulty bands present in the generated pack. |

`verify-pack PATH` accepts either storage format and prints the verification summary:

```console
$ python3 -m puzzle_verifier verify-pack examples/sample-pack.jsonl
{"count": 5, "states_checked": 320, "all_unique": true, "ok": true, "failures": []}
```

Add `--full` to include the complete per-level `results` array returned by `verify_pack()`:

```bash
python3 -m puzzle_verifier verify-pack --full examples/sample-pack.jsonl
```

The `--full` flag changes only the output detail, not the verification work. Both forms analyze every layout and compare all reproducible claims.

For automated checks, distinguish a completed verification failure (`1`) from a malformed or unreadable pack (`2`). An empty, structurally valid pack returns `0`; check the reported `count` separately if your workflow requires at least one level.


## Fast solver and formats (0.4.0)

`fast_solve(level, limit=1000)` and `fast_analyze_level(level)` return
dictionaries identical to `solve` / `analyze_level`, computed by
beam-guided cube enumeration (see the README "Fast solver" section and
`BENCHMARK.md` for measured speedups and equivalence testing).

The `puzzle_verifier.formats` module (re-exported at package level)
converts levels between JSON and a human-editable ASCII format:
`level_to_ascii`, `parse_ascii`, `level_from_ascii`, `validate_ascii`
(collect-all-errors editor validation), `level_to_json`,
`level_from_json`, `ascii_to_json`, `json_to_ascii`, and ASCII packs
via `levels_to_ascii` / `parse_ascii_pack` / `levels_from_ascii`.
Types: `FormatIssue`, `FormatError`, `ParsedLevel`. The CLI exposes
`convert` and `validate` subcommands over the same functions.
