# puzzle-verifier documentation

**puzzle-verifier** is a seeded generator and exhaustive solver for laser-mirror puzzles, written in Python using only the standard library. Each puzzle asks the player to orient a set of mirrors so that a laser travels from an emitter to a target without hitting a wall. The generator constructs a working beam route, then checks every possible mirror assignment and accepts the level only if exactly one assignment succeeds. You can use the command-line tools or the Python library to generate, solve, analyze, render, and independently verify puzzles.

## Start here

**[Try the interactive demo](https://felixjohn.top/demo.html)** to see the generate-and-prove-unique loop in your browser. No Python installation is required for the demo.

To install the Python package, run this command from the root of a local copy of the [repository](https://github.com/felixjohn-labs/puzzle-verifier):

```bash
python3 -m pip install .
```

The installed command is `puzzle-verifier`. You can also skip installation and run `python3 -m puzzle_verifier` directly from the repository root.

Follow the [getting started guide](guide.md) for setup instructions, your first generated puzzle, and examples of how to inspect the results. If you would rather see some finished boards first, open the [example gallery](../examples/gallery.md).

## Key facts

> **puzzle-verifier v0.4.0**
>
> - **Python:** 3.10 or newer
> - **Dependencies:** standard library only
> - **License:** [MIT](../LICENSE)
> - **Command line:** 10 subcommands — `generate`, `verify`, `benchmark`, `render`, `analyze`, `hint`, `pack`, `verify-pack`, `convert`, and `validate`
> - **Public Python API:** 29 exported names, including the fast solver (`fast_solve`, `fast_analyze_level`) and ASCII/JSON format conversion
> - **Tests:** 320 passing on Python 3.12.3, Linux x86_64, on 2026-12-24
> - **Mirror cap:** 18 per level, or 262,144 orientation assignments per exhaustive check

## Documentation map

Choose a page according to the question you want to answer. The guide and gallery are starting points; the API, algorithm, format, and verification documents are references for working with the underlying implementation.

| Document | Audience | Question answered |
|---|---|---|
| [Getting started guide](guide.md) | First-time users and CLI users | How do I install the package, generate a puzzle, and inspect its solution? |
| [Python API](api.md) | Python developers and integrators | Which classes and functions can I import, what arguments do they take, and what do they return? |
| [Algorithms](algorithms.md) | Developers and curious puzzle designers | How are routes constructed, beams traced, solutions counted, and difficulty scores calculated? |
| [Pack format](pack-format.md) | Pack producers and consumers | How are manifests, levels, proofs, and difficulty records stored in JSONL files and directories? |
| [Verification](verification.md) | Reviewers and verification-tool authors | Which claims can I recompute from a level, and what does a successful verification establish? |
| [FAQ](faq.md) | Users troubleshooting results | Why did generation fail, why do some puzzles have no difficulty score, and what limits should I expect? |
| [Example gallery](../examples/gallery.md) | Players, designers, and API users | What do generated puzzles look like across different board sizes, mirror counts, and wall densities? |
| [README](../README.md) | Anyone evaluating the project | What does the project offer, and what are the shortest working examples? |
| [Benchmarks](../BENCHMARK.md) | Performance-conscious users and reviewers | How does generation throughput change with mirror count, and how were the measurements taken? |
| [Development log](../DEVLOG.md) | Readers interested in project history | Why was the verifier built, and how does it relate to the offline game suite? |
| [Contributing](../CONTRIBUTING.md) | Prospective contributors | How do I prepare, test, and submit a change? |
| [Changelog](../CHANGELOG.md) | Existing users and maintainers | What changed between releases? |

## Reading paths

### First-time user — about 15 minutes

1. **Play a puzzle (3 minutes).** Open the [demo](https://felixjohn.top/demo.html) and experiment with the two mirror orientations, `/` and `\`. Watch how changing one mirror affects the rest of the beam route.
2. **Run the CLI (5 minutes).** Follow the [guide](guide.md) to generate a seeded puzzle. Render one of the included examples with and without the solution overlay.
3. **Check the result (4 minutes).** Run `verify` and `analyze` on the same level. Compare the solution count, number of assignments checked, and solution path length.
4. **Explore other boards (3 minutes).** Browse the [gallery](../examples/gallery.md). Compare the two rectangular boards, which have the same number of mirrors and walls but different solution paths.

For a quick check against an included file, run:

```bash
python3 -m puzzle_verifier verify examples/level-003.json
```

The expected result reports one solution, eight bends, and 256 checked assignments.

### Integrator — use the Python library

Start with the [Python API](api.md). The 13 public names fall into five groups:

- **Level representation:** `Level`
- **Beam tracing and solving:** `trace_beam`, `solve`
- **Generation and measurement:** `generate_level`, `generate_batch`, `benchmark`
- **Presentation and analysis:** `render_level`, `analyze_level`, `hint`
- **Level packs:** `generate_pack`, `write_pack`, `read_pack`, `verify_pack`

Begin with a single call to `generate_level` using a seeded `random.Random` instance. Inspect the returned level and proof separately, then use `Level.to_dict()` and `Level.from_dict()` to test serialization in your application.

Pay particular attention to mirror ordering. An orientation sequence follows the order of the level's `mirrors` collection, which need not match the order in which the beam encounters those mirrors. The [algorithms reference](algorithms.md) explains the distinction.

### Skeptic or verifier — examine the uniqueness claim

Read [Algorithms](algorithms.md) followed by [Verification](verification.md). The central distinction is between constructing a solution and establishing that no other solution exists.

With `n` mirrors, each having two orientations, there are `2^n` assignments. Finding one that reaches the target establishes solvability. Counting exactly one successful assignment after checking all of them establishes uniqueness under the implemented puzzle rules.

Try a level containing a mirror outside the successful beam route. Either orientation of that mirror leaves the route intact, so one visible beam route can correspond to multiple solutions.

When reviewing library results, distinguish `solution_count` from the length of `solutions`. The solver's `limit` argument restricts how many solutions it retains without reducing the exhaustive count.

For performance measurements and their limitations, continue to [Benchmarks](../BENCHMARK.md).

### Pack implementer — exchange and verify collections

Read the [pack format specification](pack-format.md) before writing a reader or exporter. Version 1 supports a JSONL file with a manifest on the first line or a directory containing `manifest.json` and individual level files.

Inspect the [included sample pack](../examples/sample-pack.jsonl), then request a full verification report:

```bash
python3 -m puzzle_verifier verify-pack --full examples/sample-pack.jsonl
```

The sample contains five six-mirror levels. Verification checks 64 assignments per level, for a total of 320.

Read [Verification](verification.md) before deciding which results to trust. A pack can contain uniquely solvable levels and still fail verification because a stored claim disagrees with the recomputed result. Seed provenance and generation attempt counts are historical metadata; verification does not certify them.

### Contributor — understand and test a change

Start with [Contributing](../CONTRIBUTING.md) and the [changelog](../CHANGELOG.md). Use the [development log](../DEVLOG.md) for design context, then consult the reference page corresponding to your change.

Run the test suite from the repository root:

```bash
python3 -m unittest discover
```

For changes to generation or solving, compare results on fixed seeds before comparing throughput. For changes to serialization, check both pack layouts and verify the records after reading them back.

## Conventions and scope

- **Examples:** Published example outputs and gallery boards were captured from real runs on 2026-12-24. Benchmark timings vary with hardware, Python version, and system load.
- **Coordinates:** Positions are zero-based `[x, y]` pairs, with `x` increasing to the right and `y` increasing downward. Board dimensions are written as width × height.
- **Difficulty:** Scores describe structural properties of uniquely solvable levels. They are not human-calibrated ratings.
- **Project context:** The separate offline game suite under development includes 648 levels machine-verified for solvability. That figure is not a count of uniqueness-verified levels distributed with this package.

---

**Felix Fortuna** — independent developer  
[felixjohn.top](https://felixjohn.top) · [founder@felixjohn.top](mailto:founder@felixjohn.top) · [Interactive demo](https://felixjohn.top/demo.html)
