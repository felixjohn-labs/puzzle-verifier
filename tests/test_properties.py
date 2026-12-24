"""Seeded property and fuzz tests.

Deterministic property checks (generated levels are uniquely
solvable, serialization round-trips, solver/analyzer/hint agreement)
and malformed-input fuzzing that must raise ValueError/TypeError
rather than crash or hang. No hypothesis; fixed seeds throughout.
"""

import json
import random
import tempfile
import unittest
from copy import deepcopy
from itertools import product
from pathlib import Path

from puzzle_verifier.core import (
    Level,
    analyze_level,
    generate_batch,
    generate_level,
    generate_pack,
    hint,
    read_pack,
    render_level,
    solve,
    trace_beam,
    verify_pack,
    write_pack,
)


GENERATION_CONFIGS = (
    dict(width=1, height=6, mirrors=0, walls=1, min_bends=0),
    dict(width=4, height=5, mirrors=1, walls=0, min_bends=1),
    dict(width=5, height=5, mirrors=2, walls=2, min_bends=2),
    dict(width=6, height=5, mirrors=3, walls=3, min_bends=2),
    dict(width=6, height=7, mirrors=4, walls=0, min_bends=4),
    dict(width=7, height=7, mirrors=6, walls=4, min_bends=3),
)

PACK_OPTIONS = dict(
    width=5,
    height=5,
    mirrors=2,
    walls=1,
    min_bends=2,
)

ORIENTATIONS = ("/", "\\")
ARROWS = {"N": "^", "E": ">", "S": "v", "W": "<"}
DIRECTIONS = tuple(ARROWS)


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


def generated_levels(seed, count=6):
    """Yield reproducible layouts covering each generation configuration."""
    rng = random.Random(seed)
    for config in GENERATION_CONFIGS:
        for _ in range(count):
            level, _ = generate_level(rng, **config)
            yield level


