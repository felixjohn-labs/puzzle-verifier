"""Editable ASCII layouts, ordered mirror assignments, and layout-only JSON.

ASCII headers preserve mirror order, which determines how orientation tuples
are interpreted. Without a mirrors header, mirrors are ordered by row and
then by column. Beam overlays are treated as empty terrain, not reconstructed.

Use parse_ascii() or parse_ascii_pack() to retain assignments and warnings.
Level-only readers and JSON conversions deliberately discard both. Parsing
checks structure without solving; exhaustive analysis is opt-in.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable, Mapping, Sequence, Set
from dataclasses import dataclass, field
from typing import Literal, TypeVar

from .core import Level, analyze_level

__all__ = [
    "FormatIssue",
    "FormatError",
    "ParsedLevel",
    "level_to_ascii",
    "level_to_json",
    "parse_ascii",
    "level_from_ascii",
    "level_from_json",
    "validate_ascii",
    "ascii_to_json",
    "json_to_ascii",
    "levels_to_ascii",
    "parse_ascii_pack",
    "levels_from_ascii",
]

_Cell = tuple[int, int]
_Orientations = tuple[str, ...]
_Severity = Literal["error", "warning"]
_T = TypeVar("_T")

# Keep the format's alphabet and mirror limit in sync with core.Level.
_MAX_MIRRORS = 18
_ARROWS = {"N": "^", "E": ">", "S": "v", "W": "<"}
_DIRECTIONS = {arrow: direction for direction, arrow in _ARROWS.items()}
_MIRROR_SYMBOLS = "?/\\"
_ALPHABET = frozenset("^>v<T#?/\\.*")

_H = " \t"
_HORIZONTAL = re.compile(r"[ \t]*")
_TOKEN = re.compile(r"[^ \t]+")
_RESERVED = re.compile(
    r"[ \t\u00a0]*(?:(mirrors|orientations)|(puzzle-verifier)[ \t\u00a0]+(ascii))\b",
    re.IGNORECASE | re.ASCII,
)
_INTEGER = r"(?:0|[1-9][0-9]*)"
_VERSION = re.compile(rf"v{_INTEGER}")
_PAIR = re.compile(rf"({_INTEGER}),({_INTEGER})")


@dataclass(frozen=True)
class FormatIssue:
    """One diagnostic with optional source and board coordinates.

    Lines and columns are one-based character positions in the original
    document. Cells are zero-based (x, y) pairs and may lie outside the
    intended board during recovery from malformed input.
    """

    severity: _Severity
    code: str
    message: str
    line: int | None = None
    column: int | None = None
    cell: _Cell | None = None

    def to_dict(self) -> dict:
        """Return all diagnostic fields in a JSON-compatible dictionary."""
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "line": self.line,
            "column": self.column,
            "cell": list(self.cell) if self.cell is not None else None,
        }


class FormatError(ValueError):
    """A document failure retaining all collected errors and warnings."""

    issues: tuple[FormatIssue, ...]

    def __init__(self, issues: Iterable[FormatIssue]) -> None:
        """Summarize the error count and first error without losing issues."""
        self.issues = tuple(issues)
        errors = [issue for issue in self.issues if issue.severity == "error"]
        count = len(errors)
        summary = f"{count} format error{'s' if count != 1 else ''}"
        if errors:
            first = errors[0]
            if first.line is not None:
                summary += f" at line {first.line}"
                if first.column is not None:
                    summary += f", column {first.column}"
            elif first.column is not None:
                summary += f" at column {first.column}"
            if first.cell is not None:
                summary += f" (cell {first.cell})"
            summary += f": {first.code}: {first.message}"
        super().__init__(summary)


@dataclass(frozen=True)
class ParsedLevel:
    """A validated layout, optional complete assignment, and import warnings.

    Orientations follow level.mirrors, not necessarily grid reading order.
    None means no complete assignment; () is an explicit empty assignment.
    """

    level: Level
    orientations: _Orientations | None = None
    warnings: tuple[FormatIssue, ...] = ()


def _snapshot(values: Sequence[_T], name: str) -> tuple[_T, ...]:
    """Snapshot an ordered sequence, rejecting mappings and unordered inputs."""
    if not isinstance(values, Sequence) or isinstance(values, (Mapping, Set)):
        raise TypeError(f"{name} must be an ordered sequence")
    return tuple(values)


def _assignment(
    level: Level, orientations: Sequence[str] | None
) -> _Orientations | None:
    """Validate an assignment without requiring it to solve the puzzle."""
    if orientations is None:
        return None
    supplied = _snapshot(orientations, "orientations")
    if len(supplied) != len(level.mirrors):
        raise ValueError("Expected one orientation per mirror")
    if any(not isinstance(value, str) for value in supplied):
        raise TypeError("Mirror orientations must be strings")
    if any(value not in ("/", "\\") for value in supplied):
        raise ValueError("Mirror orientations must be '/' or '\\'")
    return supplied


def level_to_ascii(
    level: Level,
    orientations: Sequence[str] | None = None,
    *,
    include_header: bool = True,
) -> str:
    """Return canonical ASCII with LF separators and no trailing newline.

    The default headers preserve mirror order and distinguish an explicitly
    supplied empty assignment from no assignment. Headerless output is
    rejected if either distinction would be lost. No beam is drawn.
    Boards exceeding 1,000,000 cells raise ValueError before rendering.
    """
    if not isinstance(level, Level):
        raise TypeError("level must be a Level instance")
    if not isinstance(include_header, bool):
        raise TypeError("include_header must be a boolean")
    if level.width * level.height > 1_000_000:
        raise ValueError("ASCII output is limited to 1,000,000 cells")

    supplied = _assignment(level, orientations)
    lines: list[str] = []
    if include_header:
        lines.append("; puzzle-verifier ascii v1")
        coordinates = "".join(f" {x},{y}" for x, y in level.mirrors)
        lines.append(f"; mirrors:{coordinates}")
        if supplied == ():
            lines.append("; orientations: empty")
    else:
        row_major = tuple(sorted(level.mirrors, key=lambda cell: (cell[1], cell[0])))
        if level.mirrors != row_major:
            raise ValueError("Headerless ASCII would lose the mirror order")
        if supplied == ():
            raise ValueError("Headerless ASCII would lose the empty assignment")

    cells = {cell: "#" for cell in level.walls}
    cells[level.emitter] = _ARROWS[level.direction]
    cells[level.target] = "T"
    for index, cell in enumerate(level.mirrors):
        cells[cell] = supplied[index] if supplied is not None else "?"

    for y in range(level.height):
        lines.append(" ".join(cells.get((x, y), ".") for x in range(level.width)))
    return "\n".join(lines)


# ASCII source positions and physical line boundaries
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Position:
    """An original source position, independent of any recovery cell."""

    line: int
    column: int

    def issue(
        self,
        code: str,
        message: str,
        cell: _Cell | None = None,
        *,
        severity: _Severity = "error",
    ) -> FormatIssue:
        return FormatIssue(severity, code, message, self.line, self.column, cell)


@dataclass(frozen=True)
class _Line:
    """An untrimmed physical line with its document-global source offset."""

    number: int
    text: str
    first_column: int = 1
    isolated_cr: bool = False

    def at(self, offset: int) -> _Position:
        return _Position(self.number, self.first_column + offset)


def _physical_lines(text: str) -> list[_Line]:
    """Remove one initial BOM and recover boundaries without Unicode splitting.

    Each isolated CR belongs to the line it terminates. Keeping this fact
    with the line lets pack parsing retain global diagnostic positions.
    """
    if not isinstance(text, str):
        raise FormatError((
            FormatIssue("error", "not_text", "ASCII input must be a string"),
        ))

    start = 1 if text.startswith("\ufeff") else 0
    column = start + 1
    lines: list[_Line] = []
    for ending in re.finditer(r"\r\n?|\n", text):
        lines.append(_Line(
            len(lines) + 1,
            text[start:ending.start()],
            column,
            ending.group() == "\r",
        ))
        start = ending.end()
        column = 1
    lines.append(_Line(len(lines) + 1, text[start:], column))
    return lines


def _line_ending_issue(line: _Line) -> FormatIssue:
    """Locate an isolated CR, including one following a pack separator."""
    return line.at(len(line.text)).issue(
        "invalid_line_ending", "Use LF or CRLF instead of an isolated CR"
    )


def _issue_order(issue: FormatIssue) -> tuple[bool, int, int]:
    """Sort within one segment, preserving discovery order for equal keys."""
    return issue.line is None, issue.line or 0, issue.column or 0


def _skip_horizontal(text: str, start: int) -> int:
    """Skip only ordinary spaces and tabs."""
    match = _HORIZONTAL.match(text, start)
    assert match is not None
    return match.end()


# ASCII comments and headers
# ---------------------------------------------------------------------------


@dataclass
class _Headers:
    """Header state for one segment; None means no usable mirror order."""

    seen: set[str] = field(default_factory=set)
    mirrors: dict[_Cell, _Position] | None = None
    empty_markers: list[_Position] = field(default_factory=list)


def _mirror_pairs(
    line: _Line,
    text: str,
    start: int,
    issues: list[FormatIssue],
) -> dict[_Cell, _Position]:
    """Decode every coordinate token, diagnosing duplicates before comparison."""
    pairs: dict[_Cell, _Position] = {}
    for token in _TOKEN.finditer(text, start):
        position = line.at(token.start())
        match = _PAIR.fullmatch(token.group())
        if match is None:
            issues.append(position.issue(
                "bad_mirrors_header",
                "Expected an unsigned x,y coordinate without leading zeros",
            ))
            continue
        try:
            cell = int(match.group(1)), int(match.group(2))
        except (ValueError, OverflowError):
            issues.append(position.issue(
                "bad_mirrors_header", "Mirror coordinate is too large to decode"
            ))
            continue
        if cell in pairs:
            issues.append(position.issue(
                "bad_mirrors_header", "Repeated mirror coordinate", cell
            ))
        else:
            pairs[cell] = position
    return pairs


def _read_comment(
    line: _Line,
    semicolon: int,
    late: bool,
    headers: _Headers,
    issues: list[FormatIssue],
) -> None:
    """Recognize reserved prefixes independently of their exact grammar."""
    text = line.text.rstrip(_H)
    for offset in range(semicolon + 1, len(text)):
        char = text[offset]
        if char != "\t" and (ord(char) < 32 or 127 <= ord(char) <= 159):
            issues.append(line.at(offset).issue(
                "unknown_character", "Control character in comment"
            ))

    match = _RESERVED.match(text, semicolon + 1)
    if match is None:
        return

    kind = match.group(1).lower() if match.group(1) else "version"
    keyword = line.at(match.start(2 if kind == "version" else 1))
    repeated = kind in headers.seen
    if repeated:
        issues.append(keyword.issue(
            "duplicate_header", f"Repeated {kind} header"
        ))
    headers.seen.add(kind)
    if late:
        issues.append(keyword.issue(
            "late_header", f"The {kind} header must precede the grid"
        ))

    code = f"bad_{kind}_header"
    nbsp = text.find("\u00a0", match.start(), match.end())
    if nbsp != -1:
        issues.append(line.at(nbsp).issue(code, "Expected a space or tab"))
        return
    if kind == "mirrors":
        # Even a malformed second header makes the order ambiguous.
        headers.mirrors = None

    before = len(issues)
    if kind == "version":
        if match.group(2) != "puzzle-verifier":
            issues.append(keyword.issue(code, "Expected 'puzzle-verifier'"))
            return
        if match.group(3) != "ascii":
            issues.append(line.at(match.start(3)).issue(code, "Expected 'ascii'"))
            return
        if match.end() == len(text) or text[match.end()] not in _H:
            issues.append(line.at(match.end()).issue(
                code, "Expected whitespace followed by a version token"
            ))
            return
        start = _skip_horizontal(text, match.end())
    else:
        if match.group(1) != kind:
            issues.append(keyword.issue(code, f"Expected lowercase '{kind}'"))
        colon = _skip_horizontal(text, match.end())
        if colon == len(text) or text[colon] != ":":
            if len(issues) == before:
                issues.append(line.at(colon).issue(
                    code, f"Expected ':' after '{kind}'"
                ))
            return
        start = _skip_horizontal(text, colon + 1)
        if kind == "mirrors":
            pairs = _mirror_pairs(line, text, start, issues)
            if not repeated and not late and len(issues) == before:
                headers.mirrors = pairs
            return
        if len(issues) != before:
            return

    token = _TOKEN.match(text, start)
    if kind == "version":
        valid = token is not None and _VERSION.fullmatch(token.group()) is not None
        expected = "Expected a version such as 'v1' without leading zeros"
    else:
        valid = token is not None and token.group() == "empty"
        expected = "Expected 'empty' after 'orientations:'"

    if not valid or token is None:
        issues.append(line.at(start).issue(code, expected))
        return
    if token.end() != len(text):
        extra = _skip_horizontal(text, token.end())
        issues.append(line.at(extra).issue(code, "Unexpected trailing header token"))
        return

    position = line.at(start)
    if kind == "version":
        if token.group() != "v1":
            issues.append(position.issue(
                "unsupported_version",
                f"Unsupported ASCII version {token.group()}; expected v1",
            ))
    else:
        headers.empty_markers.append(position)


# ASCII grid recovery and structural validation
# ---------------------------------------------------------------------------


def _recover_row(
    line: _Line,
    y: int,
    width: int | None,
    issues: list[FormatIssue],
) -> list[tuple[str, _Position]]:
    """Recover one cell per non-horizontal-whitespace character.

    Two or more tokens imply spaced mode. Unknown characters and missing
    separators are independent errors and never shift later recovery cells.
    """
    tokens = list(_TOKEN.finditer(line.text))
    spaced = len(tokens) > 1
    row: list[tuple[str, _Position]] = []
    for token in tokens:
        for offset in range(token.start(), token.end()):
            char = line.text[offset]
            position = line.at(offset)
            cell = len(row), y
            row.append((char, position))
            if char not in _ALPHABET:
                issues.append(position.issue(
                    "unknown_character", f"Unknown grid character {char!r}", cell
                ))
            if spaced and offset != token.start():
                issues.append(position.issue(
                    "bad_row_spacing",
                    "Expected a space or tab between cells in a spaced row",
                    cell,
                ))

    if width is not None and len(row) != width:
        x = min(width, len(row))
        if len(row) > width:
            position = row[width][1]
        else:
            position = line.at(tokens[-1].end())
        issues.append(position.issue(
            "ragged_row", f"Expected {width} cells, found {len(row)}", (x, y)
        ))
    return row


def _check_mirror_order(
    headers: _Headers,
    mirrors: dict[_Cell, tuple[str, _Position]],
    issues: list[FormatIssue],
) -> None:
    """Report every extra and omitted mirror in an otherwise usable grid."""
    listed = headers.mirrors
    if listed is None:
        return
    for cell, position in listed.items():
        if cell not in mirrors:
            issues.append(position.issue(
                "mirrors_header_mismatch",
                "Listed coordinate is not a grid mirror",
                cell,
            ))
    for cell, (_, position) in mirrors.items():
        if cell not in listed:
            issues.append(position.issue(
                "mirrors_header_mismatch",
                "Grid mirror is missing from the mirrors header",
                cell,
            ))


def _read_grid(
    rows: Sequence[_Line],
    headers: _Headers,
    issues: list[FormatIssue],
) -> tuple[Level | None, _Orientations | None]:
    """Collect grid diagnostics and construct a Level only on zero errors."""
    width: int | None = None
    clean_grid = True
    emitter: _Cell | None = None
    direction: str | None = None
    target: _Cell | None = None
    walls: set[_Cell] = set()
    mirrors: dict[_Cell, tuple[str, _Position]] = {}
    overlay: tuple[_Cell, _Position] | None = None

    for y, line in enumerate(rows):
        before = len(issues)
        row = _recover_row(line, y, width, issues)
        if len(issues) != before:
            clean_grid = False
        if width is None:
            width = len(row)

        for x, (char, position) in enumerate(row):
            cell = x, y
            if char in _DIRECTIONS:
                if emitter is None:
                    emitter = cell
                    direction = _DIRECTIONS[char]
                else:
                    issues.append(position.issue(
                        "duplicate_emitter", "Only one emitter is allowed", cell
                    ))
            elif char == "T":
                if target is None:
                    target = cell
                else:
                    issues.append(position.issue(
                        "duplicate_target", "Only one target is allowed", cell
                    ))
            elif char == "#":
                walls.add(cell)
            elif char in _MIRROR_SYMBOLS:
                mirrors[cell] = char, position
            elif char == "*" and overlay is None:
                overlay = cell, position

    if emitter is None:
        issues.append(FormatIssue(
            "error", "missing_emitter", "The grid must contain an emitter"
        ))
    if target is None:
        issues.append(FormatIssue(
            "error", "missing_target", "The grid must contain a target"
        ))

    if len(mirrors) > _MAX_MIRRORS:
        cell = next(
            cell for index, cell in enumerate(mirrors) if index == _MAX_MIRRORS
        )
        issues.append(mirrors[cell][1].issue(
            "too_many_mirrors",
            f"At most {_MAX_MIRRORS} mirrors are allowed; found {len(mirrors)}",
            cell,
        ))

    if overlay is not None:
        cell, position = overlay
        issues.append(position.issue(
            "beam_overlay_ignored",
            "Beam overlay cells are treated as empty terrain",
            cell,
            severity="warning",
        ))

    mixed = False
    specified = False
    if mirrors:
        specified = next(iter(mirrors.values()))[0] != "?"
        for cell, (char, position) in mirrors.items():
            if (char != "?") != specified:
                mixed = True
                issues.append(position.issue(
                    "mixed_orientations",
                    "Partially specified mirror assignments are discarded",
                    cell,
                    severity="warning",
                ))
                break

    if clean_grid:
        _check_mirror_order(headers, mirrors, issues)
    if mirrors:
        for position in headers.empty_markers:
            issues.append(position.issue(
                "bad_orientations_header",
                "An empty assignment requires a grid with no mirrors",
            ))

    if any(issue.severity == "error" for issue in issues):
        return None, None

    assert width is not None and emitter is not None and direction is not None
    assert target is not None
    order = tuple(headers.mirrors if headers.mirrors is not None else mirrors)
    level = Level(
        width=width,
        height=len(rows),
        emitter=emitter,
        direction=direction,
        target=target,
        walls=frozenset(walls),
        mirrors=order,
    )
    orientations: _Orientations | None = None
    if specified and not mixed:
        orientations = tuple(mirrors[cell][0] for cell in order)
    elif headers.empty_markers:
        orientations = ()
    return level, orientations


def _parse_segment(
    lines: Sequence[_Line],
    *,
    empty_at: _Position | None = None,
) -> tuple[ParsedLevel | None, tuple[FormatIssue, ...]]:
    """Parse one segment without raising, retaining its ordered diagnostics.

    For an empty pack member, empty_at is the global line number of the
    following separator, or the preceding separator for a trailing member.
    Pack callers split untrimmed physical lines before calling this helper.
    """
    issues: list[FormatIssue] = []
    headers = _Headers()
    rows: list[_Line] = []
    first: _Position | None = None
    separator_seen = False

    for line in lines:
        if line.isolated_cr:
            issues.append(_line_ending_issue(line))
        if line.text == "===":
            separator_seen = True
            issues.append(line.at(0).issue(
                "unexpected_separator",
                "A single level cannot contain a pack separator",
            ))
            continue

        start = _skip_horizontal(line.text, 0)
        if start == len(line.text):
            continue
        if first is None:
            first = line.at(start)
        if line.text[start] == ";":
            _read_comment(line, start, bool(rows), headers, issues)
        else:
            rows.append(line)

    level: Level | None = None
    orientations: _Orientations | None = None
    if rows:
        level, orientations = _read_grid(rows, headers, issues)
    elif first is not None:
        issues.append(first.issue(
            "no_grid_rows", "Comments or headers must be followed by a grid"
        ))
    elif empty_at is not None:
        issues.append(empty_at.issue(
            "empty_segment", "Empty ASCII pack segment"
        ))
    elif not separator_seen:
        issues.append(FormatIssue("error", "empty_input", "ASCII input is empty"))

    ordered = tuple(sorted(issues, key=_issue_order))
    if level is None:
        return None, ordered
    return ParsedLevel(level, orientations, ordered), ordered


def parse_ascii(text: str) -> ParsedLevel:
    """Parse one ASCII layout, retaining complete assignments and warnings.

    Compact and spaced rows may coexist. A mirrors header establishes the
    assignment order; without one, grid reading order is used. Beam overlays
    become empty cells and mixed assignments become None, with warnings.

    Raise FormatError with all recoverable diagnostics on malformed input.
    Parsing never solves the puzzle or checks whether an assignment solves it.
    """
    parsed, issues = _parse_segment(_physical_lines(text))
    if parsed is None:
        raise FormatError(issues)
    return parsed


def level_from_ascii(text: str) -> Level:
    """Read only the layout, deliberately discarding assignments and warnings.

    Use parse_ascii() when the assignment or import diagnostics must survive.
    """
    return parse_ascii(text).level


# --- part 2 continues ---
def validate_ascii(text: str, *, check_solvability: bool = False) -> dict:
    """Return a JSON-compatible validation report with a fixed set of fields.

    Malformed and non-string inputs produce diagnostics rather than raising
    FormatError. All recoverable warnings are retained even when structural
    errors prevent level construction.

    Raise TypeError before parsing if check_solvability is not a boolean.
    Exhaustive analysis runs exactly once when requested on a valid layout.
    It analyzes the layout, not the supplied orientation assignment.
    """
    if not isinstance(check_solvability, bool):
        raise TypeError("check_solvability must be a boolean")
    try:
        parsed, diagnostics = _parse_segment(_physical_lines(text))
    except FormatError as error:
        parsed = None
        diagnostics = error.issues

    issues = list(diagnostics)
    level = parsed.level if parsed is not None else None
    orientations = parsed.orientations if parsed is not None else None
    analysis: dict = {}

    if level is not None and check_solvability:
        analysis = analyze_level(level)
        count = analysis["solution_count"]
        if count == 0:
            issues.append(FormatIssue(
                "warning", "unsolvable", "The level has no solutions"
            ))
        elif count > 1:
            issues.append(FormatIssue(
                "warning", "not_unique", f"The level has {count} solutions"
            ))

    records = [issue.to_dict() for issue in issues]
    return {
        "ok": parsed is not None,
        "errors": [record for record in records if record["severity"] == "error"],
        "warnings": [
            record for record in records if record["severity"] == "warning"
        ],
        "issues": records,
        "level": level.to_dict() if level is not None else None,
        "orientations": list(orientations) if orientations is not None else None,
        "width": level.width if level is not None else None,
        "height": level.height if level is not None else None,
        "mirrors": len(level.mirrors) if level is not None else None,
        "walls": len(level.walls) if level is not None else None,
        "solution_count": analysis.get("solution_count"),
        "unique": analysis.get("unique"),
        "difficulty_score": analysis.get("difficulty_score"),
        "difficulty_band": analysis.get("difficulty_band"),
        "bends": analysis.get("bends"),
        "near_miss_count": analysis.get("near_miss_count"),
    }


# Layout-only JSON
# ---------------------------------------------------------------------------


_LEVEL_FIELDS = frozenset({
    "width",
    "height",
    "emitter",
    "direction",
    "target",
    "walls",
    "mirrors",
})


def _check_indent(indent: int | None) -> None:
    """Require a nonnegative integer indentation or ordinary single-line JSON."""
    if indent is None:
        return
    if isinstance(indent, bool) or not isinstance(indent, int):
        raise TypeError("indent must be an integer or None")
    if indent < 0:
        raise ValueError("indent must be nonnegative")
    if indent > 32:
        raise ValueError("indent must not exceed 32")


def level_to_json(level: Level, *, indent: int | None = 2) -> str:
    """Serialize a Level as a bare JSON object without a trailing newline.

    Preserve the field order, sorted walls and ordered mirrors supplied by
    Level.to_dict(). JSON contains only the layout, never an assignment,
    import warnings, proof or difficulty information.
    """
    if not isinstance(level, Level):
        raise TypeError("level must be a Level instance")
    _check_indent(indent)
    return json.dumps(
        level.to_dict(),
        indent=indent,
        ensure_ascii=True,
        allow_nan=False,
    )


def _json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Build a JSON object without silently overwriting duplicate keys."""
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r}")
        result[key] = value
    return result


