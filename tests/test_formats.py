"""Tests for puzzle_verifier.formats."""

import json
import random
import unittest
from dataclasses import FrozenInstanceError
from unittest.mock import patch

from puzzle_verifier import core, formats
from puzzle_verifier.core import Level, analyze_level, render_level
from puzzle_verifier.formats import (
    FormatError,
    FormatIssue,
    ParsedLevel,
    ascii_to_json,
    json_to_ascii,
    level_from_ascii,
    level_from_json,
    level_to_ascii,
    level_to_json,
    levels_from_ascii,
    levels_to_ascii,
    parse_ascii,
    parse_ascii_pack,
    validate_ascii,
)


VERSION_HEADER = "; puzzle-verifier ascii v1"
EMPTY_HEADER = "; orientations: empty"


def make_level(
    width=2,
    height=1,
    emitter=(0, 0),
    direction="E",
    target=(1, 0),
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


def make_asymmetric_level():
    return make_level(
        width=3,
        height=2,
        target=(2, 0),
        walls=((1, 1),),
        mirrors=((2, 1), (1, 0)),
    )


def generated_levels(seed=17429):
    rng = random.Random(seed)
    sizes = ((2, 1), (1, 7), (8, 1), (3, 3), (5, 4), (8, 6), (12, 3))

    for width, height in sizes:
        cells = [(x, y) for y in range(height) for x in range(width)]
        for index in range(6):
            rng.shuffle(cells)
            available = len(cells) - 2
            maximum = min(18, available)
            if index == 0:
                mirror_count = 0
            elif index == 1:
                mirror_count = maximum
            else:
                mirror_count = rng.randint(0, maximum)
            wall_count = rng.randint(0, available - mirror_count)
            mirrors = tuple(cells[2:2 + mirror_count])
            walls = cells[2 + mirror_count:2 + mirror_count + wall_count]
            level = make_level(
                width=width,
                height=height,
                emitter=cells[0],
                direction=rng.choice(("N", "E", "S", "W")),
                target=cells[1],
                walls=walls,
                mirrors=mirrors,
            )
            orientations = tuple(rng.choice(("/", "\\")) for _ in mirrors)
            yield level, orientations


def issue_key(issue):
    return issue.severity, issue.code, issue.line, issue.column, issue.cell


def issue_keys(issues):
    return [issue_key(issue) for issue in issues]


def canonicalize(text):
    parsed = parse_ascii(text)
    return level_to_ascii(parsed.level, parsed.orientations)


class CanonicalAsciiExportTests(unittest.TestCase):
    def test_minimal_level(self):
        self.assertEqual(
            level_to_ascii(make_level()),
            "; puzzle-verifier ascii v1\n; mirrors:\n> T",
        )

    def test_zero_mirrors_without_assignment(self):
        level = make_level()
        text = level_to_ascii(level, None)
        self.assertEqual(text, VERSION_HEADER + "\n; mirrors:\n> T")
        self.assertIsNone(parse_ascii(text).orientations)

    def test_zero_mirrors_with_explicit_empty_assignment(self):
        level = make_level()
        expected = (
            "; puzzle-verifier ascii v1\n"
            "; mirrors:\n"
            "; orientations: empty\n"
            "> T"
        )
        self.assertEqual(level_to_ascii(level, ()), expected)
        self.assertEqual(level_to_ascii(level, []), expected)
        self.assertEqual(parse_ascii(expected), ParsedLevel(level, ()))

    def test_empty_assignment_is_distinct_from_no_assignment(self):
        level = make_level()
        unspecified = level_to_ascii(level)
        explicit = level_to_ascii(level, ())
        self.assertNotEqual(unspecified, explicit)
        self.assertEqual(explicit.replace(EMPTY_HEADER + "\n", ""), unspecified)
        self.assertIsNone(parse_ascii(unspecified).orientations)
        self.assertEqual(parse_ascii(explicit).orientations, ())

    def test_non_row_major_mirror_order_without_assignment(self):
        self.assertEqual(
            level_to_ascii(make_asymmetric_level()),
            "; puzzle-verifier ascii v1\n"
            "; mirrors: 2,1 1,0\n"
            "> ? T\n"
            ". # ?",
        )

    def test_non_row_major_mirror_order_with_assignment(self):
        self.assertEqual(
            level_to_ascii(make_asymmetric_level(), ("\\", "/")),
            "; puzzle-verifier ascii v1\n"
            "; mirrors: 2,1 1,0\n"
            "> / T\n"
            ". # \\",
        )

    def test_all_emitter_symbols(self):
        for direction, symbol in (("N", "^"), ("E", ">"), ("S", "v"), ("W", "<")):
            with self.subTest(direction=direction):
                level = make_level(direction=direction)
                self.assertEqual(
                    level_to_ascii(level),
                    VERSION_HEADER + "\n; mirrors:\n" + symbol + " T",
                )

    def test_vertical_level(self):
        level = make_level(width=1, height=3, direction="S", target=(0, 2))
        self.assertEqual(
            level_to_ascii(level),
            VERSION_HEADER + "\n; mirrors:\nv\n.\nT",
        )

    def test_multidigit_coordinates_and_empty_terrain(self):
        level = make_level(
            width=12,
            target=(11, 0),
            walls=((3, 0), (8, 0)),
            mirrors=((10, 0), (2, 0)),
        )
        self.assertEqual(
            level_to_ascii(level, ("/", "\\")),
            "; puzzle-verifier ascii v1\n"
            "; mirrors: 10,0 2,0\n"
            "> . \\ # . . . . # . / T",
        )

    def test_headerless_zero_mirrors(self):
        self.assertEqual(level_to_ascii(make_level(), include_header=False), "> T")

    def test_headerless_row_major_mirrors(self):
        level = make_level(
            width=3,
            height=2,
            target=(2, 0),
            walls=((1, 1),),
            mirrors=((1, 0), (0, 1)),
        )
        self.assertEqual(
            level_to_ascii(level, include_header=False),
            "> ? T\n? # .",
        )
        text = level_to_ascii(level, ("/", "\\"), include_header=False)
        self.assertEqual(text, "> / T\n\\ # .")
        self.assertEqual(parse_ascii(text), ParsedLevel(level, ("/", "\\")))

    def test_headerless_rejects_non_row_major_order(self):
        level = make_asymmetric_level()
        for orientations in (None, ("/", "\\"), ("/", "/")):
            with self.subTest(orientations=orientations):
                with self.assertRaises(ValueError):
                    level_to_ascii(level, orientations, include_header=False)

    def test_headerless_rejects_explicit_empty_assignment(self):
        for orientations in ((), []):
            with self.subTest(orientations=orientations):
                with self.assertRaises(ValueError):
                    level_to_ascii(make_level(), orientations, include_header=False)

    def test_export_does_not_require_a_solving_assignment(self):
        level = make_level(
            width=2, height=2, target=(1, 1), mirrors=((1, 0),)
        )
        self.assertEqual(
            level_to_ascii(level, ("/",)),
            VERSION_HEADER + "\n; mirrors: 1,0\n> /\n. T",
        )

    def test_deterministic_output_and_canonical_whitespace(self):
        level = make_asymmetric_level()
        first = level_to_ascii(level, ["\\", "/"])
        for _ in range(5):
            self.assertEqual(level_to_ascii(level, ("\\", "/")), first)
        self.assertTrue(first.isascii())
        self.assertNotIn("\r", first)
        self.assertNotIn("\t", first)
        self.assertNotIn("*", first)
        self.assertFalse(first.endswith("\n"))
        self.assertEqual(len(first.split("\n")), level.height + 2)
        for line in first.split("\n"):
            self.assertTrue(line)
            self.assertEqual(line, line.strip())
            self.assertNotIn("  ", line)

    def test_export_requires_level_and_boolean_header_flag(self):
        with self.assertRaises(TypeError):
            level_to_ascii(make_level().to_dict())
        for value in (0, 1, None, "false"):
            with self.subTest(include_header=value):
                with self.assertRaises(TypeError):
                    level_to_ascii(make_level(), include_header=value)


class FormatRoundTripTests(unittest.TestCase):
    def assert_round_trips(self, level, orientations):
        layout = level_to_ascii(level)
        assigned = level_to_ascii(level, orientations)
        encoded = level_to_json(level)

        self.assertEqual(level_from_ascii(layout), level)
        self.assertEqual(parse_ascii(assigned).orientations, tuple(orientations))
        self.assertIsNone(parse_ascii(layout).orientations)
        self.assertEqual(level_from_json(encoded), level)
        self.assertEqual(json.loads(ascii_to_json(layout)), level.to_dict())
        self.assertEqual(level_from_ascii(json_to_ascii(encoded)), level)

        self.assertEqual(parse_ascii(layout), ParsedLevel(level))
        self.assertEqual(parse_ascii(assigned), ParsedLevel(level, tuple(orientations)))
        self.assertEqual(level_from_ascii(assigned), level)
        self.assertEqual(level_to_ascii(level_from_ascii(layout)), layout)
        self.assertEqual(canonicalize(assigned), assigned)
        self.assertEqual(level_to_json(level_from_json(encoded)), encoded)
        self.assertEqual(json_to_ascii(encoded), layout)
        self.assertEqual(json_to_ascii(encoded, orientations), assigned)
        self.assertEqual(ascii_to_json(assigned), encoded)

    def test_minimal_horizontal_level(self):
        level = make_level()
        self.assertEqual(level.walls, frozenset())
        self.assertEqual(level.mirrors, ())
        self.assert_round_trips(level, ())

    def test_minimal_vertical_level(self):
        level = make_level(width=1, height=2, direction="S", target=(0, 1))
        self.assert_round_trips(level, [])

    def test_all_four_directions_including_outward_facing(self):
        for direction in ("N", "E", "S", "W"):
            with self.subTest(direction=direction):
                self.assert_round_trips(make_level(direction=direction), ())

    def test_one_column_with_walls_and_mirrors(self):
        level = make_level(
            width=1,
            height=7,
            emitter=(0, 6),
            direction="N",
            target=(0, 0),
            walls=((0, 3),),
            mirrors=((0, 5), (0, 1), (0, 4)),
        )
        self.assert_round_trips(level, ("\\", "/", "/"))

    def test_one_row_with_walls_and_mirrors(self):
        level = make_level(
            width=8,
            emitter=(7, 0),
            direction="W",
            target=(0, 0),
            walls=((2, 0), (4, 0)),
            mirrors=((6, 0), (1, 0)),
        )
        self.assert_round_trips(level, ["/", "\\"])

    def test_wall_immediately_in_front_of_emitter(self):
        level = make_level(width=3, target=(2, 0), walls=((1, 0),))
        self.assert_round_trips(level, ())

    def test_asymmetric_mirror_order(self):
        self.assert_round_trips(make_asymmetric_level(), ("\\", "/"))

    def test_exactly_eighteen_mirrors_without_analysis(self):
        mirrors = tuple((x, 0) for x in range(18, 0, -1))
        level = make_level(width=20, target=(19, 0), mirrors=mirrors)
        orientations = ("/", "\\") * 9
        with patch("puzzle_verifier.formats.analyze_level") as analyze:
            self.assert_round_trips(level, orientations)
            report = validate_ascii(level_to_ascii(level))
            self.assertIs(report["ok"], True)
            self.assertEqual(report["mirrors"], 18)
            self.assertIsNone(report["solution_count"])
            analyze.assert_not_called()

    def test_generated_levels(self):
        for index, (level, orientations) in enumerate(generated_levels()):
            with self.subTest(
                index=index,
                width=level.width,
                height=level.height,
                mirrors=len(level.mirrors),
            ):
                self.assert_round_trips(level, orientations)

    def test_generated_serialization_is_repeatable(self):
        first = list(generated_levels(seed=918))
        second = list(generated_levels(seed=918))
        self.assertEqual(first, second)
        for (level, assignment), (other, other_assignment) in zip(first, second):
            with self.subTest(level=level):
                self.assertEqual(
                    level_to_ascii(level, assignment),
                    level_to_ascii(other, other_assignment),
                )
                self.assertEqual(level_to_json(level), level_to_json(other))


class MirrorOrientationTests(unittest.TestCase):
    def test_header_order_controls_orientation_indices(self):
        text = "; mirrors: 2,1 1,0\n> / T\n. # \\"
        parsed = parse_ascii(text)
        self.assertEqual(parsed.level, make_asymmetric_level())
        self.assertEqual(parsed.level.mirrors, ((2, 1), (1, 0)))
        self.assertEqual(parsed.orientations, ("\\", "/"))
        self.assertEqual(parsed.warnings, ())

    def test_without_header_order_is_y_then_x(self):
        parsed = parse_ascii(">./\n\\#T")
        self.assertEqual(parsed.level.mirrors, ((2, 0), (0, 1)))
        self.assertEqual(parsed.orientations, ("/", "\\"))
        self.assertEqual(parsed.level.walls, frozenset({(1, 1)}))

    def test_three_cycle_projects_orientations_by_coordinate(self):
        level = make_level(
            width=4,
            height=2,
            target=(3, 1),
            walls=((1, 1),),
            mirrors=((0, 1), (1, 0), (3, 0)),
        )
        header = VERSION_HEADER + "\n; mirrors: 0,1 1,0 3,0\n"
        cases = (
            (("\\", "/", "/"), "> / . /\n\\ # . T"),
            (("/", "\\", "/"), "> \\ . /\n/ # . T"),
            (("/", "/", "\\"), "> / . \\\n/ # . T"),
        )
        for orientations, grid in cases:
            with self.subTest(orientations=orientations):
                text = header + grid
                self.assertEqual(level_to_ascii(level, orientations), text)
                self.assertEqual(parse_ascii(text), ParsedLevel(level, orientations))

    def test_headerless_import_preserves_orientation_by_cell_not_index(self):
        grid = "> / T\n. # \\"
        ordered = parse_ascii("; mirrors: 2,1 1,0\n" + grid)
        visible = parse_ascii(grid)
        self.assertEqual(ordered.level.mirrors, ((2, 1), (1, 0)))
        self.assertEqual(visible.level.mirrors, ((1, 0), (2, 1)))
        self.assertEqual(ordered.orientations, ("\\", "/"))
        self.assertEqual(visible.orientations, ("/", "\\"))
        self.assertEqual(
            dict(zip(ordered.level.mirrors, ordered.orientations)),
            dict(zip(visible.level.mirrors, visible.orientations)),
        )

    def test_all_unknown_mirrors(self):
        parsed = parse_ascii(">???T")
        self.assertEqual(parsed.level.mirrors, ((1, 0), (2, 0), (3, 0)))
        self.assertIsNone(parsed.orientations)
        self.assertEqual(parsed.warnings, ())

    def test_all_specified_mirrors(self):
        for symbols in ("///", "\\\\\\", "/\\/", "\\//"):
            with self.subTest(symbols=symbols):
                parsed = parse_ascii(">" + symbols + "T")
                self.assertEqual(parsed.orientations, tuple(symbols))
                self.assertIsInstance(parsed.orientations, tuple)
                self.assertEqual(parsed.warnings, ())

    def test_mixed_orientations_warn_at_first_opposite_status(self):
        for text in (">??/\\T", ">/\\??T"):
            with self.subTest(text=text):
                parsed = parse_ascii(text)
                self.assertIsNone(parsed.orientations)
                self.assertEqual(len(parsed.level.mirrors), 4)
                self.assertEqual(
                    issue_keys(parsed.warnings),
                    [("warning", "mixed_orientations", 1, 4, (3, 0))],
                )

    def test_mixed_warning_uses_grid_encounter_order_not_header_order(self):
        text = "; mirrors: 2,1 1,0\n> ? T\n. # \\"
        parsed = parse_ascii(text)
        self.assertEqual(parsed.level, make_asymmetric_level())
        self.assertIsNone(parsed.orientations)
        self.assertEqual(
            issue_keys(parsed.warnings),
            [("warning", "mixed_orientations", 3, 5, (2, 1))],
        )

    def test_ordered_sequence_is_snapshotted(self):
        orientations = ["\\", "/"]
        text = level_to_ascii(make_asymmetric_level(), orientations)
        orientations.reverse()
        parsed = parse_ascii(text)
        self.assertEqual(parsed.orientations, ("\\", "/"))
        self.assertIsInstance(parsed.orientations, tuple)

    def test_assignment_requires_exact_length(self):
        for assignment in ((), ("/",), ("/", "\\", "/")):
            with self.subTest(assignment=assignment):
                with self.assertRaises(ValueError):
                    level_to_ascii(make_asymmetric_level(), assignment)

    def test_assignment_rejects_invalid_symbols(self):
        for symbol in ("?", "", "//", "x", "／"):
            with self.subTest(symbol=symbol):
                with self.assertRaises(ValueError):
                    level_to_ascii(make_asymmetric_level(), ("/", symbol))

    def test_assignment_rejects_wrong_types_and_unordered_collections(self):
        for assignment in ({"/", "\\"}, {0: "/", 1: "\\"}, ("/", None), 42):
            with self.subTest(assignment=assignment):
                with self.assertRaises(TypeError):
                    level_to_ascii(make_asymmetric_level(), assignment)


class AsciiInputVariationTests(unittest.TestCase):
    def test_compact_spaced_and_mixed_row_modes(self):
        expected = make_level(
            width=3,
            height=2,
            target=(2, 0),
            walls=((1, 1),),
            mirrors=((1, 0), (2, 1)),
        )
        for grid in (
            ">?T\n.#?",
            "> ? T\n. # ?",
            ">?T\n. # ?",
            "> ? T\n.#?",
            ">\t?\tT\n.\t#\t?",
            ">  ?   T\n.    #  ?",
            " \t>?T \t\n\t.  #\t ?   ",
        ):
            with self.subTest(grid=grid):
                self.assertEqual(parse_ascii(grid), ParsedLevel(expected))

    def test_single_cell_rows_with_trailing_spaces(self):
        level = make_level(width=1, height=3, direction="S", target=(0, 2))
        self.assertEqual(parse_ascii(" v  \n\t.\t\n T   "), ParsedLevel(level))

    def test_horizontal_whitespace_never_creates_empty_cells(self):
        self.assertEqual(parse_ascii(">     \t  T"), ParsedLevel(make_level()))

    def test_blank_lines_do_not_count_as_grid_rows(self):
        level = make_level(width=1, height=2, direction="S", target=(0, 1))
        self.assertEqual(parse_ascii("\n\t\nv\n \t \n\nT\n\n"), ParsedLevel(level))

    def test_lf_crlf_initial_bom_and_trailing_newlines(self):
        original = level_to_ascii(make_asymmetric_level(), ("\\", "/"))
        expected = ParsedLevel(make_asymmetric_level(), ("\\", "/"))
        for ending in ("\n", "\r\n"):
            for prefix in ("", "\ufeff"):
                for trailing in (0, 1, 4):
                    with self.subTest(ending=ending, prefix=prefix, trailing=trailing):
                        text = prefix + original.replace("\n", ending) + ending * trailing
                        self.assertEqual(parse_ascii(text), expected)

    def test_comments_before_between_and_after_grid_rows(self):
        text = (
            "  ; author: Zoë 雪\n"
            "; notes:\tordinary comment\n"
            "; mirrors: 2,1 1,0\n"
            "> / T\n"
            "\t; another comment with > T ? *\n"
            ". # \\\n"
            "; end"
        )
        self.assertEqual(parse_ascii(text), ParsedLevel(make_asymmetric_level(), ("\\", "/")))

    def test_reserved_keywords_require_word_boundaries(self):
        text = (
            "; mirrorsExtra: 999,999\n"
            "; orientations_note: empty\n"
            "; puzzle-verifier ascii2 v9\n"
            "; puzzle-verifier other v9\n"
            ">T"
        )
        self.assertEqual(parse_ascii(text), ParsedLevel(make_level()))

    def test_headers_in_reverse_order_with_horizontal_whitespace(self):
        text = (
            "\t;orientations \t: \tempty \t\n"
            " ; mirrors\t: \t\n"
            ";puzzle-verifier\tascii  v1\t\n"
            ">T"
        )
        self.assertEqual(parse_ascii(text), ParsedLevel(make_level(), ()))

    def test_mirrors_header_with_tabs_and_no_space_after_colon(self):
        text = ";mirrors\t:2,1\t 1,0  \n>/T\n.#\\"
        self.assertEqual(parse_ascii(text), ParsedLevel(make_asymmetric_level(), ("\\", "/")))

    def test_empty_marker_without_other_headers(self):
        self.assertEqual(parse_ascii("; orientations: empty\n>T"), ParsedLevel(make_level(), ()))

    def test_bom_and_tabs_count_as_original_character_columns(self):
        parsed = parse_ascii("\ufeff\t>  *\tT \r\n")
        self.assertEqual(parsed.level, make_level(width=3, target=(2, 0)))
        self.assertEqual(
            issue_keys(parsed.warnings),
            [("warning", "beam_overlay_ignored", 1, 6, (1, 0))],
        )


class RendererCompatibilityTests(unittest.TestCase):
    def test_render_level_without_solution(self):
        level = make_level(
            width=4,
            height=2,
            target=(1, 1),
            walls=((0, 1),),
            mirrors=((3, 0), (3, 1)),
        )
        self.assertEqual(parse_ascii(render_level(level)), ParsedLevel(level))

    def test_render_level_with_solution(self):
        level = make_level(
            width=4,
            height=2,
            target=(1, 1),
            walls=((0, 1),),
            mirrors=((3, 0), (3, 1)),
        )
        solution = core.solve(level)["first_solution"]
        text = render_level(level, solution)
        parsed = parse_ascii(text)
        self.assertEqual(parsed.level, level)
        self.assertEqual(parsed.orientations, ("\\", "/"))
        self.assertIn("*", text)
        self.assertEqual(
            issue_keys(parsed.warnings),
            [("warning", "beam_overlay_ignored", 1, text.index("*") + 1, (1, 0))],
        )

    def test_multiple_overlay_cells_become_empty_with_one_warning(self):
        text = "> * * \\\n# T * /"
        level = make_level(
            width=4,
            height=2,
            target=(1, 1),
            walls=((0, 1),),
            mirrors=((3, 0), (3, 1)),
        )
        parsed = parse_ascii(text)
        self.assertEqual(parsed.level, level)
        self.assertEqual(parsed.orientations, ("\\", "/"))
        self.assertEqual(
            issue_keys(parsed.warnings),
            [("warning", "beam_overlay_ignored", 1, 3, (1, 0))],
        )
        self.assertEqual(level_from_ascii(text), level)
        self.assertEqual(
            canonicalize(text),
            VERSION_HEADER + "\n; mirrors: 3,0 3,1\n> . . \\\n# T . /",
        )

    def test_overlay_need_not_describe_a_possible_beam(self):
        parsed = parse_ascii("<T.\n***")
        self.assertEqual(parsed.level, make_level(width=3, height=2, direction="W"))
        self.assertIsNone(parsed.orientations)
        self.assertEqual(
            issue_keys(parsed.warnings),
            [("warning", "beam_overlay_ignored", 2, 1, (0, 1))],
        )


class _FormatFailureCase(unittest.TestCase):
    def assertFormatFailure(self, text, *expected, reader=parse_ascii):
        with self.assertRaises(FormatError) as caught:
            reader(text)
        error = caught.exception
        self.assertIsInstance(error.issues, tuple)
        self.assertEqual(issue_keys(error.issues), list(expected))
        return error


class TestAsciiDiagnostics(_FormatFailureCase):
    def test_collects_independent_errors_and_warnings_in_source_order(self):
        error = self.assertFormatFailure(
            ">*?T\n\t@/T^X\n..",
            ("warning", "beam_overlay_ignored", 1, 2, (1, 0)),
            ("error", "unknown_character", 2, 2, (0, 1)),
            ("warning", "mixed_orientations", 2, 3, (1, 1)),
            ("error", "duplicate_target", 2, 4, (2, 1)),
            ("error", "duplicate_emitter", 2, 5, (3, 1)),
            ("error", "unknown_character", 2, 6, (4, 1)),
            ("error", "ragged_row", 2, 6, (4, 1)),
            ("error", "ragged_row", 3, 3, (2, 2)),
        )
        self.assertEqual(
            str(error),
            "6 format errors at line 2, column 2 (cell (0, 1)): "
            "unknown_character: Unknown grid character '@'",
        )

    def test_unlocated_errors_follow_located_issues(self):
        error = self.assertFormatFailure(
            "*X",
            ("warning", "beam_overlay_ignored", 1, 1, (0, 0)),
            ("error", "unknown_character", 1, 2, (1, 0)),
            ("error", "missing_emitter", None, None, None),
            ("error", "missing_target", None, None, None),
        )
        self.assertEqual(len(error.issues), 4)

    def test_single_unlocated_error_summary(self):
        error = self.assertFormatFailure(
            ">", ("error", "missing_target", None, None, None)
        )
        self.assertEqual(
            str(error),
            "1 format error: missing_target: The grid must contain a target",
        )

    def test_non_text_input(self):
        for text in (None, b">T", 42, [">T"]):
            with self.subTest(text=text):
                self.assertFormatFailure(
                    text, ("error", "not_text", None, None, None)
                )

    def test_empty_input(self):
        for text in ("", " \t", "\r\n\n \t\r\n", "\ufeff\t\n"):
            with self.subTest(text=text):
                self.assertFormatFailure(
                    text, ("error", "empty_input", None, None, None)
                )

    def test_no_grid_rows_suppresses_grid_checks(self):
        self.assertFormatFailure(
            "\n \t; notes: test\n; mirrors: 7,1\n" + EMPTY_HEADER,
            ("error", "no_grid_rows", 2, 3, None),
        )

    def test_isolated_cr_recovers_each_physical_line(self):
        self.assertFormatFailure(
            "\ufeff>T\r..\r..\r\n.!",
            ("error", "invalid_line_ending", 1, 4, None),
            ("error", "invalid_line_ending", 2, 3, None),
            ("error", "unknown_character", 4, 2, (1, 3)),
        )

    def test_unknown_grid_characters_are_not_aliases(self):
        for char in ("V", "t", "0", "O", "→", "／", "＼", "？", "Ｔ", "\u00a0"):
            with self.subTest(char=char):
                self.assertFormatFailure(
                    ">" + char + "T",
                    ("error", "unknown_character", 1, 2, (1, 0)),
                )

    def test_original_columns_include_bom_tabs_and_interior_bom(self):
        self.assertFormatFailure(
            "\ufeff\t> \tX T\n.\ufeff.",
            ("error", "unknown_character", 1, 6, (1, 0)),
            ("error", "unknown_character", 2, 2, (1, 1)),
        )

    def test_comment_controls_have_no_recovery_cell(self):
        self.assertFormatFailure(
            "; a\x00\t\x7f\n>T",
            ("error", "unknown_character", 1, 4, None),
            ("error", "unknown_character", 1, 6, None),
        )

    def test_each_missing_separator_in_spaced_tokens(self):
        self.assertFormatFailure(
            ">.. .T",
            ("error", "bad_row_spacing", 1, 2, (1, 0)),
            ("error", "bad_row_spacing", 1, 3, (2, 0)),
            ("error", "bad_row_spacing", 1, 6, (4, 0)),
        )

    def test_lexical_and_spacing_errors_share_a_cell_in_discovery_order(self):
        self.assertFormatFailure(
            ">X T",
            ("error", "unknown_character", 1, 2, (1, 0)),
            ("error", "bad_row_spacing", 1, 2, (1, 0)),
        )

    def test_ragged_short_insertion_and_long_first_extra_cell(self):
        self.assertFormatFailure(
            ">.T\n\t.  . \t\n. . .  #",
            ("error", "ragged_row", 2, 6, (2, 1)),
            ("error", "ragged_row", 3, 8, (3, 2)),
        )

    def test_missing_entities(self):
        for text, codes in (
            (".", ("missing_emitter", "missing_target")),
            ("T", ("missing_emitter",)),
            (">", ("missing_target",)),
        ):
            with self.subTest(text=text):
                self.assertFormatFailure(
                    text, *(("error", code, None, None, None) for code in codes)
                )

    def test_every_emitter_and_target_after_first_is_reported(self):
        self.assertFormatFailure(
            ">T\n^T\n<T",
            ("error", "duplicate_emitter", 2, 1, (0, 1)),
            ("error", "duplicate_target", 2, 2, (1, 1)),
            ("error", "duplicate_emitter", 3, 1, (0, 2)),
            ("error", "duplicate_target", 3, 2, (1, 2)),
        )

    def test_mirror_overflow_once_at_nineteenth_with_total(self):
        for count in (19, 23):
            with self.subTest(count=count):
                error = self.assertFormatFailure(
                    "> " + "? " * count + "T",
                    ("error", "too_many_mirrors", 1, 39, (19, 0)),
                )
                self.assertIn(f"found {count}", error.issues[0].message)

    def test_single_level_separator_is_excluded_from_grid_recovery(self):
        self.assertFormatFailure(
            ">.\n===\n.T\n===",
            ("error", "unexpected_separator", 2, 1, None),
            ("error", "unexpected_separator", 4, 1, None),
        )
        self.assertFormatFailure(
            "===", ("error", "unexpected_separator", 1, 1, None)
        )


class TestAsciiHeaderDiagnostics(_FormatFailureCase):
    def test_malformed_version_tokens(self):
        for token in ("V1", "v01", "v00", "v1.0", "v-1", "1", "v"):
            with self.subTest(token=token):
                self.assertFormatFailure(
                    f"; puzzle-verifier ascii {token}\n>T",
                    ("error", "bad_version_header", 1, 25, None),
                )

    def test_missing_version_and_trailing_annotation(self):
        for header, column in (
            ("; puzzle-verifier ascii", 24),
            ("; puzzle-verifier ascii \t", 24),
            ("; puzzle-verifier ascii: v1", 24),
            (VERSION_HEADER + " notes", 28),
        ):
            with self.subTest(header=header):
                self.assertFormatFailure(
                    header + "\n>T",
                    ("error", "bad_version_header", 1, column, None),
                )

    def test_reserved_version_prefix_is_case_sensitive_in_grammar(self):
        for header, column in (
            ("; Puzzle-verifier ascii v1", 3),
            ("; puzzle-verifier ASCII v1", 19),
        ):
            with self.subTest(header=header):
                self.assertFormatFailure(
                    header + "\n>T",
                    ("error", "bad_version_header", 1, column, None),
                )

    def test_unsupported_versions_still_collect_grid_errors(self):
        for version in ("v0", "v2", "v123456789"):
            with self.subTest(version=version):
                self.assertFormatFailure(
                    f"; puzzle-verifier ascii {version}\n>X",
                    ("error", "unsupported_version", 1, 25, None),
                    ("error", "unknown_character", 2, 2, (1, 0)),
                    ("error", "missing_target", None, None, None),
                )

    def test_duplicate_recognized_headers(self):
        for header in (VERSION_HEADER, "; mirrors:", EMPTY_HEADER):
            with self.subTest(header=header):
                self.assertFormatFailure(
                    f"{header}\n\t{header}\n{header}\n>T",
                    ("error", "duplicate_header", 2, 4, None),
                    ("error", "duplicate_header", 3, 3, None),
                )

    def test_duplicate_mirrors_header_disables_set_comparison(self):
        self.assertFormatFailure(
            "; mirrors: 9,9\n; mirrors:\n>?T",
            ("error", "duplicate_header", 2, 3, None),
        )

    def test_late_headers_but_not_ordinary_comments(self):
        for header in (VERSION_HEADER, "; mirrors: 8,8", EMPTY_HEADER):
            with self.subTest(header=header):
                self.assertFormatFailure(
                    f">T\n; notes: harmless\n \t{header}\n..",
                    ("error", "late_header", 3, 5, None),
                )

    def test_duplicate_late_malformed_header_tie_order(self):
        self.assertFormatFailure(
            "; mirrors:\n>T\n; MIRRORS:",
            ("error", "duplicate_header", 3, 3, None),
            ("error", "late_header", 3, 3, None),
            ("error", "bad_mirrors_header", 3, 3, None),
        )

    def test_mirrors_keyword_case_and_missing_colon(self):
        for header, column in (
            ("; Mirrors: 1,0", 3),
            ("; MIRRORS:", 3),
            ("; mirrors", 10),
            ("; mirrors 1,0", 11),
        ):
            with self.subTest(header=header):
                self.assertFormatFailure(
                    header + "\n>?T",
                    ("error", "bad_mirrors_header", 1, column, None),
                )

    def test_malformed_coordinate_tokens(self):
        for token in (
            "01,0", "1,00", "+1,0", "1,-0", "-1,0", "1,0,",
            "1,0;2,0", "1", ",0", "1,", "1.0,0", "１,0",
        ):
            with self.subTest(token=token):
                self.assertFormatFailure(
                    f"; mirrors: {token}\n>?T",
                    ("error", "bad_mirrors_header", 1, 12, None),
                )

    def test_spaces_around_coordinate_comma_report_each_bad_token(self):
        for token, columns in (
            ("1 ,0", (12, 14)),
            ("1, 0", (12, 15)),
            ("1 , 0", (12, 14, 16)),
        ):
            with self.subTest(token=token):
                self.assertFormatFailure(
                    f"; mirrors: {token}\n>?T",
                    *(("error", "bad_mirrors_header", 1, c, None) for c in columns),
                )

    def test_duplicate_coordinate_has_cell_and_suppresses_mismatch(self):
        self.assertFormatFailure(
            "; mirrors: 1,0 1,0\n>??T",
            ("error", "bad_mirrors_header", 1, 16, (1, 0)),
        )

    def test_all_bad_coordinates_and_decodable_duplicates_are_collected(self):
        self.assertFormatFailure(
            "; mirrors: 1,0 +2,0 1,0 bad\n>??T",
            ("error", "bad_mirrors_header", 1, 16, None),
            ("error", "bad_mirrors_header", 1, 21, (1, 0)),
            ("error", "bad_mirrors_header", 1, 25, None),
        )

    def test_oversized_coordinate_literal_is_a_format_error(self):
        huge = "9" * 10000
        for token in (huge + ",0", "1," + huge):
            with self.subTest(axis="x" if token.startswith("9") else "y"):
                self.assertFormatFailure(
                    f"; mirrors: {token}\n>?T",
                    ("error", "bad_mirrors_header", 1, 12, None),
                )

    def test_mirror_mismatch_reports_all_extras_and_omissions(self):
        self.assertFormatFailure(
            "; mirrors: 0,0 1,0 2,0 9,8\n>#.??T",
            ("error", "mirrors_header_mismatch", 1, 12, (0, 0)),
            ("error", "mirrors_header_mismatch", 1, 16, (1, 0)),
            ("error", "mirrors_header_mismatch", 1, 20, (2, 0)),
            ("error", "mirrors_header_mismatch", 1, 24, (9, 8)),
            ("error", "mirrors_header_mismatch", 2, 4, (3, 0)),
            ("error", "mirrors_header_mismatch", 2, 5, (4, 0)),
        )

    def test_empty_mirrors_header_asserts_no_mirrors(self):
        self.assertFormatFailure(
            "; mirrors:\n> ? T\n. . ?",
            ("error", "mirrors_header_mismatch", 2, 3, (1, 0)),
            ("error", "mirrors_header_mismatch", 3, 5, (2, 1)),
        )

    def test_unclean_grid_suppresses_mirror_set_comparison(self):
        for grid, expected in (
            (">?XT", ("error", "unknown_character", 2, 3, (2, 0))),
            (">? T", ("error", "bad_row_spacing", 2, 2, (1, 0))),
            (">?T\n..", ("error", "ragged_row", 3, 3, (2, 1))),
        ):
            with self.subTest(grid=grid):
                self.assertFormatFailure("; mirrors: 9,9\n" + grid, expected)

    def test_bad_orientations_marker_syntax(self):
        for header, column in (
            ("; Orientations: empty", 3),
            ("; orientations empty", 16),
            ("; orientations:", 16),
            ("; orientations: EMPTY", 17),
            ("; orientations: none", 17),
            ("; orientations: empty extra", 23),
        ):
            with self.subTest(header=header):
                self.assertFormatFailure(
                    header + "\n>T",
                    ("error", "bad_orientations_header", 1, column, None),
                )

    def test_empty_assignment_marker_rejects_grid_mirrors(self):
        for mirror in ("?", "/", "\\"):
            with self.subTest(mirror=mirror):
                self.assertFormatFailure(
                    EMPTY_HEADER + f"\n>{mirror}T",
                    ("error", "bad_orientations_header", 1, 17, None),
                )

    def test_reserved_words_require_boundaries_and_accept_horizontal_spacing(self):
        text = (
            "; mirrorsExtra: ignored\n; orientations2: ignored\n"
            "; puzzle-verifier asciiArt\n;\tmirrors \t: \t1,0 \t\n"
            ";puzzle-verifier\tascii\tv1\n>?T"
        )
        self.assertEqual(parse_ascii(text), ParsedLevel(
            make_level(width=3, target=(2, 0), mirrors=((1, 0),)), None
        ))


class TestAsciiValidationReports(unittest.TestCase):
    def assertReport(self, report, *, level=None, orientations=None,
                     issues=(), analysis=None):
        records = [issue.to_dict() for issue in issues]
        expected = {
            "ok": level is not None,
            "errors": [r for r in records if r["severity"] == "error"],
            "warnings": [r for r in records if r["severity"] == "warning"],
            "issues": records,
            "level": level.to_dict() if level is not None else None,
            "orientations": orientations,
            "width": level.width if level is not None else None,
            "height": level.height if level is not None else None,
            "mirrors": len(level.mirrors) if level is not None else None,
            "walls": len(level.walls) if level is not None else None,
        }
        for key in (
            "solution_count", "unique", "difficulty_score",
            "difficulty_band", "bends", "near_miss_count",
        ):
            expected[key] = analysis.get(key) if analysis is not None else None
        self.assertEqual(report, expected)
        self.assertIs(report["ok"], expected["ok"])
        self.assertIs(report["unique"], expected["unique"])
        self.assertEqual(json.loads(json.dumps(report)), report)

    def test_success_has_fixed_shape_without_implicit_analysis(self):
        with patch.object(formats, "analyze_level") as analyze:
            report = validate_ascii(">T")
        analyze.assert_not_called()
        self.assertReport(report, level=make_level())
        self.assertEqual((report["mirrors"], report["walls"]), (0, 0))
        self.assertIsNone(report["solution_count"])

    def test_report_preserves_assignment_order_and_explicit_empty_list(self):
        level = make_asymmetric_level()
        self.assertReport(
            validate_ascii("; mirrors: 2,1 1,0\n>/T\n.#\\"),
            level=level, orientations=["\\", "/"],
        )
        self.assertReport(
            validate_ascii(EMPTY_HEADER + "\n>T"),
            level=make_level(), orientations=[],
        )

    def test_invalid_report_retains_ordered_warnings_without_partial_layout(self):
        with patch.object(formats, "analyze_level") as analyze:
            report = validate_ascii(">*X?/", check_solvability=True)
        analyze.assert_not_called()
        self.assertReport(report, issues=(
            FormatIssue("warning", "beam_overlay_ignored",
                        "Beam overlay cells are treated as empty terrain", 1, 2, (1, 0)),
            FormatIssue("error", "unknown_character",
                        "Unknown grid character 'X'", 1, 3, (2, 0)),
            FormatIssue("warning", "mixed_orientations",
                        "Partially specified mirror assignments are discarded", 1, 5, (4, 0)),
            FormatIssue("error", "missing_target", "The grid must contain a target"),
        ))

    def test_non_text_report_has_full_failure_shape(self):
        with patch.object(formats, "analyze_level") as analyze:
            report = validate_ascii(None, check_solvability=True)
        analyze.assert_not_called()
        self.assertReport(report, issues=(
            FormatIssue("error", "not_text", "ASCII input must be a string"),
        ))

    def test_warnings_alone_do_not_invalidate_report(self):
        level = make_level(width=5, target=(4, 0), mirrors=((1, 0), (3, 0)))
        self.assertReport(validate_ascii(">/*?T"), level=level, issues=(
            FormatIssue("warning", "beam_overlay_ignored",
                        "Beam overlay cells are treated as empty terrain", 1, 3, (2, 0)),
            FormatIssue("warning", "mixed_orientations",
                        "Partially specified mirror assignments are discarded", 1, 4, (3, 0)),
        ))

    def test_unique_zero_mirror_analysis_runs_once(self):
        level = make_level()
        with patch.object(formats, "analyze_level", wraps=analyze_level) as analyze:
            report = validate_ascii(">T", check_solvability=True)
        analyze.assert_called_once_with(level)
        self.assertReport(report, level=level, analysis=analyze_level(level))
        self.assertEqual(report["solution_count"], 1)
        self.assertIs(report["unique"], True)
        self.assertEqual(report["bends"], 0)
        self.assertEqual(report["near_miss_count"], 0)

    def test_analysis_is_of_layout_not_supplied_assignment(self):
        level = make_level(width=2, height=2, target=(1, 1), mirrors=((1, 0),))
        report = validate_ascii(">/\n.T", check_solvability=True)
        self.assertReport(
            report, level=level, orientations=["/"], analysis=analyze_level(level)
        )
        self.assertEqual(report["solution_count"], 1)
        self.assertIs(report["unique"], True)

    def test_unsolvable_analysis_distinguishes_zero_false_and_none(self):
        for text in ("<T", ">#T"):
            with self.subTest(text=text):
                level = level_from_ascii(text)
                report = validate_ascii(text, check_solvability=True)
                self.assertReport(report, level=level, analysis=analyze_level(level), issues=(
                    FormatIssue("warning", "unsolvable", "The level has no solutions"),
                ))
                self.assertEqual(report["solution_count"], 0)
                self.assertIs(report["unique"], False)
                self.assertEqual(report["near_miss_count"], 0)
                self.assertIsNone(report["difficulty_score"])

    def test_nonunique_analysis_preserves_count_and_analysis_fields(self):
        level = level_from_ascii(">?..\n.T??")
        report = validate_ascii(">?..\n.T??", check_solvability=True)
        self.assertReport(report, level=level, analysis=analyze_level(level), issues=(
            FormatIssue("warning", "not_unique", "The level has 4 solutions"),
        ))
        self.assertEqual(report["solution_count"], 4)
        self.assertIs(report["unique"], False)
        self.assertIsNone(report["difficulty_score"])
        self.assertEqual(report["bends"], 1)

    def test_analysis_warning_follows_import_warning(self):
        level = make_level(width=3, target=(2, 0), direction="W")
        report = validate_ascii("<*T", check_solvability=True)
        self.assertReport(report, level=level, analysis=analyze_level(level), issues=(
            FormatIssue("warning", "beam_overlay_ignored",
                        "Beam overlay cells are treated as empty terrain", 1, 2, (1, 0)),
            FormatIssue("warning", "unsolvable", "The level has no solutions"),
        ))


class TestLevelJson(_FormatFailureCase):
    def setUp(self):
        self.level = make_asymmetric_level()
        self.data = self.level.to_dict()
        self.raw = json.dumps(self.data)

    def assertJsonFailure(self, text, code="invalid_level", line=None, column=None):
        return self.assertFormatFailure(
            text, ("error", code, line, column, None), reader=level_from_json
        )

    def test_bare_level_with_bom_and_json_whitespace(self):
        self.assertEqual(level_from_json("\ufeff \r\n" + self.raw + "\t\n"), self.level)
        self.assertEqual(level_to_json(self.level), json.dumps(self.data, indent=2))

    def test_wrapper_ignores_sibling_metadata(self):
        wrapper = {"proof": {"valid": False}, "level": self.data, "difficulty": 99}
        self.assertEqual(level_from_json(json.dumps(wrapper)), self.level)

    def test_every_outer_level_field_makes_wrapper_ambiguous(self):
        for field, value in self.data.items():
            with self.subTest(field=field):
                error = self.assertJsonFailure(json.dumps({"level": self.data, field: value}))
                self.assertIn(field, error.issues[0].message)

    def test_non_object_document_or_wrapped_value(self):
        for value in (None, True, 17, "level", [], [self.data]):
            with self.subTest(value=value):
                self.assertJsonFailure(json.dumps(value))
                self.assertJsonFailure(json.dumps({"level": value}))

    def test_duplicate_and_escaped_equivalent_level_keys(self):
        for suffix in (r', "width": 3}', r', "\u0077idth": 3}'):
            with self.subTest(suffix=suffix):
                self.assertJsonFailure(self.raw[:-1] + suffix, "invalid_json")

    def test_nested_duplicate_keys_in_ignored_metadata(self):
        for proof in (r'{"a":1,"a":2}', r'[{"x":1,"\u0078":2}]'):
            with self.subTest(proof=proof):
                text = '{"level":' + self.raw + ',"proof":' + proof + "}"
                self.assertJsonFailure(text, "invalid_json")

    def test_nonfinite_numbers_even_in_ignored_metadata(self):
        for token in ("NaN", "Infinity", "-Infinity", "1e9999", "-1e9999"):
            with self.subTest(token=token):
                text = '{"level":' + self.raw + ',"proof":[' + token + "]}"
                self.assertJsonFailure(text, "invalid_json")

    def test_json_syntax_locations_and_extra_documents(self):
        for text, line, column in (
            ("", 1, 1),
            ("\ufeff{]", 1, 3),
            ('{"a":\n}', 2, 1),
            (self.raw + "\n" + self.raw, 2, 1),
            (self.raw + "!", 1, len(self.raw) + 1),
        ):
            with self.subTest(text=text):
                self.assertJsonFailure(text, "invalid_json", line, column)

    def test_json_requires_text(self):
        for value in (None, self.data, self.raw.encode()):
            with self.subTest(value=value):
                self.assertJsonFailure(value, "invalid_json")

    def test_missing_and_unknown_level_fields(self):
        for field in self.data:
            with self.subTest(missing=field):
                data = self.data.copy()
                del data[field]
                error = self.assertJsonFailure(json.dumps(data))
                self.assertIn(field, error.issues[0].message)
        for field in ("orientations", "proof", "extra"):
            with self.subTest(unknown=field):
                data = dict(self.data, **{field: []})
                error = self.assertJsonFailure(json.dumps({"level": data}))
                self.assertIn(field, error.issues[0].message)

    def test_boolean_and_float_dimensions_and_coordinates(self):
        for field, value in (
            ("width", True), ("height", 2.0),
            ("emitter", [False, 0]), ("target", [2.0, 0]),
            ("walls", [[True, 1]]), ("mirrors", [[2, 1], [1, 0.0]]),
        ):
            with self.subTest(field=field, value=value):
                self.assertJsonFailure(json.dumps(dict(self.data, **{field: value})))

    def test_core_geometry_and_direction_errors_are_invalid_level(self):
        for field, value in (
            ("direction", "east"), ("target", [0, 0]), ("emitter", [-1, 0]),
            ("walls", [[1, 1], [1, 1]]), ("walls", [[1, 0]]),
            ("mirrors", [[2, 1], [2, 1]]), ("mirrors", [[3, 1]]),
        ):
            with self.subTest(field=field, value=value):
                self.assertJsonFailure(json.dumps(dict(self.data, **{field: value})))

    def test_indent_uses_standard_json_serialization(self):
        for indent in (None, 0, 1, 2, 4):
            with self.subTest(indent=indent):
                expected = json.dumps(self.data, indent=indent)
                self.assertEqual(level_to_json(self.level, indent=indent), expected)
                self.assertEqual(ascii_to_json(level_to_ascii(self.level), indent=indent), expected)

    def test_invalid_indent_types_and_values(self):
        for indent, exception in (
            (True, TypeError), (False, TypeError), (2.0, TypeError),
            ("  ", TypeError), (-1, ValueError),
        ):
            with self.subTest(indent=indent):
                with self.assertRaises(exception):
                    level_to_json(self.level, indent=indent)
                with self.assertRaises(exception):
                    ascii_to_json(">T", indent=indent)

    def test_ascii_to_json_discards_assignments_and_overlay_warnings(self):
        text = "; mirrors: 2,1 1,0\n>/T\n*#\\"
        result = ascii_to_json(text)
        self.assertEqual(result, json.dumps(self.data, indent=2))
        self.assertIsNone(parse_ascii(json_to_ascii(result)).orientations)
        self.assertEqual(ascii_to_json(EMPTY_HEADER + "\n>T"), level_to_json(make_level()))

    def test_json_to_ascii_uses_only_explicit_orientations(self):
        wrapper = json.dumps({"level": self.data, "orientations": ["/", "/"]})
        self.assertEqual(json_to_ascii(wrapper), level_to_ascii(self.level))
        self.assertEqual(
            json_to_ascii(wrapper, ["\\", "/"]),
            VERSION_HEADER + "\n; mirrors: 2,1 1,0\n> / T\n. # \\",
        )
        self.assertEqual(
            json_to_ascii(level_to_json(make_level()), []),
            VERSION_HEADER + "\n; mirrors:\n" + EMPTY_HEADER + "\n> T",
        )


class TestAsciiPacks(_FormatFailureCase):
    def test_empty_and_whitespace_only_packs(self):
        for text in ("", " \t", "\n\t\r\n", "\ufeff \r\n"):
            with self.subTest(text=text):
                self.assertEqual(parse_ascii_pack(text), [])
                self.assertEqual(levels_from_ascii(text), [])

    def test_singleton_pack_has_no_separator(self):
        level = make_level()
        self.assertEqual(levels_to_ascii([level]), level_to_ascii(level))
        self.assertEqual(parse_ascii_pack(">T"), [ParsedLevel(level, None)])
        self.assertEqual(levels_from_ascii(">T"), [level])

    def test_multiple_levels_round_trip_with_independent_assignments(self):
        levels = [make_asymmetric_level(), make_level(), make_asymmetric_level()]
        assignments = [("\\", "/"), (), None]
        expected = "\n===\n".join(
            level_to_ascii(level, assignment)
            for level, assignment in zip(levels, assignments)
        )
        text = levels_to_ascii(levels, orientations_list=assignments)
        self.assertEqual(text, expected)
        self.assertEqual(parse_ascii_pack(text), [
            ParsedLevel(levels[0], ("\\", "/")),
            ParsedLevel(levels[1], ()),
            ParsedLevel(levels[2], None),
        ])
        self.assertEqual(levels_from_ascii(text), levels)

    def test_segment_warnings_have_global_lines_and_local_cells(self):
        parsed = parse_ascii_pack(">*T\r\n===\r\n; mirrors: 2,0 1,0\r\n>?/T")
        self.assertEqual(len(parsed), 2)
        self.assertEqual(issue_keys(parsed[0].warnings), [
            ("warning", "beam_overlay_ignored", 1, 2, (1, 0)),
        ])
        self.assertEqual(issue_keys(parsed[1].warnings), [
            ("warning", "mixed_orientations", 4, 3, (2, 0)),
        ])
        self.assertEqual(parsed[1].level.mirrors, ((2, 0), (1, 0)))
        self.assertIsNone(parsed[1].orientations)

    def test_leading_trailing_and_consecutive_separators(self):
        for text, lines in (
            ("===\n>T", (1,)),
            (">T\n===\n", (2,)),
            (">T\n===\n===\n>T", (3,)),
            ("===", (1, 1)),
            ("===\n===\n>T\n===", (1, 2, 4)),
        ):
            with self.subTest(text=text):
                self.assertFormatFailure(
                    text, *(("error", "empty_segment", line, 1, None) for line in lines),
                    reader=parse_ascii_pack,
                )

    def test_whitespace_only_and_comment_only_segments_are_distinct(self):
        self.assertFormatFailure(
            ">T\n===\n \t\n===\n\t; notes: no grid\n===\n \n",
            ("error", "empty_segment", 4, 1, None),
            ("error", "no_grid_rows", 5, 2, None),
            ("error", "empty_segment", 6, 1, None),
            reader=parse_ascii_pack,
        )



class ReviewRegressionTests(unittest.TestCase):
    """Regressions from the adversarial formats review."""

    def test_nbsp_in_reserved_headers_is_diagnosed(self):
        for header, code in (
            (";\u00a0mirrors: 1,0", "bad_mirrors_header"),
            ("; puzzle-verifier\u00a0ascii v1", "bad_version_header"),
            ("; \u00a0orientations: empty", "bad_orientations_header"),
        ):
            with self.subTest(header=header):
                errors = validate_ascii(header + "\n>T")["errors"]
                self.assertIn(code, [error["code"] for error in errors])
        text = "; ordinary\u00a0comment\n;\u00a0mirrors2: 1,0\n>T"
        self.assertTrue(validate_ascii(text)["ok"])

    def test_bom_separator_columns_point_at_separator(self):
        for parse, code in (
            (parse_ascii, "unexpected_separator"),
            (parse_ascii_pack, "empty_segment"),
        ):
            with self.subTest(code=code):
                with self.assertRaises(FormatError) as caught:
                    parse("\ufeff===\n>T")
                issue = caught.exception.issues[0]
                self.assertEqual(
                    (issue.code, issue.line, issue.column), (code, 1, 2)
                )

    def test_control_character_in_reserved_comment(self):
        report = validate_ascii("; mirrors: 1,0\x00\n>?T")
        codes = [error["code"] for error in report["errors"]]
        self.assertIn("unknown_character", codes)
        self.assertIn("bad_mirrors_header", codes)

    def test_huge_board_ascii_export_rejected(self):
        # Core now rejects such boards at construction; the exporter guard
        # is defense in depth, exercised via a bypass-constructed Level.
        level = object.__new__(Level)
        for name, value in (
            ("width", 2_000_000), ("height", 1), ("emitter", (0, 0)),
            ("direction", "E"), ("target", (1, 0)),
            ("walls", frozenset()), ("mirrors", ()),
        ):
            object.__setattr__(level, name, value)
        with self.assertRaises(ValueError):
            level_to_ascii(level)

    def test_check_solvability_must_be_bool(self):
        with self.assertRaises(TypeError):
            validate_ascii(">T", check_solvability="false")

    def test_indent_capped(self):
        with self.assertRaises(ValueError):
            level_to_json(level_from_ascii(">T"), indent=33)
        with self.assertRaises(ValueError):
            level_to_json(level_from_ascii(">T"), indent=10**100)
class TestFormatProperties(unittest.TestCase):
    ANALYSIS_FIELDS = {
        "solution_count",
        "unique",
        "difficulty_score",
        "difficulty_band",
        "bends",
        "near_miss_count",
    }
    REPORT_FIELDS = {
        "ok",
        "errors",
        "warnings",
        "issues",
        "level",
        "orientations",
        "width",
        "height",
        "mirrors",
        "walls",
    } | ANALYSIS_FIELDS
    ISSUE_FIELDS = {"severity", "code", "message", "line", "column", "cell"}
    ERROR_CODES = {
        "not_text",
        "empty_input",
        "empty_segment",
        "no_grid_rows",
        "invalid_line_ending",
        "unexpected_separator",
        "unknown_character",
        "bad_row_spacing",
        "ragged_row",
        "duplicate_header",
        "late_header",
        "bad_version_header",
        "unsupported_version",
        "bad_mirrors_header",
        "bad_orientations_header",
        "mirrors_header_mismatch",
        "missing_emitter",
        "duplicate_emitter",
        "missing_target",
        "duplicate_target",
        "too_many_mirrors",
    }
    WARNING_CODES = {
        "beam_overlay_ignored",
        "mixed_orientations",
        "unsolvable",
        "not_unique",
    }
    JSON_CODES = {"invalid_json", "invalid_level"}
    GRID_ALPHABET = "^>v<T#?/\\.*"
    INVALID_CHARS = "!@X0~\u2603"

    @staticmethod
    def _random_case(rng):
        while True:
            width = rng.randint(1, 9)
            height = rng.randint(1, 9)
            if width * height >= 2:
                break

        cells = [(x, y) for y in range(height) for x in range(width)]
        rng.shuffle(cells)
        emitter, target = cells[:2]
        available = cells[2:]
        mirror_count = rng.randint(0, min(18, len(available)))
        wall_count = rng.randint(0, len(available) - mirror_count)
        mirrors = available[:mirror_count]
        rng.shuffle(mirrors)
        walls = available[mirror_count:mirror_count + wall_count]

        level = Level(
            width=width,
            height=height,
            emitter=emitter,
            direction=rng.choice(("N", "E", "S", "W")),
            target=target,
            walls=frozenset(walls),
            mirrors=tuple(mirrors),
        )
        orientations = tuple(rng.choice(("/", "\\")) for _ in mirrors)
        return level, orientations

    def _assert_round_trips(self, level, orientations):
        layout = level_to_ascii(level)
        document = level_to_json(level)
        self.assertEqual(level_from_json(document), level)
        self.assertEqual(level_to_json(level_from_json(document)), document)
        self.assertEqual(json_to_ascii(document), layout)
        self.assertEqual(ascii_to_json(layout), document)

        for assignment in (None, orientations):
            text = level_to_ascii(level, assignment)
            expected = ParsedLevel(level, assignment)
            self.assertEqual(parse_ascii(text), expected)
            self.assertEqual(level_from_ascii(text), level)
            self.assertEqual(canonicalize(text), text)
            self.assertEqual(canonicalize(canonicalize(text)), text)

            converted = ascii_to_json(text)
            self.assertEqual(converted, document)
            self.assertEqual(level_from_json(converted), level)
            self.assertEqual(json_to_ascii(converted), layout)
            self.assertEqual(json_to_ascii(converted, assignment), text)
            self.assertEqual(ascii_to_json(json_to_ascii(document)), document)

            compact = "\n".join(
                line if line.startswith(";") else line.replace(" ", "")
                for line in text.split("\n")
            )
            self.assertEqual(parse_ascii(compact), expected)
            self.assertEqual(level_from_ascii(compact), level)
            self.assertEqual(canonicalize(compact), text)
            self.assertEqual(ascii_to_json(compact), document)

    def _assert_random_packs(self, rng, cases):
        remaining = list(cases)
        rng.shuffle(remaining)
        while remaining:
            size = min(len(remaining), rng.randint(2, 9))
            batch = remaining[:size]
            del remaining[:size]
            levels = [level for level, _ in batch]
            missing = set(rng.sample(range(size), size // 2))
            assignments = [
                None if index in missing else orientations
                for index, (_, orientations) in enumerate(batch)
            ]
            expected = [
                ParsedLevel(level, assignment)
                for level, assignment in zip(levels, assignments)
            ]
            text = levels_to_ascii(levels, orientations_list=assignments)
            self.assertEqual(
                text,
                "\n===\n".join(
                    level_to_ascii(level, assignment)
                    for level, assignment in zip(levels, assignments)
                ),
            )
            parsed = parse_ascii_pack(text)
            self.assertEqual(parsed, expected)
            self.assertEqual(levels_from_ascii(text), levels)
            self.assertEqual(
                levels_to_ascii(
                    [item.level for item in parsed],
                    orientations_list=[item.orientations for item in parsed],
                ),
                text,
            )

    def test_random_level_round_trips(self):
        rng = random.Random(731942)
        cases = [self._random_case(rng) for _ in range(300)]
        self.assertEqual({level.direction for level, _ in cases}, set("NESW"))
        self.assertTrue(any(not level.mirrors for level, _ in cases))
        self.assertTrue(any(
            level.mirrors != tuple(sorted(level.mirrors, key=lambda c: (c[1], c[0])))
            for level, _ in cases
        ))
        for index, (level, orientations) in enumerate(cases):
            with self.subTest(index=index, width=level.width, height=level.height):
                self._assert_round_trips(level, orientations)
        self._assert_random_packs(rng, cases)

    @staticmethod
    def _generate_small_level(width, height, seed):
        level, _proof = core.generate_level(
            random.Random(seed), width=width, height=height,
            mirrors=2, walls=1, min_bends=1, max_attempts=5000,
        )
        return level

    def test_generated_level_round_trips_and_analysis(self):
        rng = random.Random(862710)
        cases = []
        for width, height in ((4, 4), (5, 4), (5, 5)):
            for seed in (7, 41, 103):
                with self.subTest(width=width, height=height, seed=seed):
                    level = self._generate_small_level(width, height, seed)
                    self.assertIsInstance(level, Level)
                    self.assertEqual((level.width, level.height), (width, height))
                    orientations = tuple(
                        rng.choice(("/", "\\")) for _ in level.mirrors
                    )
                    cases.append((level, orientations))
                    self._assert_round_trips(level, orientations)

                    analysis = analyze_level(level)
                    self.assertEqual(analysis["solution_count"], 1)
                    self.assertIs(analysis["unique"], True)
                    for assignment in (None, orientations):
                        text = level_to_ascii(level, assignment)
                        report = validate_ascii(text, check_solvability=True)
                        self.assertEqual(set(report), self.REPORT_FIELDS)
                        self.assertIs(report["ok"], True)
                        self.assertEqual(report["issues"], [])
                        self.assertEqual(report["level"], level.to_dict())
                        self.assertIs(report["unique"], True)
                        self.assertEqual(report["solution_count"], 1)
                        for field in self.ANALYSIS_FIELDS:
                            self.assertEqual(report[field], analysis[field], field)
        self._assert_random_packs(rng, cases)

    def _mutate_ascii(self, rng, level, text, mutation):
        lines = text.split("\n")
        first_row = len(lines) - level.height
        row_index = rng.randrange(first_row, len(lines))
        row = lines[row_index]

        if mutation == "replace":
            offset = 2 * rng.randrange(level.width)
            choices = (self.GRID_ALPHABET + self.INVALID_CHARS).replace(
                row[offset], ""
            )
            lines[row_index] = row[:offset] + rng.choice(choices) + row[offset + 1:]
        elif mutation == "delete":
            offset = rng.randrange(len(row))
            lines[row_index] = row[:offset] + row[offset + 1:]
        elif mutation == "duplicate":
            lines.insert(row_index + 1, row)
        else:
            self.assertEqual(mutation, "header")
            coordinates = lines[1].split()[2:]
            bad = rng.choice((
                "-1,0",
                "0,x",
                "00,1",
                "1:2",
                f"{level.width},{rng.randrange(level.height)}",
            ))
            if coordinates:
                coordinates[rng.randrange(len(coordinates))] = bad
            else:
                coordinates.append(bad)
            lines[1] = "; mirrors: " + " ".join(coordinates)

        mutated = "\n".join(lines)
        self.assertNotEqual(mutated, text)
        return mutated

    def _assert_issue_bounds(self, issue, lines, level):
        self.assertEqual(set(issue), self.ISSUE_FIELDS)
        self.assertIn(issue["severity"], ("error", "warning"))
        codes = self.ERROR_CODES if issue["severity"] == "error" else self.WARNING_CODES
        self.assertIn(issue["code"], codes)
        self.assertIsInstance(issue["message"], str)
        self.assertTrue(issue["message"])

        line, column = issue["line"], issue["column"]
        if line is not None:
            self.assertIs(type(line), int)
            self.assertGreaterEqual(line, 1)
            self.assertLessEqual(line, len(lines))
        if column is not None:
            self.assertIsNotNone(line)
            self.assertIs(type(column), int)
            self.assertGreaterEqual(column, 1)
            # A short row can be diagnosed at its end insertion point.
            self.assertLessEqual(column, len(lines[line - 1]) + 1)

        cell = issue["cell"]
        if cell is not None:
            self.assertIsInstance(cell, list)
            self.assertEqual(len(cell), 2)
            x, y = cell
            self.assertIs(type(x), int)
            self.assertIs(type(y), int)
            self.assertGreaterEqual(x, 0)
            self.assertGreaterEqual(y, 0)
            self.assertLessEqual(x, level.width)
            self.assertLessEqual(y, level.height)

    def _assert_mutation_report(self, text, level, report):
        self.assertIsInstance(report, dict)
        self.assertEqual(set(report), self.REPORT_FIELDS)
        self.assertIs(type(report["ok"]), bool)
        for field in ("issues", "errors", "warnings"):
            self.assertIsInstance(report[field], list)
        for field in self.ANALYSIS_FIELDS:
            self.assertIsNone(report[field])

        lines = text.split("\n")
        for issue in report["issues"]:
            self._assert_issue_bounds(issue, lines, level)
        for severity in ("error", "warning"):
            self.assertEqual(
                report[severity + "s"],
                [i for i in report["issues"] if i["severity"] == severity],
            )

        if report["ok"]:
            self.assertEqual(report["errors"], [])
            parsed = parse_ascii(text)
            recovered = parsed.level
            self.assertEqual(level_from_ascii(text), recovered)
            self.assertEqual(report["level"], recovered.to_dict())
            self.assertEqual(report["width"], recovered.width)
            self.assertEqual(report["height"], recovered.height)
            self.assertEqual(report["mirrors"], len(recovered.mirrors))
            self.assertEqual(report["walls"], len(recovered.walls))
            self.assertEqual(
                report["orientations"],
                None if parsed.orientations is None else list(parsed.orientations),
            )
            self.assertEqual(report["warnings"], [i.to_dict() for i in parsed.warnings])
            canonical = level_to_ascii(recovered, parsed.orientations)
            self.assertEqual(canonicalize(text), canonical)
            self.assertEqual(canonicalize(canonical), canonical)
            self.assertEqual(parse_ascii(canonical), ParsedLevel(recovered, parsed.orientations))
        else:
            self.assertTrue(report["errors"])
            for field in ("level", "orientations", "width", "height", "mirrors", "walls"):
                self.assertIsNone(report[field])
            with self.assertRaises(FormatError) as caught:
                parse_ascii(text)
            self.assertEqual(report["issues"], [i.to_dict() for i in caught.exception.issues])

    def test_random_ascii_mutation_invariants(self):
        rng = random.Random(195807)
        mutations = ["replace", "delete", "duplicate", "header"] * 50
        rng.shuffle(mutations)
        outcomes = set()
        for index, mutation in enumerate(mutations):
            level, orientations = self._random_case(rng)
            text = level_to_ascii(level, rng.choice((None, orientations)))
            mutated = self._mutate_ascii(rng, level, text, mutation)
            with self.subTest(index=index, mutation=mutation, text=mutated):
                report = validate_ascii(mutated)
                self._assert_mutation_report(mutated, level, report)
                outcomes.add(report["ok"])
        self.assertEqual(outcomes, {False, True})

    def test_random_json_mutation_invariants(self):
        rng = random.Random(913572)
        replacements = (None, True, False, -1, 1.5, "bad", [], {}, [0, 1])
        mutations = ["delete", "type_flip"] * 100
        rng.shuffle(mutations)
        for index, mutation in enumerate(mutations):
            level, _ = self._random_case(rng)
            data = json.loads(level_to_json(level))
            field = rng.choice(sorted(data))
            if mutation == "delete":
                del data[field]
            else:
                choices = [v for v in replacements if type(v) is not type(data[field])]
                data[field] = rng.choice(choices)

            with self.subTest(index=index, mutation=mutation, field=field, data=data):
                document = json.dumps(data)
                try:
                    recovered = level_from_json(document)
                except FormatError as error:
                    self.assertTrue(error.issues)
                    for issue in error.issues:
                        self.assertEqual(issue.severity, "error")
                        self.assertIn(issue.code, self.JSON_CODES)
                        self.assertEqual(issue.code, "invalid_level")
                else:
                    self.assertIsInstance(recovered, Level)
                    self.assertEqual(recovered, Level.from_dict(data))
