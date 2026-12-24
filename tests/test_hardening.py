"""Resource-limit and untrusted-input hardening tests.

Boundary tests for the board, collection, pack byte, claim, and
aggregate verification limits: values at each limit are accepted and
values past it raise ValueError before expensive work is done.
"""

import random
import unittest
from itertools import repeat

from puzzle_verifier.core import (
    Level,
    analyze_level,
    benchmark,
    generate_batch,
    generate_level,
    hint,
    render_level,
    solve,
    trace_beam,
)


def _board_fields(width=7, height=7):
    """Return disjoint, in-bounds cells for a board with at least two cells."""
    return {
        "width": width,
        "height": height,
        "emitter": (0, 0),
        "direction": "E" if width > 1 else "S",
        "target": (width - 1, height - 1),
        "walls": (),
        "mirrors": (),
    }


def _level_dict():
    """Return a fresh, valid 7x7 layout with two ordered mirrors."""
    return {
        "width": 7,
        "height": 7,
        "emitter": [0, 3],
        "direction": "E",
        "target": [0, 1],
        "walls": [[5, 5]],
        "mirrors": [[2, 3], [2, 1]],
    }


def _generate(**overrides):
    """Generate a cheap zero-mirror puzzle with deterministic randomness."""
    params = {
        "mirrors": 0,
        "walls": 0,
        "min_bends": 0,
        "max_attempts": 1,
    }
    params.update(overrides)
    return generate_level(random.Random(42), **params)


class _MustNotIterate(list):
    """Fail immediately if a sized collection is read before its size check."""

    def __iter__(self):
        raise AssertionError("Oversized collection must not be iterated")


class BoardLimitTests(unittest.TestCase):
    VALID_SIZES = ((128, 128), (1, 128), (128, 1))
    INVALID_SIZES = ((129, 5), (5, 129), (128, 129))

    def test_level_accepts_boundary_dimensions(self):
        """Level accepts dimensions up to 128 and exactly 16,384 cells."""
        for width, height in self.VALID_SIZES:
            with self.subTest(width=width, height=height):
                level = Level(**_board_fields(width, height))
                self.assertEqual((level.width, level.height), (width, height))
                self.assertEqual(level.target, (width - 1, height - 1))

    def test_from_dict_accepts_boundary_dimensions(self):
        """from_dict accepts 128x128 and single-row or single-column boards."""
        for width, height in self.VALID_SIZES:
            with self.subTest(width=width, height=height):
                original = Level(**_board_fields(width, height))
                restored = Level.from_dict(original.to_dict())
                self.assertEqual(restored, original)

    def test_generate_accepts_boundary_dimensions(self):
        """Generation accepts 128x128, 1x128, and 128x1 boards."""
        for width, height in self.VALID_SIZES:
            with self.subTest(width=width, height=height):
                level, proof = _generate(width=width, height=height)
                self.assertEqual((level.width, level.height), (width, height))
                self.assertEqual(proof["solution_count"], 1)

    def test_level_rejects_oversized_dimensions(self):
        """Level rejects dimensions above 128 with a resource-limit message."""
        for width, height in self.INVALID_SIZES:
            with self.subTest(width=width, height=height):
                with self.assertRaisesRegex(ValueError, "128|16384"):
                    Level(**_board_fields(width, height))

    def test_from_dict_rejects_oversized_dimensions(self):
        """from_dict rejects dimensions above 128 with a limit message."""
        for width, height in self.INVALID_SIZES:
            with self.subTest(width=width, height=height):
                data = _level_dict()
                data.update(width=width, height=height)
                with self.assertRaisesRegex(ValueError, "128|16384"):
                    Level.from_dict(data)

    def test_generate_rejects_oversized_dimensions(self):
        """Generation rejects dimensions above 128 with a limit message."""
        for width, height in self.INVALID_SIZES:
            with self.subTest(width=width, height=height):
                with self.assertRaisesRegex(ValueError, "128|16384"):
                    _generate(width=width, height=height)

    def test_dimensions_checked_before_cells(self):
        """Oversized dimensions are rejected before any cell conversion."""
        data = _level_dict()
        data.update(width=10**9, emitter=None, walls=_MustNotIterate([(1, 1)]))
        with self.assertRaisesRegex(ValueError, "128|16384"):
            Level.from_dict(data)