def _json_constant(token: str) -> float:
    """Reject the nonstandard NaN and infinity tokens accepted by json."""
    raise ValueError(f"Non-finite JSON number {token!r}")


def _json_float(token: str) -> float:
    """Reject syntactically valid floating-point literals that overflow."""
    value = float(token)
    if not math.isfinite(value):
        raise ValueError(f"Non-finite JSON number {token!r}")
    return value


def _decode_json(text: str) -> object:
    """Decode one strict JSON document, checking even ignored metadata."""
    if not isinstance(text, str):
        raise FormatError((
            FormatIssue("error", "invalid_json", "JSON input must be a string"),
        ))

    bom = text.startswith("\ufeff")
    source = text[1:] if bom else text
    try:
        return json.loads(
            source,
            object_pairs_hook=_json_object,
            parse_constant=_json_constant,
            parse_float=_json_float,
        )
    except json.JSONDecodeError as error:
        column = error.colno + int(bom and error.lineno == 1)
        raise FormatError((
            FormatIssue(
                "error", "invalid_json", error.msg, error.lineno, column
            ),
        )) from error
    except (ValueError, OverflowError, RecursionError) as error:
        raise FormatError((
            FormatIssue("error", "invalid_json", str(error)),
        )) from error


def _level_object(document: object) -> dict:
    """Extract an unambiguous bare or wrapped level with exactly seven fields."""
    if not isinstance(document, dict):
        raise ValueError("Expected a JSON object containing a level")

    if "level" in document:
        conflicts = _LEVEL_FIELDS.intersection(document)
        if conflicts:
            names = ", ".join(sorted(conflicts))
            raise ValueError(
                f"Ambiguous wrapper: outer level fields are not allowed: {names}"
            )
        data = document["level"]
        if not isinstance(data, dict):
            raise ValueError("The 'level' field must contain a JSON object")
    else:
        data = document

    missing = _LEVEL_FIELDS.difference(data)
    unknown = set(data).difference(_LEVEL_FIELDS)
    if missing or unknown:
        problems: list[str] = []
        if missing:
            names = ", ".join(sorted(missing))
            problems.append(f"Missing level fields: {names}")
        if unknown:
            names = ", ".join(repr(name) for name in sorted(unknown))
            problems.append(f"Unknown level fields: {names}")
        raise ValueError("; ".join(problems))

    return data


