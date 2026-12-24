# How it works: generation and the uniqueness proof

**puzzle-verifier v0.3.0** · Python 3.10+ · Standard library only

The generator starts with a beam route rather than a random collection of puzzle pieces. It constructs a route through the requested number of mirrors, places walls outside that route, and then exhaustively tests every possible mirror orientation assignment.

These are two distinct operations with different guarantees:

- **Construction establishes solvability.** There is at least one way to orient the mirrors so that the beam reaches the target.
- **Exhaustive enumeration establishes uniqueness.** Exactly one complete orientation assignment must reach the target for the generator to accept the level.

Finding a working assignment is not enough to establish uniqueness. A different assignment might produce another successful route, or it might produce exactly the same route while changing a mirror the beam never encounters.

This document explains how the implementation makes that distinction, starting with the simulation shared by generation, solving, and verification.

For usage examples, see the [guide](guide.md). For function signatures, return values, and exceptions, see the [API reference](api.md).

## 1. The puzzle model

A `Level` describes an immutable layout with seven fields:

| Field | Meaning |
|---|---|
| `width` | Number of columns. |
| `height` | Number of rows. |
| `emitter` | Cell from which the beam starts. |
| `direction` | Initial direction of travel. |
| `target` | Cell the beam must reach. |
| `walls` | Set of blocking cells. |
| `mirrors` | Ordered sequence of rotatable mirror cells. |

Coordinates are zero-based `(x, y)` pairs. The origin is at the top left, `x` increases to the right, and `y` increases downward.

Every occupied cell must lie within the board. The emitter, target, walls, and mirrors must occupy disjoint positions. A level can contain at most 18 mirrors.

A `Level` does not store the mirrors' orientations, the intended route, a solution, or a proof. Those are separate from the layout.

### Assignments and mirror order

Each mirror has exactly two possible orientations: `/` and `\`.

An **assignment** specifies one orientation for every mirror, in the order stored in `level.mirrors`. For example, given:

```python
mirrors = ((2, 1), (2, 2), (3, 1), (1, 2))
orientations = ("/", "/", "\\", "/")
```

the assignment means:

| Mirror index | Cell | Orientation |
|---:|---|:---:|
| 0 | `(2, 1)` | `/` |
| 1 | `(2, 2)` | `/` |
| 2 | `(3, 1)` | `\` |
| 3 | `(1, 2)` | `/` |

The mirror index is independent of the order in which the beam encounters the mirrors. In particular, the beam can encounter mirror 2 before mirror 0.

An assignment is complete even if its beam never visits some of the mirrors. This detail matters when counting solutions.

## 2. Beam simulation

The public entry point for simulating one assignment is:

```python
trace_beam(level, orientations)
```

It validates the assignment, constructs a mapping from mirror cells to their indices, and calls the internal `_walk()` function.

The same `_walk()` implementation is used by the exhaustive solver. Consequently, the solver evaluates assignments using the same movement, reflection, and termination rules exposed through `trace_beam()`.

### 2.1 Position and direction

At any step, the beam has a current position `(x, y)` and a direction of travel.

The four directions correspond to these step vectors:

| Direction | Name | `dx` | `dy` |
|:---:|---|---:|---:|
| `N` | North | 0 | −1 |
| `E` | East | 1 | 0 |
| `S` | South | 0 | 1 |
| `W` | West | −1 | 0 |

One step advances the beam by one cell:

```python
x += dx
y += dy
```

The beam starts at `level.emitter`, traveling in `level.direction`. It takes its first step before inspecting a destination cell.

There is no diagonal movement, beam splitting, variable speed, or interaction between multiple beams.

### 2.2 Reflection rules

A mirror changes the direction of travel by 90 degrees. Its orientation and the incoming direction determine the outgoing direction completely.

The implementation uses the following reflection table:

| Incoming direction | `/` mirror | `\` mirror |
|:---:|:---:|:---:|
| `N` | `E` | `W` |
| `E` | `N` | `S` |
| `S` | `W` | `E` |
| `W` | `S` | `N` |

For example, a beam traveling east turns north at `/` and south at `\`.

When the beam encounters a mirror, `_walk()` looks up the mirror's stored index, reads the corresponding orientation, applies the reflection table, and updates the step vector.

The mirror itself does not change orientation during simulation.

### 2.3 The traversal loop

The order of operations inside `_walk()` determines both the simulation result and what appears in the recorded path.

The following is pseudocode corresponding to the implementation:

```text
position = level.emitter
direction = level.direction
seen = {(position, direction)}
bends = 0

repeat:
    advance position by one step in direction

    if position is outside the board:
        return "edge", bends

    if position is a wall:
        return "wall", bends

    state = (position, direction)

    if state is already in seen:
        return "loop", bends

    add state to seen

    if recording a path:
        append position to path

    if position is the target:
        return "target", bends

    if position contains a mirror:
        direction = reflect(direction, mirror orientation)
        bends += 1
```

In particular, the traversal state is checked **before reflection at the current cell**. The direction in that state is the incoming direction.

There are four possible termination reasons:

| `exit_reason` | Meaning | Successful? |
|---|---|:---:|
| `target` | The beam entered the target cell. | Yes |
| `wall` | The next cell was a wall. | No |
| `edge` | The next step left the board. | No |
| `loop` | The beam repeated a previously seen traversal state. | No |

Only `target` counts as a solution.

### 2.4 Path recording and bend counting

`trace_beam()` supplies `_walk()` with an initially empty path list. The returned dictionary contains five fields:

| Field | Meaning |
|---|---|
| `hit_target` | Whether the exit reason was `target`. |
| `path` | Ordered list of recorded cell visits. |
| `bends` | Number of reflections performed. |
| `loop` | Whether the exit reason was `loop`. |
| `exit_reason` | One of the four termination reasons. |

The path includes:

- Ordinary cells the beam passes through.
- Mirror cells where reflections occur.
- The target cell on a successful trace.
- Repeated visits to a cell with different traversal states.

The path excludes:

- The initial emitter position.
- A blocking wall.
- An out-of-bounds step.
- The repeated traversal state that terminates a loop.

The initial emitter position is excluded because the first operation is a step away from it. A later visit to the emitter from a different direction can be recorded.

Path length is therefore `len(trace["path"])`, not the number of distinct cells visited or the number of `*` characters in a rendering.

A bend is counted whenever the reflection table is applied. It is not a count of distinct mirror cells. If a trace legitimately encounters the same mirror more than once before terminating, each reflection contributes a bend.

### 2.5 Worked example: one mirror, two assignments

Consider this small level:

```python
from puzzle_verifier import Level, render_level, trace_beam

tiny = Level(
    width=4,
    height=4,
    emitter=(0, 2),
    direction="E",
    target=(2, 0),
    walls=frozenset({(3, 3)}),
    mirrors=((2, 2),),
)
```

Without an assignment, `render_level(tiny)` produces:

```text
. . T .
. . . .
> . ? .
. . . #
```

The emitter faces east. The only mirror is two cells to its right, and the target is two cells above the mirror.

#### Assignment 1: `/`

```python
trace_beam(tiny, ("/",))
```

```python
{'hit_target': True, 'path': [(1, 2), (2, 2), (2, 1), (2, 0)], 'bends': 1, 'loop': False, 'exit_reason': 'target'}
```

The beam travels through the following cells:

| Step | Cell | Action |
|---:|---|---|
| 1 | `(1, 2)` | Continue east. |
| 2 | `(2, 2)` | Reflect from east to north. |
| 3 | `(2, 1)` | Continue north. |
| 4 | `(2, 0)` | Reach the target. |

The solved rendering is:

```text
. . T .
. . * .
> * / .
. . . #
```

The path length is four, although only two stars are visible. The mirror and target retain their own symbols.

#### Assignment 2: `\`

```python
trace_beam(tiny, ("\\",))
```

```python
{'hit_target': False, 'path': [(1, 2), (2, 2), (2, 3)], 'bends': 1, 'loop': False, 'exit_reason': 'edge'}
```

This time the mirror turns the beam south. It visits `(2, 3)` and then attempts to enter `(2, 4)`, which is outside the board.

The out-of-bounds position is not appended to the path. The trace still has one bend because the reflection occurred before the beam left the board.

### 2.6 A crossing is not necessarily a loop

Checking whether a cell has been visited before would be insufficient for loop detection.

Consider this level:

```python
crossing = Level(
    6, 6,
    (5, 3), "W",
    (0, 2),
    frozenset({(0, 5), (2, 1), (4, 4)}),
    ((4, 3), (5, 2), (4, 0), (5, 0)),
)
```

Three assignments illustrate different outcomes.

With `("/", "/", "/", "/")`:

```python
{'hit_target': False, 'path': [(4, 3)], 'bends': 1, 'loop': False, 'exit_reason': 'wall'}
```

The first mirror turns the westbound beam south into the wall at `(4, 4)`. The wall is not recorded.

With `("\\", "/", "/", "/")`:

```python
{'hit_target': False, 'path': [(4, 3), (4, 2), (4, 1), (4, 0), (5, 0)], 'bends': 3, 'loop': False, 'exit_reason': 'edge'}
```

With `("\\", "/", "/", "\\")`:

```python
{'hit_target': True, 'path': [(4, 3), (4, 2), (4, 1), (4, 0), (5, 0), (5, 1), (5, 2), (4, 2), (3, 2), (2, 2), (1, 2), (0, 2)], 'bends': 4, 'loop': False, 'exit_reason': 'target'}
```

Notice that `(4, 2)` appears twice in the successful path.

On the first visit, the beam is traveling north. On the second, it is traveling west. Those visits have different traversal states:

```python
((4, 2), "N")
((4, 2), "W")
```

The second visit must be allowed to continue. Rejecting it as a loop would incorrectly classify a successful assignment as unsuccessful.

### 2.7 Worked example: a genuine loop

The following hand-authored level places four mirrors around the emitter:

```python
loop_level = Level(
    6, 6,
    (2, 1), "E",
    (5, 5),
    frozenset(),
    ((4, 1), (4, 4), (1, 4), (1, 1)),
)

