"""Verification, exhaustive solving, and generation of laser-mirror puzzles."""

from __future__ import annotations

import json
import os
import random
import time
from collections.abc import Sequence, Sized
from inspect import signature
from math import log2
from os import PathLike
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import Counter
from dataclasses import dataclass
from itertools import islice, product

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

Cell = tuple[int, int]
Orientations = tuple[str, ...]

_STEPS = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
_REFLECT = {
    "/": {"N": "E", "E": "N", "S": "W", "W": "S"},
    "\\": {"N": "W", "W": "N", "S": "E", "E": "S"},
}
_MAX_MIRRORS = 18

# Resource limits for untrusted input (level dicts and shared packs).
# Legitimate boards are single-digit (benchmarks use at most 9x9 and
# 10 mirrors; the sample pack holds five 7x7 levels), so these caps are
# generous multiples of real use while bounding worst-case memory and
# exhaustive-verification time. Violations raise ValueError naming the
# limit and the offending value, before the expensive work is done.
_MAX_BOARD_DIMENSION = 128
_MAX_BOARD_CELLS = 16_384
# A beam bends at most once per (mirror cell, incoming direction) state
# before loop detection stops it, so no solution bends more than this.
_MAX_BENDS = 4 * _MAX_MIRRORS
_MAX_PACK_LEVELS = 1_000
_MAX_BATCH_COUNT = 10_000
_MAX_ATTEMPTS = 1_000_000
_MAX_MANIFEST_BYTES = 64 * 1024
_MAX_RECORD_BYTES = 1024 * 1024
_MAX_PACK_BYTES = 32 * 1024 * 1024
_MAX_CREATED_BY_CHARS = 200
_MIN_SEED = -(2**63)
_MAX_SEED = 2**63 - 1
# Aggregate exhaustive-verification budget across a whole pack, in
# orientation assignments: 32 levels at the 18-mirror cap, or 1,000
# levels at 13 mirrors. One 18-mirror level is 262,144 assignments.
_MAX_VERIFY_STATES = 1 << 23
# Assignments alone do not bound beam steps on large boards, so
# verification also has an estimated-work budget: per level,
# assignments * (1 + (4*mirrors + 1) * max_dimension), an upper bound
# on beam steps (at most 4*mirrors bends, each segment at most
# max_dimension steps). The bound is loose; real paths are far shorter.
_MAX_VERIFY_WORK = 1 << 33
_MAX_CLAIM_STATES = 1 << _MAX_MIRRORS


def _validate_dimensions(width: object, height: object) -> None:
    """Validate board dimensions, including the resource caps."""
    if any(type(n) is not int or n <= 0 for n in (width, height)):
        raise ValueError("Width and height must be positive integers")
    if (
        width > _MAX_BOARD_DIMENSION
        or height > _MAX_BOARD_DIMENSION
        or width * height > _MAX_BOARD_CELLS
    ):
        # Bounded repr: interpolating an arbitrarily large int could
        # itself fail or consume unbounded resources.
        shown = [
            str(n) if n <= 1_000_000 else f">{1_000_000}"
            for n in (width, height)
        ]
        raise ValueError(
            f"Board {shown[0]}x{shown[1]} exceeds the limit of "
            f"{_MAX_BOARD_DIMENSION} cells per dimension and "
            f"{_MAX_BOARD_CELLS} cells in total"
        )


def _bounded_cells(value: object, cap: int, label: str) -> list:
    """Materialize a cell collection, rejecting more than cap entries.

    Sized collections are length-checked before iteration; unsized
    iterables are consumed only up to cap + 1 entries, so a hostile or
    accidental huge iterator cannot force unbounded allocation.
    """
    if isinstance(value, Sized) and len(value) > cap:
        raise ValueError(f"At most {cap} {label} are allowed")
    cells = list(islice(iter(value), cap + 1))  # type: ignore[arg-type]
    if len(cells) > cap:
        raise ValueError(f"At most {cap} {label} are allowed")
    return cells


