"""Equivalence tests: fast cube enumeration vs exhaustive core.

Every test compares ``fast_solve``/``fast_analyze_level`` against
``solve``/``analyze_level`` field by field (whole-dict equality), on
hand-built edge cases, seeded random levels across sizes and mirror
counts, generated uniquely-solvable levels, and the bundled examples.
"""

import json
import random
import unittest
from pathlib import Path

from puzzle_verifier.core import Level, analyze_level, generate_level, solve
from puzzle_verifier import fast as _fast
from puzzle_verifier.fast import (
    _enumerate_cubes,
    fast_analyze_level,
    fast_solve,
)

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
LIMITS = (0, 1, 2, 5, 1000)


def assert_equivalent(case: unittest.TestCase, level: Level) -> None:
    for limit in LIMITS:
        case.assertEqual(
            solve(level, limit=limit),
            fast_solve(level, limit=limit),
            f"limit={limit} level={level}",
        )
    case.assertEqual(
        analyze_level(level), fast_analyze_level(level), f"level={level}"
    )
    cubes = _enumerate_cubes(level)
    case.assertEqual(
        sum(1 << (len(level.mirrors) - c[3].bit_count()) for c in cubes),
        1 << len(level.mirrors),
        f"cube weights must partition 2^n, level={level}",
    )


def random_level(rng: random.Random, max_dim=10, max_mirrors=12) -> Level:
    width = rng.randint(1, max_dim)
    height = rng.randint(1, max_dim)
    if width * height < 2:
        width = 2
    cells = [(x, y) for x in range(width) for y in range(height)]
    rng.shuffle(cells)
    mirrors = rng.randint(0, min(max_mirrors, len(cells) - 2))
    walls = rng.randint(0, min(8, len(cells) - 2 - mirrors))
    return Level(
        width,
        height,
        cells[0],
        rng.choice("NESW"),
        cells[1],
        frozenset(cells[2:2 + walls]),
        tuple(cells[2 + walls:2 + walls + mirrors]),
    )


class TestFastEdgeCases(unittest.TestCase):
    def test_no_mirrors_straight_hit(self):
        assert_equivalent(self, Level(3, 1, (0, 0), "E", (2, 0),
                                      frozenset(), ()))

    def test_no_mirrors_wall_and_edge(self):
        assert_equivalent(self, Level(3, 1, (0, 0), "E", (2, 0),
                                      frozenset({(1, 0)}), ()))
        assert_equivalent(self, Level(3, 1, (0, 0), "W", (2, 0),
                                      frozenset(), ()))

    def test_single_mirror_unique(self):
        assert_equivalent(self, Level(3, 3, (0, 1), "E", (2, 0),
                                      frozenset(), ((2, 1),)))

    def test_off_path_mirrors_multiply_solutions(self):
        # Beam hits target directly; all 5 mirrors are free variables,
        # so all 32 assignments solve and product order is pure
        # lexicographic order of the free mirrors.
        level = Level(6, 3, (0, 1), "E", (5, 1), frozenset(),
                      ((0, 0), (1, 0), (2, 0), (3, 2), (4, 2)))
        assert_equivalent(self, level)
        result = fast_solve(level, limit=3)
        self.assertEqual(result["solution_count"], 32)
        self.assertEqual(result["solutions"][0], ("/",) * 5)
        self.assertEqual(result["solutions"][1],
                         ("/", "/", "/", "/", "\\"))
        self.assertEqual(result["bends"], 0)

    def test_weighted_loop_near_miss_boundary(self):
        # Genuine loop returning through the emitter in its initial
        # direction; the fifth mirror is free, so the loop cube
        # weighs two assignments.  Moving the target one cell makes
        # the loop path fall below the near-miss threshold.
        mirrors = ((3, 9), (3, 11), (0, 11), (0, 9), (1, 4))
        for target_y, length, near in ((1, 9, 2), (0, 10, 0)):
            with self.subTest(target_y=target_y):
                level = Level(4, 12, (2, 9), "E", (3, target_y),
                              frozenset(), mirrors)
                assert_equivalent(self, level)
                loops = [c for c in _enumerate_cubes(level)
                         if c[0] == _fast._LOOP]
                self.assertEqual(
                    loops, [(_fast._LOOP, 4, 9, 0b01111, 0b00101)])
                analysis = fast_analyze_level(level)
                self.assertEqual(analysis["solution_path_length"], length)
                self.assertEqual(analysis["near_miss_count"], near)
                self.assertEqual(analysis["decoy_ratio"], near / 16)

    def test_emitter_revisit_other_direction(self):
        # Beam re-enters the emitter travelling S (initial E): not a
        # loop; it continues to the target.
        level = Level(3, 3, (1, 1), "E", (1, 2), frozenset(),
                      ((2, 1), (2, 0), (1, 0)))
        assert_equivalent(self, level)
        self.assertEqual(fast_solve(level)["solution_count"], 1)
        self.assertEqual(
            fast_analyze_level(level)["solution_path_length"], 5)

    def test_revisited_mirror_counts_another_bend(self):
        # First solution enters mirror (2, 2) twice: four distinct
        # mirrors, five bends, path length 12.
        level = Level(5, 5, (0, 2), "E", (2, 4), frozenset(),
                      ((2, 2), (2, 0), (4, 0), (4, 2)))
        assert_equivalent(self, level)
        result = fast_solve(level, limit=0)
        self.assertEqual(result["solution_count"], 9)
        self.assertEqual(result["first_solution"],
                         ("/", "/", "\\", "/"))
        self.assertEqual(result["bends"], 5)
        analysis = fast_analyze_level(level)
        self.assertEqual(analysis["solution_path_length"], 12)
        self.assertEqual(analysis["bends"], 5)
        self.assertIn((_fast._TARGET, 5, 12, 0b1111, 0b0100),
                      _enumerate_cubes(level))

    def test_target_behind_mirror_and_wall_shadow(self):
        level = Level(5, 3, (0, 1), "E", (4, 1),
                      frozenset({(3, 0), (3, 2)}),
                      ((2, 1), (4, 0), (0, 0)))
        assert_equivalent(self, level)

    def test_one_cell_wide_corridors(self):
        assert_equivalent(self, Level(1, 6, (0, 0), "S", (0, 5),
                                      frozenset(), ()))
        assert_equivalent(self, Level(6, 1, (5, 0), "W", (0, 0),
                                      frozenset(), ()))
        assert_equivalent(self, Level(2, 2, (0, 0), "E", (1, 1),
                                      frozenset(), ((1, 0), (0, 1))))

    def test_limit_validation_matches_core(self):
        level = Level(3, 3, (0, 1), "E", (2, 0), frozenset(), ((2, 1),))
        for bad in (-1, 1.5, "3", True, None):
            with self.assertRaises(ValueError):
                fast_solve(level, limit=bad)
            with self.assertRaises(ValueError):
                solve(level, limit=bad)

    def test_solve_type_validation_matches_core(self):
        for bad in (None, "level", 42, object()):
            with self.assertRaises(TypeError):
                fast_solve(bad)
            with self.assertRaises(TypeError):
                solve(bad)
            # Type check precedes limit validation in both.
            with self.assertRaises(TypeError):
                fast_solve(bad, limit=-1)
            with self.assertRaises(TypeError):
                solve(bad, limit=-1)

    def test_analyze_type_validation_matches_core(self):
        for bad in (None, "level", 42, object()):
            with self.assertRaises(TypeError):
                fast_analyze_level(bad)
            with self.assertRaises(TypeError):
                analyze_level(bad)

    def test_mirror_encounter_order_differs_from_index_order(self):
        # Beam meets mirror 1 before mirror 0; the product-order
        # first solution lives in the later-discovered cube.
        level = Level(4, 4, (1, 2), "E", (0, 0), frozenset(),
                      ((3, 0), (3, 2), (3, 3), (0, 3)))
        assert_equivalent(self, level)
        result = fast_solve(level)
        self.assertEqual(result["solution_count"], 6)
        self.assertEqual(result["first_solution"],
                         ("/", "\\", "/", "\\"))
        self.assertEqual(result["bends"], 3)
        self.assertEqual(
            fast_analyze_level(level)["solution_path_length"], 9)
        # Two solution cubes with interleaving product-order ranks:
        # heap merge must interleave their streams exactly.
        self.assertEqual(
            fast_solve(level, limit=1000)["solutions"],
            solve(level, limit=1000)["solutions"])
        self.assertEqual(len(fast_solve(level)["solutions"]), 6)

    def test_large_sparse_board(self):
        level = Level(128, 128, (0, 0), "E", (5, 0), frozenset(),
                      ((3, 0), (3, 120), (120, 120)))
        assert_equivalent(self, level)

    def test_tuple_subclass_cells_delegate_to_core(self):
        class Point(tuple):
            def __eq__(self, other):
                return isinstance(other, Point) and tuple.__eq__(
                    self, other)

            __hash__ = tuple.__hash__

        level = Level(2, 1, (0, 0), "E", Point((1, 0)), frozenset(), ())
        self.assertEqual(fast_solve(level), solve(level))
        self.assertEqual(fast_analyze_level(level), analyze_level(level))

    def test_bundled_examples(self):
        for path in sorted(EXAMPLES.glob("level-*.json")):
            level = Level.from_dict(json.loads(path.read_text()))
            assert_equivalent(self, level)


