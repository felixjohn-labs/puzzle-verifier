import io
import math
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from puzzle_verifier.__main__ import main
from puzzle_verifier.core import (
    Level,
    analyze_level,
    benchmark,
    generate_pack,
    hint,
    read_pack,
    verify_pack,
    write_pack,
    generate_batch,
    render_level,
    solve,
    trace_beam,
)


GENERATION_OPTIONS = {
    "seed": 42,
    "count": 3,
    "width": 5,
    "height": 5,
    "mirrors": 2,
    "walls": 0,
    "min_bends": 2,
}


def make_level(
    *,
    width=5,
    height=5,
    emitter=(0, 2),
    direction="E",
    target=(4, 2),
    walls=(),
    mirrors=(),
):
    return Level(
        width=width,
        height=height,
        emitter=emitter,
        direction=direction,
        target=target,
        walls=frozenset(walls),
        mirrors=tuple(mirrors),
    )


class TestTraceBeam(unittest.TestCase):
    def test_straight_beam_hits_target(self):
        level = make_level()
        result = trace_beam(level, ())

        self.assertTrue(result["hit_target"])
        self.assertFalse(result["loop"])
        self.assertEqual(result["exit_reason"], "target")
        self.assertEqual(result["bends"], 0)
        self.assertEqual(
            [tuple(cell) for cell in result["path"]],
            [(1, 2), (2, 2), (3, 2), (4, 2)],
        )

    def test_forward_slash_reflection(self):
        level = make_level(target=(2, 0), mirrors=((2, 2),))
        result = trace_beam(level, ("/",))

        self.assertTrue(result["hit_target"])
        self.assertFalse(result["loop"])
        self.assertEqual(result["exit_reason"], "target")
        self.assertEqual(result["bends"], 1)
        self.assertEqual(
            [tuple(cell) for cell in result["path"]],
            [(1, 2), (2, 2), (2, 1), (2, 0)],
        )

    def test_backslash_reflection(self):
        level = make_level(target=(2, 4), mirrors=((2, 2),))
        result = trace_beam(level, ("\\",))

        self.assertTrue(result["hit_target"])
        self.assertFalse(result["loop"])
        self.assertEqual(result["exit_reason"], "target")
        self.assertEqual(result["bends"], 1)
        self.assertEqual(
            [tuple(cell) for cell in result["path"]],
            [(1, 2), (2, 2), (2, 3), (2, 4)],
        )

    def test_wall_blocks_beam(self):
        level = make_level(walls=((2, 2),))
        result = trace_beam(level, ())

        self.assertFalse(result["hit_target"])
        self.assertFalse(result["loop"])
        self.assertEqual(result["exit_reason"], "wall")
        self.assertEqual(result["bends"], 0)
        self.assertNotIn(
            level.target, [tuple(cell) for cell in result["path"]]
        )

    def test_edge_exit(self):
        level = make_level(target=(4, 4))
        result = trace_beam(level, ())

        self.assertFalse(result["hit_target"])
        self.assertFalse(result["loop"])
        self.assertEqual(result["exit_reason"], "edge")
        self.assertEqual(result["bends"], 0)
        self.assertEqual(
            [tuple(cell) for cell in result["path"]],
            [(1, 2), (2, 2), (3, 2), (4, 2)],
        )

    def test_four_mirror_loop(self):
        # The emitter lies on the bottom side of the rectangle.
        # (2, 2) /  : E -> N
        # (2, 0) \  : N -> W
        # (0, 0) /  : W -> S
        # (0, 2) \  : S -> E
        # The beam then passes through the emitter heading east.
        level = make_level(
            emitter=(1, 2),
            direction="E",
            target=(4, 4),
            mirrors=((0, 0), (0, 2), (2, 0), (2, 2)),
        )
        result = trace_beam(level, ("/", "\\", "\\", "/"))

        self.assertTrue(result["loop"])
        self.assertFalse(result["hit_target"])
        self.assertEqual(result["exit_reason"], "loop")
        self.assertGreaterEqual(result["bends"], 4)

        path = {tuple(cell) for cell in result["path"]}
        for mirror in level.mirrors:
            self.assertIn(mirror, path)


