"""Fast exact solving and analysis via beam-guided cube enumeration.

The exhaustive functions in :mod:`.core` trace the beam separately for
every one of the ``2**n`` mirror-orientation assignments.  Most of
that work is redundant: the beam's fate depends only on the mirrors it
actually enters, in the order it enters them.  Mirrors the beam never
reaches cannot influence the termination reason, the bend count, or
the path length.

This module traces the beam once per *partial* assignment instead.
When the beam enters a mirror whose orientation is not yet fixed, the
search branches on the two orientations; mirrors already fixed
reflect deterministically, and mirrors never entered never branch.
Each leaf of the search tree is a "cube": a partial assignment
covering ``2**k`` complete assignments (``k`` mirrors left unfixed)
that all share the same termination reason, bend count, and path
length.  The cubes partition the full ``2**n`` assignment space, so
exact counts are recovered by weighting each cube by ``2**k``.

Two structural facts keep the inner loop small:

* Event-to-event ray jumping.  Between mirrors the beam travels in a
  straight line, so a cached ray from the emitter or a mirror cell
  goes straight to the next wall, target, mirror, or edge, carrying
  the number of path cells it crosses.

* Loop detection needs no visited set.  Reflection is reversible:
  for a fixed assignment, the directed-state transition
  ``(cell, incoming direction) -> next state`` is injective (a
  state's predecessor cell and incoming direction are uniquely
  determined), so the first repeated directed state -- the loop
  condition in :func:`.core._walk` -- must be the initial
  ``(emitter, direction)`` state.  A ray therefore only has to check
  whether it re-enters the emitter travelling in the initial
  direction; crossing an earlier segment, revisiting a cell in
  another direction, or re-entering the emitter in another direction
  can never be the first repeat.  (This relies on the current
  optical rules; non-bijective tiles such as one-way redirectors or
  splitters would invalidate it.)

Path-length accounting matches :func:`.core._walk` exactly: wall and
out-of-bounds steps are not counted, the target and every mirror
entry (including revisits) are counted, and the repeated emitter
state that closes a loop is not counted.

``fast_solve`` and ``fast_analyze_level`` return dictionaries
identical to :func:`.core.solve` and :func:`.core.analyze_level`,
including the product-order (``"/"`` before ``"\\\\"``, by mirror
index) definition of the first solution and of the retained solution
list, which is reconstructed from the solution cubes rather than
from search order.

Complexity is governed by the number of cubes rather than ``2**n``.
On generated levels the beam typically exits after entering only a
few mirrors, so the cube count is tiny compared with ``2**n``.  In
the worst case -- a layout where the beam enters nearly every mirror
under nearly every assignment -- the cube count approaches ``2**n``
and the advantage shrinks to the ray-jumping constant factor.  The
search remains exponential in the worst case; no approximation is
involved in either regime.
"""

from __future__ import annotations

import heapq
from bisect import bisect_left, bisect_right
from itertools import islice, product

from .core import Level, _difficulty, analyze_level, solve

__all__ = ["fast_solve", "fast_analyze_level"]

# Directions encoded 0..3 clockwise.  Reflection is an XOR: "/"
# maps N<->E and S<->W (xor 1); "\\" maps N<->W and E<->S (xor 3).
_DIR_INDEX = {"N": 0, "E": 1, "S": 2, "W": 3}
_DX = (0, 1, 0, -1)
_DY = (-1, 0, 1, 0)

# Termination reasons.  _EDGE/_WALL/_TARGET/_LOOP double as ray
# events; mirror events are encoded _MIRROR_BASE + mirror index.
_EDGE, _WALL, _TARGET, _LOOP = 0, 1, 2, 3
# Event kind for the emitter cell in the sparse row/column index.
# It becomes a _LOOP event only when entered travelling in the
# initial direction; otherwise the beam passes through it.
_EMITTER = 4
_MIRROR_BASE = 10