def level_from_json(text: str) -> Level:
    """Read one bare level or a record containing a 'level' object.

    Wrapper metadata is ignored after strict JSON decoding. Duplicate keys
    at any depth, non-finite numbers and additional documents are rejected.
    A wrapper cannot also contain bare level fields.

    Raise FormatError with invalid_json for decoding failures or
    invalid_level for shape, schema and Level validation failures.
    """
    document = _decode_json(text)
    try:
        data = _level_object(document)
        return Level.from_dict(data)
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
        RecursionError,
    ) as error:
        raise FormatError((
            FormatIssue("error", "invalid_level", f"Invalid level: {error}"),
        )) from error


def ascii_to_json(text: str, *, indent: int | None = 2) -> str:
    """Convert one ASCII layout to JSON, discarding assignments and warnings.

    Use parse_ascii() first when the caller needs to inspect information
    that cannot be represented in layout-only JSON.
    """
    return level_to_json(level_from_ascii(text), indent=indent)


def json_to_ascii(
    text: str,
    orientations: Sequence[str] | None = None,
) -> str:
    """Convert one JSON layout to canonical ASCII with an optional assignment.

    Only the explicitly supplied orientations are used. Wrapper metadata
    never supplies an assignment or changes the imported layout.
    """
    return level_to_ascii(level_from_json(text), orientations)