@dataclass(frozen=True)
class Level:
    """An immutable puzzle layout; mirror order determines orientation order."""

    width: int
    height: int
    emitter: Cell
    direction: str
    target: Cell
    walls: frozenset[Cell]
    mirrors: tuple[Cell, ...]

    def __post_init__(self) -> None:
        """Validate dimensions, direction, cell bounds, and disjointness.

        Boards are capped at 128 cells per dimension and 16,384 cells
        in total, and at most 18 mirrors are allowed, so exhaustive
        verification of any constructed level stays bounded.
        """
        _validate_dimensions(self.width, self.height)
        if not isinstance(self.direction, str) or self.direction not in _STEPS:
            raise ValueError("Direction must be N, E, S, or W")
        # Coerce to immutable containers so later mutation of a caller's
        # set/list (or exhaustion of an iterator) cannot corrupt the level.
        # Collection sizes are checked before materializing so oversized
        # inputs are rejected without first copying them.
        wall_cells = _bounded_cells(
            self.walls, self.width * self.height, "walls"
        )
        # Validate shape, type, and bounds before hashing any cell
        # into a set, so invalid coordinates (including huge ints)
        # never reach a hash table.
        for cell in wall_cells:
            if not isinstance(cell, tuple) or len(cell) != 2:
                raise ValueError("Each cell must be a coordinate pair")
            x, y = cell
            if type(x) is not int or type(y) is not int:
                raise ValueError("Coordinates must be integers")
            if not (0 <= x < self.width and 0 <= y < self.height):
                raise ValueError(f"Cell out of bounds: {cell}")
        object.__setattr__(self, "walls", frozenset(wall_cells))
        object.__setattr__(
            self,
            "mirrors",
            tuple(_bounded_cells(self.mirrors, _MAX_MIRRORS, "mirrors")),
        )

        occupied: set[Cell] = set()
        for cell in (self.emitter, self.target, *self.walls, *self.mirrors):
            if not isinstance(cell, tuple) or len(cell) != 2:
                raise ValueError("Each cell must be a coordinate pair")
            x, y = cell
            if type(x) is not int or type(y) is not int:
                raise ValueError("Coordinates must be integers")
            if not (0 <= x < self.width and 0 <= y < self.height):
                raise ValueError(f"Cell out of bounds: {cell}")
            if cell in occupied:
                raise ValueError(f"Overlapping cells: {cell}")
            occupied.add(cell)

    def to_dict(self) -> dict:
        """Return a deterministic, JSON-compatible representation."""
        return {
            "width": self.width,
            "height": self.height,
            "emitter": list(self.emitter),
            "direction": self.direction,
            "target": list(self.target),
            "walls": [list(cell) for cell in sorted(self.walls)],
            "mirrors": [list(cell) for cell in self.mirrors],
        }

    @classmethod
    def from_dict(cls, d: dict) -> Level:
        """Deserialize and validate a puzzle, preserving mirror order.

        Dimensions and collection sizes are validated before any cell
        is converted, so oversized untrusted input is rejected without
        processing it. Unknown extra keys are ignored for compatibility
        with wrapped level files; pack records are stricter (see
        read_pack). Coordinates must be genuine integers: bool, float,
        and string coordinates are rejected, as are duplicates,
        overlaps, and out-of-bounds cells.
        """
        if not isinstance(d, dict):
            raise ValueError("Level must be a dictionary")

        try:
            width, height = d["width"], d["height"]
            _validate_dimensions(width, height)

            def cell(value: object) -> Cell:
                if not isinstance(value, (list, tuple)) or len(value) != 2:
                    raise ValueError("Expected a coordinate pair")
                x, y = value
                if type(x) is not int or type(y) is not int:
                    raise ValueError("Coordinates must be integers")
                # Bounds before hashing: invalid coordinates never
                # reach the wall frozenset or occupied set.
                if not (0 <= x < width and 0 <= y < height):
                    raise ValueError(f"Cell out of bounds: {(x, y)}")
                return x, y
            if not isinstance(d["walls"], (list, tuple, set, frozenset)):
                raise ValueError("Walls must be a collection of cells")
            if not isinstance(d["mirrors"], (list, tuple)):
                raise ValueError("Mirrors must be an ordered sequence of cells")
            if len(d["mirrors"]) > _MAX_MIRRORS:
                raise ValueError(f"At most {_MAX_MIRRORS} mirrors are allowed")
            if len(d["walls"]) > width * height:
                raise ValueError(
                    f"At most {width * height} walls are allowed on a "
                    f"{width}x{height} board"
                )
            walls = frozenset(cell(v) for v in d["walls"])
            if len(walls) != len(d["walls"]):
                raise ValueError("Duplicate wall cells")
            return cls(
                width=width,
                height=height,
                emitter=cell(d["emitter"]),
                direction=d["direction"],
                target=cell(d["target"]),
                walls=walls,
                mirrors=tuple(cell(v) for v in d["mirrors"]),
            )
        except KeyError as exc:
            raise ValueError(f"Missing level field: {exc.args[0]}") from exc


def _walk(
    level: Level,
    orientations: Orientations,
    indices: dict[Cell, int],
    path: list[Cell] | None = None,
) -> tuple[str, int]:
    """Follow the beam, optionally recording its path."""
    x, y = level.emitter
    direction = level.direction
    dx, dy = _STEPS[direction]
    seen = {(level.emitter, direction)}
    bends = 0

    while True:
        x += dx
        y += dy
        if not (0 <= x < level.width and 0 <= y < level.height):
            return "edge", bends

        cell = (x, y)
        if cell in level.walls:
            return "wall", bends

        state = (cell, direction)
        if state in seen:
            return "loop", bends
        seen.add(state)

        if path is not None:
            path.append(cell)
        if cell == level.target:
            return "target", bends

        index = indices.get(cell)
        if index is not None:
            direction = _REFLECT[orientations[index]][direction]
            dx, dy = _STEPS[direction]
            bends += 1


def trace_beam(level: Level, orientations: Orientations) -> dict:
    """Trace one orientation assignment until target, wall, edge, or loop."""
    if not isinstance(level, Level):
        raise TypeError("level must be a Level instance")
    if not isinstance(orientations, Sequence):
        raise ValueError("orientations must be an ordered sequence")
    if len(orientations) != len(level.mirrors):
        raise ValueError("Expected one orientation per mirror")
    if any(o not in ("/", "\\") for o in orientations):
        raise ValueError("Mirror orientations must be '/' or '\\'")

    indices = {cell: i for i, cell in enumerate(level.mirrors)}
    path: list[Cell] = []
    reason, bends = _walk(level, orientations, indices, path)
    return {
        "hit_target": reason == "target",
        "path": path,
        "bends": bends,
        "loop": reason == "loop",
        "exit_reason": reason,
    }


def solve(level: Level, limit: int = 1000) -> dict:
    """Exhaustively count solutions, retaining at most limit assignments."""
    if not isinstance(level, Level):
        raise TypeError("level must be a Level instance")
    if type(limit) is not int or limit < 0:
        raise ValueError("limit must be a nonnegative integer")

    indices = {cell: i for i, cell in enumerate(level.mirrors)}
    solutions: list[Orientations] = []
    first_solution = None
    first_bends = None
    solution_count = 0
    states_checked = 0

    for orientations in product(("/", "\\"), repeat=len(level.mirrors)):
        states_checked += 1
        reason, bends = _walk(level, orientations, indices)
        if reason != "target":
            continue
        solution_count += 1
        if first_solution is None:
            first_solution = orientations
            first_bends = bends
        if len(solutions) < limit:
            solutions.append(orientations)

    return {
        "solution_count": solution_count,
        "solutions": solutions,
        "first_solution": first_solution,
        "bends": first_bends,
        "states_checked": states_checked,
    }


