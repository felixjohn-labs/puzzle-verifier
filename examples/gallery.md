# Example gallery

These eight laser-mirror puzzles were generated with puzzle-verifier v0.3.0 and captured on 2026-12-24. They range from a 5×5 starter board with three mirrors to a 10×10 board with twelve. Each entry includes the generator parameters, seed, uniqueness proof summary (re-running the exhaustive check is what establishes uniqueness), difficulty analysis, and ASCII views of the unsolved and solved board.

**These are deliberately decoy-rich examples, not a representative sample of generated levels.** For each of the eight configurations, seeds 0–299 were tried using `generate_level(random.Random(seed), **params)`. The level with the highest `near_miss_count` was kept, with ties broken in favor of the longer solution path.

A **near miss** is a non-solving mirror assignment whose beam path is at least as long as the solution path. The `decoy_ratio` is the fraction of non-solving assignments that qualify as near misses. Ratios quoted in the commentary are rounded to at most four decimal places.

Every level was exhaustively verified to have exactly one solution, with `states_checked` equal to `2^mirrors`. Difficulty is a structural heuristic based on mirror count and near misses, not a human-calibrated rating.

**Reading the boards:** An arrow (`^`, `>`, `v`, or `<`) marks the emitter and its firing direction. `T` is the target, `#` a wall, and `.` an empty cell. Unsolved mirrors appear as `?`; the solved view shows their `/` or `\` orientations and marks the beam with `*`.

To reproduce any entry, substitute its seed and parameters into this example:

```python
import random
from puzzle_verifier import analyze_level, generate_level, render_level, solve

seed = 97
params = {"width": 5, "height": 5, "mirrors": 3, "walls": 2}

level, proof = generate_level(random.Random(seed), **params)
solution = solve(level)["first_solution"]

