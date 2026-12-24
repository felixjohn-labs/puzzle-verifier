"""Verification, exhaustive solving, and generation of laser-mirror puzzles."""

from __future__ import annotations

import random
import time
from collections import Counter
from dataclasses import dataclass
from itertools import product

__all__ = [
    "Level",
    "trace_beam",
    "solve",
    "generate_level",
    "generate_batch",
    "benchmark",
    "render_level",
]

Cell = tuple[int, int]
Orientations = tuple[str, ...]

_STEPS = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
_REFLECT = {
    "/": {"N": "E", "E": "N", "S": "W", "W": "S"},
    "\\": {"N": "W", "W": "N", "S": "E", "E": "S"},
}
_MAX_MIRRORS = 18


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
        """Validate dimensions, direction, cell bounds, and disjointness."""
        if any(type(n) is not int or n <= 0 for n in (self.width, self.height)):
            raise ValueError("Width and height must be positive integers")
        if not isinstance(self.direction, str) or self.direction not in _STEPS:
            raise ValueError("Direction must be N, E, S, or W")
        # Coerce to immutable containers so later mutation of a caller's
        # set/list (or exhaustion of an iterator) cannot corrupt the level.
        object.__setattr__(self, "walls", frozenset(self.walls))
        object.__setattr__(self, "mirrors", tuple(self.mirrors))
        if len(self.mirrors) > _MAX_MIRRORS:
            raise ValueError(f"At most {_MAX_MIRRORS} mirrors are allowed")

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
        """Deserialize and validate a puzzle, preserving mirror order."""
        if not isinstance(d, dict):
            raise ValueError("Level must be a dictionary")

        def cell(value: object) -> Cell:
            if not isinstance(value, (list, tuple)) or len(value) != 2:
                raise ValueError("Expected a coordinate pair")
            x, y = value
            if type(x) is not int or type(y) is not int:
                raise ValueError("Coordinates must be integers")
            return x, y

        try:
            if not isinstance(d["walls"], (list, tuple, set, frozenset)):
                raise ValueError("Walls must be a collection of cells")
            if not isinstance(d["mirrors"], (list, tuple)):
                raise ValueError("Mirrors must be an ordered sequence of cells")
            walls = frozenset(cell(v) for v in d["walls"])
            if len(walls) != len(d["walls"]):
                raise ValueError("Duplicate wall cells")
            return cls(
                width=d["width"],
                height=d["height"],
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
    if width <= 0 or height <= 0:
        raise ValueError("Dimensions must be positive")
    if not 0 <= mirrors <= _MAX_MIRRORS or walls < 0 or min_bends < 0:
        raise ValueError("Invalid mirror, wall, or minimum bend count")
    if mirrors + walls + 2 > width * height:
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
    if orientations is not None:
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
