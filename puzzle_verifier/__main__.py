import argparse
import json
import sys

from puzzle_verifier.core import (
    Level,
    benchmark,
    generate_batch,
    render_level,
    solve,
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


def main(argv=None) -> int:
    parser = _build_parser()

    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code

    try:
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
            else:
                result = benchmark(**options)

        print(json.dumps(result))
        return 0
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