def _candidate(
    rng: random.Random, width: int, height: int, mirrors: int, walls: int
) -> Level | None:
    """Randomly grow a feasible beam route before placing the walls."""
    directions = [
        d for d, (dx, dy) in _STEPS.items()
        if (dx and width > 1) or (dy and height > 1)
    ]
    direction = rng.choice(directions)
    dx, dy = _STEPS[direction]
    x = (0 if dx > 0 else width - 1) if dx else rng.randrange(width)
    y = (0 if dy > 0 else height - 1) if dy else rng.randrange(height)
    emitter = (x, y)
    used = {emitter}
    stops: list[Cell] = []

    for i in range(mirrors + 1):
        choices: list[int] = []
        for sign in ((1,) if i == 0 else (1, -1)):
            room = width * height - len(used) - walls - (mirrors - i)
            distance = 0
            while room > 0:
                distance += sign
                nx, ny = x + dx * distance, y + dy * distance
                if not (0 <= nx < width and 0 <= ny < height):
                    break
                cell = (nx, ny)
                if cell == emitter or cell in stops:
                    break
                if cell not in used:
                    choices.append(distance)
                    room -= 1

        if not choices:
            return None
        distance = rng.choice(choices)
        sign = 1 if distance > 0 else -1
        for _ in range(abs(distance)):
            x += dx * sign
            y += dy * sign
            used.add((x, y))
        stops.append((x, y))
        dx, dy = dy, dx

    target = stops.pop()
    rng.shuffle(stops)
    available = [
        (x, y) for y in range(height) for x in range(width)
        if (x, y) not in used
    ]
    wall_cells = frozenset(rng.sample(available, walls))
    return Level(width, height, emitter, direction, target, wall_cells, tuple(stops))


def generate_level(
    rng: random.Random,
    width: int = 7,
    height: int = 7,
    mirrors: int = 6,
    walls: int = 4,
    min_bends: int = 2,
    max_attempts: int = 2000,
) -> tuple[Level, dict]:
    """Generate a randomly placed puzzle and prove uniqueness exhaustively."""
    if any(type(n) is not int for n in
           (width, height, mirrors, walls, min_bends, max_attempts)):
        raise ValueError("Generation parameters must be integers")
    _validate_dimensions(width, height)
    if not 0 <= mirrors <= _MAX_MIRRORS or walls < 0 or min_bends < 0:
        raise ValueError("Invalid mirror, wall, or minimum bend count")
    if min_bends > _MAX_BENDS:
        raise ValueError(
            f"min_bends must be at most {_MAX_BENDS}, the most bends "
            "any solution can have"
        )
    if not 1 <= max_attempts <= _MAX_ATTEMPTS:
        raise ValueError(
            f"max_attempts must be between 1 and {_MAX_ATTEMPTS}"
        )
    if walls > width * height or mirrors + walls + 2 > width * height:
        raise RuntimeError("Not enough cells for the requested layout")

    for attempt in range(1, max_attempts + 1):
        level = _candidate(rng, width, height, mirrors, walls)
        if level is None:
            continue
        result = solve(level, limit=1)
        if result["solution_count"] == 1 and result["bends"] >= min_bends:
            return level, {
                "solution_count": result["solution_count"],
                "bends": result["bends"],
                "attempts": attempt,
                "states_checked": result["states_checked"],
            }

    raise RuntimeError(f"No qualifying level found in {max_attempts} attempts")


def generate_batch(seed: int, count: int, **kw) -> list[dict]:
    """Generate a reproducible batch of serialized levels and proofs."""
    if type(count) is not int or count < 0:
        raise ValueError("count must be a nonnegative integer")
    if count > _MAX_BATCH_COUNT:
        raise ValueError(f"count must be at most {_MAX_BATCH_COUNT}")
    if type(seed) is int and not _MIN_SEED <= seed <= _MAX_SEED:
        raise ValueError("seed must fit in a signed 64-bit integer")
    rng = random.Random(seed)
    batch = []
    for _ in range(count):
        level, proof = generate_level(rng, **kw)
        batch.append({"level": level.to_dict(), "proof": proof})
    return batch


def benchmark(seed: int = 1, count: int = 50, **kw) -> dict:
    """Measure generation throughput, acceptance rate, and bend statistics."""
    start = time.perf_counter()
    batch = generate_batch(seed, count, **kw)
    elapsed = time.perf_counter() - start
    attempts = sum(item["proof"]["attempts"] for item in batch)
    bends = [item["proof"]["bends"] for item in batch]
    return {
        "count": count,
        "total_attempts": attempts,
        "acceptance_rate": count / attempts if attempts else 0.0,
        "bends_distribution": dict(sorted(Counter(bends).items())),
        "mean_bends": sum(bends) / count if count else 0.0,
        "elapsed_seconds": elapsed,
        "levels_per_second": count / elapsed if elapsed else 0.0,
    }


_ARROWS = {"N": "^", "E": ">", "S": "v", "W": "<"}


def render_level(
    level: Level, orientations: Orientations | None = None
) -> str:
    """Render a level as ASCII art.

    The emitter is drawn as an arrow in its firing direction, the target
    as ``T``, walls as ``#`` and mirrors as their orientation (``/`` or
    ``\\``), or ``?`` when no orientations are given. When orientations
    are given, cells the beam passes through are marked ``*``.
    """
    if not isinstance(level, Level):
        raise TypeError("level must be a Level instance")
    if orientations is not None:
        if not isinstance(orientations, Sequence):
            raise ValueError("orientations must be an ordered sequence")
        if len(orientations) != len(level.mirrors):
            raise ValueError("Expected one orientation per mirror")
        if any(o not in ("/", "\\") for o in orientations):
            raise ValueError("Mirror orientations must be '/' or '\\'")

    beam: set[Cell] = set()
    if orientations is not None:
        beam = set(trace_beam(level, orientations)["path"])

    mirror_index = {cell: i for i, cell in enumerate(level.mirrors)}
    rows = []
    for y in range(level.height):
        row = []
        for x in range(level.width):
            cell = (x, y)
            if cell == level.emitter:
                row.append(_ARROWS[level.direction])
            elif cell == level.target:
                row.append("T")
            elif cell in level.walls:
                row.append("#")
            elif cell in mirror_index:
                if orientations is None:
                    row.append("?")
                else:
                    row.append(orientations[mirror_index[cell]])
            elif cell in beam:
                row.append("*")
            else:
                row.append(".")
        rows.append(" ".join(row))
    return "\n".join(rows)


# ---------------------------------------------------------------------------
# Difficulty analysis
# ---------------------------------------------------------------------------

_DIFFICULTY_BANDS = ("easy", "medium", "hard", "expert")


