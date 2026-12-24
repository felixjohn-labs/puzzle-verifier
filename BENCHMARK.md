# Puzzle Verifier Benchmark

Local benchmark of seeded laser-mirror puzzle generation and exhaustive uniqueness verification.

**800 levels generated. 800 independently re-verified. All 800 had exactly one solution.**

## Method

| Parameter | Value |
|---|---|
| Measurement date | 2026-12-22 |
| Python | 3.12.3 |
| Platform | Linux x86_64 |
| Dependencies | Python standard library only |
| Configurations | 4 |
| Levels per configuration | 200 |
| Total levels | 800 |
| Seeds | 1000–1003 |

For each configuration:

1. Generate 200 levels using seeded constructive generation.
2. Exhaustively check each candidate for uniqueness during generation.
3. Record generation attempts, bends, path lengths, and elapsed generation time.
4. Run a separate exhaustive verification pass over all 200 accepted levels.
5. Record verification time and the number of levels with exactly one solution.

Generation time includes the solver checks required to accept or reject candidates. Re-verification time measures the separate pass over accepted levels.

## Results

### Generation and verification

All elapsed times are totals for 200 levels per configuration.

| Grid | Mirrors | Walls | States/level | Generation (s) | Levels/s | Re-verify (s) | Unique |
|---|---:|---:|---:|---:|---:|---:|---:|
| 6×6 | 4 | 3 | 16 | 0.0206 | 9,706 | 0.0121 | 200/200 |
| 7×7 | 6 | 4 | 64 | 0.0665 | 3,008 | 0.0464 | 200/200 |
| 8×8 | 8 | 6 | 256 | 0.2581 | 775 | 0.1946 | 200/200 |
| 9×9 | 10 | 8 | 1,024 | 1.1496 | 174 | 0.8415 | 200/200 |
| **Total** | — | — | — | **1.4948** | — | **1.0946** | **800/800** |

The independent re-verification pass evaluated 272,000 orientation assignments in total.

### Generation characteristics

| Grid | Mirrors | Mean attempts | Max attempts | Bends | Mean path length | Path length range |
|---|---:|---:|---:|---:|---:|---:|
| 6×6 | 4 | 1.06 | 3 | 4 | 11.96 | 6–20 |
| 7×7 | 6 | 1.255 | 4 | 6 | 18.97 | 9–30 |
| 8×8 | 8 | 1.38 | 5 | 8 | 26.32 | 15–40 |
| 9×9 | 10 | 1.54 | 7 | 10 | 36.34 | 20–53 |

- **Attempts:** candidate generations required to produce one accepted level.
- **Bends:** direction changes along the constructed solution route.
- **Path length:** length of the solution's beam route.
- **States/level:** complete mirror orientation assignments evaluated during exhaustive verification.

## Interpretation

### Verification scales exponentially

Each mirror has two possible orientations. For `n` mirrors, the exhaustive solver evaluates:

```text
states = 2^n
```

| Mirrors | Orientation assignments |
|---:|---:|
| 4 | 16 |
| 6 | 64 |
| 8 | 256 |
| 10 | 1,024 |
| 12 | 4,096 |
| 16 | 65,536 |
| 18 | 262,144 |

Each additional mirror doubles the search space. Each two-mirror increase in the benchmark quadruples it.

Between the smallest and largest configurations, the state count increased by 64× and the measured re-verification time increased by approximately 69.5×. Actual runtime also depends on the cost of tracing each beam.

The practical cap is 18 mirrors. Configurations above 10 mirrors were not timed in this benchmark.

### Generation attempts increase with size

Mean attempts rose from 1.06 to 1.54 across the four configurations. The maximum observed attempts rose from 3 to 7.

Larger configurations required more candidate generations per accepted level in this sample. Grid dimensions, mirror counts, and wall counts changed together, so these measurements do not isolate the effect of any single parameter.

### Bend count is not an independent difficulty metric

The generator constructs a solution route through every mirror. Consequently, bend count always equals mirror count.

Path length and generation attempts show variation within configurations. Neither metric, on its own, establishes human solving difficulty.

## Reproducibility

From the `puzzle-verifier` directory:

```bash
python3 --version
python3 -m unittest discover
python3 -m puzzle_verifier benchmark
```

