import argparse
import json
import sys
from collections import Counter

from puzzle_verifier.core import (
    Level,
    analyze_level,
    benchmark,
    generate_batch,
    generate_pack,
    hint,
    render_level,
    solve,
    verify_pack,
    write_pack,
)
from puzzle_verifier.formats import (
    ascii_to_json,
    json_to_ascii,
    level_from_json,
    parse_ascii_pack,
    validate_ascii,
)

_MAX_LEVEL_FILE_BYTES = 1024 * 1024


def _add_generation_arguments(parser, default_count):
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--count", type=int, default=default_count)
    parser.add_argument("--width", type=int, default=7)
    parser.add_argument("--height", type=int, default=7)
    parser.add_argument("--mirrors", type=int, default=6)
    parser.add_argument("--walls", type=int, default=4)
    parser.add_argument("--min-bends", type=int, default=2)


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="puzzle_verifier",
        description="Generate, verify, and benchmark mirror puzzles.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate_parser = subparsers.add_parser(
        "generate", help="Generate uniquely solvable puzzles."
    )
    _add_generation_arguments(generate_parser, default_count=1)

    verify_parser = subparsers.add_parser(
        "verify", help="Verify a puzzle from a JSON file."
    )
    verify_parser.add_argument("file", help="Path to a level JSON file.")

    benchmark_parser = subparsers.add_parser(
        "benchmark", help="Benchmark puzzle generation."
    )
    _add_generation_arguments(benchmark_parser, default_count=50)

    render_parser = subparsers.add_parser(
        "render", help="Render a puzzle from a JSON file as ASCII art."
    )
    render_parser.add_argument("file", help="Path to a level JSON file.")
    render_parser.add_argument(
        "--solution",
        action="store_true",
        help="Overlay the first solution's orientations and beam path.",
    )

    analyze_parser = subparsers.add_parser(
        "analyze", help="Analyze a puzzle's solution and difficulty."
    )
    analyze_parser.add_argument("file", help="Path to a level JSON file.")

    hint_parser = subparsers.add_parser(
        "hint", help="Get a hint for a uniquely solvable puzzle."
    )
    hint_parser.add_argument("file", help="Path to a level JSON file.")
    hint_parser.add_argument(
        "--current",
        metavar="STR",
        help="Current mirror orientations, one '/' or '\\' per mirror.",
    )

    pack_parser = subparsers.add_parser(
        "pack", help="Generate and write a puzzle pack."
    )
    pack_parser.add_argument(
        "--out",
        required=True,
        metavar="PATH",
        help="Output path for a .jsonl file or pack directory.",
    )
    _add_generation_arguments(pack_parser, default_count=1)

    verify_pack_parser = subparsers.add_parser(
        "verify-pack", help="Verify all puzzles in a pack."
    )
    verify_pack_parser.add_argument(
        "path", help="Path to a .jsonl file or pack directory."
    )
    verify_pack_parser.add_argument(
        "--full",
        action="store_true",
        help="Include individual puzzle verification results.",
    )

    convert_parser = subparsers.add_parser(
        "convert", help="Convert a level between JSON and ASCII formats."
    )
    convert_parser.add_argument("file", help="Path to a level file, or - for stdin.")
    convert_parser.add_argument(
        "--to", required=True, choices=["ascii", "json"], help="Target format."
    )
    convert_parser.add_argument(
        "-o", "--out", metavar="PATH", help="Write to PATH instead of stdout."
    )

    validate_parser = subparsers.add_parser(
        "validate", help="Validate an ASCII level file, collecting all errors."
    )
    validate_parser.add_argument("file", help="Path to an ASCII level file, or - for stdin.")
    validate_parser.add_argument(
        "--pack", action="store_true", help="Treat input as an ASCII pack."
    )
    validate_parser.add_argument(
        "--solve",
        action="store_true",
        help="Also solve and report uniqueness/difficulty (exhaustive).",
    )

    return parser


def _read_text_capped(filename):
    if filename == "-":
        raw = sys.stdin.buffer.read(_MAX_LEVEL_FILE_BYTES + 1)
    else:
        with open(filename, "rb") as file:
            raw = file.read(_MAX_LEVEL_FILE_BYTES + 1)
    if len(raw) > _MAX_LEVEL_FILE_BYTES:
        raise ValueError(
            f"Level file exceeds {_MAX_LEVEL_FILE_BYTES} bytes."
        )
    return raw.decode("utf-8")