def _enumerate_cubes(level: Level) -> list[tuple[int, int, int, int, int]]:
    """Return ``(reason, bends, path_length, assigned, values)`` cubes.

    ``assigned`` and ``values`` are bitmasks over mirror indices: an
    assigned mirror is ``"\\\\"`` when its ``values`` bit is set and
    ``"/"`` when it is clear; mirrors with a clear ``assigned`` bit
    are unrestricted.  The cubes partition all
    ``2**len(level.mirrors)`` assignments: a cube with ``k``
    unassigned mirrors stands for ``2**k`` complete assignments with
    identical reason, bends, and path length.
    """
    width, height = level.width, level.height
    start_dir = _DIR_INDEX[level.direction]

    # Sparse event index: per row/column, sorted (coordinate, kind)
    # for every cell that can stop or turn the beam -- walls, the
    # target, mirrors, and the emitter (for loop detection).  Setup
    # is O(walls + mirrors), independent of grid area, so huge
    # sparse grids cost no more than small ones.
    rows: dict[int, list[tuple[int, int]]] = {}
    cols: dict[int, list[tuple[int, int]]] = {}
    events = [(cell, _WALL) for cell in level.walls]
    events.append((level.target, _TARGET))
    events.append((level.emitter, _EMITTER))
    events.extend(
        (cell, _MIRROR_BASE + i) for i, cell in enumerate(level.mirrors)
    )
    for (x, y), kind in events:
        row = rows.get(y)
        if row is None:
            rows[y] = [(x, kind)]
        else:
            row.append((x, kind))
        col = cols.get(x)
        if col is None:
            cols[x] = [(y, kind)]
        else:
            col.append((y, kind))
    for lst in rows.values():
        if len(lst) > 1:
            lst.sort()
    for lst in cols.values():
        if len(lst) > 1:
            lst.sort()

    # Ray cache indexed by origin: mirrors 0..n-1 and the emitter
    # as n, four directions each.  Only those cells originate rays,
    # so the cache is a small list and hits need no hashing.
    # A cached ray is (counted_steps, event): counted_steps is the
    # number of path cells the ray adds, including the event cell
    # for target/mirror events and excluding the wall,
    # out-of-bounds, or repeated-emitter step.
    n = len(level.mirrors)
    sources = level.mirrors + (level.emitter,)
    rays: list[tuple[int, int] | None] = [None] * (4 * (n + 1))

    def compute_ray(source: int, direction: int) -> tuple[int, int]:
        x, y = sources[source]
        if direction == 1:  # E
            line, pos, edge_steps, forward = rows[y], x, width - 1 - x, True
        elif direction == 3:  # W
            line, pos, edge_steps, forward = rows[y], x, x, False
        elif direction == 2:  # S
            line, pos, edge_steps, forward = cols[x], y, height - 1 - y, True
        else:  # N
            line, pos, edge_steps, forward = cols[x], y, y, False
        if forward:
            # Strictly beyond the origin cell, whatever its kind.
            idx = bisect_right(line, (pos, float("inf")))
            step = 1
        else:
            idx = bisect_left(line, (pos, -1)) - 1
            step = -1
        while 0 <= idx < len(line):
            coord, kind = line[idx]
            if kind == _EMITTER and direction != start_dir:
                # Ordinary pass-through; keep looking beyond it.
                idx += step
                continue
            dist = coord - pos if forward else pos - coord
            if kind == _EMITTER:
                return dist - 1, _LOOP
            if kind == _WALL:
                return dist - 1, _WALL
            return dist, kind  # target or mirror: event cell counted
        return edge_steps, _EDGE

    cubes: list[tuple[int, int, int, int, int]] = []
    # Stack frames: (source, direction, path_length, bends,
    # assigned, values).  One branch is followed inline; the other
    # is pushed.
    stack = [(n, start_dir, 0, 0, 0, 0)]
    while stack:
        source, direction, plen, bends, assigned, values = stack.pop()
        while True:
            slot = (source << 2) | direction
            result = rays[slot]
            if result is None:
                result = compute_ray(source, direction)
                rays[slot] = result
            steps, event = result
            plen += steps
            if event < _MIRROR_BASE:  # edge / wall / target / loop
                cubes.append((event, bends, plen, assigned, values))
                break
            source = event - _MIRROR_BASE
            bends += 1
            bit = 1 << source
            if assigned & bit:
                direction ^= 3 if values & bit else 1
                continue
            assigned |= bit
            # Push the "\\" branch; continue inline with "/".
            stack.append((
                source, direction ^ 3, plen, bends, assigned, values | bit,
            ))
            direction ^= 1
    return cubes


def _has_exotic_cells(level: Level) -> bool:
    """True if any cell is not a plain tuple.

    ``Level`` accepts tuple subclasses, whose overridden equality
    can make :mod:`.core` treat a cell as different from the plain
    coordinate tuple the beam steps on.  The arithmetic indexing
    here cannot reproduce such semantics, so those levels are
    delegated to the exhaustive implementation unchanged.
    """
    if type(level.emitter) is not tuple or type(level.target) is not tuple:
        return True
    return any(
        type(cell) is not tuple
        for cell in (*level.walls, *level.mirrors)
    )


def _lex_key(values: int, n: int) -> int:
    """Order key of a cube's lexicographically smallest completion.

    Mirror 0 is the most significant position; ``"/"`` (unassigned,
    or assigned with a clear value bit) sorts before ``"\\\\"``.
    Comparing keys therefore compares smallest completions in the
    product order used by :func:`.core.solve`.
    """
    key = 0
    while values:
        low = values & -values
        key |= 1 << (n - 1 - (low.bit_length() - 1))
        values ^= low
    return key


def _completion(values: int, n: int) -> tuple[str, ...]:
    """Lexicographically smallest completion of a cube."""
    return tuple("\\" if (values >> i) & 1 else "/" for i in range(n))