The reference run used Python 3.12.3 and the following configuration schedule:

| Seed | Grid | Mirrors | Walls | Levels |
|---:|---|---:|---:|---:|
| 1000 | 6×6 | 4 | 3 | 200 |
| 1001 | 7×7 | 6 | 4 | 200 |
| 1002 | 8×8 | 8 | 6 | 200 |
| 1003 | 9×9 | 10 | 8 | 200 |

All 30 unit tests passed in the reference environment.

For comparison runs, retain the same seeds, configuration order, level counts, Python version, and generator implementation.

## Caveats

- **Single machine:** timings are local measurements, not cross-platform performance guarantees.
- **Finite sample:** the results cover 800 accepted levels across four configurations.
- **Separate verification pass:** re-verification checks accepted output again; it is not a comparison against a separately implemented solver.
- **Construction bias:** bend count equals mirror count by design.
- **Timing precision:** displayed elapsed times are rounded. Throughput figures are reported from the original measurements.
- **Scope:** uniqueness is established under the implemented puzzle rules. The benchmark does not measure player difficulty, enjoyment, or solving time.

## Difficulty distribution (v0.3.0)

**Date:** 2026-12-24  
**Seed:** `20261224`  
**Sample size:** 50 generated levels per configuration, 250 levels total

This benchmark measures the distribution of structural difficulty scores and near-miss counts across five generator configurations.

### Scoring method

For uniquely solvable levels, `analyze_level(level)` computes:

```text
difficulty_score = 100 * (0.75 * mirrors + 0.25 * log2(1 + near_miss_count)) / 18
```

A near miss is a non-solving mirror assignment whose beam path length is greater than or equal to the solution path length.

Difficulty bands are easy `[0, 25)`, medium `[25, 50)`, hard `[50, 75)`, and expert `[75, 100]`. Levels without exactly one solution receive a `null` difficulty score.

### Results

| Board | Mirrors | Easy | Medium | Hard | Expert | Score range | Total near misses |
|---|---:|---:|---:|---:|---:|---:|---:|
| 6×6 | 4 | 50 | 0 | 0 | 0 | 16.67–20.26 | 30 |
| 7×7 | 6 | 0 | 50 | 0 | 0 | 25.00–29.98 | 50 |
| 8×8 | 8 | 0 | 50 | 0 | 0 | 33.33–40.15 | 88 |
| 9×9 | 10 | 0 | 50 | 0 | 0 | 41.67–47.22 | 93 |
| 10×10 | 12 | 0 | 0 | 50 | 0 | 50.00–54.17 | 80 |

Band columns report the number of levels in each band. Total near misses is the sum of `near_miss_count` across all 50 levels in the corresponding configuration.

### Interpretation

- **Mirror count was the main driver of difficulty bands.** At every tested configuration, all 50 levels fell into the same band.
- **Near misses moved scores within bands.** Although scores varied within each configuration, the near-miss contribution did not move any sampled level into a different band.
- **The medium band covered three configurations.** All sampled levels with six, eight, or ten mirrors were rated medium, despite their distinct score ranges.
- **Near-miss totals did not increase monotonically with mirror count.** The 10-mirror configuration produced 93 near misses, compared with 80 for the 12-mirror configuration.
- **No expert-rated levels were observed.** The expert band generally requires mirror counts near the 18-mirror cap. This benchmark tested configurations with at most 12 mirrors.

### Limitations

These results describe the sampled generator configurations and seed, not the full distribution of possible levels. Board size and mirror count increased together, so the benchmark does not isolate their individual effects on near-miss frequency.

The difficulty score is a structural heuristic. These measurements do not establish a relationship between difficulty bands and human solving time, error rates, or perceived difficulty.

## Fast cube enumeration

`fast_solve` and `fast_analyze_level` are exact alternatives to the exhaustive `solve` and `analyze_level` implementations in `core.py`. They avoid tracing the beam separately for every mirror-orientation assignment by grouping assignments that produce the same beam path into **cubes**.

On the generated levels measured here, the fast implementation was **2.7× to 1,815.2× faster for solving** and **3.6× to 1,904.7× faster for analysis**. The improvement depends on how many mirrors the beam actually encounters, not just how many mirrors the board contains.