class TestSolver(unittest.TestCase):
    def test_zero_solutions(self):
        level = make_level(target=(4, 4))
        result = solve(level)

        self.assertEqual(result["solution_count"], 0)
        self.assertEqual(result["solutions"], [])
        self.assertIsNone(result["first_solution"])
        self.assertEqual(result["states_checked"], 1)

    def test_multiple_solutions_with_off_path_mirror(self):
        level = make_level(mirrors=((1, 1),))
        result = solve(level)

        self.assertEqual(result["solution_count"], 2)
        self.assertEqual(len(result["solutions"]), 2)
        self.assertEqual(result["states_checked"], 2)
        self.assertIn(result["first_solution"], result["solutions"])

        for orientations in result["solutions"]:
            beam = trace_beam(level, orientations)
            self.assertTrue(beam["hit_target"])
            self.assertEqual(beam["bends"], 0)

    def test_unique_single_mirror_solution(self):
        level = make_level(target=(2, 0), mirrors=((2, 2),))
        result = solve(level)

        self.assertEqual(result["solution_count"], 1)
        self.assertEqual(len(result["solutions"]), 1)
        self.assertEqual(result["states_checked"], 2)
        self.assertEqual(result["bends"], 1)
        self.assertEqual(result["first_solution"], result["solutions"][0])

        beam = trace_beam(level, result["first_solution"])
        self.assertTrue(beam["hit_target"])

    def test_unique_generated_solution(self):
        options = dict(GENERATION_OPTIONS, count=1)
        batch = generate_batch(**options)
        level = Level.from_dict(batch[0]["level"])
        result = solve(level)

        self.assertEqual(result["solution_count"], 1)
        self.assertEqual(len(result["solutions"]), 1)
        self.assertIsNotNone(result["first_solution"])
        self.assertEqual(result["states_checked"], 2 ** len(level.mirrors))

        beam = trace_beam(level, result["first_solution"])
        self.assertTrue(beam["hit_target"])
        self.assertFalse(beam["loop"])
        self.assertEqual(beam["bends"], result["bends"])
        self.assertGreaterEqual(beam["bends"], options["min_bends"])


class TestGenerator(unittest.TestCase):
    def test_same_seed_is_deterministic(self):
        first = generate_batch(**GENERATION_OPTIONS)
        second = generate_batch(**GENERATION_OPTIONS)

        self.assertEqual(first, second)

    def test_generated_levels_are_all_unique(self):
        batch = generate_batch(**GENERATION_OPTIONS)
        self.assertEqual(len(batch), GENERATION_OPTIONS["count"])

        for index, entry in enumerate(batch):
            with self.subTest(index=index):
                level = Level.from_dict(entry["level"])
                proof = entry["proof"]
                result = solve(level)

                self.assertEqual(result["solution_count"], 1)
                self.assertEqual(proof["solution_count"], 1)
                self.assertEqual(proof["bends"], result["bends"])
                self.assertEqual(
                    proof["states_checked"], result["states_checked"]
                )
                self.assertEqual(
                    result["states_checked"], 2 ** len(level.mirrors)
                )
                self.assertGreaterEqual(proof["attempts"], 1)
                self.assertGreaterEqual(
                    result["bends"], GENERATION_OPTIONS["min_bends"]
                )

                beam = trace_beam(level, result["first_solution"])
                self.assertTrue(beam["hit_target"])
                self.assertFalse(beam["loop"])


class TestLevel(unittest.TestCase):
    def test_from_dict_roundtrip(self):
        level = make_level(
            target=(4, 4),
            walls=((1, 1), (3, 3)),
            mirrors=((2, 2), (2, 4)),
        )
        data = json.loads(json.dumps(level.to_dict()))
        restored = Level.from_dict(data)

        self.assertEqual(restored.to_dict(), level.to_dict())
        self.assertEqual(restored.width, level.width)
        self.assertEqual(restored.height, level.height)
        self.assertEqual(restored.emitter, level.emitter)
        self.assertEqual(restored.direction, level.direction)
        self.assertEqual(restored.target, level.target)
        self.assertEqual(restored.walls, level.walls)
        self.assertEqual(restored.mirrors, level.mirrors)

    def test_validation_rejects_wall_mirror_overlap(self):
        with self.assertRaises(ValueError):
            make_level(walls=((2, 2),), mirrors=((2, 2),))

    def test_validation_rejects_emitter_target_overlap(self):
        with self.assertRaises(ValueError):
            make_level(target=(0, 2))

    def test_validation_rejects_invalid_direction(self):
        with self.assertRaises(ValueError):
            make_level(direction="NE")

    def test_validation_rejects_too_many_mirrors(self):
        mirrors = tuple((x, y) for y in range(2) for x in range(10))
        with self.assertRaises(ValueError):
            make_level(
                width=10,
                height=5,
                emitter=(0, 2),
                target=(9, 2),
                mirrors=mirrors,
            )