print(proof)
print(analyze_level(level))
print(render_level(level))
print(render_level(level, solution))
```

See the [getting started guide](../docs/guide.md) for setup, [Algorithms](../docs/algorithms.md) for the scoring and verification rules, and the [Python API](../docs/api.md) for function details.

## At a glance

| # | Example | Board | Mirrors | Walls | Seed | Path | Near misses | Decoy ratio | Score | Band | States checked |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| 1 | starter 5x5 | 5×5 | 3 | 2 | 97 | 6 | 6 | 0.8571 | 16.40 | easy | 8 |
| 2 | easy 6x6 | 6×6 | 4 | 3 | 257 | 5 | 6 | 0.4000 | 20.57 | easy | 16 |
| 3 | classic 7x7 | 7×7 | 6 | 4 | 64 | 20 | 12 | 0.1905 | 30.14 | medium | 64 |
| 4 | wide 10x6 | 10×6 | 8 | 5 | 26 | 15 | 20 | 0.0784 | 39.43 | medium | 256 |
| 5 | tall 6x10 | 6×10 | 8 | 5 | 209 | 18 | 16 | 0.0627 | 39.01 | medium | 256 |
| 6 | large 9x9 | 9×9 | 10 | 8 | 199 | 20 | 67 | 0.0655 | 50.12 | hard | 1024 |
| 7 | hard 10x10 | 10×10 | 12 | 8 | 171 | 33 | 28 | 0.0068 | 56.75 | hard | 4096 |
| 8 | dense walls 8x8 | 8×8 | 8 | 12 | 60 | 20 | 11 | 0.0431 | 38.31 | medium | 256 |

Decoy ratios are rounded to four decimal places in this table; scores are the stored two-decimal values. Every level below has `solution_count` 1.

## 1. starter 5x5 — 5×5, 3 mirrors

The emitter and target share a row on this 5×5 board, but the three mirrors take the beam down to the bottom row and back up to reach the target. With two walls and a solution path length of just 6, this first-attempt level has a low threshold for counting a near miss. Six of the seven unsuccessful assignments meet that threshold, giving it the highest decoy ratio in the gallery at 0.8571. The score is still only 16.4 (easy), illustrating how strongly mirror count influences the difficulty calculation.

Reproduce exactly (same package version and Python environment): `generate_level(random.Random(97), width=5, height=5, mirrors=3, walls=2)` (proof: attempts 1, bends 3, states_checked 8). Solution orientations in mirror order: `/ \ \`.

Unsolved (`?` = mirror to orient):

```text
# . . . .
. . . . .
. # . . .
> . . ? T
. . . ? ?
```

Solved (mirror orientations shown, `*` = beam path):

```text
# . . . .
. . . . .
. # . . .
> * * \ T
. . . \ /
```

| Metric | Value |
|---|---|
| Solution count | 1 (unique) |
| States checked | 8 |
| Solution path length | 6 |
| Bends | 3 |
| Near misses | 6 |
| Decoy ratio | 0.8571 |
| Difficulty score | 16.40 (easy) |

Level JSON:

```json
{
  "width": 5,
  "height": 5,
  "emitter": [
    0,
    3
  ],
  "direction": "E",
  "target": [
    4,
    3
  ],
  "walls": [
    [
      0,
      0
    ],
    [
      1,
      2
    ]
  ],
  "mirrors": [
    [
      4,
      4
    ],
    [
      3,
      4
    ],
    [
      3,
      3
    ]
  ]
}
```

## 2. easy 6x6 — 6×6, 4 mirrors

All four mirrors, the emitter, and the target fit into the top two rows of this 6×6 board, which also contains three walls. The solution path has length 5, the shortest in the gallery, and every cell it visits before the target contains a mirror, leaving no separate `*` symbols in the solved render. Seed 257 succeeded on the first generation attempt and produced six near misses, exactly as many as the starter board. Here, however, there are 15 unsuccessful assignments, so the decoy ratio falls to 0.4 while the difficulty score rises to 20.57 (easy).

Reproduce exactly: `generate_level(random.Random(257), width=6, height=6, mirrors=4, walls=3)` (proof: attempts 1, bends 4, states_checked 16). Solution orientations in mirror order: `/ \ \ /`.

Unsolved (`?` = mirror to orient):

```text
. ? ? v . .
. T ? ? # .
. . . . . .
. . . . . .
. # . . . .
# . . . . .
```

Solved (mirror orientations shown, `*` = beam path):

```text
. / \ v . .
. T \ / # .
. . . . . .
. . . . . .
. # . . . .
# . . . . .
```

| Metric | Value |
|---|---|
| Solution count | 1 (unique) |
| States checked | 16 |
| Solution path length | 5 |
| Bends | 4 |
| Near misses | 6 |
| Decoy ratio | 0.4000 |
| Difficulty score | 20.57 (easy) |

Level JSON:

```json
{
  "width": 6,
  "height": 6,
  "emitter": [
    3,
    0
  ],
  "direction": "S",
  "target": [
    1,
    1
  ],
  "walls": [
    [
      0,
      5
    ],
    [
      1,
      4
    ],
    [
      4,
      1
    ]
  ],
  "mirrors": [
    [
      1,
      0
    ],
    [
      2,
      1
    ],
    [
      2,
      0
    ],
    [
      3,
      1
    ]
  ]
}
```

## 3. classic 7x7 — 7×7, 6 mirrors

From the upper-right corner, the beam travels across the top row and down the left edge before turning toward the group of mirrors near the bottom-right corner. The six mirrors and four walls give this 7×7 example a solution path length of 20, four times that of the preceding board despite adding only two bends. Of the 64 assignments checked, one solves the puzzle and 12 others produce paths at least as long, for a decoy ratio of 0.1905. Generated on the first attempt, it is the first medium example in the gallery, scoring 30.14.

Reproduce exactly: `generate_level(random.Random(64), width=7, height=7, mirrors=6, walls=4)` (proof: attempts 1, bends 6, states_checked 64). Solution orientations in mirror order: `\ \ / / \ \`.

Unsolved (`?` = mirror to orient):

```text
? . . . . . <
. # . . . . .
. # . . . . .
. . . # . . .
. . . . . . #
? . . . ? T ?
. . . . ? . ?
```

Solved (mirror orientations shown, `*` = beam path):

```text
/ * * * * * <
* # . . . . .
* # . . . . .
* . . # . . .
* . . . . . #
\ * * * \ T \
. . . . \ * /
```

| Metric | Value |
|---|---|
| Solution count | 1 (unique) |
| States checked | 64 |
| Solution path length | 20 |
| Bends | 6 |
| Near misses | 12 |
| Decoy ratio | 0.1905 |
| Difficulty score | 30.14 (medium) |

Level JSON:

```json
{
  "width": 7,
  "height": 7,
  "emitter": [
    6,
    0
  ],
  "direction": "W",
  "target": [
    5,
    5
  ],
  "walls": [
    [
      1,
      1
    ],
    [
      1,
      2
    ],
    [
      3,
      3
    ],
    [
      6,
      4
    ]
  ],
  "mirrors": [
    [
      6,
      5
    ],
    [
      4,
      6
    ],
    [
      0,
      0
    ],
    [
      6,
      6
    ],
    [
      0,
      5
    ],
    [
      4,
      5
    ]
  ]
}
```

## 4. wide 10x6 — 10×6, 8 mirrors

The first rectangular board is ten cells wide and six high, with eight mirrors and five walls; seed 26 required three generation attempts, the most of any entry here. Follow the beam upward from the bottom edge and notice how it travels right across one row before returning left along the row immediately below. Its solution path length is 15, shorter than the preceding six-mirror example even though the solver now checks 256 assignments. The 20 near misses give it a decoy ratio of 0.0784 and a difficulty score of 39.43 (medium).

Reproduce exactly: `generate_level(random.Random(26), width=10, height=6, mirrors=8, walls=5)` (proof: attempts 3, bends 8, states_checked 256). Solution orientations in mirror order: `/ \ \ / / \ \ /`.

Unsolved (`?` = mirror to orient):

```text
. . # . . . # . . .
. . . T . . . . . .
. . ? ? . . . . . #
. . ? ? ? . . ? # .
. . . ? . . . ? . .
. # . . ^ . . . . .
```

Solved (mirror orientations shown, `*` = beam path):

```text
. . # . . . # . . .
. . . T . . . . . .
. . / / . . . . . #
. . \ \ / * * \ # .
. . . \ * * * / . .
. # . . ^ . . . . .
```

| Metric | Value |
|---|---|
| Solution count | 1 (unique) |
| States checked | 256 |
| Solution path length | 15 |
| Bends | 8 |
| Near misses | 20 |
| Decoy ratio | 0.0784 |
| Difficulty score | 39.43 (medium) |

Level JSON:

```json
{
  "width": 10,
  "height": 6,
  "emitter": [
    4,
    5
  ],
  "direction": "N",
  "target": [
    3,
    1
  ],
  "walls": [
    [
      1,
      5
    ],
    [
      2,
      0
    ],
    [
      6,
      0
    ],
    [
      8,
      3
    ],
    [
      9,
      2
    ]
  ],
  "mirrors": [
    [
      2,
      2
    ],
    [
      2,
      3
    ],
    [
      3,
      3
    ],
    [
      3,
      2
    ],
    [
      7,
      4
    ],
    [
      7,
      3
    ],
    [
      3,
      4
    ],
    [
      4,
      3
    ]
  ]
}
```

## 5. tall 6x10 — 6×10, 8 mirrors

Swap the dimensions of the wide board while keeping eight mirrors and five walls, and the exhaustive search still covers exactly 256 assignments. This independently generated example, accepted on the first attempt with seed 209, sends the beam upward from the bottom row into a group of mirrors in the upper half before returning downward to the target. Its solution path is longer than the wide board's, at 18 rather than 15, but it has fewer near misses: 16 rather than 20. The resulting decoy ratio is 0.0627, and the score of 39.01 keeps it in the medium band.

Reproduce exactly: `generate_level(random.Random(209), width=6, height=10, mirrors=8, walls=5)` (proof: attempts 1, bends 8, states_checked 256). Solution orientations in mirror order: `\ \ \ \ \ \ \ /`.

Unsolved (`?` = mirror to orient):

```text
. # . . # .
? ? . . # .
. ? . ? . .
. . . . # .
? ? . ? ? .
. . . . . .
. . . . T .
. . . . . .
. . . . . .
# ^ . . . .
```

Solved (mirror orientations shown, `*` = beam path):

```text
. # . . # .
/ \ . . # .
* \ * \ . .
* . . * # .
\ \ . \ \ .
. * . . * .
. * . . T .
. * . . . .
. * . . . .
# ^ . . . .
```

| Metric | Value |
|---|---|
| Solution count | 1 (unique) |
| States checked | 256 |
| Solution path length | 18 |
| Bends | 8 |
| Near misses | 16 |
| Decoy ratio | 0.0627 |
| Difficulty score | 39.01 (medium) |

Level JSON:

```json
{
  "width": 6,
  "height": 10,
  "emitter": [
    1,
    9
  ],
  "direction": "N",
  "target": [
    4,
    6
  ],
  "walls": [
    [
      0,
      9
    ],
    [
      1,
      0
    ],
    [
      4,
      0
    ],
    [
      4,
      1
    ],
    [
      4,
      3
    ]
  ],
  "mirrors": [
    [
      1,
      2
    ],
    [
      3,
      2
    ],
    [
      3,
      4
    ],
    [
      1,
      1
    ],
    [
      1,
      4
    ],
    [
      4,
      4
    ],
    [
      0,
      4
    ],
    [
      0,
      1
    ]
  ]
}
```

## 6. large 9x9 — 9×9, 10 mirrors

The emitter and target sit just two columns apart on the top row, yet the successful beam takes a path of length 20 through ten mirrors on this 9×9 board with eight walls. Seed 199 produced the accepted level on its second attempt, and exhaustive analysis found 67 near misses among 1,023 unsuccessful assignments, giving a decoy ratio of 0.0655. That is the largest absolute near-miss count in the gallery, although several smaller boards have higher ratios. The near-miss adjustment pushes the score to 50.12 (hard), just above the threshold that twelve mirrors would reach even with no near misses.

Reproduce exactly: `generate_level(random.Random(199), width=9, height=9, mirrors=10, walls=8)` (proof: attempts 2, bends 10, states_checked 1024). Solution orientations in mirror order: `/ / / / / \ \ \ \ \`.

Unsolved (`?` = mirror to orient):

```text
. . . . v . T . #
. . . . . # . ? ?
. . . . . . ? ? .
. . . . . . . . .
. # . . . . . . .
. . . . ? . ? ? ?
# . . . . . ? ? .
. . # . . . # . .
. . . # . # . . .
```

Solved (mirror orientations shown, `*` = beam path):

```text
. . . . v . T . #
. . . . * # * / \
. . . . * . \ / *
. . . . * . . . *
. # . . * . . . *
. . . . \ * \ / /
# . . . . . \ / .
. . # . . . # . .
. . . # . # . . .
```

| Metric | Value |
|---|---|
| Solution count | 1 (unique) |
| States checked | 1024 |
| Solution path length | 20 |
| Bends | 10 |
| Near misses | 67 |
| Decoy ratio | 0.0655 |
| Difficulty score | 50.12 (hard) |

Level JSON:

```json
{
  "width": 9,
  "height": 9,
  "emitter": [
    4,
    0
  ],
  "direction": "S",
  "target": [
    6,
    0
  ],
  "walls": [
    [
      0,
      6
    ],
    [
      1,
      4
    ],
    [
      2,
      7
    ],
    [
      3,
      8
    ],
    [
      5,
      1
    ],
    [
      5,
      8
    ],
    [
      6,
      7
    ],
    [
      8,
      0
    ]
  ],
  "mirrors": [
    [
      7,
      6
    ],
    [
      7,
      1
    ],
    [
      8,
      5
    ],
    [
      7,
      5
    ],
    [
      7,
      2
    ],
    [
      6,
      6
    ],
    [
      8,
      1
    ],
    [
      4,
      5
    ],
    [
      6,
      5
    ],
    [
      6,
      2
    ]
  ]
}
```

## 7. hard 10x10 — 10×10, 12 mirrors

With twelve mirrors and eight walls, this 10×10 board has the gallery's largest search space: 4,096 assignments, four times as many as the preceding ten-mirror board. The successful beam starts near the bottom-left corner, reaches the top row, and eventually approaches the target from the left, completing the longest solution path in the gallery at 33. Only 28 of the 4,095 unsuccessful assignments reach that path length, giving this second-attempt puzzle the gallery's lowest decoy ratio, 0.0068. Its score of 56.75 (hard) is nevertheless the highest here because twelve mirrors alone contribute 50 points.

Reproduce exactly: `generate_level(random.Random(171), width=10, height=10, mirrors=12, walls=8)` (proof: attempts 2, bends 12, states_checked 4096). Solution orientations in mirror order: `\ \ / / / \ / / \ \ / \`.

Unsolved (`?` = mirror to orient):

```text
. # . ? . . . ? # .
? . ? . . . . . . .
? T ? ? . . . . . .
. . . . . . . . . #
. . . . # . . . # .
. . . . ? . ? . . .
. # . . . . . . . .
# . . . . . . . . .
> . . . ? . ? ? . .
# . . . . . . . . .
```

Solved (mirror orientations shown, `*` = beam path):

```text
. # . / * * * \ # .
/ * \ * . . . * . .
\ T \ / . . . * . .
. . . . . . . * . #
. . . . # . . * # .
. . . . / * \ * . .
. # . . * . * * . .
# . . . * . * * . .
> * * * / . \ / . .
# . . . . . . . . .
```

| Metric | Value |
|---|---|
| Solution count | 1 (unique) |
| States checked | 4096 |
| Solution path length | 33 |
| Bends | 12 |
| Near misses | 28 |
| Decoy ratio | 0.0068 |
| Difficulty score | 56.75 (hard) |

Level JSON:

```json
{
  "width": 10,
  "height": 10,
  "emitter": [
    0,
    8
  ],
  "direction": "E",
  "target": [
    1,
    2
  ],
  "walls": [
    [
      0,
      7
    ],
    [
      0,
      9
    ],
    [
      1,
      0
    ],
    [
      1,
      6
    ],
    [
      4,
      4
    ],
    [
      8,
      0
    ],
    [
      8,
      4
    ],
    [
      9,
      3
    ]
  ],
  "mirrors": [
    [
      2,
      1
    ],
    [
      7,
      0
    ],
    [
      4,
      5
    ],
    [
      4,
      8
    ],
    [
      3,
      0
    ],
    [
      6,
      8
    ],
    [
      7,
      8
    ],
    [
      3,
      2
    ],
    [
      2,
      2
    ],
    [
      0,
      2
    ],
    [
      0,
      1
    ],
    [
      6,
      5
    ]
  ]
}
```

## 8. dense walls 8x8 — 8×8, 8 mirrors

Twelve walls occupy this 8×8 board, including two immediately beside the target on the top row, so the successful beam must approach it from below. The solution first travels toward the right edge before returning to the group of mirrors beneath the target, covering a path of length 20 with eight bends. Seed 60 succeeded on its second attempt, producing 11 near misses and a decoy ratio of 0.0431 across the 255 unsuccessful assignments. At 38.31 (medium), it scores slightly below both rectangular eight-mirror examples despite having seven more walls; wall count does not enter the scoring formula directly.

Reproduce exactly: `generate_level(random.Random(60), width=8, height=8, mirrors=8, walls=12)` (proof: attempts 2, bends 8, states_checked 256). Solution orientations in mirror order: `/ / \ / / / \ /`.

Unsolved (`?` = mirror to orient):

```text
. # T # . . # #
. ? ? . . . # .
. . ? . . . . ?
. ? ? . . . . .
. . . ? . . . ?
. # # . . . . .
. . # . . # # .
. . . ^ # # . .
```

Solved (mirror orientations shown, `*` = beam path):

```text
. # T # . . # #
. / / . . . # .
. * / * * * * \
. \ / . . . . *
. . . / * * * /
. # # * . . . .
. . # * . # # .
. . . ^ # # . .
```

| Metric | Value |
|---|---|
| Solution count | 1 (unique) |
| States checked | 256 |
| Solution path length | 20 |
| Bends | 8 |
| Near misses | 11 |
| Decoy ratio | 0.0431 |
| Difficulty score | 38.31 (medium) |

Level JSON:

```json
{
  "width": 8,
  "height": 8,
  "emitter": [
    3,
    7
  ],
  "direction": "N",
  "target": [
    2,
    0
  ],
  "walls": [
    [
      1,
      0
    ],
    [
      1,
      5
    ],
    [
      2,
      5
    ],
    [
      2,
      6
    ],
    [
      3,
      0
    ],
    [
      4,
      7
    ],
    [
      5,
      6
    ],
    [
      5,
      7
    ],
    [
      6,
      0
    ],
    [
      6,
      1
    ],
    [
      6,
      6
    ],
    [
      7,
      0
    ]
  ],
  "mirrors": [
    [
      2,
      1
    ],
    [
      1,
      1
    ],
    [
      7,
      2
    ],
    [
      3,
      4
    ],
    [
      2,
      3
    ],
    [
      7,
      4
    ],
    [
      1,
      3
    ],
    [
      2,
      2
    ]
  ]
}
```

## What to try next

Pick a configuration from the gallery, keep its dimensions and mirror count fixed, and change only the seed. Compare the resulting solution path lengths and near-miss counts with the selected example. This is a useful way to see what the gallery's selection method favors.

To build your own collection, generate several levels and filter them with `analyze_level(level)["near_miss_count"]`. Try ranking the same candidates by `decoy_ratio` instead, especially when comparing configurations with different mirror counts. See the [Python API](../docs/api.md) for generation and analysis functions.

For a complete collection rather than individual boards, follow the [guide](../docs/guide.md) to generate a pack. You can also verify the included sample from the repository root:

```bash
python3 -m puzzle_verifier verify-pack --full examples/sample-pack.jsonl
```

The [pack format specification](../docs/pack-format.md) describes the stored records, and the [verification reference](../docs/verification.md) explains which claims the verifier independently recomputes.