### Methodology

- **Corpora:** Seeded, generated uniquely solvable levels; dense random layouts; and an all-solve layout with every mirror outside the beam's path.
- **Seeds:** `1`, `42`, `2024`, `8675309`.
- **Correctness:** Whole-dictionary equivalence between the exhaustive and fast implementations was asserted for every benchmark level before timing.
- **Warmup:** Both implementations were warmed up before measurement.
- **Calibration:** Timing blocks were calibrated to run for at least 0.15 seconds.
- **Aggregation:** Median of 5 timed blocks, with garbage collection disabled during each block.
- **Solve configuration:** `limit=1`, matching the call used by `generate_level` when checking uniqueness.
- **Analysis configuration:** Full `analyze_level` versus `fast_analyze_level`, including exact near-miss counts and difficulty calculations.

#### Environment

| Property | Value |
|---|---|
| Python | `3.12.3` |
| Platform | `Linux-7.0.0-58-generic-x86_64-with-glibc2.39` |
| Architecture | `x86_64` |

All timings below are in **milliseconds per level**. Speedups are relative to the exhaustive implementation (`core / fast`), as recorded in `bench-raw.json`. Displayed timings are rounded, so dividing the displayed values may not reproduce the recorded speedup exactly.

### Generated levels

These levels were generated with a unique solution. `m` is the number of mirrors and `w` is the number of walls.

| Board | m | w | Levels | Solve core (ms) | Solve fast (ms) | Solve speedup | Analyze core (ms) | Analyze fast (ms) | Analyze speedup |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 6×6 | 4 | 3 | 128 | 0.0512 | 0.0189 | 2.7× | 0.0646 | 0.0179 | 3.6× |
| 7×7 | 6 | 4 | 96 | 0.223 | 0.0235 | 9.5× | 0.2603 | 0.0232 | 11.2× |
| 8×8 | 8 | 5 | 64 | 0.9234 | 0.0277 | 33.3× | 1.0596 | 0.0281 | 37.7× |
| 9×9 | 10 | 6 | 40 | 4.0683 | 0.0376 | 108.1× | 4.8338 | 0.038 | 127.2× |
| 10×10 | 12 | 7 | 24 | 19.0069 | 0.045 | 422.6× | 20.8095 | 0.0446 | 467.0× |
| 11×11 | 14 | 8 | 12 | 85.5086 | 0.0471 | 1,815.2× | 96.9045 | 0.0509 | 1,904.7× |

The exhaustive implementation becomes substantially more expensive as the mirror count increases. On these generated corpora, fast solving and analysis remain comparatively inexpensive because most branches terminate without fixing every mirror orientation.

These are solver and analysis timings, not end-to-end level-generation timings.

### Dense random and all-solve levels

The following configurations use 18 mirrors, the maximum supported by `Level`. Each level has 262,144 possible orientation assignments.

| Layout | Levels | Solve core (ms) | Solve fast (ms) | Solve speedup | Analyze core (ms) | Analyze fast (ms) | Analyze speedup |
|---|---:|---:|---:|---:|---:|---:|---:|
| Dense random 5×5 | 16 | 407.0703 | 0.0839 | 4,851.2× | 492.6217 | 0.0914 | 5,391.3× |
| Dense random 6×6 | 16 | 469.3961 | 0.0391 | 12,000.5× | 561.1449 | 0.0409 | 13,721.9× |
| All-solve, 18 off-ray mirrors | 1 | 822.0646 | 0.0171 | 48,203.7× | 870.2906 | 0.013 | 66,811.7× |

The all-solve layout is a deliberately favorable case for cube enumeration: the beam reaches the target without encountering any mirror. Every orientation assignment solves the puzzle, but only a single cube is needed to represent the entire solution space.

Its speedup illustrates the benefit of eliminating redundant traces, not the expected performance of an arbitrary 18-mirror puzzle.

### Cube counts versus exhaustive assignments

The exhaustive solver traces all `2**n` complete assignments for a level with `n` mirrors. The fast solver branches only when the beam enters a mirror whose orientation has not yet been fixed.

Each terminal branch produces a cube. If `k` mirrors remain unfixed, that cube represents `2**k` complete assignments with identical termination reason, bend count and path length.