orientations = ("\\", "/", "\\", "/")
```

Its rendering with the beam overlaid is:

```text
. . . . . .
. / > * \ .
. * . . * .
. * . . * .
. \ * * / .
. . . . . T
```

The trace is:

```python
{'hit_target': False, 'path': [(3, 1), (4, 1), (4, 2), (4, 3), (4, 4), (3, 4), (2, 4), (1, 4), (1, 3), (1, 2), (1, 1)], 'bends': 4, 'loop': True, 'exit_reason': 'loop'}
```

The beam makes four turns:

| Mirror cell | Orientation | Incoming | Outgoing |
|---|:---:|:---:|:---:|
| `(4, 1)` | `\` | `E` | `S` |
| `(4, 4)` | `/` | `S` | `W` |
| `(1, 4)` | `\` | `W` | `N` |
| `(1, 1)` | `/` | `N` | `E` |

After the fourth reflection, the next step returns to the emitter at `(2, 1)`, traveling east.

That is exactly the initial state:

```python
((2, 1), "E")
```

`_walk()` inserted this state into `seen` before taking the first step. The return to it therefore terminates the simulation immediately as a loop.

The repeated emitter position is not appended to the path. There are eleven recorded visits and four bends.

### 2.8 Why simulation always terminates

For a fixed assignment, the beam's future is determined entirely by its current cell and direction of travel. Nothing in the layout changes during a trace.

A board has at most:

```text
width × height × 4
```

distinct in-bounds traversal states.

Every nonterminating iteration adds a previously unseen state to `seen`. Once a state repeats, the beam would follow the same sequence of transitions again. Continuing the simulation could not discover a new route to the target.

Conversely, a beam that keeps moving without reaching the target, hitting a wall, or leaving the board must eventually repeat a state, because the state space is finite.

This gives `_walk()` a termination guarantee without an arbitrary step limit.

## 3. Constructive generation

Generation is divided between two functions:

- `_candidate()` attempts to construct one feasible layout.
- `generate_level()` repeatedly constructs and exhaustively checks layouts until one satisfies the acceptance conditions.

The distinction is important because an attempt can fail before there is a complete level to solve.

The default generation parameters are:

| Parameter | Default |
|---|---:|
| `width` | 7 |
| `height` | 7 |
| `mirrors` | 6 |
| `walls` | 4 |
| `min_bends` | 2 |
| `max_attempts` | 2,000 |

Before starting, `generate_level()` checks the parameter types and ranges and verifies that the requested pieces can fit:

```text
mirrors + walls + 2 ≤ width × height
```

The extra two cells are the emitter and target.

This is a necessary occupancy check, not a guarantee that a suitable route or unique level exists.

### 3.1 Choose the initial direction and emitter

`_candidate()` first constructs a list of possible directions based on the board dimensions.

Horizontal directions are available only when `width > 1`. Vertical directions are available only when `height > 1`.

| Board shape | Possible initial directions |
|---|---|
| Width and height both greater than one | `N`, `E`, `S`, `W` |
| One column, multiple rows | `N`, `S` |
| One row, multiple columns | `E`, `W` |

A 1×1 board cannot accommodate distinct emitter and target cells and fails the earlier occupancy check.

The generator chooses one available direction with `rng.choice()` and places the emitter on the corresponding border, facing inward.

| Direction | Emitter `x` | Emitter `y` |
|:---:|---|---|
| `E` | `0` | Random row |
| `W` | `width - 1` | Random row |
| `S` | Random column | `0` |
| `N` | Random column | `height - 1` |

Equivalently, a positive horizontal step requires `x = 0`, and a negative horizontal step requires `x = width - 1`. The same rule applies vertically.

This is a generator restriction, not a general puzzle rule. A manually constructed `Level` may place the emitter in the interior, as the loop example demonstrates.

### 3.2 Grow a route one segment at a time

For `n` requested mirrors, `_candidate()` constructs `n + 1` straight segments.

The first `n` segments end at future mirror positions. The final segment ends at the target.

During construction, it maintains two different collections:

- `used`: a set containing every cell occupied by the route so far, initially just the emitter.
- `stops`: an ordered list of segment endpoints, initially empty.

The distinction allows a later segment to cross an earlier segment without placing a new mirror on an already traversed cell.

At each iteration, the generator identifies possible signed distances along the current axis, chooses one, advances through the corresponding cells, and records the new endpoint.

It then swaps the components of the step vector:

```python
dx, dy = dy, dx
```

This changes a horizontal axis into a vertical one, or a vertical axis into a horizontal one.

The swap alone does not select the actual direction of the next segment. That also depends on the sign of the distance chosen in the next iteration.

### 3.3 Signed distances and perpendicular turns

The first segment is constrained to travel forward from the emitter.

For subsequent segments, the generator scans both signs:

```python
(1,) if i == 0 else (1, -1)
```

A candidate distance `d` identifies the cell:

```text
(x + dx × d, y + dy × d)
```

For example, if the current axis vector is `(-1, 0)`:

- A positive distance moves west.
- A negative distance moves east.

After that segment, swapping the vector produces `(0, -1)`, so the next segment can move north or south.

The implementation does not randomly choose a left or right turn and then separately choose a length. Instead, it builds a single list of eligible signed distances and chooses uniformly from that list.

A side with more eligible endpoints therefore contributes more choices.

### 3.4 Reserve space for the remaining pieces

The generator cannot simply extend each segment as far as the board allows. It must preserve enough unused cells for the requested walls and future route stops.

For segment index `i`, starting at zero, the available room is calculated as:

```python
room = width * height - len(used) - walls - (mirrors - i)
```

The terms have specific meanings:

- `width * height` is the total board area.
- `len(used)` is the number of distinct cells already occupied by the route.
- `walls` reserves space for walls that will be placed later.
- `mirrors - i` reserves one fresh cell for each stop still needed after the current segment.

For example, at the beginning of a four-mirror construction on a 6×6 board with three walls, the emitter is the only used cell:

```text
room = 36 - 1 - 3 - 4
     = 28
```

The generator can consume at most 28 additional distinct cells on that segment while preserving the required capacity. The actual board boundary will usually impose a much shorter maximum.

The room calculation is reset for each sign being scanned. Exploring one direction does not consume capacity in the other direction because neither route has been selected yet.

### 3.5 Which distances are eligible?

The following pseudocode shows how the distance list is constructed for one segment:

```text
choices = []

for sign in permitted signs:
    room = width × height - len(used) - walls - (mirrors - i)
    distance = 0

    while room > 0:
        distance += sign
        cell = (x + dx × distance, y + dy × distance)

        if cell is outside the board:
            stop scanning this sign

        if cell is the emitter or a previous stop:
            stop scanning this sign

        if cell is not in used:
            append distance to choices
            room -= 1
```

There are three distinct cases for an in-bounds cell:

| Cell encountered | Can pass through? | Can stop here? | Consumes room? |
|---|:---:|:---:|:---:|
| Emitter or previous stop | No | No | No |
| Previously used intermediate route cell | Yes | No | No |
| Unused cell | Yes | Yes | Yes |

The middle case is what permits a route to cross itself.

A previous intermediate cell is not a valid location for a new mirror or target, but the scan may continue beyond it. Passing through that cell does not consume additional room because the cell was already counted in `used`.

An emitter or earlier stop is different. Encountering either terminates the scan in that direction. Allowing a segment to pass through a previous mirror would interfere with the intended sequence of reflections.

If no eligible distances exist, `_candidate()` returns `None`. It does not backtrack to an earlier segment and try a different choice. The outer generation loop must start another construction attempt.

### 3.6 Commit the segment

Once the list is populated, the generator chooses a distance:

```python
distance = rng.choice(choices)
sign = 1 if distance > 0 else -1
```

It advances one cell at a time, adding every traversed cell to `used`:

```python
for _ in range(abs(distance)):
    x += dx * sign
    y += dy * sign
    used.add((x, y))