def staircase_level(n):
    """Build a unique staircase with a long wrong turn at the first mirror."""
    start_y = n + 1
    stops = [
        ((i + 1) // 2, start_y + i // 2)
        for i in range(1, n + 2)
    ]
    return make_level(
        width=stops[-1][0] + 1,
        height=stops[-1][1] + 1,
        emitter=(0, start_y),
        target=stops[-1],
        mirrors=stops[:-1],
    )


def random_bad_value(rng):
    """Return a small JSON-compatible value suitable for type mutations."""
    return rng.choice(
        (True, False, None, 1.5, -0.5, "", "invalid", "3", [], [1], {}, {"x": 1})
    )


def mutate_mapping(mapping, rng):
    """Delete, replace, or add a field in a nonempty mapping."""
    key = rng.choice(tuple(mapping))
    operation = rng.randrange(4)
    if operation == 0:
        del mapping[key]
    elif operation == 1:
        mapping[key] = random_bad_value(rng)
    elif operation == 2:
        mapping[key] = rng.randint(-2, 8)
    else:
        mapping["unexpected"] = random_bad_value(rng)


def mutate_level_dict(data, rng):
    """Apply one seeded mutation to a valid layout with walls and mirrors."""
    operation = rng.choice(
        (
            "delete",
            "wrong_type",
            "dimension",
            "coordinate",
            "coordinate_type",
            "cell_shape",
            "duplicate_wall",
            "duplicate_mirror",
            "overlap",
            "direction",
            "extra",
            "large_width",
            "collection",
            "valid_change",
        )
    )

    if operation == "delete":
        del data[rng.choice(tuple(data))]
    elif operation == "wrong_type":
        data[rng.choice(tuple(data))] = random_bad_value(rng)
    elif operation == "dimension":
        data[rng.choice(("width", "height"))] = rng.choice(
            (-10, -1, 0, 1, True, 2.0, "5", None, [], {})
        )
    elif operation in ("coordinate", "coordinate_type", "cell_shape"):
        cells = [
            data["emitter"],
            data["target"],
            *data["walls"],
            *data["mirrors"],
        ]
        cell = rng.choice(cells)
        axis = rng.randrange(2)
        if operation == "coordinate":
            bound = data["width"] if axis == 0 else data["height"]
            cell[axis] = rng.choice(
                (-10**30, -1, bound, bound + 1, 10**6, 10**30)
            )
        elif operation == "coordinate_type":
            cell[axis] = random_bad_value(rng)
        else:
            cell[:] = rng.choice(([], [1], [0, 1, 2], [[0], [1]]))
    elif operation == "duplicate_wall":
        data["walls"].append(rng.choice(data["walls"]).copy())
    elif operation == "duplicate_mirror":
        data["mirrors"].append(rng.choice(data["mirrors"]).copy())
    elif operation == "overlap":
        cells = [
            data["emitter"],
            data["target"],
            *data["walls"],
            *data["mirrors"],
        ]
        source, destination = rng.sample(cells, 2)
        destination[:] = source
    elif operation == "direction":
        data["direction"] = rng.choice(
            ("", "NE", "north", "e", " E", "?", None, True, [], {})
        )
    elif operation == "extra":
        data["extra_" + str(rng.randrange(10))] = random_bad_value(rng)
    elif operation == "large_width":
        # Deserialization and serialization do not allocate a board.
        data["width"] = 10**6
    elif operation == "collection":
        key = rng.choice(("walls", "mirrors"))
        index = rng.randrange(len(data[key]))
        data[key][index] = random_bad_value(rng)
    else:
        data["direction"] = rng.choice(DIRECTIONS)
        rng.shuffle(data["mirrors"])

    return operation


def mutate_pack_dict(pack, rng):
    """Mutate a small pack without introducing large search spaces."""
    manifest = pack["manifest"]
    params = manifest["generator_params"]
    records = pack["levels"]
    index = rng.randrange(len(records))
    record = records[index]

    operation = rng.choice(
        (
            "pack",
            "manifest",
            "count",
            "params",
            "record",
            "record_shape",
            "levels_shape",
            "remove_record",
            "append_record",
            "layout",
            "direction",
            "proof",
            "proof_claim",
            "difficulty",
            "difficulty_claim",
            "unique_claim",
            "multiple_claims",
            "constraint",
            "nonunique_layout",
            "unsolvable_layout",
            "metadata",
        )
    )

    if operation == "pack":
        mutate_mapping(pack, rng)
    elif operation == "manifest":
        mutate_mapping(manifest, rng)
    elif operation == "count":
        manifest["count"] = rng.choice(
            (-1, 0, 1, len(records) + 1, 6, None, True, 2.0, "2", [], {})
        )
    elif operation == "params":
        mutate_mapping(params, rng)
    elif operation == "record":
        mutate_mapping(record, rng)
    elif operation == "record_shape":
        records[index] = rng.choice(
            (None, False, 3, "record", [], {}, {"level": None})
        )
    elif operation == "levels_shape":
        pack["levels"] = rng.choice((None, {}, False, "levels", [None], []))
    elif operation == "remove_record":
        records.pop(index)
        if rng.randrange(2):
            manifest["count"] = len(records)
    elif operation == "append_record":
        records.append(deepcopy(record))
        if rng.randrange(2):
            manifest["count"] = len(records)
    elif operation == "layout":
        mutate_mapping(record["level"], rng)
    elif operation == "direction":
        record["level"]["direction"] = rng.choice(DIRECTIONS)
    elif operation == "proof":
        mutate_mapping(record["proof"], rng)
    elif operation == "proof_claim":
        key = rng.choice(("solution_count", "states_checked", "bends"))
        record["proof"][key] += rng.randint(1, 3)
    elif operation == "difficulty":
        mutate_mapping(record["difficulty"], rng)
    elif operation == "difficulty_claim":
        difficulty = record["difficulty"]
        key = rng.choice(
            (
                "solution_count",
                "states_checked",
                "mirrors",
                "bends",
                "near_miss_count",
                "solution_path_length",
                "difficulty_score",
                "difficulty_band",
                "decoy_ratio",
            )
        )
        if key == "difficulty_band":
            difficulty[key] = rng.choice(("easy", "medium", "hard", "expert"))
        elif key == "difficulty_score":
            difficulty[key] = rng.choice((0.0, 25.0, 50.0, 100.0))
        elif key == "decoy_ratio":
            difficulty[key] = rng.choice((0.0, 0.25, 0.75, 1.0))
        else:
            difficulty[key] += rng.randint(1, 3)
    elif operation == "unique_claim":
        record["difficulty"]["unique"] = False
    elif operation == "multiple_claims":
        record["proof"]["solution_count"] = 0
        records[(index + 1) % len(records)]["difficulty"]["unique"] = False
    elif operation == "constraint":
        key = rng.choice(("width", "height", "mirrors", "walls", "min_bends"))
        params[key] = rng.randint(0, 8)
    elif operation == "nonunique_layout":
        record["level"] = make_level(
            walls=((4, 4),),
            mirrors=((1, 1), (3, 3)),
        ).to_dict()
    elif operation == "unsolvable_layout":
        record["level"] = make_level(
            walls=((1, 2),),
            mirrors=((1, 1), (3, 3)),
        ).to_dict()
    else:
        manifest["seed"] = rng.randint(-8, 8)
        manifest["created_by"] = "property-test"

    return operation, index


class TestGenerationProperties(unittest.TestCase):
    def assert_generated_solution(self, level, proof, config):
        self.assertEqual(level.width, config["width"])
        self.assertEqual(level.height, config["height"])
        self.assertEqual(len(level.mirrors), config["mirrors"])
        self.assertEqual(len(level.walls), config["walls"])

        result = solve(level)
        self.assertEqual(result["solution_count"], 1)
        self.assertEqual(result["states_checked"], 2 ** config["mirrors"])
        self.assertGreaterEqual(result["bends"], config["min_bends"])
        self.assertIsNotNone(result["first_solution"])
        self.assertEqual(result["solutions"], [result["first_solution"]])

        for key in ("solution_count", "states_checked", "bends"):
            self.assertEqual(proof[key], result[key])

        beam = trace_beam(level, result["first_solution"])
        self.assertTrue(beam["hit_target"])
        self.assertEqual(beam["exit_reason"], "target")
        self.assertFalse(beam["loop"])
        self.assertEqual(beam["bends"], result["bends"])

    def test_generate_level_always_has_unique_verified_solution(self):
        """Every generated level has exactly one solution meeting its bend constraint."""
        for config in GENERATION_CONFIGS:
            for seed in range(32):
                with self.subTest(config=config, seed=seed):
                    level, proof = generate_level(random.Random(seed), **config)
                    self.assert_generated_solution(level, proof, config)

    def test_generate_batch_always_has_unique_verified_solutions(self):
        """Every record in each seeded batch independently verifies as unique."""
        for config in GENERATION_CONFIGS:
            for seed in range(12):
                batch = generate_batch(seed=seed, count=4, **config)
                self.assertEqual(len(batch), 4)
                for index, entry in enumerate(batch):
                    with self.subTest(config=config, seed=seed, index=index):
                        level = Level.from_dict(entry["level"])
                        self.assert_generated_solution(
                            level, entry["proof"], config
                        )

    def test_same_seed_produces_identical_batches(self):
        """A fixed seed and generation configuration reproduce all batch dictionaries."""
        for config in GENERATION_CONFIGS:
            for seed in (0, 1, 42, -17, 987654):
                with self.subTest(config=config, seed=seed):
                    first = generate_batch(seed=seed, count=5, **config)
                    second = generate_batch(seed=seed, count=5, **config)
                    self.assertEqual(first, second)

    def test_different_seeds_produce_different_layout_sequences(self):
        """Distinct fixed seeds yield different layout sequences on a varied board."""
        config = dict(
            width=7, height=8, mirrors=4, walls=5, min_bends=3
        )
        sequences = []
        for seed in (11, 29, 57, 103, 1009):
            batch = generate_batch(seed=seed, count=6, **config)
            layouts = [entry["level"] for entry in batch]
            self.assertNotIn(layouts, sequences)
            sequences.append(layouts)

    def test_generate_pack_is_deterministic(self):
        """Repeated pack generation reproduces the manifest, layouts, and claims."""
        for seed in (0, 23, 2024, -8):
            for count in (0, 1, 5):
                with self.subTest(seed=seed, count=count):
                    first = generate_pack(seed, count, **PACK_OPTIONS)
                    second = generate_pack(seed, count, **PACK_OPTIONS)
                    self.assertEqual(first, second)

                    batch = generate_batch(seed, count, **PACK_OPTIONS)
                    self.assertEqual(
                        [
                            {"level": record["level"], "proof": record["proof"]}
                            for record in first["levels"]
                        ],
                        batch,
                    )


class TestRoundTripProperties(unittest.TestCase):
    def test_generated_level_dict_and_json_round_trip(self):
        """Level identity, mirror order, and serialized data survive dict and JSON round trips."""
        for index, level in enumerate(generated_levels(3101, count=12)):
            with self.subTest(index=index):
                data = level.to_dict()
                restored = Level.from_dict(data)
                self.assertEqual(restored, level)
                self.assertEqual(restored.to_dict(), data)

                decoded = json.loads(json.dumps(data))
                self.assertEqual(decoded, data)
                restored_json = Level.from_dict(decoded)
                self.assertEqual(restored_json, level)
                self.assertEqual(restored_json.to_dict(), data)

    def test_pack_round_trip_jsonl_and_directory(self):
        """Both pack storage formats preserve complete packs and verification results."""
        for seed, count in ((0, 0), (5, 1), (42, 4), (2025, 7)):
            with self.subTest(seed=seed, count=count):
                pack = generate_pack(seed, count, **PACK_OPTIONS)
                original = deepcopy(pack)
                self.assertEqual(json.loads(json.dumps(pack)), pack)

                report = verify_pack(pack)
                self.assertTrue(report["ok"])
                self.assertTrue(report["all_unique"])
                self.assertEqual(report["failures"], [])
                self.assertEqual(report["count"], count)
                self.assertEqual(
                    report["states_checked"],
                    count * 2 ** PACK_OPTIONS["mirrors"],
                )

                with tempfile.TemporaryDirectory() as directory:
                    for name in ("levels.jsonl", "levels"):
                        with self.subTest(destination=name):
                            path = Path(directory) / name
                            write_pack(pack, path)
                            if name.endswith(".jsonl"):
                                self.assertTrue(path.is_file())
                            else:
                                self.assertTrue(path.is_dir())

                            restored = read_pack(path)
                            self.assertEqual(restored, original)
                            self.assertEqual(verify_pack(restored), report)
                            self.assertEqual(verify_pack(path), report)
                            self.assertEqual(pack, original)


class TestAnalysisProperties(unittest.TestCase):
    def assert_analysis_agrees(self, level):
        result = solve(level)
        analysis = analyze_level(level)

        for key in ("solution_count", "states_checked", "bends"):
            self.assertEqual(analysis[key], result[key])

        count = result["solution_count"]
        states = result["states_checked"]
        self.assertEqual(states, 2 ** len(level.mirrors))
        self.assertEqual(analysis["mirrors"], len(level.mirrors))
        self.assertIs(analysis["unique"], count == 1)

        near_misses = analysis["near_miss_count"]
        ratio = analysis["decoy_ratio"]
        self.assertGreaterEqual(near_misses, 0)
        self.assertLessEqual(near_misses + count, states)
        self.assertGreaterEqual(ratio, 0.0)
        self.assertLessEqual(ratio, 1.0)

        failures = states - count
        expected_ratio = near_misses / failures if failures else 0.0
        self.assertAlmostEqual(ratio, expected_ratio)

        if count:
            beam = trace_beam(level, result["first_solution"])
            self.assertTrue(beam["hit_target"])
            self.assertEqual(analysis["bends"], beam["bends"])
            self.assertEqual(
                analysis["solution_path_length"], len(beam["path"])
            )
        else:
            self.assertIsNone(analysis["solution_path_length"])
            self.assertIsNone(analysis["bends"])
            self.assertEqual(near_misses, 0)
            self.assertEqual(ratio, 0.0)

        score = analysis["difficulty_score"]
        band = analysis["difficulty_band"]
        if count == 1:
            self.assertIsInstance(score, (int, float))
            self.assertNotIsInstance(score, bool)
            self.assertGreaterEqual(score, 0)
            self.assertLessEqual(score, 100)
            if score < 25:
                expected_band = "easy"
            elif score < 50:
                expected_band = "medium"
            elif score < 75:
                expected_band = "hard"
            else:
                expected_band = "expert"
            self.assertEqual(band, expected_band)
        else:
            self.assertIsNone(score)
            self.assertIsNone(band)

        return analysis

    def test_analyzer_agrees_with_solver_on_generated_levels(self):
        """Generated levels have matching solver and analyzer metrics and valid difficulty."""
        for index, level in enumerate(generated_levels(4101, count=10)):
            with self.subTest(index=index):
                analysis = self.assert_analysis_agrees(level)
                self.assertTrue(analysis["unique"])

    def test_analyzer_agrees_on_multi_and_zero_solution_levels(self):
        """Nonunique and unsolvable layouts have matching counts and no difficulty rating."""
        cases = (
            (make_level(mirrors=((1, 1),)), 2),
            (make_level(mirrors=((1, 1), (3, 3))), 4),
            (
                make_level(
                    target=(2, 0),
                    mirrors=((2, 2), (4, 4)),
                ),
                2,
            ),
            (make_level(target=(4, 4)), 0),
            (
                make_level(
                    walls=((1, 2),),
                    mirrors=((2, 2), (3, 3)),
                ),
                0,
            ),
            (
                make_level(
                    target=(4, 4),
                    mirrors=((2, 2),),
                ),
                0,
            ),
        )
        for level, expected_count in cases:
            with self.subTest(level=level):
                analysis = self.assert_analysis_agrees(level)
                self.assertEqual(analysis["solution_count"], expected_count)
                self.assertFalse(analysis["unique"])

    def test_difficulty_band_thresholds_across_search_sizes(self):
        """Unique staircases spanning all four difficulty bands obey the score thresholds."""
        for mirrors, expected_band in (
            (4, "easy"),
            (6, "medium"),
            (10, "hard"),
            (14, "expert"),
        ):
            with self.subTest(mirrors=mirrors):
                analysis = self.assert_analysis_agrees(
                    staircase_level(mirrors)
                )
                self.assertTrue(analysis["unique"])
                self.assertEqual(analysis["difficulty_band"], expected_band)

    def test_near_misses_match_independent_path_recount(self):
        """Near misses count exactly the failed traces at least as long as the reference."""
        for index, level in enumerate(generated_levels(4102, count=4)):
            with self.subTest(index=index):
                result = solve(level)
                reference = trace_beam(level, result["first_solution"])
                reference_length = len(reference["path"])
                near_misses = 0
                for orientations in product(
                    ORIENTATIONS, repeat=len(level.mirrors)
                ):
                    beam = trace_beam(level, orientations)
                    if (
                        not beam["hit_target"]
                        and len(beam["path"]) >= reference_length
                    ):
                        near_misses += 1

                analysis = analyze_level(level)
                self.assertEqual(analysis["near_miss_count"], near_misses)


class TestHintProperties(unittest.TestCase):
    def test_hints_converge_from_slashes_and_flipped_solution(self):
        """Each hint corrects exactly one wrong mirror and reaches the unique solution in at most n steps."""
        for index, level in enumerate(generated_levels(5101, count=8)):
            result = solve(level)
            self.assertEqual(result["solution_count"], 1)
            solution = result["first_solution"]
            n = len(level.mirrors)
            flipped = tuple("\\" if value == "/" else "/" for value in solution)

            for start_name, start in (
                ("slashes", ("/",) * n),
                ("flipped", flipped),
            ):
                with self.subTest(index=index, start=start_name):
                    current = list(start)
                    initial_wrong = sum(
                        actual != correct
                        for actual, correct in zip(current, solution)
                    )
                    previous_wrong = None
                    steps = 0

                    for _ in range(n + 1):
                        advice = hint(level, current=tuple(current))
                        actual_wrong = sum(
                            actual != correct
                            for actual, correct in zip(current, solution)
                        )
                        self.assertEqual(advice["wrong_count"], actual_wrong)
                        if previous_wrong is not None:
                            self.assertEqual(
                                advice["wrong_count"], previous_wrong - 1
                            )

                        self.assertIs(advice["all_correct"], actual_wrong == 0)
                        if advice["all_correct"]:
                            self.assertIsNone(advice["mirror_index"])
                            self.assertIsNone(advice["orientation"])
                            self.assertIsNone(advice["cell"])
                            break

                        self.assertLess(steps, n)
                        mirror_index = advice["mirror_index"]
                        self.assertIs(type(mirror_index), int)
                        self.assertIn(mirror_index, range(n))
                        self.assertEqual(
                            tuple(advice["cell"]), level.mirrors[mirror_index]
                        )
                        self.assertEqual(
                            advice["orientation"], solution[mirror_index]
                        )
                        self.assertNotEqual(
                            current[mirror_index], advice["orientation"]
                        )

                        previous_wrong = advice["wrong_count"]
                        current[mirror_index] = advice["orientation"]
                        steps += 1
                    else:
                        self.fail("Hints did not converge within the mirror count")

                    self.assertLessEqual(steps, n)
                    self.assertEqual(steps, initial_wrong)
                    self.assertEqual(tuple(current), solution)
                    self.assertTrue(
                        trace_beam(level, tuple(current))["hit_target"]
                    )


class TestTraceProperties(unittest.TestCase):
    def assert_trace_invariants(self, level, orientations):
        beam = trace_beam(level, orientations)
        path = [tuple(cell) for cell in beam["path"]]
        reason = beam["exit_reason"]

        self.assertIn(reason, ("edge", "wall", "target", "loop"))
        self.assertIs(beam["hit_target"], reason == "target")
        self.assertIs(
            beam["hit_target"], bool(path) and path[-1] == level.target
        )
        self.assertIs(beam["loop"], reason == "loop")
        self.assertLessEqual(len(path), 4 * level.width * level.height)

        previous = level.emitter
        for cell in path:
            x, y = cell
            self.assertTrue(0 <= x < level.width)
            self.assertTrue(0 <= y < level.height)
            self.assertNotIn(cell, level.walls)
            self.assertEqual(
                abs(x - previous[0]) + abs(y - previous[1]), 1
            )
            previous = cell

        # Count visits, not distinct cells: a mirror may be entered twice.
        mirror_cells = set(level.mirrors)
        self.assertEqual(
            beam["bends"], sum(cell in mirror_cells for cell in path)
        )
        self.assertLessEqual(beam["bends"], len(path))

    def test_random_orientation_trace_invariants(self):
        """Random assignments produce bounded, adjacent, unobstructed paths with consistent exit flags and bends."""
        rng = random.Random(6101)
        for index, level in enumerate(generated_levels(6102, count=10)):
            for trial in range(20):
                orientations = tuple(
                    rng.choice(ORIENTATIONS) for _ in level.mirrors
                )
                with self.subTest(index=index, trial=trial):
                    self.assert_trace_invariants(level, orientations)

            with self.subTest(index=index, assignment="solution"):
                self.assert_trace_invariants(
                    level, solve(level)["first_solution"]
                )

    def test_trace_invariants_with_revisits_loops_and_empty_paths(self):
        """Trace invariants allow repeated mirror or emitter visits, loops, and immediate exits."""
        cases = (
            (
                make_level(
                    emitter=(1, 2),
                    target=(4, 4),
                    mirrors=((0, 0), (0, 2), (2, 0), (2, 2)),
                ),
                ("/", "\\", "\\", "/"),
                "loop",
            ),
            (
                make_level(
                    target=(2, 4),
                    mirrors=((2, 2), (2, 0), (4, 0), (4, 2)),
                ),
                ("/", "/", "\\", "/"),
                "target",
            ),
            (
                make_level(
                    width=3,
                    height=3,
                    emitter=(1, 1),
                    target=(1, 2),
                    mirrors=((2, 1), (2, 0), (1, 0)),
                ),
                ("/", "\\", "/"),
                "target",
            ),
            (make_level(direction="W"), (), "edge"),
            (make_level(walls=((1, 2),)), (), "wall"),
        )
        for level, orientations, expected_reason in cases:
            with self.subTest(level=level):
                self.assert_trace_invariants(level, orientations)
                beam = trace_beam(level, orientations)
                self.assertEqual(beam["exit_reason"], expected_reason)


class TestMalformedLevelProperties(unittest.TestCase):
    def assert_consistent_level(self, level):
        self.assertIsInstance(level, Level)
        self.assertIs(type(level.width), int)
        self.assertIs(type(level.height), int)
        self.assertGreater(level.width, 0)
        self.assertGreater(level.height, 0)
        self.assertIn(level.direction, DIRECTIONS)
        self.assertIsInstance(level.walls, frozenset)
        self.assertIsInstance(level.mirrors, tuple)
        self.assertLessEqual(len(level.mirrors), 18)

        cells = (
            level.emitter,
            level.target,
            *level.walls,
            *level.mirrors,
        )
        self.assertEqual(len(cells), len(set(cells)))
        for cell in cells:
            self.assertIsInstance(cell, tuple)
            self.assertEqual(len(cell), 2)
            x, y = cell
            self.assertIs(type(x), int)
            self.assertIs(type(y), int)
            self.assertTrue(0 <= x < level.width)
            self.assertTrue(0 <= y < level.height)

        data = level.to_dict()
        restored = Level.from_dict(data)
        self.assertEqual(restored, level)
        self.assertEqual(restored.to_dict(), data)
        self.assertEqual(Level.from_dict(json.loads(json.dumps(data))), level)

    def test_fuzz_malformed_level_dicts(self):
        """Mutated level dictionaries either raise ValueError or produce consistent round-trippable levels."""
        rng = random.Random(7101)
        original = make_level(
            width=6,
            height=5,
            target=(5, 4),
            walls=((1, 0), (3, 1), (5, 3)),
            mirrors=((2, 2), (2, 4), (4, 4)),
        ).to_dict()

        for iteration in range(4000):
            data = deepcopy(original)
            operation = mutate_level_dict(data, rng)
            with self.subTest(iteration=iteration, operation=operation):
                try:
                    level = Level.from_dict(data)
                except ValueError:
                    continue

                # A large accepted dimension must never trigger board
                # allocation, rendering, or solving in this fuzz test.
                self.assert_consistent_level(level)

    def test_non_dictionary_level_inputs_raise_value_error(self):
        """Non-dictionary inputs are rejected with ValueError rather than incidental exceptions."""
        for value in (
            None,
            True,
            False,
            0,
            1.5,
            "level",
            [],
            [1, 2],
            (),
            set(),
        ):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    Level.from_dict(value)


class TestMalformedPackProperties(unittest.TestCase):
    def assert_consistent_report(self, pack, report):
        self.assertIsInstance(report, dict)
        count = report["count"]
        results = report["results"]
        failures = report["failures"]

        self.assertIs(type(count), int)
        self.assertGreaterEqual(count, 0)
        self.assertEqual(count, len(pack["levels"]))
        self.assertEqual(count, pack["manifest"]["count"])
        self.assertEqual(count, len(results))
        self.assertIsInstance(failures, list)
        self.assertTrue(all(type(index) is int for index in failures))
        self.assertTrue(set(failures).issubset(range(count)))
        self.assertEqual(len(failures), len(set(failures)))
        self.assertIs(report["ok"], not failures)

        expected_failures = []
        total_states = 0
        unique_flags = []
        for index, result in enumerate(results):
            self.assertEqual(result["index"], index)
            self.assertIsInstance(result["errors"], list)
            self.assertIs(result["ok"], not result["errors"])
            self.assertIs(result["unique"], result["solution_count"] == 1)

            level = Level.from_dict(pack["levels"][index]["level"])
            solved = solve(level, limit=0)
            for key in ("solution_count", "states_checked", "bends"):
                self.assertEqual(result[key], solved[key])

            self.assertEqual(
                result["states_checked"], 2 ** len(level.mirrors)
            )
            total_states += result["states_checked"]
            unique_flags.append(result["unique"])

            if not result["unique"]:
                self.assertFalse(result["ok"])
            if not result["ok"]:
                self.assertTrue(result["errors"])
                expected_failures.append(index)

        self.assertEqual(set(failures), set(expected_failures))
        self.assertEqual(report["states_checked"], total_states)
        self.assertIs(report["all_unique"], all(unique_flags))

        if report["ok"]:
            self.assertTrue(report["all_unique"])
        elif report["all_unique"]:
            # A unique layout can still have incorrect stored claims
            # or disagree with the manifest's generation constraints.
            self.assertTrue(failures)
            for index in failures:
                self.assertTrue(results[index]["unique"])
                self.assertTrue(results[index]["errors"])

    def test_fuzz_malformed_pack_structures_and_claims(self):
        """Mutated packs either raise ValueError or TypeError, or return a self-consistent verification report."""
        rng = random.Random(8101)
        original = generate_pack(seed=8102, count=3, **PACK_OPTIONS)

        for iteration in range(2500):
            pack = deepcopy(original)
            operation, index = mutate_pack_dict(pack, rng)
            with self.subTest(
                iteration=iteration, operation=operation, index=index
            ):
                try:
                    report = verify_pack(pack)
                except (ValueError, TypeError):
                    continue

                self.assert_consistent_report(pack, report)

                if operation in (
                    "proof_claim",
                    "unique_claim",
                    "multiple_claims",
                    "nonunique_layout",
                    "unsolvable_layout",
                ):
                    self.assertFalse(report["ok"])
                    self.assertIn(index, report["failures"])

                if operation in ("nonunique_layout", "unsolvable_layout"):
                    self.assertFalse(report["all_unique"])

    def test_non_pack_inputs_raise_validation_errors(self):
        """Non-pack objects that are not filesystem paths raise only documented validation errors."""
        for value in (None, True, False, 1, 2.5, [], [None], (), set()):
            with self.subTest(value=value):
                with self.assertRaises((ValueError, TypeError)):
                    verify_pack(value)


class TestRandomLayoutProperties(unittest.TestCase):
    def random_level(self, rng):
        width = rng.randint(3, 6)
        height = rng.randint(3, 6)
        cells = [
            (x, y)
            for y in range(height)
            for x in range(width)
        ]
        mirror_count = rng.randint(0, min(6, len(cells) - 2))
        wall_count = rng.randint(
            0, min(4, len(cells) - mirror_count - 2)
        )

        # Sample every role disjointly in one draw. Independent draws
        # almost never succeed when mirrors and walls fill all but two
        # cells; overlap rejection is covered by the fuzz tests.
        chosen = rng.sample(cells, 2 + mirror_count + wall_count)
        emitter, target = chosen[:2]
        occupied = chosen[2:]
        return Level(
            width=width,
            height=height,
            emitter=emitter,
            direction=rng.choice(DIRECTIONS),
            target=target,
            walls=frozenset(occupied[mirror_count:]),
            mirrors=tuple(occupied[:mirror_count]),
        )

    def test_random_layout_solver_matches_brute_force_traces(self):
        """Exhaustive trace recounts agree with solve for random layouts and every retention limit."""
        rng = random.Random(9101)
        for iteration in range(350):
            level = self.random_level(rng)
            n = len(level.mirrors)
            hits = []
            for orientations in product(ORIENTATIONS, repeat=n):
                beam = trace_beam(level, orientations)
                if beam["hit_target"]:
                    hits.append(orientations)

            for limit in (0, 1, 3, 10, 100):
                with self.subTest(
                    iteration=iteration, mirrors=n, limit=limit
                ):
                    result = solve(level, limit=limit)
                    self.assertEqual(result["states_checked"], 2 ** n)
                    self.assertEqual(result["solution_count"], len(hits))
                    self.assertEqual(
                        len(result["solutions"]), min(limit, len(hits))
                    )
                    self.assertEqual(
                        len(set(result["solutions"])),
                        len(result["solutions"]),
                    )
                    self.assertTrue(
                        set(result["solutions"]).issubset(hits)
                    )

                    if hits:
                        first = result["first_solution"]
                        self.assertIsNotNone(first)
                        self.assertIn(first, hits)
                        beam = trace_beam(level, first)
                        self.assertTrue(beam["hit_target"])
                        self.assertEqual(result["bends"], beam["bends"])
                        if limit:
                            self.assertEqual(result["solutions"][0], first)
                    else:
                        self.assertIsNone(result["first_solution"])
                        self.assertIsNone(result["bends"])
                        self.assertEqual(result["solutions"], [])


class TestRenderProperties(unittest.TestCase):
    def test_render_dimensions_symbols_and_layout(self):
        """Rendering preserves board dimensions, legal glyphs, emitter direction, target, walls, and mirror count."""
        for index, level in enumerate(generated_levels(10101, count=10)):
            solution = solve(level)["first_solution"]
            self.assertIsNotNone(solution)

            for orientations in (None, solution):
                with self.subTest(
                    index=index, solved=orientations is not None
                ):
                    art = render_level(level, orientations)
                    lines = art.splitlines()
                    self.assertEqual(len(lines), level.height)

                    allowed = {".", "#", "T", "^", ">", "v", "<"}
                    if orientations is None:
                        allowed.add("?")
                    else:
                        allowed.update(("/", "\\", "*"))

                    rows = []
                    for line in lines:
                        symbols = line.split(" ")
                        self.assertEqual(len(symbols), level.width)
                        self.assertTrue(set(symbols).issubset(allowed))
                        rows.append(symbols)

                    ex, ey = level.emitter
                    tx, ty = level.target
                    self.assertEqual(rows[ey][ex], ARROWS[level.direction])
                    self.assertEqual(rows[ty][tx], "T")

                    glyphs = [symbol for row in rows for symbol in row]
                    self.assertEqual(glyphs.count("T"), 1)
                    self.assertEqual(glyphs.count("#"), len(level.walls))
                    self.assertEqual(
                        sum(symbol in ARROWS.values() for symbol in glyphs),
                        1,
                    )
                    self.assertEqual(
                        sum(symbol in ("?", "/", "\\") for symbol in glyphs),
                        len(level.mirrors),
                    )

                    for x, y in level.walls:
                        self.assertEqual(rows[y][x], "#")
                    for mirror_index, (x, y) in enumerate(level.mirrors):
                        expected = (
                            "?" if orientations is None
                            else orientations[mirror_index]
                        )
                        self.assertEqual(rows[y][x], expected)

                    if orientations is not None:
                        beam = trace_beam(level, orientations)
                        self.assertTrue(beam["hit_target"])
                        expected_stars = set(beam["path"]) - {
                            level.emitter,
                            level.target,
                            *level.mirrors,
                        }
                        actual_stars = {
                            (x, y)
                            for y, row in enumerate(rows)
                            for x, symbol in enumerate(row)
                            if symbol == "*"
                        }
                        self.assertEqual(actual_stars, expected_stars)


if __name__ == "__main__":
    unittest.main()