class LevelCollectionLimitTests(unittest.TestCase):
    def test_eighteen_mirrors_accepted(self):
        """Exactly 18 disjoint mirrors are accepted from tuples and iterators."""
        cells = tuple((x, 1) for x in range(18))
        for source in ("tuple", "generator"):
            with self.subTest(source=source):
                fields = _board_fields(32, 32)
                fields["mirrors"] = (
                    cells if source == "tuple" else (cell for cell in cells)
                )
                level = Level(**fields)
                self.assertEqual(level.mirrors, cells)
                self.assertIsInstance(level.mirrors, tuple)

    def test_nineteen_mirrors_rejected(self):
        """A nineteenth mirror is rejected for sized and unsized inputs."""
        cells = tuple((x, 1) for x in range(19))
        for source in ("tuple", "generator"):
            with self.subTest(source=source):
                fields = _board_fields(32, 32)
                fields["mirrors"] = (
                    cells if source == "tuple" else (cell for cell in cells)
                )
                with self.assertRaisesRegex(ValueError, "18"):
                    Level(**fields)

    def test_walls_iterator_consumption_bounded(self):
        """An infinite walls source is rejected after at most cells + 1 reads."""
        width, height = 7, 7
        cap = width * height
        consumed = 0

        def tracked_walls():
            nonlocal consumed
            for cell in repeat((1, 1)):
                consumed += 1
                if consumed > cap + 1:
                    raise AssertionError("Walls iterator read beyond cells + 1")
                yield cell

        fields = _board_fields(width, height)
        fields["walls"] = tracked_walls()
        with self.assertRaisesRegex(ValueError, "49"):
            Level(**fields)
        self.assertGreater(consumed, 0)
        self.assertLessEqual(consumed, cap + 1)

    def test_walls_list_exceeds_cell_count(self):
        """A 7x7 board rejects a walls list longer than 49 before deduplication."""
        fields = _board_fields()
        fields["walls"] = [(1, 1)] * 50
        with self.assertRaisesRegex(ValueError, "49"):
            Level(**fields)

    def test_sized_collections_checked_before_iteration(self):
        """Oversized walls and mirrors are rejected before materialization."""
        for field, size, limit in (("walls", 50, 49), ("mirrors", 19, 18)):
            with self.subTest(field=field, size=size):
                fields = _board_fields()
                fields[field] = _MustNotIterate([(1, 1)] * size)
                with self.assertRaisesRegex(ValueError, str(limit)):
                    Level(**fields)

    def test_source_mutation_cannot_change_level(self):
        """Mutating caller-owned lists cannot change stored walls or mirrors."""
        walls = [(1, 1), (2, 2)]
        mirrors = [(3, 3), (4, 4)]
        fields = _board_fields()
        fields.update(walls=walls, mirrors=mirrors)
        level = Level(**fields)
        original = level.to_dict()

        walls.clear()
        walls.append((0, 0))
        mirrors.reverse()
        mirrors.append((6, 6))

        self.assertIsInstance(level.walls, frozenset)
        self.assertIsInstance(level.mirrors, tuple)
        self.assertEqual(level.walls, frozenset({(1, 1), (2, 2)}))
        self.assertEqual(level.mirrors, ((3, 3), (4, 4)))
        self.assertEqual(level.to_dict(), original)


class FromDictHardeningTests(unittest.TestCase):
    def test_coordinates_require_genuine_integers(self):
        """Boolean, float, string, and None coordinates raise ValueError."""
        for field in ("emitter", "target", "walls", "mirrors"):
            for axis in (0, 1):
                for value in (True, False, 1.0, "1", None):
                    with self.subTest(field=field, axis=axis, value=value):
                        data = _level_dict()
                        pair = [4, 4]
                        pair[axis] = value
                        data[field] = (
                            [pair] if field in ("walls", "mirrors") else pair
                        )
                        with self.assertRaises(ValueError):
                            Level.from_dict(data)

    def test_coordinate_pair_shape_and_type(self):
        """Each cell must be a two-element list or tuple, not another type."""
        malformed = (
            [],
            [1],
            [1, 2, 3],
            (),
            (1,),
            (1, 2, 3),
            "12",
            12,
            None,
            {1, 2},
            {"x": 1, "y": 2},
        )
        for field in ("emitter", "target", "walls", "mirrors"):
            for pair in malformed:
                with self.subTest(field=field, pair=pair):
                    data = _level_dict()
                    data[field] = (
                        [pair] if field in ("walls", "mirrors") else pair
                    )
                    with self.assertRaises(ValueError):
                        Level.from_dict(data)

    def test_direction_requires_uppercase_cardinal_string(self):
        """Wrong types, unknown values, and lowercase directions are invalid."""
        for direction in (None, True, 1, 1.0, [], {}, "", "X", "NE", "e", "n"):
            with self.subTest(direction=direction):
                data = _level_dict()
                data["direction"] = direction
                with self.assertRaises(ValueError):
                    Level.from_dict(data)

    def test_invalid_dimensions(self):
        """Dimensions must be positive genuine integers no greater than 128."""
        for field in ("width", "height"):
            for value in (True, False, 7.0, "7", 0, -1, 10**9):
                with self.subTest(field=field, value=value):
                    data = _level_dict()
                    data[field] = value
                    with self.assertRaises(ValueError):
                        Level.from_dict(data)

    def test_invalid_collection_types(self):
        """Walls require a cell collection and mirrors an ordered list or tuple."""
        cases = (
            ("walls", None),
            ("walls", 7),
            ("walls", "12"),
            ("walls", ""),
            ("walls", {"cell": [1, 2]}),
            ("walls", iter([(1, 2)])),
            ("mirrors", None),
            ("mirrors", "12"),
            ("mirrors", {(1, 2): "/"}),
            ("mirrors", {(1, 2), (3, 4)}),
            ("mirrors", frozenset({(1, 2)})),
            ("mirrors", iter([(1, 2)])),
        )
        for field, value in cases:
            with self.subTest(field=field, value=value):
                data = _level_dict()
                data[field] = value
                with self.assertRaises(ValueError):
                    Level.from_dict(data)

    def test_duplicate_overlapping_and_out_of_bounds_cells(self):
        """Duplicate, overlapping, and out-of-bounds cells raise ValueError."""
        cases = (
            ("duplicate walls", {"walls": [[4, 4], [4, 4]]}),
            ("duplicate mirrors", {"mirrors": [[2, 3], [2, 3]]}),
            ("emitter equals target", {"target": [0, 3]}),
            ("wall on emitter", {"walls": [[0, 3]]}),
            ("wall on target", {"walls": [[0, 1]]}),
            ("mirror on emitter", {"mirrors": [[0, 3]]}),
            ("mirror on target", {"mirrors": [[0, 1]]}),
            ("mirror on wall", {"mirrors": [[5, 5]]}),
            ("mirror beyond width", {"mirrors": [[7, 2]]}),
            ("mirror beyond height", {"mirrors": [[2, 7]]}),
            ("negative mirror coordinate", {"mirrors": [[-1, 2]]}),
        )
        for label, changes in cases:
            with self.subTest(case=label):
                data = _level_dict()
                data.update(changes)
                with self.assertRaises(ValueError):
                    Level.from_dict(data)

    def test_each_required_field_must_be_present(self):
        """Omitting any of the seven required fields raises ValueError."""
        for field in _level_dict():
            with self.subTest(missing=field):
                data = _level_dict()
                del data[field]
                with self.assertRaises(ValueError):
                    Level.from_dict(data)

    def test_extra_keys_ignored_on_round_trip(self):
        """Unknown fields are accepted but omitted from canonical output."""
        expected = _level_dict()
        data = _level_dict()
        data["metadata"] = {"author": "test", "version": 3}
        level = Level.from_dict(data)
        self.assertEqual(level.to_dict(), expected)
        self.assertEqual(Level.from_dict(level.to_dict()), level)

    def test_huge_collections_rejected_before_conversion(self):
        """100,000 entries exceed the 49-wall or 18-mirror limit before iteration."""
        for field, limit in (("walls", 49), ("mirrors", 18)):
            with self.subTest(field=field, limit=limit):
                data = _level_dict()
                data[field] = _MustNotIterate([[4, 4]] * 100_000)
                with self.assertRaisesRegex(ValueError, rf"\b{limit}\b"):
                    Level.from_dict(data)


