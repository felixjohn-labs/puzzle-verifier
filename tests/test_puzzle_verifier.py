import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from puzzle_verifier.__main__ import main
from puzzle_verifier.core import (
    Level,
    benchmark,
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