class TestCLI(unittest.TestCase):
    def run_cli(self, argv):
        stdout = io.StringIO()
        stderr = io.StringIO()

        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = main(argv)

        return status, stdout.getvalue(), stderr.getvalue()

    def verify_json(self, data):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "level.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            return self.run_cli(["verify", str(path)])

    def test_verify_bare_level(self):
        level = make_level(target=(2, 0), mirrors=((2, 2),))
        status, stdout, stderr = self.verify_json(level.to_dict())

        self.assertEqual(status, 0)
        self.assertEqual(stderr, "")

        result = json.loads(stdout)
        self.assertEqual(
            set(result),
            {
                "solution_count",
                "unique",
                "bends",
                "states_checked",
                "first_solution",
            },
        )
        self.assertEqual(result["solution_count"], 1)
        self.assertIs(result["unique"], True)
        self.assertEqual(result["bends"], 1)
        self.assertEqual(result["states_checked"], 2)
        self.assertIsNotNone(result["first_solution"])

    def test_verify_wrapped_level(self):
        level = make_level(mirrors=((1, 1),))
        data = {"level": level.to_dict(), "proof": {"solution_count": 1}}
        status, stdout, stderr = self.verify_json(data)

        self.assertEqual(status, 0)
        self.assertEqual(stderr, "")

        result = json.loads(stdout)
        self.assertEqual(result["solution_count"], 2)
        self.assertIs(result["unique"], False)
        self.assertEqual(result["states_checked"], 2)

    def test_verify_unsolvable_level(self):
        level = make_level(target=(4, 4))
        status, stdout, stderr = self.verify_json(level.to_dict())

        self.assertEqual(status, 0)
        self.assertEqual(stderr, "")

        result = json.loads(stdout)
        self.assertEqual(result["solution_count"], 0)
        self.assertIs(result["unique"], False)
        self.assertIsNone(result["first_solution"])

    def test_generate_json_parses(self):
        status, stdout, stderr = self.run_cli(
            [
                "generate",
                "--seed", "42",
                "--count", "2",
                "--width", "5",
                "--height", "5",
                "--mirrors", "2",
                "--walls", "0",
                "--min-bends", "2",
            ]
        )

        self.assertEqual(status, 0)
        self.assertEqual(stderr, "")

        batch = json.loads(stdout)
        self.assertIsInstance(batch, list)
        self.assertEqual(len(batch), 2)

        for entry in batch:
            self.assertIn("level", entry)
            self.assertIn("proof", entry)
            level = Level.from_dict(entry["level"])
            self.assertEqual(level.width, 5)
            self.assertEqual(level.height, 5)
            self.assertEqual(len(level.mirrors), 2)
            self.assertEqual(len(level.walls), 0)
            self.assertEqual(entry["proof"]["solution_count"], 1)
            self.assertGreaterEqual(entry["proof"]["bends"], 2)

    def test_benchmark_json_parses(self):
        status, stdout, stderr = self.run_cli(
            [
                "benchmark",
                "--seed", "42",
                "--count", "2",
                "--width", "5",
                "--height", "5",
                "--mirrors", "2",
                "--walls", "0",
                "--min-bends", "2",
            ]
        )

        self.assertEqual(status, 0)
        self.assertEqual(stderr, "")

        stats = json.loads(stdout)
        self.assertEqual(stats["count"], 2)
        self.assertGreaterEqual(stats["total_attempts"], 2)
        self.assertIn("acceptance_rate", stats)
        self.assertIn("bends_distribution", stats)
        self.assertGreaterEqual(stats["mean_bends"], 2)
        self.assertGreaterEqual(stats["elapsed_seconds"], 0)
        self.assertIn("levels_per_second", stats)

    def test_verify_missing_file_returns_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.json"
            status, stdout, stderr = self.run_cli(["verify", str(path)])

        self.assertEqual(status, 2)
        self.assertEqual(stdout, "")
        self.assertTrue(stderr.strip())

    def test_verify_invalid_json_returns_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.json"
            path.write_text("{invalid json", encoding="utf-8")
            status, stdout, stderr = self.run_cli(["verify", str(path)])

        self.assertEqual(status, 2)
        self.assertEqual(stdout, "")
        self.assertTrue(stderr.strip())

    def test_verify_invalid_level_returns_error(self):
        data = make_level().to_dict()
        data["direction"] = "INVALID"
        status, stdout, stderr = self.verify_json(data)

        self.assertEqual(status, 2)
        self.assertEqual(stdout, "")
        self.assertTrue(stderr.strip())

    def test_invalid_argument_returns_error(self):
        status, stdout, stderr = self.run_cli(
            ["generate", "--count", "not-an-integer"]
        )

        self.assertEqual(status, 2)
        self.assertEqual(stdout, "")
        self.assertTrue(stderr.strip())

    def test_missing_subcommand_returns_error(self):
        status, stdout, stderr = self.run_cli([])

        self.assertEqual(status, 2)
        self.assertEqual(stdout, "")
        self.assertTrue(stderr.strip())


if __name__ == "__main__":
    unittest.main()


class TestRegressions(unittest.TestCase):
    def test_path_includes_emitter_revisit(self):
        level = Level(3, 3, (1, 1), "E", (1, 2), frozenset(), ((2, 1), (2, 0), (1, 0)))
        result = trace_beam(level, ("/", "\\", "/"))
        self.assertTrue(result["hit_target"])
        self.assertIn((1, 1), result["path"])

    def test_walls_coerced_immutable(self):
        walls = {(1, 0)}
        level = Level(3, 1, (0, 0), "E", (2, 0), walls, ())
        walls.add((2, 0))
        self.assertEqual(level.walls, frozenset({(1, 0)}))

    def test_iterator_walls_not_consumed(self):
        level = Level(3, 1, (0, 0), "E", (2, 0), iter([(1, 0)]), ())
        self.assertEqual(trace_beam(level, ())["exit_reason"], "wall")