class GenerationParameterLimitTests(unittest.TestCase):
    def test_max_attempts_outside_limits(self):
        """max_attempts must be between 1 and 1,000,000 inclusive."""
        for attempts in (0, -1, 1_000_001):
            with self.subTest(max_attempts=attempts):
                with self.assertRaises(ValueError):
                    _generate(max_attempts=attempts)

    def test_max_attempts_inclusive_boundaries(self):
        """Both 1 and 1,000,000 are accepted as attempt limits."""
        for attempts in (1, 1_000_000):
            with self.subTest(max_attempts=attempts):
                _, proof = _generate(max_attempts=attempts)
                self.assertEqual(proof["attempts"], 1)

    def test_min_bends_above_limit(self):
        """A minimum of 73 bends exceeds the supported maximum of 72."""
        with self.assertRaisesRegex(ValueError, "72"):
            _generate(min_bends=73)

    def test_min_bends_at_limit_is_valid_but_impossible(self):
        """A valid 72-bend requirement fails by exhaustion, not validation."""
        with self.assertRaises(RuntimeError):
            _generate(min_bends=72, max_attempts=1)

    def test_generate_rejects_width_129(self):
        """Generation rejects width 129 even with otherwise valid defaults."""
        with self.assertRaisesRegex(ValueError, "128|16384"):
            generate_level(random.Random(42), width=129)

    def test_batch_count_limits_and_types(self):
        """Batch count must be a genuine integer between 0 and 10,000."""
        for count in (10_001, -1, True, False, 1.0):
            with self.subTest(count=count):
                with self.assertRaises(ValueError):
                    generate_batch(seed=42, count=count)

    def test_batch_seed_above_signed_maximum(self):
        """A seed of 2**63 is rejected even for an empty batch."""
        with self.assertRaises(ValueError):
            generate_batch(seed=2**63, count=0)

    def test_batch_seed_magnitude_boundaries(self):
        """Both signs of the maximum seed magnitude 2**63 - 1 are accepted."""
        for seed in (2**63 - 1, -(2**63)):
            with self.subTest(seed=seed):
                self.assertEqual(generate_batch(seed=seed, count=0), [])

    def test_batch_seed_signed_minimum(self):
        """The signed 64-bit minimum seed is accepted."""
        self.assertEqual(generate_batch(seed=-(2**63), count=0), [])

    def test_benchmark_rejects_excessive_count(self):
        """Benchmark inherits the batch count limit of 10,000."""
        with self.assertRaises(ValueError):
            benchmark(seed=42, count=10_001)


class PublicTypeConsistencyTests(unittest.TestCase):
    def setUp(self):
        self.level = Level.from_dict(_level_dict())

    def test_non_level_arguments_raise_type_error(self):
        """All five level-consuming APIs reject non-Level inputs with TypeError."""
        calls = (
            (solve, ()),
            (trace_beam, ("/\\",)),
            (render_level, ()),
            (analyze_level, ()),
            (hint, ()),
        )
        for function, args in calls:
            for value in (None, 7, "level", _level_dict(), object()):
                with self.subTest(function=function.__name__, value=value):
                    with self.assertRaises(TypeError):
                        function(value, *args)

    def test_orientation_generators_rejected(self):
        """Trace and render require an orientation Sequence, not a generator."""
        for function in (trace_beam, render_level):
            with self.subTest(function=function.__name__):
                orientations = (char for char in "/\\")
                with self.assertRaises(ValueError):
                    function(self.level, orientations)

    def test_orientation_strings_accepted(self):
        """Correct-length orientation strings behave identically to tuples."""
        for function in (trace_beam, render_level):
            for orientations in ("//", "/\\", "\\/", "\\\\"):
                with self.subTest(
                    function=function.__name__, orientations=orientations
                ):
                    expected = function(self.level, tuple(orientations))
                    self.assertEqual(function(self.level, orientations), expected)

    def test_invalid_orientation_lengths_and_characters(self):
        """Trace and render reject wrong lengths and non-mirror characters."""
        for function in (trace_beam, render_level):
            for orientations in ("", "/", "///", "/x", "?\\", ("X", "/")):
                with self.subTest(
                    function=function.__name__, orientations=orientations
                ):
                    with self.assertRaises(ValueError):
                        function(self.level, orientations)

    def test_solve_limit_requires_nonnegative_integer(self):
        """Boolean, float, and negative solution retention limits are invalid."""
        for limit in (True, False, 1.0, 0.0, -1):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    solve(self.level, limit=limit)

    def test_solve_zero_limit_accepted(self):
        """A zero retention limit counts solutions without storing assignments."""
        result = solve(self.level, limit=0)
        self.assertEqual(result["solutions"], [])
        self.assertEqual(result["solution_count"], 1)
        self.assertEqual(result["states_checked"], 4)