```

The endpoint is appended to `stops`, and the axis vector is swapped for the next iteration.

Because each chosen distance is nonzero and each endpoint is fresh, every segment has positive length and every stop occupies a distinct cell.

### 3.7 Assign the target, shuffle the mirrors, and place walls

After all `mirrors + 1` segments have been constructed, the last stop becomes the target:

```python
target = stops.pop()
```

The remaining stops are the mirror positions. At this point, they are still listed in the order in which the constructed route visits them.

The generator shuffles them:

```python
rng.shuffle(stops)
```

This prevents the stored mirror indices from directly revealing the intended visitation order. The shuffle can happen to preserve that order, but the format does not encode it deliberately.

Finally, `_candidate()` constructs a row-major list of cells outside `used` and samples the requested number of wall positions without replacement:

```python
available = [
    (x, y) for y in range(height) for x in range(width)
    if (x, y) not in used
]

wall_cells = frozenset(rng.sample(available, walls))
```

Conditional on the constructed route, the walls form a uniformly sampled subset of the available cells. No wall can obstruct the intended route.

The function returns a `Level` containing the original emitter and direction, the target, the sampled walls, and the shuffled mirror positions.

It does not return the construction history or an assignment describing the intended solution.

### 3.8 Worked example: reconstructing the seed-7 route

The following call generates a four-mirror level:

```python
import random
from puzzle_verifier import generate_level, render_level, solve

level, proof = generate_level(
    random.Random(7),
    width=6,
    height=6,
    mirrors=4,
    walls=3,
)
```

The serialized layout is:

```json
{"width": 6, "height": 6, "emitter": [3, 5], "direction": "N", "target": [1, 5], "walls": [[1, 1], [2, 4], [5, 4]], "mirrors": [[2, 1], [2, 2], [3, 1], [1, 2]]}
```

Solving and rendering it:

```python
solution = solve(level)["first_solution"]
print(render_level(level, solution))
```

```text
. . . . . .
. # / \ . .
. / / * . .
. * . * . .
. * # * . #
. T . ^ . .
```

Reading the successful route from the emitter, the five segments are:

| Segment | From | To | Travel | Length |
|---:|---|---|:---:|---:|
| 1 | `(3, 5)` | `(3, 1)` | `N` | 4 |
| 2 | `(3, 1)` | `(2, 1)` | `W` | 1 |
| 3 | `(2, 1)` | `(2, 2)` | `S` | 1 |
| 4 | `(2, 2)` | `(1, 2)` | `W` | 1 |
| 5 | `(1, 2)` | `(1, 5)` | `S` | 3 |

The route visits mirror indices `2, 0, 1, 3`, not `0, 1, 2, 3`.

This example also illustrates the distance-sign convention. Starting with `(dx, dy) = (0, -1)`, the successive swapped vectors and signed distances corresponding to this route are:

| Segment | Axis vector | Signed distance |
|---:|---|---:|
| 1 | `(0, -1)` | 4 |
| 2 | `(-1, 0)` | 1 |
| 3 | `(0, -1)` | −1 |
| 4 | `(-1, 0)` | 1 |
| 5 | `(0, -1)` | −3 |

The negative distances on segments 3 and 5 produce southward movement despite the axis vector pointing north.

The generation proof is:

```python
{'solution_count': 1, 'bends': 4, 'attempts': 2, 'states_checked': 16}
```

The level was accepted on the second attempt. The summary does not say whether the first attempt failed during construction or produced a complete layout that failed acceptance.

### 3.9 What construction guarantees

Every successfully constructed candidate has an intended emitter-to-target route.

Each intermediate stop joins two perpendicular segments. For any incoming direction and desired perpendicular outgoing direction, exactly one of the two mirror orientations performs the required turn.

Consequently, assigning the appropriate orientation to each mirror reproduces the constructed route:

1. The emitter starts in the direction of the first segment.
2. Each mirror turns the beam onto the next segment.
3. No earlier stop interrupts a later segment.
4. No wall lies on the route.
5. The final segment reaches the target.

This establishes the existence of at least one successful assignment.

The constructed route visits every requested mirror exactly once, so its bend count equals the mirror count. If the candidate is uniquely solvable, that constructed assignment must be the unique solution.

For accepted generated levels, therefore:

```text
bends = mirrors
```

This equality is a property of construction. It is not a general rule imposed by the simulator on arbitrary layouts.

Construction does **not** guarantee that another assignment cannot reach the target. Nor does it guarantee an aesthetically pleasing layout, a particular human solving difficulty, or a uniform distribution over uniquely solvable levels.

Generated emitters are restricted to borders, mirrors and targets are route stops, walls are restricted to off-route cells, and route crossings are permitted. Those choices shape the distribution of generated puzzles before the uniqueness check even begins.

### 3.10 The acceptance loop

`generate_level()` applies the following procedure after validating its inputs.

**Pseudocode:**

```text
for attempt from 1 through max_attempts:
    level = construct_candidate()

    if construction failed:
        continue

    result = solve(level, limit=1)

    if result.solution_count == 1
       and result.bends >= min_bends:
        return level and proof summary

raise RuntimeError
```

An attempt is consumed whether construction fails, a completed candidate is rejected, or the candidate is accepted.

The `attempts` field is the one-based number of the successful attempt. The `states_checked` field, by contrast, describes only the exhaustive solve of the accepted layout. It does not include assignments examined for previously rejected candidates.

Because accepted levels have exactly as many bends as mirrors, `min_bends` does not select among different bend counts for a fixed mirror count. A nonnegative threshold at or below the mirror count is satisfied by the constructed unique solution.

A threshold greater than the mirror count makes acceptance impossible. For `mirrors < min_bends <= 72` the implementation exhausts its attempt budget; `min_bends > 72` (4 × 18 mirrors, the most bends any beam can make) is rejected immediately with `ValueError`.

If no candidate qualifies, the function raises `RuntimeError` with a message of the form:

```text
No qualifying level found in 2000 attempts
```

The number in the message is the configured `max_attempts`, which must lie in `1..1000000`; values outside that range raise `ValueError` before any attempt.

### 3.11 How often does generation need another attempt?

The reference run documented in [BENCHMARK.md](../BENCHMARK.md), measured on 2026-12-22, recorded the following generation characteristics:

| Board | Mirrors | Walls | Accepted levels | Mean attempts | Maximum attempts |
|---|---:|---:|---:|---:|---:|
| 6×6 | 4 | 3 | 200 | 1.06 | 3 |
| 7×7 | 6 | 4 | 200 | 1.255 | 4 |
| 8×8 | 8 | 6 | 200 | 1.38 | 5 |
| 9×9 | 10 | 8 | 200 | 1.54 | 7 |

The acceptance rate is the number of accepted levels divided by the total number of attempts. Failed constructions contribute to the denominator even when no solver call was needed.

In this sample, mean attempts ranged from 1.06 to 1.54. All 800 accepted levels were exhaustively rechecked in a separate pass and found to have exactly one solution.

These are observations from four seeded configurations on one Linux x86_64 machine running Python 3.12.3. Board dimensions, mirror counts, and wall counts changed together. The results do not isolate the effect of any one parameter or guarantee similar acceptance rates for other configurations.

## 4. Exhaustive enumeration and the uniqueness proof

The public solver is:

```python
solve(level, limit=1000)
```

Unlike `_candidate()`, it makes no assumptions about how the level was created. It can evaluate generated layouts, hand-authored layouts, unsolvable puzzles, and puzzles with multiple solutions.

Its task is to count **all successful assignments**.

### 4.1 Enumerating the complete assignment space

For `n` mirrors, each with two possible orientations, the number of complete assignments is:

```text
2ⁿ
```

The implementation uses `itertools.product`:

```python
from itertools import product

for orientations in product(("/", "\\"), repeat=len(level.mirrors)):
    ...