class TestRender(unittest.TestCase):
    def test_render_without_orientations(self):
        level = make_level(target=(2, 0), walls=((4, 4),), mirrors=((2, 2),))
        art = render_level(level)
        rows = art.splitlines()
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[2].split()[0], ">")  # emitter firing east
        self.assertEqual(rows[0].split()[2], "T")
        self.assertEqual(rows[4].split()[4], "#")
        self.assertEqual(rows[2].split()[2], "?")

    def test_render_with_solution_marks_beam(self):
        level = make_level(target=(2, 0), mirrors=((2, 2),))
        art = render_level(level, ("/",))
        rows = [row.split() for row in art.splitlines()]
        self.assertEqual(rows[2][2], "/")
        self.assertEqual(rows[2][1], "*")
        self.assertEqual(rows[1][2], "*")

    def test_render_rejects_wrong_orientation_count(self):
        level = make_level(mirrors=((2, 2),))
        with self.assertRaises(ValueError):
            render_level(level, ())
        with self.assertRaises(ValueError):
            render_level(level, ("x",))


class TestExamples(unittest.TestCase):
    def test_all_example_levels_are_unique(self):
        examples = sorted(
            (Path(__file__).resolve().parent.parent / "examples").glob("*.json")
        )
        self.assertGreaterEqual(len(examples), 4)
        for path in examples:
            with self.subTest(path=path.name):
                level = Level.from_dict(json.loads(path.read_text()))
                result = solve(level)
                self.assertEqual(result["solution_count"], 1)
                self.assertEqual(
                    result["states_checked"], 2 ** len(level.mirrors)
                )


class TestEdgeCases(unittest.TestCase):
    def test_solve_limit_zero_counts_without_retaining(self):
        level = make_level(mirrors=((1, 1),))
        result = solve(level, limit=0)
        self.assertEqual(result["solution_count"], 2)
        self.assertEqual(result["solutions"], [])
        self.assertIsNotNone(result["first_solution"])

    def test_solve_rejects_negative_limit(self):
        with self.assertRaises(ValueError):
            solve(make_level(), limit=-1)

    def test_trace_rejects_bad_orientations(self):
        level = make_level(mirrors=((2, 2),))
        with self.assertRaises(ValueError):
            trace_beam(level, ())
        with self.assertRaises(ValueError):
            trace_beam(level, ("x",))

    def test_from_dict_missing_and_duplicate_fields(self):
        data = make_level(walls=((1, 1),)).to_dict()
        del data["target"]
        with self.assertRaises(ValueError):
            Level.from_dict(data)
        data = make_level().to_dict()
        data["walls"] = [[1, 1], [1, 1]]
        with self.assertRaises(ValueError):
            Level.from_dict(data)
        with self.assertRaises(ValueError):
            Level.from_dict([1, 2, 3])

    def test_generate_batch_count_zero(self):
        self.assertEqual(generate_batch(seed=1, count=0), [])
        with self.assertRaises(ValueError):
            generate_batch(seed=1, count=-1)

    def test_benchmark_count_zero(self):
        stats = benchmark(seed=1, count=0)
        self.assertEqual(stats["count"], 0)
        self.assertEqual(stats["mean_bends"], 0.0)

    def test_version_matches_pyproject(self):
        try:
            import tomllib
        except ModuleNotFoundError:
            self.skipTest("tomllib requires Python 3.11+")

        import puzzle_verifier

        root = Path(__file__).resolve().parent.parent
        with open(root / "pyproject.toml", "rb") as handle:
            declared = tomllib.load(handle)["project"]["version"]
        self.assertEqual(puzzle_verifier.__version__, declared)


class TestRenderCLI(unittest.TestCase):
    def run_cli(self, argv):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = main(argv)
        return status, stdout.getvalue(), stderr.getvalue()

    def test_render_example_with_solution(self):
        root = Path(__file__).resolve().parent.parent
        status, stdout, stderr = self.run_cli(
            ["render", "--solution", str(root / "examples" / "level-001.json")]
        )
        self.assertEqual(status, 0)
        self.assertEqual(stderr, "")
        self.assertIn("T", stdout)
        self.assertIn("*", stdout)

    def test_render_unsolvable_with_solution_errors(self):
        level = make_level(target=(4, 4))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "level.json"
            path.write_text(json.dumps(level.to_dict()), encoding="utf-8")
            status, stdout, stderr = self.run_cli(
                ["render", "--solution", str(path)]
            )
        self.assertEqual(status, 2)
        self.assertTrue(stderr.strip())

    def test_help_exits_zero(self):
        status, stdout, _ = self.run_cli(["--help"])
        self.assertEqual(status, 0)
        self.assertIn("generate", stdout)
        self.assertIn("render", stdout)