import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from puzzle_verifier.core import generate_pack, read_pack, verify_pack, write_pack


def make_pack():
    """Return a fresh, small, deterministic pack for hardening tests."""
    return generate_pack(
        seed=42,
        count=3,
        width=5,
        height=5,
        mirrors=2,
        walls=0,
        min_bends=2,
    )


def pack_json_bytes(value):
    """Encode a JSON object without a line terminator."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")


def pack_jsonl_lines(pack):
    """Return the bare manifest and record lines as bytes."""
    return [
        pack_json_bytes(pack["manifest"]),
        *(pack_json_bytes(record) for record in pack["levels"]),
    ]


def write_jsonl_lines(path, lines, newline=b"\n", final_newline=True):
    """Write raw JSONL lines without invoking pack validation."""
    with path.open("wb") as stream:
        for index, line in enumerate(lines):
            if index:
                stream.write(newline)
            stream.write(line)
        if final_newline:
            stream.write(newline)


def write_manual_jsonl(path, pack):
    """Serialize a possibly malformed pack to exercise reader validation."""
    write_jsonl_lines(path, pack_jsonl_lines(pack))


def padded_json_bytes(value, size):
    """Pad a valid JSON object to exactly size bytes with whitespace."""
    raw = pack_json_bytes(value)
    if len(raw) > size:
        raise ValueError("Requested padding size is smaller than the object")
    return raw.ljust(size, b" ")


class TestPackManifestHardening(unittest.TestCase):
    def test_manifest_limits_verify_write_and_read(self):
        """Manifest counts, seeds, creators and generator parameters are bounded."""
        cases = (
            ("manifest", "count", 1001, r"manifest\.count"),
            ("manifest", "count", -1, r"manifest\.count"),
            ("manifest", "count", True, r"manifest\.count"),
            ("manifest", "count", False, r"manifest\.count"),
            ("manifest", "seed", 2**63, r"manifest\.seed"),
            ("manifest", "seed", -(2**63) - 1, r"manifest\.seed"),
            ("manifest", "created_by", "x" * 201, r"created_by"),
            ("manifest", "created_by", "", r"created_by"),
            ("manifest", "created_by", "   ", r"created_by"),
            ("manifest", "created_by", 123, r"created_by"),
            ("manifest", "created_by", None, r"created_by"),
            ("generator_params", "width", 129, r"limit"),
            ("generator_params", "min_bends", 73, r"min_bends"),
            ("generator_params", "max_attempts", 0, r"max_attempts"),
            ("generator_params", "max_attempts", 1_000_001, r"max_attempts"),
            ("generator_params", "mirrors", 19, r"mirrors"),
        )

        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            for section, field, value, message in cases:
                pack = make_pack()
                target = pack["manifest"]
                if section == "generator_params":
                    target = target["generator_params"]
                target[field] = value

                with self.subTest(
                    section=section, field=field, value=value, operation="verify"
                ):
                    with self.assertRaisesRegex(ValueError, message):
                        verify_pack(pack)

                with self.subTest(
                    section=section, field=field, value=value, operation="write"
                ):
                    destination = root / "output.jsonl"
                    with self.assertRaisesRegex(ValueError, message):
                        write_pack(pack, destination)
                    self.assertFalse(destination.exists())

                with self.subTest(
                    section=section, field=field, value=value, operation="read"
                ):
                    source = root / "input.jsonl"
                    write_manual_jsonl(source, pack)
                    with self.assertRaisesRegex(ValueError, message):
                        read_pack(source)

    def test_created_by_at_character_limit(self):
        """Exactly 200 creator characters are accepted, including non-ASCII."""
        for character in ("x", "\u00e9"):
            with self.subTest(character=character):
                pack = make_pack()
                pack["manifest"]["created_by"] = character * 200
                self.assertTrue(verify_pack(pack)["ok"])

                with TemporaryDirectory() as temporary:
                    path = Path(temporary) / "pack.jsonl"
                    write_pack(pack, path)
                    self.assertEqual(read_pack(path), pack)

    def test_empty_pack_at_seed_limit(self):
        """An empty pack accepts both signed 64-bit seed extremes."""
        for seed in (2**63 - 1, -(2**63)):
            with self.subTest(seed=seed):
                pack = generate_pack(seed=seed, count=0)
                result = verify_pack(pack)
                self.assertTrue(result["ok"])
                self.assertEqual(result["count"], 0)
                self.assertEqual(result["states_checked"], 0)

    def test_write_oversized_pack_creates_no_destination(self):
        """A 1001-level pack is rejected before publishing either format."""
        pack = make_pack()
        pack["manifest"]["count"] = 1001
        pack["levels"] = [pack["levels"][0]] * 1001

        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in ("oversized.jsonl", "oversized"):
                with self.subTest(destination=name):
                    path = root / name
                    with self.assertRaisesRegex(ValueError, r"manifest\.count"):
                        write_pack(pack, path)
                    self.assertFalse(path.exists())


class TestPackClaimHardening(unittest.TestCase):
    def test_claims_above_physical_limits(self):
        """Claims above the state, attempt, bend, mirror or path caps raise."""
        cases = (
            ("proof", "states_checked", 262_145),
            ("proof", "solution_count", 262_145),
            ("proof", "attempts", 1_000_001),
            ("proof", "bends", 73),
            ("difficulty", "states_checked", 262_145),
            ("difficulty", "solution_count", 262_145),
            ("difficulty", "bends", 73),
            ("difficulty", "mirrors", 19),
            ("difficulty", "near_miss_count", 262_145),
            ("difficulty", "solution_path_length", 65_537),
        )

        for section, field, value in cases:
            with self.subTest(section=section, field=field, value=value):
                pack = make_pack()
                pack["levels"][0][section][field] = value
                with self.assertRaisesRegex(ValueError, rf"{section}\.{field}"):
                    verify_pack(pack)

    def test_in_cap_solution_count_tampering(self):
        """An incorrect but bounded solution count fails verification, not parsing."""
        for section in ("proof", "difficulty"):
            with self.subTest(section=section):
                pack = make_pack()
                pack["levels"][0][section]["solution_count"] += 1
                result = verify_pack(pack)

                self.assertFalse(result["ok"])
                self.assertEqual(result["failures"], [0])
                self.assertEqual(result["count"], 3)
                self.assertTrue(result["results"][1]["ok"])
                self.assertTrue(result["results"][2]["ok"])
                self.assertTrue(
                    any(
                        f"{section}.solution_count" in error
                        for error in result["results"][0]["errors"]
                    )
                )

    def test_bends_at_physical_limit(self):
        """A claim of exactly 72 bends is structurally valid but incorrect here."""
        for section in ("proof", "difficulty"):
            with self.subTest(section=section):
                pack = make_pack()
                pack["levels"][0][section]["bends"] = 72
                result = verify_pack(pack)

                self.assertFalse(result["ok"])
                self.assertEqual(result["failures"], [0])
                self.assertTrue(
                    any(
                        f"{section}.bends" in error
                        for error in result["results"][0]["errors"]
                    )
                )


class TestPackJsonlHardening(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "pack.jsonl"
        self.pack = make_pack()

    def test_record_byte_limit(self):
        """JSONL records may contain at most 1 MiB excluding the line ending."""
        limit = 1024 * 1024
        for size in (limit - 1, limit, limit + 1):
            with self.subTest(size=size):
                lines = pack_jsonl_lines(self.pack)
                lines[1] = padded_json_bytes(self.pack["levels"][0], size)
                write_jsonl_lines(self.path, lines)

                if size > limit:
                    with self.assertRaisesRegex(ValueError, r"limit|bytes"):
                        read_pack(self.path)
                else:
                    self.assertEqual(read_pack(self.path), self.pack)

    def test_manifest_byte_limit(self):
        """A JSONL manifest may contain at most 64 KiB excluding its newline."""
        limit = 64 * 1024
        for size in (limit - 1, limit, limit + 1):
            with self.subTest(size=size):
                lines = pack_jsonl_lines(self.pack)
                lines[0] = padded_json_bytes(self.pack["manifest"], size)
                write_jsonl_lines(self.path, lines)

                if size > limit:
                    with self.assertRaisesRegex(ValueError, r"limit|bytes"):
                        read_pack(self.path)
                else:
                    self.assertEqual(read_pack(self.path), self.pack)

    def test_total_pack_byte_limit(self):
        """The 32 MiB aggregate limit fires before an eventual count mismatch."""
        manifest = deepcopy(self.pack["manifest"])
        manifest["count"] = 1000
        record = padded_json_bytes(self.pack["levels"][0], 900 * 1024)

        # Reuse one valid, individually bounded record rather than allocating
        # the entire oversized pack in memory. The declared count allows all
        # 40 lines, so excess-record validation cannot mask the byte limit.
        with self.path.open("wb") as stream:
            stream.write(pack_json_bytes(manifest) + b"\n")
            for _ in range(40):
                stream.write(record)
                stream.write(b"\n")

        self.assertGreater(self.path.stat().st_size, 32 * 1024 * 1024)
        with self.assertRaisesRegex(ValueError, r"limit|bytes"):
            read_pack(self.path)

    def test_crlf_round_trip(self):
        """CRLF line endings are accepted without changing the decoded pack."""
        write_pack(self.pack, self.path)
        raw = self.path.read_bytes()
        self.path.write_bytes(raw.replace(b"\n", b"\r\n"))
        self.assertEqual(read_pack(self.path), self.pack)

    def test_final_line_without_newline(self):
        """A complete final JSONL record does not require a trailing newline."""
        write_jsonl_lines(
            self.path, pack_jsonl_lines(self.pack), final_newline=False
        )
        self.assertFalse(self.path.read_bytes().endswith(b"\n"))
        self.assertEqual(read_pack(self.path), self.pack)

    def test_blank_middle_line(self):
        """Blank and whitespace-only JSONL records are rejected."""
        for blank in (b"", b" ", b"\t  "):
            with self.subTest(blank=blank):
                lines = pack_jsonl_lines(self.pack)
                lines.insert(2, blank)
                write_jsonl_lines(self.path, lines)
                with self.assertRaisesRegex(ValueError, r"blank"):
                    read_pack(self.path)

    def test_non_utf8_record(self):
        """Invalid UTF-8 in a record line raises ValueError."""
        lines = pack_jsonl_lines(self.pack)
        lines[1] = b"\xff" + lines[1]
        write_jsonl_lines(self.path, lines)
        with self.assertRaisesRegex(ValueError, r"UTF-8"):
            read_pack(self.path)

    def test_duplicate_manifest_key(self):
        """Duplicate manifest keys are rejected even when their values agree."""
        lines = pack_jsonl_lines(self.pack)
        lines[0] = b'{"seed":42,' + lines[0][1:]
        write_jsonl_lines(self.path, lines)
        with self.assertRaisesRegex(ValueError, r"Duplicate JSON key"):
            read_pack(self.path)

    def test_nan_constant(self):
        """Nonstandard NaN constants are rejected during JSON decoding."""
        self.pack["levels"][0]["difficulty"]["decoy_ratio"] = float("nan")
        lines = pack_jsonl_lines(self.pack)
        self.assertIn(b"NaN", lines[1])
        write_jsonl_lines(self.path, lines)
        with self.assertRaisesRegex(ValueError, r"constant|NaN"):
            read_pack(self.path)


class TestPackDirectoryHardening(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.directory = self.root / "pack"
        self.pack = make_pack()
        write_pack(self.pack, self.directory)

    def make_symlink(self, link, target, *, directory=False):
        """Create a test symlink or skip where symlinks are unavailable."""
        try:
            link.symlink_to(target.resolve(), target_is_directory=directory)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"Cannot create symlinks: {exc}")

    def test_directory_file_byte_limits(self):
        """Directory manifests are capped at 64 KiB and records at 1 MiB."""
        cases = (
            ("manifest.json", self.pack["manifest"], 64 * 1024),
            ("level-001.json", self.pack["levels"][0], 1024 * 1024),
        )
        for filename, value, limit in cases:
            path = self.directory / filename
            original = path.read_bytes()
            for size in (limit, limit + 1):
                with self.subTest(filename=filename, size=size):
                    try:
                        path.write_bytes(padded_json_bytes(value, size))
                        if size > limit:
                            with self.assertRaisesRegex(ValueError, r"limit|bytes"):
                                read_pack(self.directory)
                        else:
                            self.assertEqual(read_pack(self.directory), self.pack)
                    finally:
                        path.write_bytes(original)

    def test_symlinked_pack_directory(self):
        """A symlink to an otherwise valid pack directory is rejected."""
        link = self.root / "linked-pack"
        self.make_symlink(link, self.directory, directory=True)
        with self.assertRaisesRegex(ValueError, r"symlink"):
            read_pack(link)

    def test_symlinked_level_file(self):
        """A required level file cannot be a symlink to a valid record."""
        level = self.directory / "level-001.json"
        target = self.root / "real-level.json"
        level.rename(target)
        self.make_symlink(level, target)
        with self.assertRaisesRegex(ValueError, r"invalid pack file|symlink"):
            read_pack(self.directory)

    def test_symlinked_jsonl_file(self):
        """A symlink to an otherwise valid JSONL pack is rejected."""
        target = self.root / "real.jsonl"
        link = self.root / "linked.jsonl"
        write_pack(self.pack, target)
        self.make_symlink(link, target)
        with self.assertRaisesRegex(ValueError, r"symlink"):
            read_pack(link)

    def test_extra_non_level_file(self):
        """An unrelated README file does not invalidate a directory pack."""
        (self.directory / "README.txt").write_text(
            "Additional pack information.\n", encoding="utf-8"
        )
        self.assertEqual(read_pack(self.directory), self.pack)

    def test_directory_entry_limit(self):
        """Directory scans accept 1064 entries but reject the 1065th."""
        existing = len(list(self.directory.iterdir()))
        for index in range(1064 - existing):
            (self.directory / f"extra-{index:04d}.txt").touch()

        with self.subTest(entries=1064):
            self.assertEqual(read_pack(self.directory), self.pack)

        with self.subTest(entries=1065):
            (self.directory / "one-too-many.txt").touch()
            with self.assertRaisesRegex(ValueError, r"too many entries|1064"):
                read_pack(self.directory)


class TestPackVerificationBudget(unittest.TestCase):
    def test_excess_assignments_rejected_before_analysis(self):
        """More than 8388608 assignments are rejected before any analysis."""
        pack = make_pack()
        manifest = pack["manifest"]
        manifest["count"] = 33
        manifest["generator_params"].update(
            width=128, height=128, mirrors=18, walls=0
        )

        record = deepcopy(pack["levels"][0])
        record["level"] = {
            "width": 128,
            "height": 128,
            "emitter": [0, 0],
            "direction": "E",
            "target": [127, 127],
            "walls": [],
            "mirrors": [[x, 1] for x in range(18)],
        }
        record["difficulty"]["mirrors"] = 18
        record["difficulty"]["states_checked"] = 262_144
        record["proof"]["states_checked"] = 262_144
        pack["levels"] = [deepcopy(record) for _ in range(33)]

        # 33 * 2**18 exceeds the aggregate budget. An exact-boundary
        # verification would exhaustively analyze 32 * 2**18 assignments,
        # so avoid that expensive case and guard against any analysis here.
        with patch(
            "puzzle_verifier.core.analyze_level",
            side_effect=AssertionError("Analysis started before budget rejection"),
        ) as analyze:
            with self.assertRaisesRegex(ValueError, r"assignments|limit"):
                verify_pack(pack)
            analyze.assert_not_called()

    def test_normal_pack_within_budget(self):
        """A normal generated pack verifies all assignments within budget."""
        pack = make_pack()
        result = verify_pack(pack)
        self.assertTrue(result["ok"])
        self.assertTrue(result["all_unique"])
        self.assertEqual(result["count"], 3)
        self.assertEqual(result["states_checked"], 3 * 2**2)
        self.assertEqual(result["failures"], [])


class TestReviewFixes(unittest.TestCase):
    """Regressions for issues found reviewing the first hardening pass."""

    def _big_board_pack(self, copies):
        pack = make_pack()
        pack["manifest"]["count"] = copies
        pack["manifest"]["generator_params"].update(
            width=128, height=128, mirrors=18, walls=0
        )
        record = deepcopy(pack["levels"][0])
        record["level"] = {
            "width": 128,
            "height": 128,
            "emitter": [0, 0],
            "direction": "E",
            "target": [127, 127],
            "walls": [],
            "mirrors": [[x, 1] for x in range(18)],
        }
        record["difficulty"]["mirrors"] = 18
        record["difficulty"]["states_checked"] = 262_144
        record["proof"]["states_checked"] = 262_144
        pack["levels"] = [deepcopy(record) for _ in range(copies)]
        return pack

    def test_verify_work_budget_bounds_large_boards(self):
        """32 max-mirror levels on 128x128 boards fit the assignment
        budget exactly but exceed the estimated beam-step budget."""
        pack = self._big_board_pack(32)
        with patch(
            "puzzle_verifier.core.analyze_level",
            side_effect=AssertionError("Analysis started before rejection"),
        ) as analyze:
            with self.assertRaisesRegex(ValueError, r"beam steps"):
                verify_pack(pack)
            analyze.assert_not_called()

    def test_write_pack_enforces_serialized_byte_limits(self):
        """A pack whose serialized form exceeds the reader limits is
        rejected before publishing, so written packs always read back."""
        pack = make_pack()
        with TemporaryDirectory() as temporary:
            destination = Path(temporary) / "pack.jsonl"
            with patch("puzzle_verifier.core._MAX_PACK_BYTES", 10):
                with self.assertRaisesRegex(ValueError, r"byte limit"):
                    write_pack(pack, destination)
            self.assertFalse(destination.exists())

    def test_jsonl_blank_cr_line_rejected(self):
        """A blank CR-terminated line is not silently swallowed."""
        pack = make_pack()
        lines = pack_jsonl_lines(pack)
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "pack.jsonl"
            path.write_bytes(
                lines[0] + b"\r\r\n" + b"\n".join(lines[1:]) + b"\n"
            )
            with self.assertRaisesRegex(ValueError, r"blank"):
                read_pack(path)

    def test_huge_dimension_error_is_bounded(self):
        """Formatting the board-limit error never interpolates a huge int."""
        with self.assertRaisesRegex(ValueError, r"exceeds the limit"):
            Level(
                width=10**5000,
                height=5,
                emitter=(0, 0),
                direction="E",
                target=(4, 0),
                walls=frozenset(),
                mirrors=(),
            )

    def test_malformed_record_rejected_before_later_records(self):
        """Record validation happens as records are read, so a malformed
        first record is reported even if a later line is also invalid."""
        pack = make_pack()
        lines = pack_jsonl_lines(pack)
        bad_record = json.loads(lines[1])
        bad_record["level"]["width"] = 129
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "pack.jsonl"
            path.write_bytes(
                lines[0]
                + b"\n"
                + json.dumps(bad_record).encode()
                + b"\n{not json}\n"
            )
            with self.assertRaisesRegex(ValueError, r"levels\[0\]"):
                read_pack(path)


import signal
from contextlib import contextmanager
from threading import current_thread, main_thread


class TestPackFuzzHardening(unittest.TestCase):
    """Exercise pack readers and verification with reproducible mutations."""

    @staticmethod
    def _jsonl_bytes(pack):
        """Return individual JSONL lines as bytes without terminators."""
        lines = []
        for line in pack_jsonl_lines(pack):
            if isinstance(line, str):
                line = line.encode("utf-8")
            lines.append(line.rstrip(b"\r\n"))
        return lines

    @staticmethod
    def _flip_bytes(rng, data):
        """Flip random bits in one to four distinct bytes."""
        mutated = bytearray(data)
        count = rng.randint(1, min(4, len(mutated)))
        for index in rng.sample(range(len(mutated)), count):
            mutated[index] ^= 1 << rng.randrange(8)
        return bytes(mutated)

    @contextmanager
    def _case_timeout(self):
        """Interrupt stalled cases when an unused POSIX timer is available."""
        if (
            not hasattr(signal, "setitimer")
            or current_thread() is not main_thread()
            or signal.getsignal(signal.SIGALRM) != signal.SIG_DFL
            or signal.getitimer(signal.ITIMER_REAL) != (0.0, 0.0)
        ):
            yield
            return

        def expired(signum, frame):
            """Fail rather than leave a stalled reader running."""
            self.fail("Pack fuzz case exceeded the five-second timeout")

        previous = signal.signal(signal.SIGALRM, expired)
        try:
            signal.setitimer(signal.ITIMER_REAL, 5.0)
            yield
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0.0)
            signal.signal(signal.SIGALRM, previous)

    def _assert_verification_result(self, result):
        """Require a structured result without assuming claims are correct."""
        self.assertIsInstance(result, dict)
        self.assertIsInstance(result.get("ok"), bool)
        self.assertIsInstance(result.get("results"), list)
        self.assertEqual(result.get("count"), len(result["results"]))

    def _mutate_jsonl(self, rng, original, lines, operation):
        """Apply one byte-level or whole-line mutation to clean input."""
        if operation == "truncate":
            return original[:rng.randrange(len(original))]

        if operation == "flip":
            return self._flip_bytes(rng, original)

        if operation == "insert":
            position = rng.randrange(len(original) + 1)
            payload = rng.choice((
                b"\x00",
                b"\xff",
                b"\n",
                b"\r",
                b"\r\n",
                b"\x00\xff\n\r",
                bytes(rng.randrange(256) for _ in range(rng.randint(1, 12))),
            ))
            return original[:position] + payload + original[position:]

        mutated = list(lines)
        if operation == "duplicate":
            index = rng.randrange(len(mutated))
            mutated.insert(index, mutated[index])
        elif operation == "delete":
            del mutated[rng.randrange(len(mutated))]
        elif operation == "swap":
            first, second = rng.sample(range(len(mutated)), 2)
            mutated[first], mutated[second] = mutated[second], mutated[first]
        else:
            self.fail(f"Unknown JSONL mutation: {operation}")

        return b"\n".join(mutated) + b"\n"

    def test_fuzz_jsonl_pack_bytes(self):
        """Mutated JSONL must be rejected cleanly or remain verifiable."""
        rng = random.Random(0xB17EF022)
        pack = make_pack()
        lines = self._jsonl_bytes(pack)
        self.assertGreaterEqual(len(lines), 2)
        original = b"\n".join(lines) + b"\n"

        operations = [
            "truncate",
            "flip",
            "insert",
            "duplicate",
            "delete",
            "swap",
        ] * 100
        rng.shuffle(operations)

        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "fuzz.jsonl"
            path.write_bytes(original)
            self.assertEqual(read_pack(path), pack)

            for iteration, operation in enumerate(operations):
                with self.subTest(iteration=iteration, operation=operation):
                    mutated = self._mutate_jsonl(
                        rng, original, lines, operation
                    )
                    path.write_bytes(mutated)

                    with self._case_timeout():
                        try:
                            loaded = read_pack(path)
                        except ValueError:
                            continue

                        self.assertIsInstance(loaded, dict)
                        try:
                            result = verify_pack(loaded)
                        except ValueError:
                            # Verification may reject a resource budget.
                            continue

                        self._assert_verification_result(result)

    def test_fuzz_directory_pack_files(self):
        """Corrupt directory contents and restore every changed file."""
        rng = random.Random(0xD1EC7027)
        pack = make_pack()
        operations = [
            "truncate",
            "flip",
            "rename",
            "extra",
            "remove",
        ] * 40
        rng.shuffle(operations)

        with TemporaryDirectory() as temporary:
            root = Path(temporary) / "pack"
            write_pack(pack, root)
            self.assertEqual(read_pack(root), pack)

            manifest = root / "manifest.json"
            levels = sorted(root.glob("level-*.json"))
            self.assertTrue(levels)
            originals = {
                path: path.read_bytes() for path in [manifest, *levels]
            }
            renamed = root / "level-998.json"
            extra = root / "level-999.json"
            self.assertFalse(renamed.exists())
            self.assertFalse(extra.exists())

            for iteration, operation in enumerate(operations):
                level = rng.choice(levels)
                target = level
                if operation in ("truncate", "flip"):
                    target = rng.choice((manifest, level))

                with self.subTest(
                    iteration=iteration,
                    operation=operation,
                    filename=target.name,
                ):
                    original = originals[target]
                    try:
                        if operation == "truncate":
                            cut = rng.randrange(len(original))
                            target.write_bytes(original[:cut])
                        elif operation == "flip":
                            target.write_bytes(self._flip_bytes(rng, original))
                        elif operation == "rename":
                            target.rename(renamed)
                        elif operation == "extra":
                            extra.write_bytes(original)
                        else:
                            target.unlink()

                        with self._case_timeout():
                            try:
                                loaded = read_pack(root)
                            except ValueError:
                                continue
                            self.assertIsInstance(loaded, dict)
                    finally:
                        if operation == "rename":
                            renamed.rename(target)
                        elif operation == "extra":
                            extra.unlink()
                        else:
                            target.write_bytes(original)

            self.assertEqual(read_pack(root), pack)

    def test_jsonl_bounded_line_edges(self):
        """Enforce byte limits excluding LF, CRLF, and absent final LF."""
        pack = make_pack()
        lines = self._jsonl_bytes(pack)
        self.assertGreaterEqual(len(lines), 2)

        manifest_limit = 65_536
        record_limit = 1_048_576
        cases = (
            ("manifest", 0, manifest_limit, b"\n"),
            ("manifest", 0, manifest_limit, b"\r\n"),
            ("record", 1, record_limit, b"\n"),
            ("record", 1, record_limit, b"\r\n"),
            ("final_record", len(lines) - 1, record_limit, b""),
        )

        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "boundary.jsonl"

            for label, index, limit, ending in cases:
                for excess in (0, 1):
                    size = limit + excess
                    with self.subTest(
                        line=label, size=size, terminator=ending
                    ):
                        content = lines[index]
                        self.assertLess(len(content), size)
                        padded = content + b" " * (size - len(content))
                        self.assertEqual(len(padded), size)

                        chunks = [line + b"\n" for line in lines]
                        chunks[index] = padded + ending
                        path.write_bytes(b"".join(chunks))

                        if excess:
                            with self.assertRaises(ValueError):
                                read_pack(path)
                        else:
                            self.assertEqual(read_pack(path), pack)

    def test_fuzz_malformed_manifest_values(self):
        """Malformed manifest values must not leak internal exceptions."""
        rng = random.Random(0x5EEDFACE)
        original = make_pack()
        manifest = original["manifest"]
        params = manifest["generator_params"]

        fields = [(None, name) for name in sorted(manifest)]
        fields.extend(
            ("generator_params", name) for name in sorted(params)
        )

        values = (
            None,
            True,
            False,
            0,
            1,
            2,
            -1,
            -1000,
            129,
            1001,
            1_000_001,
            2**63,
            -(2**63) - 1,
            1 << 4096,
            -(1 << 4096),
            0.0,
            1.0,
            -0.5,
            3.14159,
            float("inf"),
            float("-inf"),
            float("nan"),
            "",
            " ",
            "2",
            "not-an-integer",
            "\x00",
            "x" * 201,
            [],
            [1, 2],
            [None, {"nested": True}],
            {},
            {"width": 7},
            {"unexpected": [False]},
        )

        for iteration in range(500):
            pack = deepcopy(original)
            mutated = pack["manifest"]
            parent, name = rng.choice(fields)
            destination = mutated if parent is None else mutated[parent]

            if rng.randrange(4) == 0:
                value = rng.randint(-20, 150)
            else:
                value = deepcopy(rng.choice(values))

            destination[name] = value
            field = name if parent is None else f"{parent}.{name}"

            with self.subTest(
                iteration=iteration,
                field=field,
                value_type=type(value).__name__,
            ):
                with self._case_timeout():
                    try:
                        result = verify_pack(pack)
                    except (ValueError, TypeError):
                        continue

                    self._assert_verification_result(result)
                    self.assertEqual(result["count"], len(original["levels"]))