# ASCII packs
# ---------------------------------------------------------------------------


def levels_to_ascii(
    levels: Sequence[Level],
    orientations_list: Sequence[Sequence[str] | None] | None = None,
) -> str:
    """Serialize an ordered sequence of levels as a canonical ASCII pack.

    When supplied, orientations_list must have exactly one entry per level.
    Each entry is either None or a complete ordered assignment, including
    an explicit empty sequence for a zero-mirror level.

    An empty sequence produces an empty string. No trailing newline or
    extra blank lines are added.
    """
    layouts = _snapshot(levels, "levels")
    if orientations_list is None:
        return "\n===\n".join(level_to_ascii(level) for level in layouts)

    assignments = _snapshot(orientations_list, "orientations_list")
    if len(assignments) != len(layouts):
        raise ValueError("Expected exactly one orientation entry per level")

    return "\n===\n".join(
        level_to_ascii(level, assignments[index])
        for index, level in enumerate(layouts)
    )


def _pack_segment(
    lines: Sequence[_Line],
    following: _Line | None,
    preceding: _Line | None,
) -> tuple[ParsedLevel | None, tuple[FormatIssue, ...]]:
    """Parse a pack member and retain diagnostics on its following separator.

    Empty members point to the following separator, except for a trailing
    member, which points to the preceding separator. Separator lines are
    excluded from grid recovery but their line endings still require checks.
    """
    boundary = following if following is not None else preceding
    empty_at = boundary.at(0) if boundary is not None else None
    parsed, issues = _parse_segment(lines, empty_at=empty_at)

    if following is not None and following.isolated_cr:
        issues = tuple(sorted(
            (*issues, _line_ending_issue(following)),
            key=_issue_order,
        ))

    return parsed, issues