class TestAnalysisAndHints(unittest.TestCase):
    def setUp(self):
        self.one_mirror = make_level(
            emitter=(4, 3),
            direction="W",
            target=(1, 0),
            mirrors=((1, 3),),
        )

        # The beam encounters mirror 1 before mirror 0.
        # Solution: W -> N at (2, 3), then N -> E at (2, 1).
        # Orientations in mirror-index order are "/" and "\\".
        self.two_mirrors = make_level(
            emitter=(4, 3),
            direction="W",
            target=(4, 1),
            mirrors=((2, 1), (2, 3)),
        )

        self.unsolvable = make_level(target=(4, 4))
        self.multiple = make_level(mirrors=((1, 1),))

    def test_analyze_unique_level(self):
        result = analyze_level(self.one_mirror)

        self.assertTrue(
            {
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
            }.issubset(result)
        )
        self.assertEqual(result["solution_count"], 1)
        self.assertIs(result["unique"], True)
        self.assertEqual(result["mirrors"], 1)
        self.assertEqual(result["states_checked"], 2)
        self.assertEqual(result["bends"], 1)
        self.assertGreater(result["solution_path_length"], 0)

        # The wrong orientation sends the beam south, where it exits
        # sooner than the northbound solution reaches the target.
        self.assertEqual(result["near_miss_count"], 0)

    def test_analyze_unsolvable_level(self):
        result = analyze_level(self.unsolvable)

        self.assertEqual(result["solution_count"], 0)
        self.assertIs(result["unique"], False)
        self.assertEqual(result["mirrors"], 0)
        self.assertEqual(result["states_checked"], 1)
        self.assertIsNone(result["difficulty_score"])

    def test_analyze_multiple_solutions(self):
        # The mirror is off the straight beam path, so either orientation
        # solves the level.
        result = analyze_level(self.multiple)

        self.assertEqual(result["solution_count"], 2)
        self.assertIs(result["unique"], False)
        self.assertEqual(result["mirrors"], 1)
        self.assertEqual(result["states_checked"], 2)
        self.assertIsNone(result["difficulty_score"])

    def test_analyze_near_miss_includes_equal_length_path(self):
        result = analyze_level(self.two_mirrors)

        self.assertEqual(result["solution_count"], 1)
        self.assertIs(result["unique"], True)
        self.assertEqual(result["mirrors"], 2)
        self.assertEqual(result["states_checked"], 4)
        self.assertEqual(result["bends"], 2)

        # Two assignments turn south at the first encountered mirror
        # and exit early. Of the other two, one solves and one turns
        # west instead of east at (2, 1). The westbound beam travels
        # just as far across the board as the eastbound solution.
        self.assertEqual(result["near_miss_count"], 1)
        self.assertGreaterEqual(result["decoy_ratio"], 0)
        self.assertLessEqual(result["decoy_ratio"], 1)

    def test_analyze_agrees_with_exhaustive_solver(self):
        for level in (
            self.one_mirror,
            self.two_mirrors,
            self.unsolvable,
            self.multiple,
        ):
            with self.subTest(level=level):
                analysis = analyze_level(level)
                proof = solve(level)

                for key in ("solution_count", "states_checked"):
                    self.assertEqual(analysis[key], proof[key])
                self.assertEqual(
                    analysis["unique"], proof["solution_count"] == 1
                )

                self.assertEqual(analysis["mirrors"], len(level.mirrors))
                self.assertEqual(
                    analysis["states_checked"], 2 ** len(level.mirrors)
                )

    def test_difficulty_score_and_band_sanity(self):
        for level in (self.one_mirror, self.two_mirrors):
            with self.subTest(level=level):
                result = analyze_level(level)
                score = result["difficulty_score"]
                band = result["difficulty_band"]

                # The public contract does not specify a numeric scale
                # or enumerate the difficulty-band labels.
                self.assertIsInstance(score, (int, float))
                self.assertNotIsInstance(score, bool)
                self.assertTrue(math.isfinite(score))
                self.assertIsInstance(band, str)
                self.assertTrue(band.strip())

                self.assertGreaterEqual(result["near_miss_count"], 0)
                self.assertLessEqual(
                    result["near_miss_count"],
                    result["states_checked"] - result["solution_count"],
                )
                self.assertGreaterEqual(result["decoy_ratio"], 0)
                self.assertLessEqual(result["decoy_ratio"], 1)

    def test_difficulty_does_not_decrease_with_more_mirrors(self):
        # Both solutions travel six grid steps, and neither board has
        # a non-solving assignment as long as the solution.
        two_mirrors = make_level(
            emitter=(4, 3),
            direction="W",
            target=(0, 1),
            mirrors=((3, 1), (3, 3)),
        )

        simpler = analyze_level(self.one_mirror)
        harder = analyze_level(two_mirrors)

        self.assertIs(simpler["unique"], True)
        self.assertIs(harder["unique"], True)
        self.assertEqual(simpler["mirrors"], 1)
        self.assertEqual(harder["mirrors"], 2)
        self.assertEqual(
            simpler["solution_path_length"],
            harder["solution_path_length"],
        )
        self.assertEqual(simpler["near_miss_count"], 0)
        self.assertEqual(harder["near_miss_count"], 0)
        self.assertGreaterEqual(
            harder["difficulty_score"], simpler["difficulty_score"]
        )

    def test_analyze_is_deterministic(self):
        self.assertEqual(
            analyze_level(self.two_mirrors),
            analyze_level(self.two_mirrors),
        )

    def test_hint_without_current(self):
        result = hint(self.one_mirror)

        self.assertTrue(
            {
                "mirror_index",
                "cell",
                "orientation",
                "wrong_count",
                "all_correct",
            }.issubset(result)
        )
        self.assertEqual(result["mirror_index"], 0)
        self.assertEqual(tuple(result["cell"]), (1, 3))
        self.assertEqual(result["orientation"], "\\")
        self.assertIs(result["all_correct"], False)

    def test_hint_follows_solution_path_not_mirror_index_order(self):
        # Both mirrors are wrong. Mirror 1 is encountered first.
        result = hint(self.two_mirrors, current="\\/")

        self.assertEqual(result["wrong_count"], 2)
        self.assertIs(result["all_correct"], False)
        self.assertEqual(result["mirror_index"], 1)
        self.assertEqual(tuple(result["cell"]), (2, 3))
        self.assertEqual(result["orientation"], "\\")

    def test_hint_skips_correct_mirror_on_solution_path(self):
        # Mirror 1 is correct; mirror 0 still needs to be changed.
        result = hint(self.two_mirrors, current="\\\\")

        self.assertEqual(result["wrong_count"], 1)
        self.assertIs(result["all_correct"], False)
        self.assertEqual(result["mirror_index"], 0)
        self.assertEqual(tuple(result["cell"]), (2, 1))
        self.assertEqual(result["orientation"], "/")

    def test_hint_with_only_first_encountered_mirror_wrong(self):
        result = hint(self.two_mirrors, current="//")

        self.assertEqual(result["wrong_count"], 1)
        self.assertIs(result["all_correct"], False)
        self.assertEqual(result["mirror_index"], 1)
        self.assertEqual(tuple(result["cell"]), (2, 3))
        self.assertEqual(result["orientation"], "\\")

    def test_hint_all_correct(self):
        result = hint(self.two_mirrors, current="/\\")

        self.assertEqual(result["wrong_count"], 0)
        self.assertIsNone(result["mirror_index"])
        self.assertIs(result["all_correct"], True)

    def test_applying_hints_reaches_solution(self):
        current = list("\\/")

        for expected_wrong_count in (2, 1):
            result = hint(self.two_mirrors, current="".join(current))

            self.assertEqual(result["wrong_count"], expected_wrong_count)
            self.assertIs(result["all_correct"], False)

            index = result["mirror_index"]
            self.assertNotEqual(current[index], result["orientation"])
            current[index] = result["orientation"]

        result = hint(self.two_mirrors, current="".join(current))
        self.assertIs(result["all_correct"], True)
        self.assertEqual(result["wrong_count"], 0)
        self.assertIsNone(result["mirror_index"])
        self.assertTrue(
            trace_beam(self.two_mirrors, tuple(current))["hit_target"]
        )

    def test_hint_rejects_unsolvable_level(self):
        with self.assertRaises(ValueError):
            hint(self.unsolvable)

    def test_hint_rejects_multiple_solutions(self):
        with self.assertRaises(ValueError):
            hint(self.multiple)

        with self.assertRaises(ValueError):
            hint(self.multiple, current="/")