```

The slash orientation comes first, and the rightmost mirror changes fastest.

For two mirrors, the enumeration order is:

```python
("/", "/")
("/", "\\")
("\\", "/")
("\\", "\\")
```

For each assignment, the solver increments `states_checked` and calls `_walk()` with a fresh traversal state and bend counter.

The mirror-cell-to-index mapping is constructed once outside the enumeration loop and reused. The solver does not request a recorded path, because it needs only the exit reason and bend count.

A successful assignment increments `solution_count`. The first successful assignment and its bend count are recorded separately from the retained solution list.

There is no random sampling, pruning, or early exit after finding a solution.

### 4.2 Exactly how many states are checked?

In solver output, a **state** means a complete mirror assignment, not a `(cell, direction)` traversal state.

Every completed call to `solve()` checks exactly `2**n` assignments:

| Mirrors (`n`) | `states_checked` |
|---:|---:|
| 0 | 1 |
| 1 | 2 |
| 2 | 4 |
| 3 | 8 |
| 4 | 16 |
| 5 | 32 |
| 6 | 64 |
| 7 | 128 |
| 8 | 256 |
| 9 | 512 |
| 10 | 1,024 |
| 11 | 2,048 |
| 12 | 4,096 |
| 13 | 8,192 |
| 14 | 16,384 |
| 15 | 32,768 |
| 16 | 65,536 |
| 17 | 131,072 |
| 18 | 262,144 |

The zero-mirror case has one assignment, the empty tuple `()`.

A straight beam that reaches the target without any mirrors is therefore uniquely solvable. A straight beam that misses the target is unsolvable, but the solver still checks one assignment.

For example, the result for an unsolvable zero-mirror layout is:

```python
{'solution_count': 0, 'solutions': [], 'first_solution': None, 'bends': None, 'states_checked': 1}
```

### 4.3 Counting solutions

Returning to the tiny one-mirror example:

```python
solve(tiny)
```

```python
{'solution_count': 1, 'solutions': [('/',)], 'first_solution': ('/',), 'bends': 1, 'states_checked': 2}
```

Both assignments were simulated. The slash assignment reached the target, and the backslash assignment left the board.

The resulting count has a precise interpretation:

| `solution_count` | Conclusion |
|---:|---|
| `0` | The level is unsolvable. |
| `1` | The level is uniquely solvable. |
| Greater than `1` | The level has multiple solutions. |

The returned `bends` value belongs to the first successful assignment in enumeration order. It is not a minimum over successful assignments. When there is no solution, both `first_solution` and `bends` are `None`.

### 4.4 Why solutions are counted by assignment, not path

Suppose the beam travels directly from the emitter to the target without encountering a particular mirror.

Changing that mirror's orientation cannot affect the beam. The modified assignment follows the same path and still succeeds.

The two assignments are nevertheless distinct solutions.

Here is a solver result for a one-mirror layout where the mirror is off the successful path:

```python
{'solution_count': 2, 'solutions': [('/',), ('\\',)], 'first_solution': ('/',), 'bends': 0, 'states_checked': 2}
```

There is one geometric beam trajectory but two successful assignments.

More generally, if a successful assignment leaves `k` mirrors unvisited, their orientations can be changed independently without affecting that trace. This gives at least `2**k` successful assignments.

It follows that **every mirror must be visited by the solution of a uniquely solvable level**.

The converse does not follow. Visiting every mirror on one successful route does not exclude a different successful route. This is why the generator must still enumerate assignments after constructing a route through every mirror.

### 4.5 `limit` controls retention, not counting

The solver's `limit` parameter restricts how many successful assignments are retained in the `solutions` list.

It does not restrict the number of assignments examined or the number of successful assignments counted.

For the off-path mirror example, `limit=1` produces:

```python
{'solution_count': 2, 'solutions': [('/',)], 'first_solution': ('/',), 'bends': 0, 'states_checked': 2}
```

With `limit=0`:

```python
{'solution_count': 2, 'solutions': [], 'first_solution': ('/',), 'bends': 0, 'states_checked': 2}
```

Both calls check both assignments and report two solutions. Even when no assignments are retained in `solutions`, the separate `first_solution` field remains available.

This is why the generator can safely use:

```python
result = solve(level, limit=1)
```

and then test:

```python
result["solution_count"] == 1
```

Testing `len(result["solutions"]) == 1` instead would be incorrect. A retained list containing one assignment might represent a level with many solutions.

### 4.6 Why the enumeration establishes uniqueness

The correctness argument combines three properties.

**1. Each simulation is deterministic and terminates.**

For a fixed layout and assignment, every movement and reflection is determined. The traversal either reaches a terminal condition or repeats a traversal state. Repeated states are detected without confusing ordinary crossings with loops.

**2. Enumeration is complete.**

Each of the `n` mirror positions independently takes one of two orientations. The Cartesian product contains every complete assignment exactly once, including assignments that differ only at unvisited mirrors.

**3. The solver counts exactly the successful assignments.**

An assignment contributes one to `solution_count` if and only if `_walk()` terminates with `target`. The solver processes the entire Cartesian product regardless of how many successes it has already found.

Together, these properties give a complete decision procedure under the implemented puzzle rules.

Finding the first solution establishes that the level is solvable. Finding a second establishes that it is not unique. To return a count of exactly one, this solver examines every remaining assignment and confirms that none succeeds.

### 4.7 What the proof dictionary represents

An accepted generated level is accompanied by a proof summary:

```python
{
    "solution_count": 1,
    "bends": 4,
    "attempts": 2,
    "states_checked": 16,
}
```

Its fields describe the generation result:

| Field | Interpretation |
|---|---|
| `solution_count` | Total successful assignments for the accepted layout. |
| `bends` | Reflections in the unique solution. |
| `attempts` | Construction attempts through and including acceptance. |
| `states_checked` | Complete assignments examined for the accepted layout. |

The word *proof* refers to the exhaustive computation that established the result. The dictionary is summary metadata, **not a formal proof certificate**.

It contains neither a transcript of every failed assignment nor a separate certificate artifact that can establish uniqueness without recomputation. A stored dictionary claiming `solution_count: 1` is not sufficient evidence on its own.

To check a layout again, run `solve()` on the reconstructed `Level`. For a level pack, `verify_pack()` performs a fresh exhaustive analysis of every stored layout and compares the reproducible results with the stored claims.

For example, verifying the bundled five-level sample pack produces:

```console
$ python3 -m puzzle_verifier verify-pack examples/sample-pack.jsonl
{"count": 5, "states_checked": 320, "all_unique": true, "ok": true, "failures": []}
```

Each level contains six mirrors, so the verification pass examines `5 × 64 = 320` complete assignments.

This recomputation uses the same underlying traversal implementation. It is a separate verification pass, not a comparison against an independently implemented solver.

Generation attempt counts and seed provenance are historical information. Verification checks the allowed attempt range but cannot establish exactly how many attempts produced a stored layout or whether it originated from the claimed seed.

See [Verification](verification.md) for the full distinction between structural validation, recomputed claims, and generation history.

## 5. Determinism and reproducibility

Randomness is confined to generation. Given a fixed layout, the solver's enumeration order and simulation results do not depend on a seed.

### 5.1 One seeded random stream

`generate_level()` receives a `random.Random` instance from its caller:

```python
import random
from puzzle_verifier import generate_level

rng = random.Random(7)

level, proof = generate_level(
    rng,
    width=6,
    height=6,
    mirrors=4,
    walls=3,
)
```

That instance supplies the random choices involved in:

- Initial direction and emitter placement.
- Signed segment distances.
- Mirror-order shuffling.
- Wall sampling.
- Subsequent construction attempts when earlier attempts fail.

The function does not reset the random stream after a rejected candidate.

Both `generate_batch()` and `generate_pack()` create one `random.Random(seed)` instance and reuse it across all requested levels. They do not reseed before each level.

For example:

```python
from puzzle_verifier import generate_batch