def _load_level(filename):
    def _no_dupes(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"Duplicate JSON key: {key!r}")
            obj[key] = value
        return obj

    def _no_constants(token):
        raise ValueError(f"Non-finite JSON number: {token}")

    data = json.loads(
        _read_text_capped(filename),
        object_pairs_hook=_no_dupes,
        parse_constant=_no_constants,
    )

    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object containing a level.")

    level_data = data.get("level", data)
    if not isinstance(level_data, dict):
        raise ValueError("Expected 'level' to be a JSON object.")

    return Level.from_dict(level_data)


def _verify_file(filename):
    level = _load_level(filename)
    result = solve(level)

    return {
        "solution_count": result["solution_count"],
        "unique": result["solution_count"] == 1,
        "bends": result["bends"],
        "states_checked": result["states_checked"],
        "first_solution": result["first_solution"],
    }


def _hint_file(filename, current):
    level = _load_level(filename)

    if current is not None:
        mirror_count = len(level.mirrors)
        if len(current) != mirror_count:
            raise ValueError(
                f"--current must contain exactly {mirror_count} characters "
                f"(one per mirror), got {len(current)}."
            )
        if any(char not in "/\\" for char in current):
            raise ValueError(
                "--current must contain only '/' and '\\' characters."
            )
        current = tuple(current)

    result = hint(level, current=current)
    if result["cell"] is not None:
        result["cell"] = list(result["cell"])

    return result


def _generate_pack(out, options):
    pack = generate_pack(**options)
    write_pack(pack, out)

    difficulty_bands = Counter(
        entry["difficulty"]["difficulty_band"] for entry in pack["levels"]
    )

    return {
        "out": out,
        "count": len(pack["levels"]),
        "seed": options["seed"],
        "difficulty_bands": dict(difficulty_bands),
    }


def main(argv=None) -> int:
    parser = _build_parser()

    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code

    try:
        exit_code = 0

        if args.command == "render":
            level = _load_level(args.file)
            orientations = None
            if args.solution:
                first = solve(level, limit=1)["first_solution"]
                if first is None:
                    raise ValueError("Level has no solution to overlay.")
                orientations = tuple(first)
            print(render_level(level, orientations))
            return 0

        if args.command == "convert":
            text = _read_text_capped(args.file)
            is_json = text.lstrip().startswith("{")
            if args.to == "ascii":
                output = json_to_ascii(text) if is_json else text
                if not is_json:
                    report = validate_ascii(text)
                    if not report["ok"]:
                        raise ValueError("Input is not a valid ASCII level.")
            else:
                if is_json:
                    level_from_json(text)  # strict validation, keep original
                    output = text
                else:
                    output = ascii_to_json(text)
            if args.out:
                with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(output if output.endswith("\n") else output + "\n")
            else:
                sys.stdout.write(output if output.endswith("\n") else output + "\n")
            return 0

        if args.command == "validate":
            text = _read_text_capped(args.file)
            if args.pack and args.solve:
                raise ValueError("--solve is not supported with --pack.")
            if args.pack:
                levels = parse_ascii_pack(text)
                result = {"ok": True, "levels": len(levels)}
                print(json.dumps(result))
                return 0
            result = validate_ascii(text, check_solvability=args.solve)
            print(json.dumps(result))
            return 0 if result["ok"] else 1

        if args.command == "verify":
            result = _verify_file(args.file)
        elif args.command == "analyze":
            result = analyze_level(_load_level(args.file))
        elif args.command == "hint":
            result = _hint_file(args.file, args.current)
        elif args.command == "verify-pack":
            result = dict(verify_pack(args.path))
            if not args.full:
                result.pop("results", None)
            exit_code = 0 if result["ok"] else 1
        else:
            options = {
                "seed": args.seed,
                "count": args.count,
                "width": args.width,
                "height": args.height,
                "mirrors": args.mirrors,
                "walls": args.walls,
                "min_bends": args.min_bends,
            }

            if args.command == "generate":
                result = generate_batch(**options)
            elif args.command == "pack":
                result = _generate_pack(args.out, options)
            else:
                result = benchmark(**options)

        print(json.dumps(result))
        return exit_code
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