| Layout | Mirrors | Assignments per level | Mean cubes per level | Maximum cubes |
|---|---:|---:|---:|---:|
| Generated 6×6 | 4 | 16 | 5 | 5 |
| Generated 7×7 | 6 | 64 | 7.25 | 11 |
| Generated 8×8 | 8 | 256 | 9.31 | 15 |
| Generated 9×9 | 10 | 1,024 | 12.5 | 21 |
| Generated 10×10 | 12 | 4,096 | 15.54 | 28 |
| Generated 11×11 | 14 | 16,384 | 17.5 | 31 |
| Dense random 5×5 | 18 | 262,144 | 58.75 | 318 |
| Dense random 6×6 | 18 | 262,144 | 16.12 | 37 |
| All-solve, off-ray | 18 | 262,144 | 1 | 1 |

For example, the generated 11×11 corpus required an average of just 17.5 cubes to represent 16,384 assignments per level. The dense random 5×5 corpus required more cubes on average than the dense random 6×6 corpus, despite having the same mirror count.

The cubes partition the complete assignment space. Weighting each cube by the number of assignments it represents preserves exact solution and near-miss counts. The returned `states_checked` remains `2**n` for compatibility with the exhaustive implementation; it is not a count of physically enumerated cubes.

The speedup is not simply the ratio of assignments to cubes. The fast implementation also caches straight-line rays between beam events, avoids per-cell visited sets, and incurs its own indexing, branching and result-reconstruction costs.

### Effect of the solution limit

`limit=1` restricts how many solutions are **retained**, not how many are counted. Both implementations still compute the exact total solution count. Neither stops after finding the first solution.

Retaining more solutions adds output-construction work, particularly when a small number of cubes represents many successful assignments.

In a **separate measurement** (not in `bench-raw.json`; fast = median of 5 runs, core = single run, same machine/session), the all-solve layout with 18 off-ray mirrors produced the following timings using the default `limit=1000`:

| Configuration | Core (ms) | Fast (ms) |
|---|---:|---:|
| All-solve, 18 mirrors, `limit=1000` | 841 | 0.996 |

The fast implementation must materialize the requested solution tuples in the same product order as `core.solve`, even when the entire solution space fits in a single cube.

This separate measurement is not included in the `limit=1` tables above.

### Limitations and worst-case behavior

**Small mirror counts.** Building the sparse event index, initializing the ray cache and reconstructing results introduce fixed overhead. The smallest generated configuration measured here showed a 2.7× solve speedup and a 3.6× analysis speedup. These results do not establish a speedup for smaller or trivial layouts, where exhaustive enumeration may already be inexpensive.

**Layout dependence.** Mirror count alone does not determine performance. Beam accessibility, walls, target placement and reflection paths determine how many branches are explored. The dense random results demonstrate that layouts with identical assignment counts can have substantially different cube counts and runtimes.

**Worst-case complexity remains exponential.** If the beam encounters nearly every mirror under nearly every assignment, the number of cubes can approach `2**n`. In that regime, the advantage from grouping assignments largely disappears. Ray caching may still help, but there is no guaranteed speedup over exhaustive enumeration. Materializing the cube list can also require exponential space.

The measured corpora are not worst-case bounds. In particular, the all-solve layout is a best-case example for assignment compression, and the observed maximum cube counts are sample maxima, not theoretical limits.

### Reproduction

The raw measurements, configuration sizes, seeds, cube counts and environment metadata are recorded in `bench-raw.json`.

To reproduce the comparison, use the recorded seeds and corpus configurations, construct the levels outside the timed blocks, and compare the corresponding implementation pairs:

```python
assert solve(level, limit=1) == fast_solve(level, limit=1)
assert analyze_level(level) == fast_analyze_level(level)
```

Warm up each implementation, calibrate the timing blocks to at least 0.15 seconds, disable garbage collection during measurement, and report the median of 5 blocks normalized to milliseconds per level.

The independent equivalence suite can be run from the repository root with:

```sh
python -m unittest discover -s tests -p "test_fast.py"
```

Use the same Python version and platform when comparing absolute timings. Hardware, interpreter builds and system load can affect the results. The benchmark measures performance on the specified corpora; it does not establish a universal speedup guarantee.