def _difficulty(mirrors: int, near_misses: int) -> tuple[float, str]:
    """Calculate the normalized difficulty score and its corresponding band."""
    score = round(
        100.0 * (0.75 * mirrors + 0.25 * log2(1 + near_misses))
        / _MAX_MIRRORS,
        2,
    )
    band = _DIFFICULTY_BANDS[min(int(score // 25), 3)]
    return score, band


def analyze_level(level: Level) -> dict:
    """Exhaustively analyze a puzzle without retaining all assignments.

    Every one of the 2**n orientation assignments is examined. For a
    multi-solution puzzle, the reference solution is the first solution
    in the same enumeration order used by solve().

    Solution path length is the number of cells recorded by _walk(),
    including the target and repeated cell visits, but excluding the
    initial emitter position, blocking walls, and out-of-bounds steps.

    A near miss is a non-solving assignment whose recorded path length
    is at least the reference solution's path length. Looping assignments
    are eligible under the same rule.

    decoy_ratio = near_miss_count / number_of_non_solving_assignments

    The ratio is zero if there are no non-solving assignments. If there
    is no solution, path length and bends are None, near_miss_count and
    decoy_ratio are zero, and difficulty is undefined.

    Only uniquely solvable puzzles receive a difficulty score and band:

        score = 100 * (0.75*n + 0.25*log2(1 + near_miss_count)) / 18

    The denominator is the supported mirror limit. The mirror term
    represents the logarithmic size of the search space; the near-miss
    term rewards misleading alternatives without letting their exponential
    growth dominate the score. Both terms are monotone, and the score
    lies in [0, 100]. Scores are rounded to two decimal places.

    Bands: easy [0, 25), medium [25, 50), hard [50, 75), expert [75, 100].

    This is a structural heuristic, not a measured human solve-time model.
    """
    if not isinstance(level, Level):
        raise TypeError("level must be a Level instance")

    n = len(level.mirrors)
    indices = {cell: i for i, cell in enumerate(level.mirrors)}

    # Reuse the path buffer. Only the histogram of failed path lengths
    # needs to survive between assignments.
    path: list[Cell] = []
    failed_lengths: Counter[int] = Counter()
    solution_count = 0
    states_checked = 0
    solution_path_length: int | None = None
    solution_bends: int | None = None

    for orientations in product(("/", "\\"), repeat=n):
        path.clear()
        reason, bends = _walk(level, orientations, indices, path)
        states_checked += 1

        if reason == "target":
            solution_count += 1
            if solution_path_length is None:
                solution_path_length = len(path)
                solution_bends = bends
        else:
            failed_lengths[len(path)] += 1

    near_miss_count = 0
    if solution_path_length is not None:
        near_miss_count = sum(
            frequency
            for length, frequency in failed_lengths.items()
            if length >= solution_path_length
        )

    failures = states_checked - solution_count
    decoy_ratio = near_miss_count / failures if failures else 0.0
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
        "decoy_ratio": decoy_ratio,
        "difficulty_score": score,
        "difficulty_band": band,
    }


# ---------------------------------------------------------------------------
# Hints
# ---------------------------------------------------------------------------

def hint(level: Level, current: Sequence[str] | None = None) -> dict:
    """Reveal at most one correct mirror orientation.

    Mirror indices are zero-based. Selection follows the correct beam's
    path, not the possibly incorrect beam produced by current.

    When current is supplied, select the first incorrectly oriented
    mirror and report the total number of incorrect mirrors. When omitted,
    select the first mirror on the solution path; wrong_count is
    then None and all_correct is False (a mirror still needs setting).

    If all orientations are already correct, or there are no mirrors,
    mirror_index, cell, and orientation are None and all_correct is True.

    Raise ValueError for invalid orientations, an unsolvable puzzle, or
    a puzzle with multiple solutions.
    """
    if not isinstance(level, Level):
        raise TypeError("level must be a Level instance")

    supplied: Orientations | None = None
    if current is not None:
        if not isinstance(current, Sequence):
            raise ValueError("current must be an ordered orientation sequence")

        supplied = tuple(current)
        if len(supplied) != len(level.mirrors):
            raise ValueError("Expected one orientation per mirror")
        if any(o not in ("/", "\\") for o in supplied):
            raise ValueError("Mirror orientations must be '/' or '\\'")

    result = solve(level, limit=1)
    count = result["solution_count"]

    if count == 0:
        raise ValueError("Cannot provide a hint: the level is unsolvable")
    if count != 1:
        raise ValueError(
            f"Cannot provide a hint: the level has {count} solutions; "
            "exactly one is required"
        )

    solution: Orientations = result["first_solution"]
    wrong_count = (
        sum(actual != correct for actual, correct in zip(supplied, solution))
        if supplied is not None
        else None
    )

    if not solution or wrong_count == 0:
        return {
            "mirror_index": None,
            "cell": None,
            "orientation": None,
            "wrong_count": wrong_count,
            "all_correct": True,
        }

    indices = {cell: i for i, cell in enumerate(level.mirrors)}
    path = trace_beam(level, solution)["path"]

    for cell in path:
        index = indices.get(cell)
        if index is None:
            continue
        if supplied is not None and supplied[index] == solution[index]:
            continue

        return {
            "mirror_index": index,
            "cell": cell,
            "orientation": solution[index],
            "wrong_count": wrong_count,
            "all_correct": False,
        }

    # An unvisited mirror could be flipped without changing the solution,
    # contradicting uniqueness. Reaching here indicates an internal error.
    raise RuntimeError("Unique solution did not visit every required mirror")


# ---------------------------------------------------------------------------
# Level packs: format and validation
# ---------------------------------------------------------------------------

_PACK_FORMAT_VERSION = 1
_PACK_CREATED_BY = "puzzle-verifier/0.3.0"

# Keep effective generator defaults synchronized with generate_level().
_PACK_GENERATOR_DEFAULTS = {
    name: parameter.default
    for name, parameter in signature(generate_level).parameters.items()
    if name != "rng"
}

_PACK_MANIFEST_FIELDS = (
    "format_version",
    "seed",
    "count",
    "generator_params",
    "created_by",
)

_PACK_LEVEL_FIELDS = (
    "width",
    "height",
    "emitter",
    "direction",
    "target",
    "walls",
    "mirrors",
)

_PACK_PROOF_FIELDS = (
    "solution_count",
    "bends",
    "attempts",
    "states_checked",
)

_PACK_DIFFICULTY_FIELDS = (
    "solution_count",
    "unique",
    "mirrors",
    "states_checked",
    "solution_path_length",
    "bends",
    "near_miss_count",
    "decoy_ratio",
    "difficulty_score",
    "difficulty_band",
)


def _pack_fields(value: object, fields: tuple[str, ...], label: str) -> None:
    """Require an object with exactly the fields defined by the format."""
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")

    expected = set(fields)
    missing = expected.difference(value)
    unexpected = value.keys() - expected

    if missing:
        names = ", ".join(sorted(missing))
        raise ValueError(f"{label} is missing field(s): {names}")
    if unexpected:
        names = ", ".join(sorted(repr(key) for key in unexpected))
        raise ValueError(f"{label} has unexpected field(s): {names}")


def _pack_integer(
    value: object,
    label: str,
    minimum: int | None = None,
    maximum: int | None = None,
) -> None:
    """Validate an integer without accepting bool as an integer."""
    if type(value) is not int:
        raise ValueError(f"{label} must be an integer")
    if minimum is not None and value < minimum:
        raise ValueError(f"{label} must be at least {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{label} must be at most {maximum}")


def _pack_number(value: object, label: str, maximum: float) -> None:
    """Validate a finite, nonnegative number within a closed interval."""
    if type(value) not in (int, float) or not 0 <= value <= maximum:
        raise ValueError(f"{label} must be a finite number in [0, {maximum}]")


def _validate_pack_params(params: dict) -> None:
    """Validate effective generator parameters, including empty packs."""
    _pack_fields(
        params,
        tuple(_PACK_GENERATOR_DEFAULTS),
        "manifest.generator_params",
    )

    for name, value in params.items():
        minimum = 1 if name in ("width", "height", "max_attempts") else 0
        _pack_integer(value, f"generator_params.{name}", minimum)

    if params["mirrors"] > _MAX_MIRRORS:
        raise ValueError(f"At most {_MAX_MIRRORS} mirrors are allowed")
    _validate_dimensions(params["width"], params["height"])
    _pack_integer(
        params["min_bends"], "generator_params.min_bends", 0, _MAX_BENDS
    )
    _pack_integer(
        params["max_attempts"],
        "generator_params.max_attempts",
        1,
        _MAX_ATTEMPTS,
    )

    required = params["mirrors"] + params["walls"] + 2
    if required > params["width"] * params["height"]:
        raise ValueError("Not enough cells for the requested layout")


def _validate_pack_manifest(manifest: dict) -> None:
    """Validate a version-1 pack manifest without generating any levels."""
    _pack_fields(manifest, _PACK_MANIFEST_FIELDS, "manifest")

    version = manifest["format_version"]
    _pack_integer(version, "manifest.format_version")
    if version != _PACK_FORMAT_VERSION:
        raise ValueError(
            f"Unsupported pack format version {version}; "
            f"expected {_PACK_FORMAT_VERSION}"
        )

    _pack_integer(manifest["seed"], "manifest.seed")
    if not _MIN_SEED <= manifest["seed"] <= _MAX_SEED:
        raise ValueError("manifest.seed must fit in a signed 64-bit integer")
    _pack_integer(manifest["count"], "manifest.count", 0, _MAX_PACK_LEVELS)

    created_by = manifest["created_by"]
    if not isinstance(created_by, str) or not created_by.strip():
        raise ValueError("manifest.created_by must be a nonempty string")
    if len(created_by) > _MAX_CREATED_BY_CHARS:
        raise ValueError(
            f"manifest.created_by must be at most "
            f"{_MAX_CREATED_BY_CHARS} characters"
        )

    _validate_pack_params(manifest["generator_params"])


def _validate_pack_record(record: dict) -> Level:
    """Validate record structure and reconstruct its immutable layout.

    Validate the types and ranges of claims here, but leave checking
    their truth to verify_pack().
    """
    _pack_fields(record, ("level", "proof", "difficulty"), "record")

    layout = record["level"]
    _pack_fields(layout, _PACK_LEVEL_FIELDS, "level")

    for name in ("emitter", "target", "walls", "mirrors"):
        if not isinstance(layout[name], list):
            raise ValueError(f"level.{name} must be a JSON array")

    for name in ("walls", "mirrors"):
        if any(not isinstance(cell, list) for cell in layout[name]):
            raise ValueError(f"level.{name} must contain coordinate arrays")

    level = Level.from_dict(layout)

    # Claims are capped at physically possible values (at most 18
    # mirrors, hence at most 2**18 assignments and 72 bends; a beam
    # path visits at most 4 states per board cell). A claim beyond
    # these bounds is malformed, not merely incorrect.
    proof = record["proof"]
    _pack_fields(proof, _PACK_PROOF_FIELDS, "proof")
    for name in ("solution_count", "states_checked"):
        _pack_integer(proof[name], f"proof.{name}", 0, _MAX_CLAIM_STATES)
    _pack_integer(proof["attempts"], "proof.attempts", 1, _MAX_ATTEMPTS)
    if proof["bends"] is not None:
        _pack_integer(proof["bends"], "proof.bends", 0, _MAX_BENDS)

    difficulty = record["difficulty"]
    _pack_fields(difficulty, _PACK_DIFFICULTY_FIELDS, "difficulty")

    for name in ("solution_count", "states_checked", "near_miss_count"):
        _pack_integer(
            difficulty[name], f"difficulty.{name}", 0, _MAX_CLAIM_STATES
        )
    _pack_integer(
        difficulty["mirrors"], "difficulty.mirrors", 0, _MAX_MIRRORS
    )
    if difficulty["solution_path_length"] is not None:
        _pack_integer(
            difficulty["solution_path_length"],
            "difficulty.solution_path_length",
            0,
            4 * _MAX_BOARD_CELLS,
        )
    if difficulty["bends"] is not None:
        _pack_integer(difficulty["bends"], "difficulty.bends", 0, _MAX_BENDS)

    if type(difficulty["unique"]) is not bool:
        raise ValueError("difficulty.unique must be a boolean")

    _pack_number(difficulty["decoy_ratio"], "difficulty.decoy_ratio", 1.0)

    score = difficulty["difficulty_score"]
    if score is not None:
        _pack_number(score, "difficulty.difficulty_score", 100.0)

    band = difficulty["difficulty_band"]
    if band is not None and band not in _DIFFICULTY_BANDS:
        raise ValueError(
            "difficulty.difficulty_band must be easy, medium, hard, "
            "expert, or null"
        )

    return level


def _validate_pack(pack: dict) -> list[Level]:
    """Validate a complete pack and return its reconstructed layouts."""
    _pack_fields(pack, ("manifest", "levels"), "pack")
    _validate_pack_manifest(pack["manifest"])

    records = pack["levels"]
    if not isinstance(records, list):
        raise ValueError("pack.levels must be a JSON array")

    expected = pack["manifest"]["count"]
    if len(records) != expected:
        raise ValueError(
            f"Manifest declares {expected} levels, found {len(records)}"
        )

    layouts: list[Level] = []
    for index, record in enumerate(records):
        try:
            layouts.append(_validate_pack_record(record))
        except ValueError as exc:
            raise ValueError(f"levels[{index}]: {exc}") from exc

    return layouts


# ---------------------------------------------------------------------------
# Level packs: generation
# ---------------------------------------------------------------------------

def generate_pack(
    seed: int,
    count: int,
    *,
    created_by: str = _PACK_CREATED_BY,
    **gen_kw,
) -> dict:
    """Generate a deterministic, JSON-compatible level pack.

    The manifest records the seed, actual requested count, format version,
    creator version string, and all effective generate_level() parameters,
    including defaults.

    Level generation uses one seeded Random instance, matching the random
    stream used by generate_batch(). Each accepted level is independently
    analyzed for difficulty.

    No timestamps, timings, or environment-dependent metadata are added.
    An empty pack is valid. Generation failures propagate to the caller;
    a partial pack is never returned.
    """
    params = {**_PACK_GENERATOR_DEFAULTS, **gen_kw}
    manifest = {
        "format_version": _PACK_FORMAT_VERSION,
        "seed": seed,
        "count": count,
        "generator_params": params,
        "created_by": created_by,
    }
    _validate_pack_manifest(manifest)

    rng = random.Random(seed)
    records: list[dict] = []

    for _ in range(count):
        level, proof = generate_level(rng, **params)
        difficulty = analyze_level(level)

        # Never publish contradictory results from the two exhaustive
        # computations, even if a future implementation changes either one.
        if any(
            proof[name] != difficulty[name]
            for name in ("solution_count", "bends", "states_checked")
        ):
            raise RuntimeError("Generation proof disagrees with level analysis")

        records.append({
            "level": level.to_dict(),
            "proof": proof,
            "difficulty": difficulty,
        })

    return {"manifest": manifest, "levels": records}


# ---------------------------------------------------------------------------
# Level packs: serialization
# ---------------------------------------------------------------------------

def _pack_json(value: dict) -> str:
    """Encode one deterministic JSON object without a trailing newline."""
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


def _pack_object(pairs: list[tuple[str, object]]) -> dict:
    """Reject duplicate JSON keys instead of silently keeping the last."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _pack_constant(value: str) -> None:
    """Reject nonstandard JSON constants such as NaN and Infinity."""
    raise ValueError(f"Invalid JSON numeric constant: {value}")


def _decode_pack_json(text: str, source: str) -> dict:
    """Decode a JSON object with source-aware diagnostics."""
    try:
        value = json.loads(
            text,
            object_pairs_hook=_pack_object,
            parse_constant=_pack_constant,
        )
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"{source}: invalid JSON: {exc}") from exc

    if not isinstance(value, dict):
        raise ValueError(f"{source}: expected a JSON object")
    return value


def _pack_filename(number: int) -> str:
    """Return a one-based filename with a minimum of three digits."""
    return f"level-{number:03d}.json"


def _write_pack_object(path: Path, value: dict) -> None:
    """Write one JSON object using UTF-8 and canonical LF termination."""
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(_pack_json(value))
        stream.write("\n")


def write_pack(pack: dict, path: str | PathLike[str]) -> None:
    """Write a validated pack as JSONL or as a directory.

    A .jsonl destination contains the bare manifest on line one, followed
    by one complete level record per line.

    Other destinations are directories containing manifest.json and
    level-001.json, level-002.json, ... in generation order.

    JSONL files may be replaced. Directory destinations must be new or
    empty, preventing accidental deletion or mixing of existing files.

    Content is staged in the destination's parent directory before
    publication. Structural validation does not establish uniqueness;
    use verify_pack() for exhaustive verification.

    The serialized form must satisfy the same byte limits read_pack()
    enforces (64 KiB manifest, 1 MiB per record, 32 MiB total), so a
    pack written here can always be read back. Oversized packs raise
    ValueError before anything is published.
    """
    _validate_pack(pack)
    manifest_json = _pack_json(pack["manifest"])
    if len(manifest_json) > _MAX_MANIFEST_BYTES:
        raise ValueError(
            f"Serialized manifest exceeds the {_MAX_MANIFEST_BYTES}-byte "
            "limit for pack files"
        )
    record_json = [_pack_json(record) for record in pack["levels"]]
    for index, encoded in enumerate(record_json):
        if len(encoded) > _MAX_RECORD_BYTES:
            raise ValueError(
                f"levels[{index}]: serialized record exceeds the "
                f"{_MAX_RECORD_BYTES}-byte limit for pack records"
            )
    total_bytes = len(manifest_json) + sum(
        len(encoded) + 1 for encoded in record_json
    )
    if total_bytes > _MAX_PACK_BYTES:
        raise ValueError(
            f"Serialized pack exceeds the {_MAX_PACK_BYTES}-byte limit"
        )

    destination = Path(path)
    jsonl = destination.suffix.lower() == ".jsonl"

    if jsonl:
        if destination.is_dir():
            raise IsADirectoryError(
                f"JSONL destination is a directory: {destination}"
            )
        if destination.is_symlink() or (
            destination.exists() and not destination.is_file()
        ):
            raise FileExistsError(
                f"JSONL destination must be a regular file: {destination}"
            )
    elif destination.exists() or destination.is_symlink():
        if (
            destination.is_symlink()
            or not destination.is_dir()
            or any(destination.iterdir())
        ):
            raise FileExistsError(
                f"Pack directory must be new or empty: {destination}"
            )

    destination.parent.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(
        prefix=".puzzle-pack-",
        dir=destination.parent,
    ) as temporary:
        staged = Path(temporary) / "pack"

        if jsonl:
            with staged.open(
                "w", encoding="utf-8", newline="\n"
            ) as stream:
                stream.write(manifest_json)
                stream.write("\n")
                for encoded in record_json:
                    stream.write(encoded)
                    stream.write("\n")
        else:
            staged.mkdir()
            _write_pack_object(staged / "manifest.json", pack["manifest"])

            for number, record in enumerate(pack["levels"], start=1):
                _write_pack_object(
                    staged / _pack_filename(number),
                    record,
                )

        if jsonl:
            if destination.exists():
                # Preserve the replaced file's permission bits.
                staged.chmod(destination.stat().st_mode & 0o777)
            staged.replace(destination)
        elif destination.exists():
            # Existing empty directory (including "."): move staged
            # children in instead of removing the directory itself.
            for child in sorted(staged.iterdir()):
                child.replace(destination / child.name)
        else:
            staged.replace(destination)


def _read_pack_object(path: Path, max_bytes: int) -> tuple[dict, int]:
    """Read one bounded JSON object from a required pack file.

    Returns the object and the number of bytes read. The file size is
    checked before reading and the read itself is capped, so a file
    that grows between the check and the read is still bounded.
    """
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Missing or invalid pack file: {path}")
    if path.stat().st_size > max_bytes:
        raise ValueError(
            f"{path}: file exceeds the {max_bytes}-byte limit for "
            "pack files"
        )

    with path.open("rb") as stream:
        raw = stream.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError(
            f"{path}: file exceeds the {max_bytes}-byte limit for "
            "pack files"
        )
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path}: expected UTF-8 text") from exc

    return _decode_pack_json(text, str(path)), len(raw)


def _read_bounded_line(
    stream, limit: int, source: str
) -> tuple[bytes, int] | None:
    """Read one JSONL line of at most limit bytes, excluding terminator.

    Returns (line, consumed) where consumed counts the raw bytes read
    including the terminator, or None at end of file. Reading is
    capped at limit + 2 bytes (allowing a CRLF terminator), so an
    oversized line is rejected without allocating it in full. Exactly
    one LF or CRLF terminator is stripped; a further trailing CR
    means a blank CR-terminated line was present and is rejected.
    Bare-CR line endings are not supported.
    """
    raw = stream.readline(limit + 2)
    if not raw:
        return None
    line = raw
    if line.endswith(b"\r\n"):
        line = line[:-2]
    elif line.endswith(b"\n"):
        line = line[:-1]
    if line.endswith(b"\r"):
        raise ValueError(f"{source}: blank JSONL record")
    if len(line) > limit:
        raise ValueError(
            f"{source}: line exceeds the {limit}-byte limit for "
            "pack records"
        )
    return line, len(raw)


def _decode_pack_line(line: bytes, source: str) -> dict:
    """Decode one bounded JSONL line as UTF-8 JSON."""
    try:
        text = line.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{source}: expected UTF-8 text") from exc
    return _decode_pack_json(text, source)


def _read_pack_data(path: str | PathLike[str]) -> dict:
    """Read either storage representation before record validation.

    Untrusted packs are size-bounded at every level: the manifest, each
    record, and the pack as a whole have byte limits, checked before
    the corresponding content is allocated or parsed. Symlinked pack
    paths are rejected, as are symlinked files inside a pack directory.
    """
    source = Path(path)
    records: list[dict] = []

    if source.is_symlink():
        raise ValueError(f"Pack source must not be a symlink: {source}")

    if source.is_dir():
        manifest, total = _read_pack_object(
            source / "manifest.json", _MAX_MANIFEST_BYTES
        )
        _validate_pack_manifest(manifest)

        # Count actual files before iterating over a manifest-supplied
        # count. This also detects stale or extra level files. The
        # scan itself is capped so a directory with a huge number of
        # entries cannot force unbounded work.
        files: set[str] = set()
        entries = 0
        # os.scandir iterates lazily; Path.iterdir() may materialize
        # the whole listing before the entry cap can take effect.
        with os.scandir(source) as listing:
            for entry in listing:
                entries += 1
                if entries > _MAX_PACK_LEVELS + 64:
                    raise ValueError(
                        f"{source}: too many entries in pack directory "
                        f"(limit {_MAX_PACK_LEVELS + 64})"
                    )
                if entry.name.startswith("level-") and entry.name.endswith(
                    ".json"
                ):
                    files.add(entry.name)
        expected = manifest["count"]
        if len(files) != expected:
            raise ValueError(
                f"{source}: manifest declares {expected} levels, "
                f"found {len(files)} level files"
            )

        # Numeric order, rather than lexical sorting, also works for
        # packs containing more than 999 levels.
        for number in range(1, expected + 1):
            filename = _pack_filename(number)
            if filename not in files:
                raise ValueError(f"{source}: missing {filename}")
            record, size = _read_pack_object(
                source / filename,
                min(_MAX_RECORD_BYTES, _MAX_PACK_BYTES - total),
            )
            total += size
            # Validate before retaining, so malformed records are
            # rejected one at a time instead of accumulating.
            try:
                _validate_pack_record(record)
            except ValueError as exc:
                raise ValueError(
                    f"levels[{number - 1}]: {exc}"
                ) from exc
            records.append(record)

    else:
        if source.exists() and not source.is_file():
            raise ValueError(f"Pack source must be a regular file: {source}")
        if source.suffix.lower() != ".jsonl":
            raise ValueError(
                f"Expected a pack directory or .jsonl file: {source}"
            )

        with source.open("rb") as stream:
            first = _read_bounded_line(
                stream, _MAX_MANIFEST_BYTES, f"{source}:1"
            )
            if first is None or not first[0].strip():
                raise ValueError(f"{source}: missing manifest on line 1")

            first_line, total = first
            manifest = _decode_pack_line(first_line, f"{source}:1")
            _validate_pack_manifest(manifest)

            line_number = 1
            while True:
                line_number += 1
                result = _read_bounded_line(
                    stream, _MAX_RECORD_BYTES, f"{source}:{line_number}"
                )
                if result is None:
                    break
                line, consumed = result
                total += consumed
                if total > _MAX_PACK_BYTES:
                    raise ValueError(
                        f"{source}: pack exceeds the "
                        f"{_MAX_PACK_BYTES}-byte limit"
                    )
                if not line.strip():
                    raise ValueError(
                        f"{source}:{line_number}: blank JSONL record"
                    )
                if len(records) >= manifest["count"]:
                    raise ValueError(
                        f"{source}:{line_number}: more records than "
                        "declared in the manifest"
                    )
                record = _decode_pack_line(
                    line, f"{source}:{line_number}"
                )
                # Validate before retaining, so malformed records are
                # rejected one at a time instead of accumulating.
                try:
                    _validate_pack_record(record)
                except ValueError as exc:
                    raise ValueError(
                        f"levels[{len(records)}]: {exc}"
                    ) from exc
                records.append(record)

    return {"manifest": manifest, "levels": records}


def read_pack(path: str | PathLike[str]) -> dict:
    """Read and structurally validate a JSONL or directory pack.

    Returns the same JSON-compatible structure as generate_pack().
    Invalid format versions, malformed records, invalid layouts, missing
    files, duplicate JSON keys, and inconsistent counts are rejected.

    Stored proof and difficulty claims are not trusted or recomputed
    during reading. Call verify_pack() to check their correctness.

    Untrusted packs are resource-bounded: at most 1,000 levels, a
    64 KiB manifest, 1 MiB per level record, and 32 MiB per pack.
    Oversized input raises ValueError before it is fully read or
    parsed. Symlinked pack paths and files are rejected; ancestor
    directories of the given path are trusted (a symlinked parent is
    followed), and JSONL lines must end with LF or CRLF.
    """
    pack = _read_pack_data(path)
    _validate_pack(pack)
    return pack


# ---------------------------------------------------------------------------
# Level packs: exhaustive verification
# ---------------------------------------------------------------------------

def verify_pack(path_or_pack: str | PathLike[str] | dict) -> dict:
    """Exhaustively verify every level and check all reproducible claims.

    Accept a pack dictionary, a JSONL filename, or a pack directory.
    Malformed packs raise ValueError. Well-formed but incorrect claims
    produce per-level errors without stopping verification of later levels.

    Each result contains a zero-based index, recomputed analysis metrics,
    an ok flag, and a list of errors.

    Summary fields:
        count: number of verified levels.
        states_checked: total assignments actually examined.
        all_unique: whether every layout has exactly one solution.
        ok: whether every layout is unique and all checked claims agree.
        failures: zero-based indices of records whose ok flag is False.

    Empty packs have all_unique=True and ok=True.

    Generation attempts are historical metadata. Their allowed range is
    checked, but the exact attempt count and seed provenance are not
    certified by solving an already generated layout.

    Verification is resource-bounded: if the pack's levels would
    require examining more than 2**23 orientation assignments in
    total, or an estimated 2**33 beam steps on large boards,
    ValueError is raised before any level is analyzed. Split larger
    packs to verify them.
    """
    if isinstance(path_or_pack, dict):
        pack = path_or_pack
    elif isinstance(path_or_pack, (str, PathLike)):
        pack = _read_pack_data(path_or_pack)
    else:
        raise TypeError("Expected a pack dictionary or filesystem path")

    layouts = _validate_pack(pack)
    params = pack["manifest"]["generator_params"]

    # Bound total exhaustive work before analyzing anything, using the
    # reconstructed layouts rather than manifest claims.
    required_states = sum(1 << len(level.mirrors) for level in layouts)
    if required_states > _MAX_VERIFY_STATES:
        raise ValueError(
            f"Pack verification requires {required_states} orientation "
            f"assignments, exceeding the limit of {_MAX_VERIFY_STATES}; "
            "split the pack to verify it"
        )
    estimated_work = sum(
        (1 << len(level.mirrors))
        * (1 + (4 * len(level.mirrors) + 1) * max(level.width, level.height))
        for level in layouts
    )
    if estimated_work > _MAX_VERIFY_WORK:
        raise ValueError(
            f"Pack verification requires an estimated {estimated_work} "
            f"beam steps, exceeding the limit of {_MAX_VERIFY_WORK}; "
            "split the pack to verify it"
        )

    results: list[dict] = []
    failures: list[int] = []
    total_states = 0
    all_unique = True

    for index, (level, record) in enumerate(zip(layouts, pack["levels"])):
        actual = analyze_level(level)
        proof = record["proof"]
        stored = record["difficulty"]
        errors: list[str] = []

        total_states += actual["states_checked"]

        if not actual["unique"]:
            all_unique = False
            errors.append(
                f"Expected exactly one solution, found "
                f"{actual['solution_count']}"
            )

        # Compare against the manifest's effective generator constraints.
        layout_params = {
            "width": level.width,
            "height": level.height,
            "mirrors": len(level.mirrors),
            "walls": len(level.walls),
        }
        for name, observed in layout_params.items():
            expected = params[name]
            if observed != expected:
                errors.append(
                    f"generator_params.{name}: expected {expected}, "
                    f"found {observed}"
                )

        if (
            actual["bends"] is not None
            and actual["bends"] < params["min_bends"]
        ):
            errors.append(
                f"Minimum bends not met: expected at least "
                f"{params['min_bends']}, found {actual['bends']}"
            )

        if proof["attempts"] > params["max_attempts"]:
            errors.append(
                f"proof.attempts exceeds max_attempts: "
                f"{proof['attempts']} > {params['max_attempts']}"
            )

        for name in ("solution_count", "bends", "states_checked"):
            if proof[name] != actual[name]:
                errors.append(
                    f"proof.{name}: stored {proof[name]!r}, "
                    f"recomputed {actual[name]!r}"
                )

        # The canonical JSON float representation round-trips exactly,
        # so no tolerance is needed for these deterministic calculations.
        for name in _PACK_DIFFICULTY_FIELDS:
            if stored[name] != actual[name]:
                errors.append(
                    f"difficulty.{name}: stored {stored[name]!r}, "
                    f"recomputed {actual[name]!r}"
                )

        if errors:
            failures.append(index)

        results.append({
            "index": index,
            **actual,
            "ok": not errors,
            "errors": errors,
        })

    return {
        "count": len(results),
        "states_checked": total_states,
        "all_unique": all_unique,
        "ok": not failures,
        "failures": failures,
        "results": results,
    }