class TestFastRandomEquivalence(unittest.TestCase):
    def test_random_small_levels(self):
        rng = random.Random(20261224)
        for _ in range(400):
            assert_equivalent(self, random_level(rng))

    def test_random_dense_mirrors(self):
        # Dense mirrors: beams bounce and revisit mirrors often.
        rng = random.Random(777)
        for _ in range(120):
            level = random_level(rng, max_dim=6, max_mirrors=14)
            assert_equivalent(self, level)

    def test_random_no_walls(self):
        rng = random.Random(31337)
        for _ in range(150):
            width = rng.randint(2, 8)
            height = rng.randint(2, 8)
            cells = [(x, y) for x in range(width) for y in range(height)]
            rng.shuffle(cells)
            mirrors = rng.randint(0, min(12, len(cells) - 2))
            level = Level(width, height, cells[0], rng.choice("NESW"),
                          cells[1], frozenset(),
                          tuple(cells[2:2 + mirrors]))
            assert_equivalent(self, level)

    def test_generated_unique_levels(self):
        rng = random.Random(4242)
        for width, mirrors, walls in ((7, 6, 4), (8, 8, 5), (9, 10, 6)):
            for _ in range(12):
                level, _proof = generate_level(
                    rng, width=width, height=width,
                    mirrors=mirrors, walls=walls)
                assert_equivalent(self, level)

    def test_many_solutions_heap_merge_order(self):
        # Target on the initial ray with mirrors scattered off it and
        # on it: solution cubes have different free-position sets.
        rng = random.Random(99)
        for _ in range(60):
            width, height = 9, 5
            cells = [(x, y) for x in range(width) for y in range(height)
                     if y != 2]
            rng.shuffle(cells)
            mirrors = tuple(cells[:10])
            level = Level(width, height, (0, 2), "E", (8, 2),
                          frozenset(), mirrors)
            assert_equivalent(self, level)
            self.assertEqual(fast_solve(level)["solution_count"], 1024)


if __name__ == "__main__":
    unittest.main()
