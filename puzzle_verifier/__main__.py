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

    return parser


def _load_level(filename):
    with open(filename, "r", encoding="utf-8") as file:
        data = json.load(file)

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