batch = generate_batch(
    seed=7,
    count=2,
    width=6,
    height=6,
    mirrors=4,
    walls=3,
)
```

The resulting levels have these generation summaries:

| Batch index | Emitter | Direction | Attempts | States checked |
|---:|---|:---:|---:|---:|
| 0 | `(3, 5)` | `N` | 2 | 16 |
| 1 | `(4, 5)` | `N` | 1 | 16 |

The first level matches the earlier seed-7 example. The second begins from the random stream position left by generation of the first level, including the first level's unsuccessful attempt.

Creating a fresh `random.Random(7)` for every call would instead restart the stream and reproduce the first level each time.

### 5.2 What reproduces exactly?

With the same seed, effective parameters, requested count, code version, and compatible Python random behavior, generation reproduces the same ordered levels and proof summaries.

For a directly supplied `Random` instance, the relevant input is its state at the beginning of the call. A previously advanced instance is not equivalent to a freshly seeded one.

Pack generation follows the same random stream as batch generation. Its additional exhaustive analysis does not consume random values.

There is no promise that a seed alone will reproduce the same output across generator versions, Python implementations or versions with different random-operation behavior, or changes to generation parameters. Even a small change to candidate construction can alter the number of random choices consumed and therefore affect later levels.

For reproducible builds, retain the seed, requested count, effective parameters, package version, and Python environment.

### 5.3 Recording generation inputs in a pack

A pack manifest records the seed and all effective generator parameters, including defaults that the caller did not explicitly supply.

For example, the manifest for a three-level pack generated with seed 42, a 6×6 board, four mirrors, and three walls is:

```json
{
  "count": 3,
  "created_by": "puzzle-verifier/0.3.0",
  "format_version": 1,
  "generator_params": {
    "height": 6,
    "max_attempts": 2000,
    "min_bends": 2,
    "mirrors": 4,
    "walls": 3,
    "width": 6
  },
  "seed": 42
}
```

Pack generation adds no timestamps or timing measurements. With matching generation inputs and creator metadata, the resulting pack content is deterministic.

The manifest supports regeneration, while the stored layouts support exhaustive verification without regeneration. These serve different purposes: reproducing a generation run and establishing that the resulting puzzles are uniquely solvable.

See the [pack format specification](pack-format.md) for the complete manifest and record structure.

---

The central guarantee of puzzle-verifier is deliberately narrow: **an accepted level has exactly one complete mirror orientation assignment whose simulated beam reaches the target under the implemented rules.** Construction supplies a feasible route, exhaustive enumeration establishes uniqueness, and deterministic generation makes the result reproducible under matching conditions.

The sections below cover complexity and benchmarks, difficulty scoring, near misses, hints, pack verification, and construction limitations and biases.
## Complexity and measured performance

The cost of exhaustive verification has two components: the number of complete mirror assignments and the cost of tracing the beam under each assignment. The former is fixed by the mirror count. The latter depends on the geometry of the level and the orientations being tested.

Let:

- `w`, `h` be the board width and height.
- `n` be the number of mirrors.
- `L` be the recorded path length of one trace.
- `L_max` be the maximum recorded path length across the assignments of a particular level.

### Cost of one beam trace

The traversal loop in `_walk()` performs a constant amount of work per step, assuming average constant-time dictionary and set operations. It tests the board boundary, checks for walls and repeated traversal states, and applies a reflection if necessary.

The traversal therefore takes `O(L + 1)` time, conventionally written as `O(path length)`. The additional constant accounts for termination, including traces that immediately encounter a wall or leave the board.

There are at most four incoming directions at each cell, so the number of distinct traversal states is bounded by:

```text
4 × width × height
```

The beam cannot continue indefinitely: a repeated traversal state terminates the trace as a loop. Consequently, traversal takes `O(w × h)` time in the worst case.

The `seen` set requires `O(L + 1)` space. Recording the path requires another `O(L)` space. The public `trace_beam()` function also validates the assignment and builds a mirror-cell-to-index dictionary, adding `O(n)` setup time and space.

The exhaustive solver builds this dictionary once per level rather than once per assignment.

### Cost of solving and analysis

Both `solve()` and `analyze_level()` examine exactly `2**n` complete assignments. Their principal cost is therefore:

```text
O(2^n × path length)
```

More precisely, if `L_i` is the recorded path length for assignment `i`, the total traversal work is proportional to:

```text
Σ (L_i + 1), for i = 1 … 2^n
```

Including assignment handling, a conservative worst-case bound is `O(2^n × (n + L_max + 1))`. Since a valid layout cannot contain more mirrors than board cells, the traversal-state bound gives an overall worst-case bound of `O(2^n × w × h)`.

The distinction between average and maximum path length matters. Many unsuccessful assignments may send the beam off the board after only a few steps, even when the successful route is long. The solution path length alone is not sufficient to predict verification time.

### Memory consumption

Neither exhaustive operation constructs a list of all `2**n` assignments before starting. `itertools.product()` supplies assignments incrementally.

The two operations differ in what they retain between traces:

| Operation | Information retained |
|---|---|
| `solve()` | Solution count, first solution and its bend count, and up to `limit` successful assignments. |
| `analyze_level()` | Solution count, reference solution length and bends, and a histogram of unsuccessful path lengths. |
| Both | Mirror index dictionary, enumeration state, counters, and the current traversal's working storage. |

If `s` is the number of solutions and `r = min(s, limit)`, the retained solution list in `solve()` requires `O(r × n)` orientation storage. The first solution is retained independently of the list limit, even when `limit=0`.

For `analyze_level()`, the implementation reuses a single path list, clearing it before each trace. A `Counter` stores the frequency of each failed path length. If `k` distinct unsuccessful path lengths occur, the histogram requires `O(k)` entries, where:

```text
k ≤ min(2^n, L_max + 1)
```

The histogram includes a possible length of zero. It does not contain the unsuccessful assignments themselves, their individual paths, or a list of successful assignments.

This lets analysis calculate near misses after enumeration without retaining an exponential collection of paths or performing a second exhaustive traversal.

### Cost of generation

`generate_level()` combines constructive route generation with exhaustive rejection testing. A useful approximation for its dominant cost is:

```text
expected generation work ≈ expected attempts × cost of one solve
```

There are two qualifications:

1. An attempt can fail during route construction, before producing a layout to solve.
2. Construction itself takes work, including searching for possible stops and scanning the board for cells available for walls.

More precisely, generation pays the construction cost for every attempt and the exhaustive solving cost for every completed candidate. Rejected candidates that reach `solve()` receive the same complete enumeration as accepted candidates.

The generation proof's `states_checked` reports the exhaustive check of the **accepted layout only**. It does not include assignments examined while rejecting earlier candidates.

`max_attempts` bounds the number of construction attempts per requested level. Exhausting that budget raises `RuntimeError`; the generator does not relax the uniqueness requirement to return a result.

### Why the limit is 18 mirrors

Every additional mirror doubles the number of complete assignments.

| Mirrors | Assignments examined per exhaustive check |
|---:|---:|
| 0 | 1 |
| 2 | 4 |
| 4 | 16 |
| 6 | 64 |
| 8 | 256 |
| 10 | 1,024 |
| 12 | 4,096 |
| 14 | 16,384 |
| 16 | 65,536 |
| 18 | 262,144 |

The implementation sets `_MAX_MIRRORS = 18` as a practical ceiling on exhaustive work. At the ceiling, even a single completed verification examines 262,144 assignments.

This is an enforced input constraint, not simply a recommendation:

- `Level.__post_init__()` rejects layouts containing more than 18 mirrors.
- `generate_level()` validates that the requested mirror count is between zero and 18 inclusive.
- Pack parameter validation enforces the same upper limit.

The cap bounds assignment growth, not elapsed time. A board with long traversal paths or a generator configuration requiring many attempts can still be expensive within the supported range.

### Measured generation and verification performance

The [generation benchmark](../BENCHMARK.md) dated **2026-12-22** used Python 3.12.3 on Linux x86_64, with only the Python standard library.

The experiment generated 200 accepted levels for each of four configurations, using seeds `1000` through `1003` respectively. It then performed a separate exhaustive verification pass over the accepted levels.

| Board | Mirrors | Walls | Assignments/level | Generation (s) | Levels/s | Re-verification (s) | Unique |
|---|---:|---:|---:|---:|---:|---:|---:|
| 6×6 | 4 | 3 | 16 | 0.0206 | 9,706 | 0.0121 | 200/200 |
| 7×7 | 6 | 4 | 64 | 0.0665 | 3,008 | 0.0464 | 200/200 |
| 8×8 | 8 | 6 | 256 | 0.2581 | 775 | 0.1946 | 200/200 |
| 9×9 | 10 | 8 | 1,024 | 1.1496 | 174 | 0.8415 | 200/200 |
| **Total** | — | — | — | **1.4948** | — | **1.0946** | **800/800** |

Elapsed times are totals for each set of 200 levels. Throughput figures come from the original measurements, rather than division by the rounded times displayed in the table.

Generation time includes the exhaustive checks needed to accept or reject candidates. Re-verification time covers only the separate pass over accepted layouts. That pass examined:

```text
200 × (16 + 64 + 256 + 1,024) = 272,000 assignments
```

All 800 accepted layouts had exactly one solution.

Between the smallest and largest configurations, the assignment count per level increased by `64×`, while measured re-verification time increased by approximately `69.5×`. This is consistent with exponential assignment growth combined with variation in per-trace work.

Generation also had to accommodate differing rejection rates:

| Board | Mirrors | Mean attempts | Maximum attempts | Mean solution path length |
|---|---:|---:|---:|---:|
| 6×6 | 4 | 1.06 | 3 | 11.96 |
| 7×7 | 6 | 1.255 | 4 | 18.97 |
| 8×8 | 8 | 1.38 | 5 | 26.32 |
| 9×9 | 10 | 1.54 | 7 | 36.34 |

These are **single-machine measurements**, not performance guarantees. Board dimensions, mirror counts, and wall counts changed together, so the experiment does not isolate the effect of any one parameter. Configurations above ten mirrors were not timed in this run.

The separate verification pass used the same solver implementation. It checked accepted output again; it did not compare two independently implemented solvers.

The public `benchmark()` function times batch generation, including candidate checks and conversion to level dictionaries. It does not itself perform the separate re-verification experiment or calculate difficulty distributions. See [BENCHMARK.md](../BENCHMARK.md) for the full methodology and the [API reference](api.md) for its return fields.

## Difficulty scoring

`analyze_level()` uses exhaustive enumeration to derive a structural difficulty score for uniquely solvable levels. The score combines the size of the assignment space with the number of unsuccessful assignments that produce relatively long beam paths.

It is a deterministic property of the layout under the implemented rules. It is not a prediction of how long a person will take to solve the puzzle.

### Formula and weighting

Let `n` be the number of mirrors and `m` be `near_miss_count`, as defined in the next section.

The implementation computes:

```python
score = round(
    100 * (0.75 * n + 0.25 * log2(1 + m)) / 18,
    2,
)
```

The two terms have different purposes.

**Mirror count** represents the logarithmic size of the search space. Since there are `2**n` assignments, their base-two logarithm is exactly `n`. This gives a linear contribution for each additional mirror even though exhaustive verification cost grows exponentially.

**Near-miss count** represents misleading alternatives. Taking `log2(1 + m)` makes zero near misses contribute zero and prevents an exponentially growing count of unsuccessful alternatives from dominating the score.

Before rounding, the score can also be written as:

```text
score = (25/6) × n + (25/18) × log2(1 + m)
```

An additional mirror therefore contributes approximately `4.17` points when the near-miss count is unchanged. Doubling `1 + m` contributes approximately `1.39` points when the mirror count is unchanged.

The score is monotone in both inputs. Rounding can cause distinct inputs to receive the same reported score.

### Lower and upper bounds

For a fixed mirror count, the smallest possible near-miss count is zero. The resulting baseline is:

```text
minimum unrounded score = 100 × 0.75n / 18
                        = 25n / 6
