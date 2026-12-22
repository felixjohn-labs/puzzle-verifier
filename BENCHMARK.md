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