def parse_ascii_pack(text: str) -> list[ParsedLevel]:
    """Parse an entire ASCII pack, retaining assignments and import warnings.

    Only an untrimmed physical line equal to '===' separates members.
    An empty or whitespace-only pack yields an empty list. Once separators
    are present, every member must contain a grid.

    Collect diagnostics from every segment using original document-global
    positions. Raise one FormatError containing all errors and warnings if
    any member or physical line ending is invalid. Never return a partial pack.
    """
    lines = _physical_lines(text)

    if not any(line.text.strip(_H) for line in lines):
        ending_issues = [
            _line_ending_issue(line) for line in lines if line.isolated_cr
        ]
        if ending_issues:
            raise FormatError(ending_issues)
        return []

    results: list[ParsedLevel] = []
    diagnostics: list[FormatIssue] = []
    preceding: _Line | None = None
    start = 0

    for end in range(len(lines) + 1):
        following = lines[end] if end < len(lines) else None
        if following is not None and following.text != "===":
            continue

        parsed, issues = _pack_segment(lines[start:end], following, preceding)
        diagnostics.extend(issues)
        if parsed is not None:
            results.append(parsed)

        preceding = following
        start = end + 1

    if any(issue.severity == "error" for issue in diagnostics):
        raise FormatError(diagnostics)

    return results


def levels_from_ascii(text: str) -> list[Level]:
    """Read pack layouts only, deliberately discarding assignments and warnings.

    Use parse_ascii_pack() to retain complete assignments and diagnostics.
    The entire pack must be valid before any layouts are returned.
    """
    return [parsed.level for parsed in parse_ascii_pack(text)]