class TestPacksAndNewCLI(unittest.TestCase):
    def run_cli(self, args):
        stdout = io.StringIO()
        stderr = io.StringIO()

        with redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                status = main(args)
            except SystemExit as exc:
                status = exc.code

        return status, stdout.getvalue(), stderr.getvalue()

    def assert_valid_pack_report(self, report):
        self.assertTrue(
            {
                "count",
                "states_checked",
                "all_unique",
                "ok",
                "failures",
                "results",
            }.issubset(report)
        )
        self.assertEqual(report["count"], GENERATION_OPTIONS["count"])
        self.assertEqual(
            report["states_checked"],
            GENERATION_OPTIONS["count"]
            * (2 ** GENERATION_OPTIONS["mirrors"]),
        )
        self.assertIs(report["all_unique"], True)
        self.assertIs(report["ok"], True)
        self.assertEqual(report["failures"], [])
        self.assertEqual(len(report["results"]), report["count"])

    def assert_failed_indices(self, report, expected):
        self.assertIs(report["ok"], False)
        self.assertTrue(report["failures"])

        # Accept either bare failure indices or detailed failure records
        # containing an index; only the reported indices are contractual.
        indices = [
            failure["index"] if isinstance(failure, dict) else failure
            for failure in report["failures"]
        ]
        self.assertEqual(set(indices), set(expected))

    def read_jsonl_records(self, path):
        return [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def tamper_claim(self, path, index, claim):
        # Modify serialized claims without changing the underlying level
        # or relying on the in-memory representation of a pack.
        records = self.read_jsonl_records(path)
        record = records[index + 1]  # line 1 is the manifest

        if claim == "proof":
            proof = record["proof"]
            self.assertEqual(proof["solution_count"], 1)
            proof["solution_count"] += 1
        elif claim == "difficulty":
            # Locate the existing score claim rather than introducing
            # a new field that the verifier might legitimately ignore.
            difficulty = record.get(
                "difficulty", record.get("analysis", record)
            )
            if isinstance(difficulty, dict):
                key = (
                    "difficulty_score"
                    if "difficulty_score" in difficulty
                    else "score"
                )
                self.assertIn(key, difficulty)
                self.assertIsNotNone(difficulty[key])
                difficulty[key] += 1
            else:
                self.assertIsInstance(difficulty, (int, float))
                record["difficulty"] += 1
        else:
            self.fail("Unknown claim type: %r" % claim)

        path.write_text(
            "".join(json.dumps(record) + "\n" for record in records),
            encoding="utf-8",
        )

    def test_bundled_sample_pack_verifies(self):
        path = (
            Path(__file__).resolve().parent.parent
            / "examples"
            / "sample-pack.jsonl"
        )
        report = verify_pack(path)
        self.assertEqual(report["count"], 5)
        self.assertTrue(report["ok"])
        self.assertTrue(report["all_unique"])

    def test_generate_and_verify_pack_in_memory(self):
        pack = generate_pack(**GENERATION_OPTIONS)
        report = verify_pack(pack)

        self.assert_valid_pack_report(report)

    def test_pack_round_trip_jsonl_and_directory(self):
        pack = generate_pack(**GENERATION_OPTIONS)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original = root / "original.jsonl"
            write_pack(pack, original)

            expected_records = self.read_jsonl_records(original)
            # Manifest line plus one record per level.
            self.assertEqual(
                len(expected_records), GENERATION_OPTIONS["count"] + 1
            )

            for name in ("levels.jsonl", "levels"):
                with self.subTest(destination=name):
                    path = root / name
                    write_pack(pack, path)

                    if path.suffix == ".jsonl":
                        self.assertTrue(path.is_file())
                    else:
                        self.assertTrue(path.is_dir())

                    restored = read_pack(path)
                    self.assert_valid_pack_report(verify_pack(restored))
                    self.assert_valid_pack_report(verify_pack(path))

                    # Compare normalized JSON records to avoid depending
                    # on tuple/list differences introduced by JSON.
                    rewritten = root / "rewritten.jsonl"
                    write_pack(restored, rewritten)
                    self.assertEqual(
                        self.read_jsonl_records(rewritten),
                        expected_records,
                    )

    def test_verify_pack_detects_tampered_proof(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "levels.jsonl"
            write_pack(generate_pack(**GENERATION_OPTIONS), path)

            self.tamper_claim(path, 1, "proof")

            self.assert_failed_indices(verify_pack(path), [1])
            self.assert_failed_indices(verify_pack(read_pack(path)), [1])

    def test_verify_pack_detects_tampered_difficulty(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "levels.jsonl"
            write_pack(generate_pack(**GENERATION_OPTIONS), path)

            self.tamper_claim(path, 2, "difficulty")

            self.assert_failed_indices(verify_pack(path), [2])

    def test_verify_pack_reports_multiple_tampered_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "levels.jsonl"
            write_pack(generate_pack(**GENERATION_OPTIONS), path)

            self.tamper_claim(path, 0, "proof")
            self.tamper_claim(path, 2, "difficulty")

            report = verify_pack(path)
            self.assertEqual(report["count"], GENERATION_OPTIONS["count"])
            self.assert_failed_indices(report, [0, 2])

    def test_reject_malformed_jsonl_pack(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "broken.jsonl"
            path.write_text('{"level":\n', encoding="utf-8")

            with self.assertRaises(ValueError):
                read_pack(path)

            with self.assertRaises(ValueError):
                verify_pack(path)

    def test_reject_structurally_malformed_pack(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "broken.jsonl"

            for record in (None, 42, {"level": None}):
                with self.subTest(record=record):
                    path.write_text(
                        json.dumps(record) + "\n", encoding="utf-8"
                    )

                    with self.assertRaises(ValueError):
                        verify_pack(path)

    def test_reject_malformed_in_memory_pack(self):
        with self.assertRaises((TypeError, ValueError)):
            verify_pack([None])  # type: ignore[arg-type]

    def test_reject_malformed_record_after_valid_record(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "levels.jsonl"
            write_pack(generate_pack(**GENERATION_OPTIONS), path)

            with path.open("a", encoding="utf-8") as stream:
                stream.write("\n{not valid JSON}\n")

            with self.assertRaises(ValueError):
                read_pack(path)

            with self.assertRaises(ValueError):
                verify_pack(path)

    def test_cli_analyze(self):
        levels = (
            make_level(target=(2, 0), mirrors=((2, 2),)),
            make_level(target=(4, 4)),
            make_level(mirrors=((1, 1),)),
        )

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "level.json"

            for level in levels:
                with self.subTest(level=level):
                    path.write_text(
                        json.dumps(level.to_dict()), encoding="utf-8"
                    )
                    status, stdout, stderr = self.run_cli(
                        ["analyze", str(path)]
                    )

                    self.assertEqual(status, 0, stderr)
                    self.assertEqual(stderr, "")

                    result = json.loads(stdout)
                    expected = analyze_level(level)
                    for key, value in expected.items():
                        self.assertEqual(result[key], value)

    def test_cli_hint_without_current(self):
        level = make_level(target=(2, 0), mirrors=((2, 2),))

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "level.json"
            path.write_text(
                json.dumps(level.to_dict()), encoding="utf-8"
            )

            status, stdout, stderr = self.run_cli(["hint", str(path)])

            self.assertEqual(status, 0, stderr)
            self.assertEqual(stderr, "")

            result = json.loads(stdout)
            self.assertEqual(result["mirror_index"], 0)
            self.assertEqual(result["cell"], [2, 2])
            self.assertEqual(result["orientation"], "/")
            self.assertIs(result["all_correct"], False)

    def test_cli_hint_with_current(self):
        level = make_level(
            emitter=(4, 3),
            direction="W",
            target=(4, 1),
            mirrors=((2, 1), (2, 3)),
        )

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "level.json"
            path.write_text(
                json.dumps(level.to_dict()), encoding="utf-8"
            )

            for current, wrong_count, mirror_index in (
                ("\\/", 2, 1),
                ("\\\\", 1, 0),
                ("/\\", 0, None),
            ):
                with self.subTest(current=current):
                    status, stdout, stderr = self.run_cli(
                        ["hint", str(path), "--current", current]
                    )

                    self.assertEqual(status, 0, stderr)
                    self.assertEqual(stderr, "")

                    result = json.loads(stdout)
                    self.assertEqual(result["wrong_count"], wrong_count)
                    self.assertEqual(result["mirror_index"], mirror_index)
                    self.assertIs(result["all_correct"], wrong_count == 0)

                    # Normalize cells to their JSON representation.
                    expected = json.loads(
                        json.dumps(hint(level, current=current))
                    )
                    for key, value in expected.items():
                        self.assertEqual(result[key], value)

    def test_cli_pack_and_verify_pack(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            for name in ("levels.jsonl", "levels"):
                with self.subTest(destination=name):
                    path = root / name
                    status, stdout, stderr = self.run_cli(
                        [
                            "pack",
                            "--out", str(path),
                            "--seed", "42",
                            "--count", "3",
                            "--width", "5",
                            "--height", "5",
                            "--mirrors", "2",
                            "--walls", "0",
                            "--min-bends", "2",
                        ]
                    )

                    self.assertEqual(status, 0, stderr)
                    self.assertTrue(path.exists())
                    self.assert_valid_pack_report(verify_pack(path))

                    status, stdout, stderr = self.run_cli(
                        ["verify-pack", str(path)]
                    )

                    self.assertEqual(status, 0, stderr)
                    self.assertEqual(stderr, "")

                    summary = json.loads(stdout)
                    self.assertIs(summary["ok"], True)
                    self.assertEqual(summary["count"], 3)
                    self.assertIs(summary["all_unique"], True)
                    self.assertEqual(summary["states_checked"], 12)

                    status, stdout, stderr = self.run_cli(
                        ["verify-pack", str(path), "--full"]
                    )

                    self.assertEqual(status, 0, stderr)
                    self.assertEqual(stderr, "")
                    self.assert_valid_pack_report(json.loads(stdout))

    def test_cli_verify_pack_tampered_claim_exit_one(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "levels.jsonl"

            for claim in ("proof", "difficulty"):
                with self.subTest(claim=claim):
                    write_pack(generate_pack(**GENERATION_OPTIONS), path)
                    self.tamper_claim(path, 1, claim)

                    status, stdout, stderr = self.run_cli(
                        ["verify-pack", str(path), "--full"]
                    )

                    self.assertEqual(status, 1, stderr)
                    self.assert_failed_indices(json.loads(stdout), [1])

    def test_cli_verify_pack_malformed_input_exit_two(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "broken.jsonl"
            path.write_text("{not valid JSON}\n", encoding="utf-8")

            for extra_args in ([], ["--full"]):
                with self.subTest(extra_args=extra_args):
                    status, stdout, stderr = self.run_cli(
                        ["verify-pack", str(path)] + extra_args
                    )

                    self.assertEqual(status, 2)