```

For the upper bound, a uniquely solvable level has exactly one successful assignment out of `2**n`. Every other assignment is unsuccessful, and near misses are a subset of those unsuccessful assignments.

Consequently:

```text
0 ≤ m ≤ 2^n − 1
```

The upper bound is `2^n − 1`, not `2^n − 2`: the definition does not require any unsuccessful assignment to be shorter than the solution.

Applying the logarithm gives:

```text
0 ≤ log2(1 + m) ≤ n
```

Substituting this into the scoring formula:

```text
100 × 0.75n / 18 ≤ unrounded score ≤ 100 × n / 18
```

The coefficient weights sum to one, and `n` cannot exceed 18. This explains why dividing by the supported mirror limit normalizes the score to `[0, 100]`.

At the mathematical upper bound:

```text
n = 18
m = 2^18 − 1 = 262,143

log2(1 + m) = log2(262,144) = 18

score = 100 × (13.5 + 4.5) / 18
      = 100
```

At the other extreme, a uniquely solvable zero-mirror layout has one successful empty assignment, no unsuccessful assignments, and a score of zero.

These are bounds derived from assignment counts. They do not establish that every intermediate combination of mirror count and near-miss count can be realized by a particular board geometry or produced by the current generator.

### Band assignment and rounding

The implementation rounds the score to two decimal places **before** selecting its band:

```python
band = _DIFFICULTY_BANDS[min(int(score // 25), 3)]
```

| Band | Rounded score interval |
|---|---|
| `easy` | `[0, 25)` |
| `medium` | `[25, 50)` |
| `hard` | `[50, 75)` |
| `expert` | `[75, 100]` |

A reported score of `25.00` is medium, `50.00` is hard, and `75.00` is expert. The index cap keeps `100.00` in the expert band.

Rounding matters near these boundaries. An unrounded score slightly below a threshold can enter the higher band when rounded. Consumers should use the returned `difficulty_band`, or reproduce the same rounding and classification order, rather than classifying the unrounded expression.

### Which mirror counts can enter each band?

The baseline and upper bound substantially restrict the bands available at each mirror count.

For an unrounded band threshold `T`, rearranging the formula gives:

```text
100 × (0.75n + 0.25 × log2(1 + m)) / 18 ≥ T

log2(1 + m) ≥ 0.72T − 3n

m ≥ 2^(0.72T − 3n) − 1
```

This gives the threshold before rounding. For the actual implementation, the relevant condition is whether the **rounded** score reaches `T`.

The following table gives the baseline, the mathematical upper bound, and the smallest integer near-miss count that enters the next band under the implemented rounding rule. A dash means the next band is outside the score bounds or there is no higher band.

| Mirrors | Score with zero near misses | Baseline band | Maximum score bound | Near misses to enter next band |
|---:|---:|---|---:|---|
| 0 | 0.00 | easy | 0.00 | — |
| 1 | 4.17 | easy | 5.56 | — |
| 2 | 8.33 | easy | 11.11 | — |
| 3 | 12.50 | easy | 16.67 | — |
| 4 | 16.67 | easy | 22.22 | — |
| 5 | 20.83 | easy | 27.78 | 7 → medium |
| 6 | 25.00 | medium | 33.33 | — |
| 7 | 29.17 | medium | 38.89 | — |
| 8 | 33.33 | medium | 44.44 | — |
| 9 | 37.50 | medium | 50.00 | 510 → hard |
| 10 | 41.67 | medium | 55.56 | 63 → hard |
| 11 | 45.83 | medium | 61.11 | 7 → hard |
| 12 | 50.00 | hard | 66.67 | — |
| 13 | 54.17 | hard | 72.22 | — |
| 14 | 58.33 | hard | 77.78 | 4,085 → expert |
| 15 | 62.50 | hard | 83.33 | 510 → expert |
| 16 | 66.67 | hard | 88.89 | 63 → expert |
| 17 | 70.83 | hard | 94.44 | 7 → expert |
| 18 | 75.00 | expert | 100.00 | — |

For example, nine mirrors would require 511 near misses to reach an unrounded score of exactly 50. With 510 near misses, the unrounded score is already sufficiently close to 50 to round to `50.00`. The implementation therefore classifies that combination as hard.

The table leads to several useful conclusions:

- Levels with up to four mirrors cannot leave the easy band. Five-mirror levels remain easy with fewer than seven near misses.
- Six through eight mirrors always produce medium scores for unique levels.
- Nine through eleven mirrors can produce medium or hard scores.
- Twelve and thirteen mirrors always produce hard scores for unique levels.
- Expert scores first become mathematically possible at fourteen mirrors, but require a substantial near-miss contribution at that count.
- At eighteen mirrors, the baseline alone reaches expert.

These are classifications permitted by the formula, not measured frequencies of generated layouts.

### Measured difficulty distribution

The v0.3.0 [difficulty distribution benchmark](../BENCHMARK.md#difficulty-distribution-v030), dated **2026-12-24**, used seed `20261224` and generated 50 levels per configuration, for a total of 250 levels.

This was a separate experiment from the 800-level generation and timing benchmark.

| Board | Mirrors | Easy | Medium | Hard | Expert | Score range | Total near misses |
|---|---:|---:|---:|---:|---:|---:|---:|
| 6×6 | 4 | 50 | 0 | 0 | 0 | 16.67–20.26 | 30 |
| 7×7 | 6 | 0 | 50 | 0 | 0 | 25.00–29.98 | 50 |
| 8×8 | 8 | 0 | 50 | 0 | 0 | 33.33–40.15 | 88 |
| 9×9 | 10 | 0 | 50 | 0 | 0 | 41.67–47.22 | 93 |
| 10×10 | 12 | 0 | 0 | 50 | 0 | 50.00–54.17 | 80 |

The last column sums `near_miss_count` across all 50 levels in each row. It is not the number of levels containing a near miss.

Every sampled level within a configuration received the same band. Near misses changed the scores within those bands but did not move a sampled level across a band boundary.

In particular, all sampled six-, eight-, and ten-mirror levels were medium despite their distinct score ranges. Near-miss totals also did not increase monotonically: the ten-mirror configuration produced 93 near misses, compared with 80 at twelve mirrors.

No expert-rated levels occurred. The experiment tested at most twelve mirrors, below the mathematical minimum for an expert score.

These local results describe a finite sample from the specified generator and seed. Board size and mirror count increased together. The experiment does not isolate their individual effects, estimate the distribution of arbitrary hand-authored levels, or measure human solving performance.

### Using the score in practice

The weighting deliberately makes mirror count the dominant contributor. The resulting compression within bands is useful for broad categories but limits discrimination between levels with similar structures.

The formula does not directly include:

- Solution path length or bend count.
- Board dimensions or wall placement.
- The number of plausible decisions encountered along the route.
- Generation attempts.
- Human solve times, mistakes, or hint usage.

Some geometric properties affect near-miss counts indirectly, but they are not separately weighted.

For level selection, use the band as a coarse filter and the numeric score for finer ordering. Within a similar mirror-count range, inspect `near_miss_count`, `decoy_ratio`, and `solution_path_length` as secondary sorting criteria.

These metrics describe different structural properties. Combining them for content selection does not turn the score into a human-calibrated rating.

## Near misses and decoy ratio

A **near miss** is a non-solving assignment whose recorded beam path is at least as long as the reference solution path.

If `L_ref` is the reference path length, the comparison is inclusive:

```text
near miss ⇔ exit_reason != "target" and path_length ≥ L_ref
```

The reference is the first solution in the same enumeration order used by `solve()`. On a uniquely solvable level there is only one possible reference.

### Counting path length

The length used by analysis is `len(path)` from `_walk()`, not the number of distinct cells visited or the number of visible `*` characters in an ASCII rendering.

It includes:

- Ordinary traversed cells and mirror cells.
- The target when reached.
- Repeated visits to a cell with different traversal states.

It excludes:

- The initial emitter position.
- A blocking wall.
- The step outside the board.
- The repeated traversal state that terminates a loop.

A looping assignment is eligible for near-miss classification. Its finite recorded path is compared against the same reference length as a wall or edge termination.

The rationale is that an incorrect assignment sustaining a long beam path can resemble progress toward a solution. The metric does not test geometric proximity to the target, agreement with a prefix of the correct route, or how many orientations differ from the solution.

A long path in the wrong part of the board can qualify. Conversely, an assignment that reaches a cell adjacent to the target but stops too early does not qualify.

### Computing near misses in one exhaustive pass

The reference solution may occur late in enumeration. At the time an unsuccessful assignment is examined, the solver may not yet know the reference length.

`analyze_level()` handles this by collecting frequencies of failed path lengths:

```python
failed_lengths[len(path)] += 1
```

After all assignments have been examined, it sums only the qualifying histogram entries:

```python
near_miss_count = sum(
    frequency
    for length, frequency in failed_lengths.items()
    if length >= solution_path_length
)
```

This calculation runs only when a reference solution exists. Multiple assignments producing the same unsuccessful path still contribute separately, because the unit of analysis is a complete assignment.

### Decoy ratio

The decoy ratio normalizes the near-miss count by the number of **unsuccessful** assignments:

```python
failures = states_checked - solution_count
decoy_ratio = near_miss_count / failures if failures else 0.0
```

For a unique level with `n` mirrors and at least one failure:

```text
decoy_ratio = near_miss_count / (2^n − 1)
```

The ratio lies in `[0, 1]`. It describes the fraction of incorrect assignments that produce paths at least as long as the reference path. It is not an estimated probability that a player will make a mistake.

The distinction between count and ratio is useful when comparing mirror counts. A larger assignment space can contain more near misses in absolute terms while having a smaller fraction of misleading assignments.

### Worked examples

The bundled `examples/level-004.json` has three mirrors. Its verified analysis is:

```json
{
  "solution_count": 1,
  "unique": true,
  "mirrors": 3,
  "states_checked": 8,
  "solution_path_length": 7,
  "bends": 3,
  "near_miss_count": 1,
  "decoy_ratio": 0.14285714285714285,
  "difficulty_score": 13.89,
  "difficulty_band": "easy"
}
```

There are eight assignments, one solution, and seven failures. One failure has a recorded path length of at least seven, giving a decoy ratio of `1/7`.

The score calculation is:

```text
100 × (0.75 × 3 + 0.25 × log2(2)) / 18
= 13.888…
→ 13.89
```

The bundled `examples/sample-pack.jsonl` provides a comparison at a fixed mirror count. Its record at zero-based index `2` has six mirrors, a solution path length of 25, and three near misses.

```text
failures    = 64 − 1 = 63
decoy_ratio = 3 / 63 = 0.047619047619047616

score = round(100 × (0.75 × 6 + 0.25 × log2(4)) / 18, 2)
      = 27.78
```

The other four records have zero near misses and receive the six-mirror baseline score of `25.0`. All five remain medium.

### Interpretation and exceptional cases

Near-miss classification depends on the reference path length. A shorter solution lowers the qualifying threshold and can inflate the near-miss count relative to a longer solution with otherwise similar unsuccessful paths.

For this reason, comparing near misses alongside solution path length is more informative than treating the count as an independent measure of deception.

Analysis also handles layouts that are not unique:

| Layout | Reference length and bends | Near misses and decoy ratio | Score and band |
|---|---|---|---|
| Unsolvable | `None` | `0` and `0.0` | `None` |
| Multiple solutions | First solution's values | Calculated against the first solution | `None` |
| Unique, no failures | Solution's values | `0` and `0.0` | Calculated normally |

Python `None` appears as `null` in JSON. An unsolvable layout does not receive a zero difficulty score; difficulty is undefined without exactly one solution.

## Hint algorithm

`hint(level, current=None)` reveals at most one correct orientation. It selects that orientation in **solution-path order**, while reporting the mirror's index in stored mirror order.

The distinction matters because the generator shuffles mirror storage order. A low mirror index does not necessarily identify an early decision along the beam.

### Selection procedure

For a valid request, the algorithm proceeds as follows:

1. Validate `current`, if supplied. It must be an ordered sequence containing exactly one valid orientation per mirror.
2. Call `solve(level, limit=1)` once and inspect the complete solution count.
3. Reject the level unless exactly one solution exists.
4. If `current` was supplied, compare it against the entire solution to calculate `wrong_count`.
5. Return an all-correct result if there are no mirrors or no incorrect orientations.
6. Trace the unique solution and scan its recorded path in visit order.
7. Return the first encountered mirror whose supplied orientation differs from the solution, or the first encountered mirror if `current` was omitted.

The supplied assignment determines which mirrors still need correction. It does not determine which beam path the algorithm follows.

Omitting `current` requests an initial hint. It does not represent an assignment in which every mirror is wrong. Individual unset markers are not supported inside a supplied sequence.

### Why follow the solution path?

The player's beam and the correct beam share an identical prefix up to the first incorrectly oriented mirror, so path order presents hints in the order the beam encounters them; later encounters on the incorrect beam can differ once that reflection is corrected.

Following the solution path instead supports progressive disclosure: correct the earliest remaining divergence, then let the player continue reasoning about the resulting route.

The bundled example illustrates the difference between visitation order and stored order:

```console
$ python3 -m puzzle_verifier hint examples/level-001.json
{"mirror_index": 3, "cell": [0, 2], "orientation": "/", "wrong_count": null, "all_correct": false}
```

The first mirror encountered on the solution route has index `3`, not index `0`.

With a complete current assignment supplied:

```console
$ python3 -m puzzle_verifier hint --current '////' examples/level-001.json
{"mirror_index": 2, "cell": [2, 0], "orientation": "\\", "wrong_count": 1, "all_correct": false}
```

The returned index identifies the first incorrect mirror along the correct route. `wrong_count` reports the total number of incorrect orientations, not merely the number encountered before that mirror.

When all orientations are correct, `mirror_index`, `cell`, and `orientation` are `None`, and `all_correct` is `True`. A uniquely solvable zero-mirror level also returns no suggestion.

### Why uniqueness is required

An unsolvable layout has no correct assignment to reveal. A layout with several solutions has no single complete assignment that the hint algorithm can treat as authoritative.

Selecting an arbitrary first solution could cause the library to mark an orientation as wrong even when it belongs to another valid solution. The implementation therefore raises `ValueError` in both cases.

Uniqueness also guarantees that the solution path visits every mirror. Otherwise, flipping an unvisited mirror would produce another successful assignment. This guarantees that any incorrect supplied orientation can be found by scanning the solution path.

### Cost per hint

Every valid hint request performs a full exhaustive solve. `limit=1` reduces retained solution storage, not the number of assignments examined.

After solving, the comparison requires `O(n)` work and the optional solution trace and path scan require `O(n + L_ref)` work. Exhaustive solving remains the dominant cost.

The library does not cache solutions between calls. A UI that needs repeated low-latency hints can manage its own verified solution and visitation-order cache, invalidating it whenever the layout or mirror order changes. That is an integration responsibility rather than a feature of `hint()`.

See the [guide](guide.md) for CLI workflows and the [API reference](api.md) for the complete return contract.

## Pack verification algorithm

`verify_pack()` treats the stored layouts as the inputs to verification and the stored proof and difficulty fields as claims to check.

It accepts an in-memory pack dictionary, a JSONL path, or a directory path. Both storage representations lead to the same verification procedure.

### Stage 1: Structural validation

Before solving any level, the verifier validates the complete pack and reconstructs its immutable `Level` objects.

Structural checks include:

- Supported format version and exact required field sets.
- Manifest count, generator parameter types, ranges, and board capacity.
- Record structure and JSON-compatible coordinate representations.
- Layout dimensions, cell bounds, disjointness, and mirror limits.
- Proof and difficulty field types, permitted null values, and numeric ranges.

File-based loading also checks the storage representation, including duplicate JSON keys, required records, and declared record counts.

A malformed pack raises an error rather than producing an ordinary verification report. Structural validity establishes that the data can be interpreted; it does not establish that its claims are true.

`read_pack()` and `write_pack()` perform structural validation without exhaustive verification. See the [pack format specification](pack-format.md) for the exact schema and storage rules.

### Stage 2: Exhaustive re-analysis

Before analyzing anything, `verify_pack()` enforces a whole-pack verification budget: at most 2^23 orientation assignments in total and at most 2^33 estimated beam steps (`sum(2**n * (1 + (4*n + 1) * max(width, height)))`); an over-budget pack raises `ValueError` with no level examined. Within budget, for each structurally valid record, `verify_pack()` calls `analyze_level()` on the reconstructed layout.

It does not reuse a stored solution count, trust a stored uniqueness flag, or regenerate a replacement layout from the manifest seed.

The recomputed analysis supplies all the information needed to check the reproducible claims:

| Claim or constraint | Verification |
|---|---|
| Uniqueness | Require exactly one successful assignment. |
| Width and height | Compare actual dimensions with manifest parameters. |
| Mirrors and walls | Compare actual counts with manifest parameters. |
| Minimum bends | Check the recomputed bend count when defined. |
| `proof.solution_count` | Compare with the exhaustive count. |
| `proof.bends` | Compare with the reference solution's bend count. |
| `proof.states_checked` | Compare with the actual enumeration count. |
| `proof.attempts` | Require a positive integer no greater than `max_attempts`. |
| `difficulty` | Compare all ten stored fields with the recomputed analysis. |

The difficulty comparison includes the assignment count, solution count, uniqueness flag, mirror count, solution path length, bends, near-miss count, decoy ratio, difficulty score, and band.

Verification therefore checks more than whether a layout happens to be unique. A unique layout can still fail because a stored metric is incorrect or because the layout contradicts the manifest's effective generator constraints.

### Exact comparison of numeric claims

Stored and recomputed values are compared directly, including `decoy_ratio` and `difficulty_score`. There is no floating-point tolerance.

This is appropriate for the library's deterministic calculations and canonical serialization:

- The decoy ratio is recomputed from the same integer counts.
- The difficulty score uses the same formula and rounding procedure.
- The canonical JSON writer preserves a representation that round-trips Python floating-point values through the standard JSON decoder.

The comparison is numeric equality, not equality of the original JSON text, subject to each field's type validation: integer fields reject `1.0` even though it equals `1`, while number fields such as `decoy_ratio` accept both `0` and `0.0`. A ratio truncated to fewer decimal places may represent a different value and fail verification.

This differs from comparing experimental measurements, where tolerance might be appropriate. Pack metrics are reproducible computational results, not timing observations.

### Failure accumulation

Once structural validation succeeds, incorrect claims do not stop verification of subsequent records.

Each result contains its zero-based index, the recomputed analysis, an `ok` flag, and an `errors` list. A record with one or more errors contributes its index once to the summary's `failures` list.

The distinction between `all_unique` and `ok` is intentional:

- `all_unique` means every layout has exactly one solution.
- `ok` means every layout is unique **and** every checked constraint and claim agrees.

For example, changing the first record's stored bend count in a verified three-level pack produced this summary:

```python
{
    "count": 3,
    "states_checked": 48,
    "all_unique": True,
    "ok": False,
    "failures": [0],
}
```

The first record reported:

```text
proof.bends: stored 5, recomputed 4
```

All three layouts were still examined. The incorrect metadata did not invalidate their mathematical uniqueness, but it prevented the pack from passing verification.

An empty pack has zero checked assignments, no failures, and both flags set to `True`. Applications requiring a nonempty delivery should additionally check `count > 0`.

### Verification scope and cost

Verification establishes properties of the stored layouts under the implemented rules. It does not establish their production history.

In particular, it cannot certify:

- That the manifest seed actually generated the supplied layouts.
- That the exact recorded number of generation attempts occurred.
- That the named creator produced the pack.

The attempt count is range-checked, but the information needed to reconstruct rejected candidates is not present in an accepted layout.

For a pack containing levels with mirror counts `n_i`, the total number of assignments examined is:

```text
total states_checked = Σ 2^n_i
```

The total traversal cost is the sum of the individual analysis costs. The verifier also retains reconstructed layouts and per-record results, so pack-level memory consumption grows with the number of records.

The bundled five-level sample pack illustrates the assignment calculation:

```console
$ python3 -m puzzle_verifier verify-pack examples/sample-pack.jsonl
{"count": 5, "states_checked": 320, "all_unique": true, "ok": true, "failures": []}
```

Each level has six mirrors, giving `5 × 64 = 320` assignments. Adding `--full` exposes the per-record results; it does not enable a more exhaustive verification mode.

See [verification.md](verification.md) for evidence boundaries, failure handling, and automation guidance.

## Limitations and design trade-offs

The implementation favors a small, inspectable verification procedure over support for arbitrarily large search spaces or sophisticated difficulty modeling.

| Design choice | Benefit | Limitation or trade-off |
|---|---|---|
| Exhaustive assignment enumeration | Exact solution counts and a direct uniqueness argument. | The assignment count doubles with every additional mirror; measured runtime also depends on beam path lengths. |
| 18-mirror ceiling | Bounds the number of assignments examined per level. | Larger mirror counts are rejected even if a particular layout would be easy to solve by other methods. |
| Constructive route-first generation | Establishes a feasible route before exhaustive testing. | Generated layouts are not uniformly sampled from all valid layouts. |
| Inward-facing border emitter | Simplifies the initial route construction. | Generated layouts omit interior emitter placements that are valid in hand-authored levels. |
| Every generated mirror is a turning stop | Ensures all requested mirrors participate in the constructed solution. | Accepted generated levels have `bends == mirrors`; bend count provides no independent variation. |
| Walls placed outside the constructed route | Preserves the intended solution. | Wall placement is conditioned on the route rather than sampled independently. |
| Structural difficulty heuristic | Deterministic, inexpensive scoring from exhaustive analysis results. | Mirror-dominated bands and no human calibration. |
| No constraint propagation or SAT solver | Keeps enumeration, counting, and verification behavior straightforward to inspect. | Does not exploit opportunities to eliminate large groups of assignments without tracing them. |
| Single-threaded, standard-library-only implementation | Simple installation and execution without external solver dependencies. | No built-in parallel batch processing or specialized solving backend. |
| Seeded pseudorandom generation | Reproducible batches under matching generation conditions. | Exact regeneration depends on the implementation and pseudorandom sequence behavior. |

The absence of solver shortcuts is a deliberate choice for this version. Constraint-based algorithms can also provide complete proofs, but the current implementation obtains completeness through explicit enumeration, with a readily checkable assignment count.

### Reproducibility across Python versions

Python documents a reproducibility guarantee for the sequence produced by `Random.random()` when a compatible seeder is given the same seed. The default `Random` implementation uses the Mersenne Twister core.

That guarantee should not be interpreted as a promise that every higher-level sampling method will produce identical results across Python versions.

The generator uses operations including `choice()`, `randrange()`, `shuffle()`, and `sample()`. Their implementation details are not all covered by the same cross-version sequence guarantee. Changes to how those operations consume random values can change generated layouts and subsequent selections in a batch.

For exact regeneration, retain the seed, effective generator parameters, level count, package version, and Python implementation and version. When supplying an already-advanced `Random` instance, its initial state at the point of generation also matters.

For long-term preservation, store the generated layouts themselves. Exhaustive verification of those layouts does not require replaying their original random stream.

### What the measurements establish

The benchmark's 800/800 uniqueness result concerns the specific accepted laser-mirror levels in the documented generation experiment. The difficulty distribution describes a separate sample of 250 generated levels.

Neither experiment establishes player difficulty or general performance across machines.

Felix Fortuna is also building a separate offline game suite containing 648 puzzle levels machine-verified for **solvability**. That is a distinct claim from exhaustive assignment uniqueness for the companion tool's benchmark levels.

## Possible extensions (not implemented)

The following are possible directions for extending the algorithms. None is implemented in v0.3.0 or represents a release commitment.

### Larger search spaces through smarter solving

A future solver could propagate constraints from partially determined beam paths, prune assignments that cannot reach the target, or encode the puzzle in a general constraint-solving system.

Such an implementation would need to preserve complete solution counting, including the multiplicity introduced by unvisited mirrors. Supporting the current near-miss analysis would require additional consideration because it depends on unsuccessful assignments as well as successful ones.

### Human-calibrated difficulty

A different difficulty model could incorporate observed solve times, orientation changes, hint requests, and completion rates alongside structural features.

Establishing such a model would require representative player data and validation against levels outside the calibration sample. The existing score and benchmark distribution do not provide that evidence.

### Alternative generators

Other construction strategies could explore interior emitters, different route geometries, alternative wall-placement policies, or generation targeted at particular structural characteristics.

Those generators could reuse the existing exhaustive verifier for layouts within the supported mirror limit. Keeping generation separate from verification would allow different sampling strategies without changing the definition of a unique solution.