def _first_solutions(
    sol_cubes: list[tuple[int, int, int, int, int]], n: int, limit: int
) -> list[tuple[str, ...]]:
    """First ``limit`` solutions in product order, by heap merge.

    Each cube's completions are generated in lexicographic order --
    its free positions act as a binary counter with the earliest
    free mirror most significant -- and a heap merges the streams,
    so retaining ``limit`` solutions does not expand the full set.
    """
    if len(sol_cubes) == 1:
        _reason, _bends, _plen, assigned, values = sol_cubes[0]
        base = list(_completion(values, n))
        free = [i for i in range(n) if not (assigned >> i) & 1]
        out = []
        for combo in islice(product(("/", "\\"), repeat=len(free)), limit):
            current = list(base)
            for pos, orientation in zip(free, combo):
                current[pos] = orientation
            out.append(tuple(current))
        return out
    heap = []
    for idx, (_reason, _bends, _plen, assigned, values) in enumerate(sol_cubes):
        free = tuple(i for i in range(n) if not (assigned >> i) & 1)
        heap.append((_completion(values, n), idx, free))
    heapq.heapify(heap)
    out: list[tuple[str, ...]] = []
    while heap and len(out) < limit:
        current, idx, free = heapq.heappop(heap)
        out.append(current)
        # Advance this cube's counter: flip the rightmost free "/"
        # to "\\" and reset later free positions to "/".
        nxt = list(current)
        for pos in reversed(free):
            if nxt[pos] == "/":
                nxt[pos] = "\\"
                for later in free:
                    if later > pos:
                        nxt[later] = "/"
                heapq.heappush(heap, (tuple(nxt), idx, free))
                break
    return out


def fast_solve(level: Level, limit: int = 1000) -> dict:
    """Exact equivalent of :func:`.core.solve` via cube enumeration.

    Returns the same dictionary: total ``solution_count``, the first
    ``limit`` solutions in product order, the ``first_solution`` and
    its ``bends``, and ``states_checked == 2**len(level.mirrors)``.
    """
    if not isinstance(level, Level):
        raise TypeError("level must be a Level instance")
    if type(limit) is not int or limit < 0:
        raise ValueError("limit must be a nonnegative integer")
    if _has_exotic_cells(level):
        return solve(level, limit=limit)
    n = len(level.mirrors)
    sol_cubes = [c for c in _enumerate_cubes(level) if c[0] == _TARGET]
    if not sol_cubes:
        return {
            "solution_count": 0,
            "solutions": [],
            "first_solution": None,
            "bends": None,
            "states_checked": 1 << n,
        }
    solution_count = sum(
        1 << (n - c[3].bit_count()) for c in sol_cubes
    )
    first_cube = min(sol_cubes, key=lambda c: _lex_key(c[4], n))
    return {
        "solution_count": solution_count,
        "solutions": (
            [_completion(first_cube[4], n)] if limit == 1
            else _first_solutions(sol_cubes, n, limit) if limit
            else []
        ),
        "first_solution": _completion(first_cube[4], n),
        "bends": first_cube[1],
        "states_checked": 1 << n,
    }


def fast_analyze_level(level: Level) -> dict:
    """Exact equivalent of :func:`.core.analyze_level` via cubes.

    The reference solution is the first in product order; near
    misses are weighted by cube size, so ``near_miss_count``,
    ``decoy_ratio``, and the difficulty score match the exhaustive
    computation exactly.
    """
    if not isinstance(level, Level):
        raise TypeError("level must be a Level instance")
    if _has_exotic_cells(level):
        return analyze_level(level)
    n = len(level.mirrors)
    solution_count = 0
    failed_lengths: dict[int, int] = {}
    first_cube: tuple[int, int, int, int, int] | None = None
    first_key: int | None = None
    for cube in _enumerate_cubes(level):
        reason, _bends, plen, assigned, values = cube
        weight = 1 << (n - assigned.bit_count())
        if reason == _TARGET:
            solution_count += weight
            key = _lex_key(values, n)
            if first_key is None or key < first_key:
                first_key = key
                first_cube = cube
        else:
            failed_lengths[plen] = failed_lengths.get(plen, 0) + weight
    states_checked = 1 << n
    if first_cube is None:
        solution_path_length = None
        solution_bends = None
        near_miss_count = 0
    else:
        solution_path_length = first_cube[2]
        solution_bends = first_cube[1]
        near_miss_count = sum(
            freq for length, freq in failed_lengths.items()
            if length >= solution_path_length
        )
    failures = states_checked - solution_count
    unique = solution_count == 1
    score: float | None = None
    band: str | None = None
    if unique:
        score, band = _difficulty(n, near_miss_count)
    return {
        "solution_count": solution_count,
        "unique": unique,
        "mirrors": n,
        "states_checked": states_checked,
        "solution_path_length": solution_path_length,
        "bends": solution_bends,
        "near_miss_count": near_miss_count,
        "decoy_ratio": near_miss_count / failures if failures else 0.0,
        "difficulty_score": score,
        "difficulty_band": band,
    }
