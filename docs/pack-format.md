# Level pack format specification

**Format version:** `1`  
**Reference implementation:** `puzzle-verifier` v0.3.0  
**Encoding:** UTF-8 JSON  
**Storage forms:** JSON Lines (`.jsonl`) and directory packs

This document specifies the level pack format used by `puzzle-verifier`, a seeded generator and exhaustive uniqueness solver for laser-mirror puzzles. It is intended for implementers of compatible readers, writers, and verifiers, and for auditors who want to check a pack without trusting its generator.

For library signatures, see the [API reference](api.md). For command-line workflows, see the [guide](guide.md). The [algorithms](algorithms.md) and [verification](verification.md) documents describe the underlying computations and their guarantees.

## 1. Overview

A level pack bundles an ordered collection of puzzle layouts with:

- A manifest describing the format version, generation seed, level count, effective generator parameters, and creator.
- A generation proof for each level, reporting the exhaustive solution count and related statistics.
- A difficulty analysis for each level, including the solution path length, near misses, and structural difficulty rating.

The same logical pack can be stored in either of two forms:

| Storage form | Representation |
|---|---|
| JSONL | One file containing the manifest followed by one level record per line. |
| Directory | One `manifest.json` file and one numbered JSON file per level record. |

Neither form stores the solution assignment itself. A verifier reconstructs each puzzle from its layout and enumerates the possible mirror orientations.

### 1.1 Validation versus verification

The reference implementation distinguishes three operations:

| Operation | Structural validation | Exhaustive verification |
|---|---|---|
| `read_pack()` | Yes | No |
| `write_pack()` | Yes | No |
| `verify_pack()` | Yes | Yes |

**Structural validation** checks the representation, required fields, types, numeric ranges, record count, and validity of each layout.

**Exhaustive verification** additionally recomputes the solution and difficulty metrics, checks uniqueness, and compares the results with the stored claims and applicable manifest constraints.

A structurally valid pack can contain false claims. Successfully reading or writing a pack does not establish that its levels are uniquely solvable.

Throughout this specification, **must** identifies requirements for producers of conforming packs. Descriptions of what the reference implementation accepts or rejects document v0.3.0 behavior, including cases where the reader accepts a representation different from the writer's canonical output.

### 1.2 Logical pack object

The in-memory representation returned by `generate_pack()` and `read_pack()` is an object with exactly two fields:

| Field | Type | Meaning |
|---|---|---|
| `manifest` | Object | The pack manifest defined in Section 3. |
| `levels` | Array of objects | Ordered level records defined in Section 4. |

The length of `levels` must equal `manifest.count`.

This outer object is a library representation, not an additional wrapper in either storage form. In particular, a JSONL pack is **not** a single serialized object containing `manifest` and `levels`.

## 2. JSON encoding and common validation rules

### 2.1 Canonical writer encoding

The reference writer encodes each manifest or record with the equivalent of:

```python
json.dumps(
    value,
    sort_keys=True,
    separators=(",", ":"),
    ensure_ascii=True,
    allow_nan=False,
)
```

It then appends one LF character and writes UTF-8 text.

| Property | Canonical representation |
|---|---|
| Character encoding | UTF-8 |
| Object key order | Sorted recursively by key |
| Item separator | `,` |
| Key/value separator | `:` |
| Insignificant whitespace | None within the encoded object |
| Non-ASCII characters | JSON escape sequences |
| Non-finite numbers | Not permitted |
| Line endings | LF (`0x0A`) |
| Final newline | Present after every object, including the last |

Each directory file contains one such newline-terminated object. A JSONL file concatenates these objects in pack order.

Producers seeking byte-for-byte compatibility must also reproduce Python's JSON number formatting. For example, the reference writer emits a floating-point zero as `0.0`.

Sorting object keys does not sort array elements. Record order, mirror order, and any other array ordering are preserved during JSON encoding.

### 2.2 Reader acceptance

The reader does not require canonical formatting. It accepts JSON objects with different key ordering, ordinary JSON whitespace, and equivalent string escapes, subject to the storage-specific framing and all validation rules below.

Directory files may contain pretty-printed, multiline JSON. JSONL objects must each occupy one physical line.

The reader does not require a final newline or enforce canonical LF-only input. The writer nevertheless always supplies LF termination.

Every decoded manifest and record must be a JSON object. An array, string, number, boolean, or `null` in place of the complete object is rejected.

Input must be UTF-8. Invalid UTF-8 produces a diagnostic of the form:

```text
<path>: expected UTF-8 text
```

### 2.3 Duplicate keys and numeric constants

Duplicate object keys are rejected at every nesting level, including inside layouts, generator parameters, proofs, and difficulty objects.

For example, an object containing two `count` keys is invalid even if both values are identical.

The decoder reports duplicate keys using:

```text
Duplicate JSON key: 'count'
```

The nonstandard JSON constants `NaN`, `Infinity`, and `-Infinity` are explicitly rejected. The decoder reports:

```text
Invalid JSON numeric constant: NaN
```

JSON decoding diagnostics include the source filename and, for JSONL object decoding, the line number.

Implementations using a JSON library that silently keeps the last occurrence of a duplicate key must detect duplicates during parsing, before converting objects into ordinary maps.

### 2.4 Types and field sets

The following conventions apply throughout format version 1:

| Type | Validation rule |
|---|---|
| Integer | An integer value, not a floating-point value or boolean. |
| Number | An integer or floating-point value within the specified finite range, excluding booleans. |
| Boolean | Exactly JSON `true` or `false`. |
| String | A JSON string, subject to any stated content restrictions. |
| Array | A JSON array with the specified element constraints. |
| Object | A JSON object containing exactly the specified fields. |
| Nullable | JSON `null` is permitted in addition to the stated type. |

The reference implementation uses exact integer-type checks. For example, `1`, `1.0`, and `true` are not interchangeable in integer fields. A JSON number written as `1.0` or `1e0` decodes as a floating-point value and is rejected where an integer is required.

All specified fields are required, including nullable fields. A nullable field may contain `null`; it may not be omitted.

Unknown fields are rejected rather than ignored. Missing fields are diagnosed before unexpected fields when both occur in the same object.

## 3. Manifest

The manifest describes the entire pack. It contains exactly five fields.

| Field | Type | Constraints |
|---|---|---|
| `format_version` | Integer | Must equal `1`. |
| `seed` | Integer | Any sign; no format-defined minimum or maximum. |
| `count` | Integer | At least `0`. |
| `generator_params` | Object | Exactly the six effective parameters in Section 3.1. |
| `created_by` | String | Must contain at least one non-whitespace character. |

The seed initializes the pseudorandom stream used during generation. Negative seeds and zero are structurally valid.

`count` is the number of level records, excluding the manifest.

The default creator string is:

```text
puzzle-verifier/0.3.0
```

Other nonblank creator strings are accepted. The reader checks that stripping leading and trailing whitespace leaves a nonempty string; it does not require a particular software name or version.

`created_by` is descriptive metadata, not an authenticated identity.

### 3.1 Effective generator parameters

`generator_params` contains exactly the following six fields. Every value must be an integer.

| Field | Minimum | Maximum | v0.3.0 default | Meaning |
|---|---:|---:|---:|---|
| `width` | 1 | — | 7 | Board width in cells. |
| `height` | 1 | — | 7 | Board height in cells. |
| `mirrors` | 0 | 18 | 6 | Required number of mirrors per level. |
| `walls` | 0 | — | 4 | Required number of walls per level. |
| `min_bends` | 0 | — | 2 | Minimum accepted solution bend count. |
| `max_attempts` | 1 | — | 2000 | Maximum generation attempts per requested level. |

A dash means there is no separate format-defined upper bound. The following additional occupancy constraint applies:

```text
mirrors + walls + 2 <= width * height
```

The two additional cells are the emitter and target.

A mirror count above 18 is rejected with:

```text
At most 18 mirrors are allowed
```

An impossible occupancy total is rejected with:

```text
Not enough cells for the requested layout
```

The occupancy check is necessary but does not guarantee that the generator can construct an acceptable level. In particular, the manifest validator does not require `min_bends <= mirrors`.

The manifest contains **effective parameters**, not merely arguments explicitly supplied by the caller. A producer must include all six fields, including values obtained from defaults.

Readers must not fill in missing parameters using local defaults. A future implementation might have different defaults.

These parameters also establish the conformance requirements checked by `verify_pack()`. They are not just a description of suggested settings.

### 3.2 Empty packs

A pack with `count: 0` is valid. Its manifest must still satisfy every field, type, range, and occupancy constraint.

For example, the logical representation of an empty pack generated with seed `1` and the default parameters is:

```json
{
  "manifest": {
    "format_version": 1,
    "seed": 1,
    "count": 0,
    "generator_params": {
      "width": 7,
      "height": 7,
      "mirrors": 6,
      "walls": 4,
      "min_bends": 2,
      "max_attempts": 2000
    },
    "created_by": "puzzle-verifier/0.3.0"
  },
  "levels": []
}
```

The JSONL representation contains only the manifest line. The directory representation requires only `manifest.json`.

## 4. Level records

Each record contains exactly three fields:

| Field | Type | Contents |
|---|---|---|
| `level` | Object | Validated puzzle layout. |
| `proof` | Object | Generation proof claims. |
| `difficulty` | Object | Exhaustive analysis claims. |

A standalone layout or a generation result containing only `level` and `proof` is not a complete pack record.

### 4.1 Level object

The `level` object contains exactly seven fields.

| Field | Type | Constraints |
|---|---|---|
| `width` | Integer | Greater than zero. |
| `height` | Integer | Greater than zero. |
| `emitter` | Cell | Beam starting position. |
| `direction` | String | Exactly `"N"`, `"E"`, `"S"`, or `"W"`. |
| `target` | Cell | Successful beam destination. |
| `walls` | Array of cells | Distinct blocking cells. |
| `mirrors` | Array of cells | Ordered, distinct mirror positions; at most 18. |

A cell is a two-element JSON array:

```json
[x, y]
```

Both coordinates must be integers satisfying:

```text
0 <= x < width
0 <= y < height
```

Coordinates are zero-based, with the origin at the top-left corner. Increasing `x` moves rightward; increasing `y` moves downward.

The emitter, target, walls, and mirrors must occupy pairwise distinct cells. Duplicate walls are explicitly rejected before conversion to an immutable wall set. Duplicate mirrors and overlaps between different kinds of occupants are rejected during `Level` construction.

An emitter need not lie on a board edge for the layout to be structurally valid.

Representative layout validation errors include:

```text
Direction must be N, E, S, or W
Coordinates must be integers
Duplicate wall cells
Overlapping cells: (0, 0)
Cell out of bounds: (3, 0)
At most 18 mirrors are allowed
```

**Mirror order is significant.** The orientation at assignment index `i` belongs to `mirrors[i]`. This order need not correspond to the order in which the solution beam visits the mirrors.

Wall order has no effect on traversal. `Level.to_dict()` serializes walls in ascending coordinate order, first by `x`, then by `y`. Consequently, generated packs have sorted walls. The reader accepts other wall orderings, and `write_pack()` preserves the arrays supplied in an already constructed pack rather than reserializing its reconstructed layouts.

#### Python container restrictions

Pack validation is stricter than standalone `Level.from_dict()`.

The pack validator requires `emitter`, `target`, `walls`, and `mirrors` to be Python lists when supplied through the in-memory API. Each wall and mirror coordinate must also be a list.

Although `Level.from_dict()` accepts certain tuples and wall sets in Python, these containers are not accepted as substitutes for JSON arrays in a pack dictionary.

The pack validator also rejects unexpected layout fields that standalone `Level.from_dict()` would otherwise ignore.

### 4.2 Proof object

The `proof` object contains exactly four fields.

| Field | Type | Structural constraint | Meaning |
|---|---|---|---|
| `solution_count` | Integer | ≥ 0 | Total successful assignments. |
| `bends` | Integer or `null` | ≥ 0 when present | Reflections in the first solution. |
| `attempts` | Integer | ≥ 1 | One-based accepted generation attempt. |
| `states_checked` | Integer | ≥ 0 | Complete assignments examined for this layout. |

The generator counts construction failures, rejected candidates, and the successful attempt itself in `attempts`.

`states_checked` describes the exhaustive check of the accepted layout. It does not include searches performed on rejected candidates.

For a correctly analyzed layout with `n` mirrors:

```text
states_checked = 2^n
```

An unsolvable layout has no first solution, so its recomputed `bends` is `null`.

The structural validator does not enforce these relationships. For example, `solution_count: 0` and `states_checked: 0` are individually valid stored integers, even though the latter cannot match a completed exhaustive analysis.

The upper bound on `attempts` is checked during verification, not structural validation.

### 4.3 Difficulty object

The `difficulty` object contains exactly ten fields.

| Field | Type | Structural constraint |
|---|---|---|
| `solution_count` | Integer | ≥ 0 |
| `unique` | Boolean | Exactly `true` or `false` |
| `mirrors` | Integer | ≥ 0 |
| `states_checked` | Integer | ≥ 0 |
| `solution_path_length` | Integer or `null` | ≥ 0 when present |
| `bends` | Integer or `null` | ≥ 0 when present |
| `near_miss_count` | Integer | ≥ 0 |
| `decoy_ratio` | Number | Finite, within `[0, 1]` |
| `difficulty_score` | Number or `null` | Finite, within `[0, 100]` when present |
| `difficulty_band` | String or `null` | `"easy"`, `"medium"`, `"hard"`, `"expert"`, or `null` |

The `mirrors` claim is structurally checked as a nonnegative integer. Unlike the layout and manifest mirror counts, it has no separate structural upper bound of 18. Verification compares it with the actual layout.

The following relationships describe correct recomputed values:

- `unique` is true exactly when `solution_count` equals one.
- `mirrors` is the number of stored mirror positions.
- `solution_path_length` and `bends` refer to the first successful assignment, or are `null` when no solution exists.
- `near_miss_count` counts unsuccessful assignments whose recorded paths are at least as long as the reference solution path.
- `difficulty_score` and `difficulty_band` are defined only for uniquely solvable layouts.

The structural validator does not enforce these relationships or cross-check the difficulty and proof objects against each other. It checks their shapes, types, and ranges independently.

A producer must supply truthful claims. A consumer requiring trustworthy results must recompute them.

## 5. JSONL storage form

A JSONL pack is a UTF-8 file with the following structure:

| Physical line | Contents |
|---:|---|
| 1 | Bare manifest object |
| 2 | Level record at index `0` |
| 3 | Level record at index `1` |
| … | Remaining records in order |
| `count + 1` | Final level record, when `count > 0` |

There is no header string, enclosing array, object wrapper, comma between lines, or separate footer.

### 5.1 Filename and framing

The file reader requires a `.jsonl` suffix, compared case-insensitively. For example, both `pack.jsonl` and `pack.JSONL` are recognized.

The writer selects JSONL storage when the destination's filename suffix, converted to lowercase, equals `.jsonl`. Other destinations select directory storage.

The reader checks for a directory before applying file-suffix rules. An existing directory can therefore be read as a directory pack even if its name ends in `.jsonl`. Such a directory is not a valid JSONL write destination.

Each line must contain exactly one complete JSON object. Blank and whitespace-only lines are invalid, including blank lines following the last record.

A single terminating newline is not an additional blank record.

### 5.2 Record counts and diagnostics

The manifest is decoded and structurally validated before reading the record lines.

The reader rejects:

- An empty file or blank first line.
- A blank record line.
- Any additional record line beyond the declared count.
- Fewer records than declared.
- Malformed JSON or a non-object value on any required line.

Representative diagnostics are:

```text
<path>: missing manifest on line 1
<path>:3: blank JSONL record
<path>:5: more records than declared in the manifest
Manifest declares 3 levels, found 2
```

Line numbers are one-based. An extra nonblank line is rejected before its JSON contents are decoded.

Missing records are detected by comparing the collected record count against `manifest.count` during complete pack validation.

JSON decoding and framing errors identify their source line. Subsequent record-schema and layout errors instead use the zero-based logical record index, such as `levels[0]`.

## 6. Directory storage form

A directory pack contains a required manifest and one required file per level. A three-level pack has the following contents:

```text
pack/
├── manifest.json
├── level-001.json
├── level-002.json
└── level-003.json
```

Each file contains one JSON object. The manifest file contains the bare manifest; each numbered file contains one complete record.

### 6.1 Filename construction

Level filenames use one-based numbering with a minimum width of three decimal digits:

```python
f"level-{number:03d}.json"
```

| Logical record index | Filename |
|---:|---|
| 0 | `level-001.json` |
| 8 | `level-009.json` |
| 9 | `level-010.json` |
| 99 | `level-100.json` |
| 998 | `level-999.json` |
| 999 | `level-1000.json` |

Numbers grow naturally beyond three digits. The reader reconstructs filenames in numeric order instead of lexically sorting them.

Names such as `level-1.json`, `level-000.json`, and `level-0001.json` do not substitute for `level-001.json`.

### 6.2 Directory reader checks

The reader performs the following operations:

1. Read and validate `manifest.json`.
2. Collect immediate directory entry names beginning with `level-` and ending with `.json`.
3. Compare the number of matching names with `manifest.count`.
4. Construct every expected filename in numeric order.
5. Require each expected name to be present and read its JSON object.
6. Validate the complete logical pack.

The name filter is case-sensitive and does not initially require the middle portion to be numeric. A name such as `level-old.json` participates in the count.

The initial count also concerns matching directory entries, not necessarily valid regular files. A required entry must subsequently pass the file checks.

A count mismatch produces:

```text
<directory>: manifest declares 3 levels, found 4 level files
```

If the count matches but an expected filename is absent, the reader reports:

```text
<directory>: missing level-002.json
```

This catches, for example, an incorrectly numbered file replacing a required name.

Files whose names do not match the level filename filter, other than the required manifest, are ignored on read. A `README.md` or unrelated JSON file does not invalidate an otherwise valid directory pack.

This reader behavior differs from the writer's requirement that an existing destination directory be empty.

### 6.3 Regular files and symbolic links

Required directory pack files must be regular files and must not be symbolic links. A missing, symlinked, or otherwise invalid required file produces:

```text
Missing or invalid pack file: <path>
```

A JSONL source that is a symbolic link is also rejected.

The reader does not reject a symbolic link to the pack directory itself before entering the directory-reading branch. The individual required files remain subject to the non-symlink checks. Consumers requiring stricter filesystem isolation must enforce that policy separately.

## 7. Exhaustive verification

`verify_pack()` accepts a logical pack dictionary, a JSONL filename, or a directory path.

It structurally validates the entire pack before beginning exhaustive analysis. Invalid structure raises `ValueError`; a verification report is not returned for a malformed pack. Filesystem errors can also propagate.

For structurally valid packs, verification processes every level, accumulating errors rather than stopping at the first incorrect claim.

### 7.1 Recomputing the analysis

A compatible verifier must derive its results from the stored layout, not from the proof or difficulty claims.

For `n` mirrors, enumerate every one of the `2^n` complete orientation assignments. The reference enumeration is equivalent to:

```python
product(("/", "\\"), repeat=n)
```

The slash orientation comes first, and the rightmost orientation varies fastest. With zero mirrors, there is one empty assignment.

For each assignment, trace the beam from the emitter along its initial direction. Mirrors reflect the beam through 90 degrees. The reflection table is:

| Incoming direction | `/` | `\` |
|---|---|---|
| `N` | `E` | `W` |
| `E` | `N` | `S` |
| `S` | `W` | `E` |
| `W` | `S` | `N` |

A trace succeeds only when it reaches the target. Leaving the board, encountering a wall, or repeating a traversal state terminates the trace unsuccessfully.

A traversal state is a cell and incoming direction, measured before reflection. The initial emitter-and-direction state is already considered visited.

Path length counts recorded cell visits, including the target, mirror cells, and repeated visits with different traversal states. It excludes the initial emitter position, an encountered wall, an out-of-bounds step, and the repeated state that terminates a loop.

Count solutions by complete assignment, not by distinct geometric path. An unvisited mirror can produce multiple successful assignments with the same beam path.

The first successful assignment in enumeration order supplies the reference path length and bend count. It is not necessarily the shortest solution.

See [Algorithms](algorithms.md) for the complete traversal and enumeration rules.

### 7.2 Difficulty calculations

Let:

- `n` be the actual mirror count.
- `S` be the total number of successful assignments.
- `F = 2^n - S` be the number of unsuccessful assignments.
- `M` be the number of near misses.

When there is a reference solution, a near miss is any unsuccessful assignment with a recorded path length greater than or equal to the reference solution's path length. Looping assignments are eligible.

When there is no solution, `M` is zero, and solution path length and bends are `null`.

Calculate:

```text
decoy_ratio = M / F    if F > 0
decoy_ratio = 0.0      otherwise
```

Do not round the ratio before storing or comparing it.

Only uniquely solvable levels receive a difficulty score:

```text
difficulty_score =
    round(100.0 * (0.75 * n + 0.25 * log2(1 + M)) / 18, 2)
```

The reference uses Python floating-point arithmetic, `math.log2()`, and `round(..., 2)`. Implementations targeting exact interoperability should reproduce those numerical semantics.

Assign the difficulty band using the rounded score:

| `difficulty_band` | Score interval |
|---|---|
| `"easy"` | `[0, 25)` |
| `"medium"` | `[25, 50)` |
| `"hard"` | `[50, 75)` |
| `"expert"` | `[75, 100]` |

When `S` is not one, the score and band are both `null`. A level with multiple solutions still has first-solution path and bend metrics.

The difficulty score is a structural heuristic, not a measurement of human solving time.

### 7.3 Required comparisons

After recomputing the complete analysis, the reference verifier performs these checks for each record:

| Check | Required result |
|---|---|
| Uniqueness | Recomputed `solution_count == 1`. |
| Board width | `level.width == generator_params.width`. |
| Board height | `level.height == generator_params.height`. |
| Mirror count | Actual mirror count equals `generator_params.mirrors`. |
| Wall count | Actual wall count equals `generator_params.walls`. |
| Minimum bends | Recomputed bends are at least `min_bends` whenever bends are not `null`. |
| Attempt budget | `proof.attempts <= generator_params.max_attempts`. |
| Proof solution count | Stored and recomputed `solution_count` agree. |
| Proof bends | Stored and recomputed `bends` agree. |
| Proof search size | Stored and recomputed `states_checked` agree. |
| Difficulty | All ten stored difficulty fields agree with the recomputed analysis. |

The comparisons use direct equality, including for floating-point values. There is no epsilon or approximate matching.

This is numeric equality, not textual equality of JSON encodings. For example, `0` and `0.0` compare equal in a field that permits either numeric type.

The verifier compares the proof and difficulty claims separately against the recomputed results. Matching false values in both objects do not establish correctness.

### 7.4 Verification results

The returned report contains exactly these summary fields and the per-level results:

| Field | Type | Meaning |
|---|---|---|
| `count` | Integer | Number of levels analyzed. |
| `states_checked` | Integer | Sum of actual assignments examined across all levels. |
| `all_unique` | Boolean | Every layout has exactly one solution. |
| `ok` | Boolean | Every layout is unique and all checked claims and constraints agree. |
| `failures` | Array of integers | Zero-based indices of records with errors. |
| `results` | Array of objects | Per-level reports in record order. |

Each per-level report contains `index`, all ten **recomputed** difficulty fields, an `ok` boolean, and an `errors` array of strings.

A reported failure does not prevent later levels from being analyzed. Multiple discrepancies in the same record can produce multiple error strings, but its index appears only once in `failures`.

`all_unique` and `ok` are independent indicators. A pack containing exclusively unique puzzles can fail verification because its claims are incorrect.

An empty pack verifies successfully. The reference library returns:

```python
{'count': 0, 'states_checked': 0, 'all_unique': True, 'ok': True, 'failures': [], 'results': []}
```

Applications requiring a nonempty delivery must impose an additional `count > 0` policy.

### 7.5 Verification boundaries

Verification does **not** certify:

- That the seed actually generated the stored layouts.
- That the exact stored attempt count is historically correct.
- That `created_by` identifies the actual producer.
- That the records were generated rather than hand-authored.

Attempt counts are constrained by their structural minimum and the manifest attempt budget, but the verifier does not replay generation.

Verification also does not require different records to contain distinct layouts.

For a detailed discussion of these guarantees, see [Verification](verification.md).

## 8. Worked examples

### 8.1 Generate a seed-42 pack

The following command generates three 6×6 levels, each with four mirrors and three walls:

```console
$ python3 -m puzzle_verifier pack --out /tmp/docs-cli-pack.jsonl --seed 42 --count 3 --width 6 --height 6 --mirrors 4 --walls 3
{"out": "/tmp/docs-cli-pack.jsonl", "count": 3, "seed": 42, "difficulty_bands": {"easy": 3}}
```

The command's standard output is a generation summary, not the pack contents.

The manifest, pretty-printed for readability, is:

```json
{
  "count": 3,
  "created_by": "puzzle-verifier/0.3.0",
  "format_version": 1,
  "generator_params": {
    "height": 6,
    "max_attempts": 2000,
    "min_bends": 2,
    "mirrors": 4,
    "walls": 3,
    "width": 6
  },
  "seed": 42
}
```

The first level record is:

```json
{
  "difficulty": {
    "bends": 4,
    "decoy_ratio": 0.0,
    "difficulty_band": "easy",
    "difficulty_score": 16.67,
    "mirrors": 4,
    "near_miss_count": 0,
    "solution_count": 1,
    "solution_path_length": 10,
    "states_checked": 16,
    "unique": true
  },
  "level": {
    "direction": "N",
    "emitter": [0, 5],
    "height": 6,
    "mirrors": [
      [0, 0],
      [2, 2],
      [2, 0],
      [0, 2]
    ],
    "target": [0, 1],
    "walls": [
      [3, 0],
      [4, 0],
      [5, 0]
    ],
    "width": 6
  },
  "proof": {
    "attempts": 1,
    "bends": 4,
    "solution_count": 1,
    "states_checked": 16
  }
}
```

Four mirrors produce 16 assignments. Exactly one reaches the target, with four reflections and ten recorded cell visits.

None of the 15 unsuccessful assignments qualifies as a near miss. The score is therefore `16.67`, placing the level in the `"easy"` band.

### 8.2 Complete canonical JSONL file

The complete seed-42 pack contains exactly these four lines:

```jsonl
{"count":3,"created_by":"puzzle-verifier/0.3.0","format_version":1,"generator_params":{"height":6,"max_attempts":2000,"min_bends":2,"mirrors":4,"walls":3,"width":6},"seed":42}
{"difficulty":{"bends":4,"decoy_ratio":0.0,"difficulty_band":"easy","difficulty_score":16.67,"mirrors":4,"near_miss_count":0,"solution_count":1,"solution_path_length":10,"states_checked":16,"unique":true},"level":{"direction":"N","emitter":[0,5],"height":6,"mirrors":[[0,0],[2,2],[2,0],[0,2]],"target":[0,1],"walls":[[3,0],[4,0],[5,0]],"width":6},"proof":{"attempts":1,"bends":4,"solution_count":1,"states_checked":16}}
{"difficulty":{"bends":4,"decoy_ratio":0.0,"difficulty_band":"easy","difficulty_score":16.67,"mirrors":4,"near_miss_count":0,"solution_count":1,"solution_path_length":14,"states_checked":16,"unique":true},"level":{"direction":"E","emitter":[0,1],"height":6,"mirrors":[[4,0],[5,0],[5,1],[4,3]],"target":[0,3],"walls":[[0,0],[2,5],[5,2]],"width":6},"proof":{"attempts":1,"bends":4,"solution_count":1,"states_checked":16}}
{"difficulty":{"bends":4,"decoy_ratio":0.0,"difficulty_band":"easy","difficulty_score":16.67,"mirrors":4,"near_miss_count":0,"solution_count":1,"solution_path_length":14,"states_checked":16,"unique":true},"level":{"direction":"E","emitter":[0,5],"height":6,"mirrors":[[4,2],[2,4],[4,5],[2,2]],"target":[5,4],"walls":[[0,2],[3,0],[5,1]],"width":6},"proof":{"attempts":1,"bends":4,"solution_count":1,"states_checked":16}}
```

Each displayed line is one physical line in the file, regardless of visual wrapping by a text viewer.

Both JSONL and directory round trips reproduce the original logical pack. The seed-42 library verification summary, excluding `results`, is:

```python
{'count': 3, 'states_checked': 48, 'all_unique': True, 'ok': True, 'failures': []}
```

The total is three levels multiplied by 16 assignments per level.

The first entry in `results` is:

```python
{'index': 0, 'solution_count': 1, 'unique': True, 'mirrors': 4, 'states_checked': 16, 'solution_path_length': 10, 'bends': 4, 'near_miss_count': 0, 'decoy_ratio': 0.0, 'difficulty_score': 16.67, 'difficulty_band': 'easy', 'ok': True, 'errors': []}
```

### 8.3 Tampered proof claim

Change only the first record's `proof.bends` from `4` to `5`.

The modified value remains structurally valid because it is a nonnegative integer. The layout and its actual solution remain unchanged.

Verification instead returns the following summary:

```python
{'count': 3, 'states_checked': 48, 'all_unique': True, 'ok': False, 'failures': [0]}
```

The first record's `errors` array contains:

```text
proof.bends: stored 5, recomputed 4
```

All three layouts were exhaustively checked. All remain unique, but the pack fails because a stored claim disagrees with the recomputation.

### 8.4 Bundled sample pack

The repository's [sample pack](../examples/sample-pack.jsonl) uses seed `20261224` and contains five levels.

Its manifest is:

```json
{
  "count": 5,
  "created_by": "puzzle-verifier/0.3.0",
  "format_version": 1,
  "generator_params": {
    "height": 7,
    "max_attempts": 2000,
    "min_bends": 2,
    "mirrors": 6,
    "walls": 4,
    "width": 7
  },
  "seed": 20261224
}
```

The generation command is:

```console
$ python3 -m puzzle_verifier pack --out examples/sample-pack.jsonl --seed 20261224 --count 5 --width 7 --height 7 --mirrors 6 --walls 4
{"out": "examples/sample-pack.jsonl", "count": 5, "seed": 20261224, "difficulty_bands": {"medium": 5}}
```

Verify the stored pack without regenerating it:

```console
$ python3 -m puzzle_verifier verify-pack examples/sample-pack.jsonl
{"count": 5, "states_checked": 320, "all_unique": true, "ok": true, "failures": []}
```

Each six-mirror layout requires 64 assignments, giving 320 across the five records.

The `--full` option includes the per-level `results` array. It does not change the verification procedure.

| CLI exit status | Meaning |
|---:|---|
| `0` | Verification passed. |
| `1` | Verification completed but one or more records failed. |
| `2` | An error occurred, including malformed input or an invalid invocation. |

## 9. Determinism and reproducibility

`generate_pack()` uses one `random.Random(seed)` instance for the entire pack. The random stream advances across successive levels, including failed generation attempts.

The generator does not restart the stream for each record. Generating later records independently with the original seed is therefore not equivalent to generating the complete pack.

Each accepted candidate undergoes exhaustive solution checking and a separate exhaustive difficulty analysis. The generator checks that the proof and analysis agree on `solution_count`, `bends`, and `states_checked` before adding the record.

A generation failure propagates to the caller. `generate_pack()` does not return a partial pack.

The manifest contains no:

- Generation timestamp.
- Elapsed time or throughput measurement.
- Output pathname.
- Host-specific environment description.

With the same seed, count, effective parameters, creator string, implementation version, compatible random-number behavior, and canonical encoding, repeated generation produces identical pack content and serialized bytes for the same storage form.

For reproducible builds, retain the package version and Python implementation and version alongside the generation settings.

Byte identity is not guaranteed across changes to:

- Generator algorithms or random sampling behavior.
- Difficulty calculations or floating-point formatting.
- Effective parameter values.
- The creator string, including a changed default package version.
- JSON formatting or newline conventions.

A different implementation can verify a pack without reproducing its pseudorandom generation stream. Conversely, reproducing the correct seed metadata alone does not establish that a pack was generated from that seed.

## 10. Writer publication and path handling

`write_pack()` structurally validates the complete logical pack before checking or modifying the destination.

The reference writer applies different destination policies depending on the selected storage form.

| Destination | Behavior |
|---|---|
| New `.jsonl` file | Allowed. |
| Existing regular `.jsonl` file | Replacement allowed. |
| Directory at a JSONL destination | Rejected with `IsADirectoryError`. |
| Symlink or other invalid JSONL destination | Rejected. |
| New directory destination | Allowed. |
| Existing empty directory | Allowed. |
| Existing nonempty directory | Rejected with `FileExistsError`. |
| Existing directory destination that is a symlink | Rejected with `FileExistsError`. |
| Existing non-directory at a directory destination | Rejected with `FileExistsError`. |

For example, attempting to publish into an existing nonempty directory produces:

```text
FileExistsError: Pack directory must be new or empty: /tmp/docs-demo-packdir
```

This policy prevents the writer from silently mixing old and new directory records or deleting unrelated files.

### 10.1 Staging

The writer creates missing parent directories as necessary and stages the complete output in a temporary directory beneath the destination's parent.

Publication depends on the destination:

- **JSONL:** Replace the destination with the staged file. When replacing an existing file, preserve its permission bits masked with `0o777`.
- **New directory:** Replace the destination path with the staged directory.
- **Existing empty directory:** Move staged children into the existing directory individually, preserving the directory itself.

Staging reduces the risk of exposing incomplete output during encoding. It does not provide a universal transactional guarantee. In particular, publication into an existing empty directory requires multiple filesystem operations and is not a single atomic replacement.

## 11. Security and robustness

### 11.1 Treat stored claims as untrusted

The format consists of JSON data. The reference implementation does not execute pack contents, evaluate expressions, import code named by the manifest, or deserialize executable Python objects.

Nevertheless, neither the manifest nor the records include authentication or integrity signatures. Canonical formatting is not evidence of origin.

A consumer should distinguish:

1. Successful JSON decoding.
2. Successful structural validation.
3. Successful exhaustive verification.
4. Any separate authenticity or distribution checks required by the application.

Only the first three are provided by the pack implementation.

Strict duplicate-key rejection, numeric range checks, and boolean-versus-integer checks prevent several ambiguous interpretations between JSON implementations.

### 11.2 Count handling

The reference reader avoids blindly iterating over an arbitrary manifest-supplied count when the corresponding data is absent.

For directory packs, it counts matching directory entries and compares the result with the manifest before constructing the numbered-file iteration.

For JSONL packs, it reads actual input lines and rejects excess records as they arrive. It does not preallocate an array of `manifest.count` entries or execute a count-controlled read loop. Missing records are detected after reading.

For in-memory packs, the actual `levels` array length is checked before individual record validation.

These checks limit unnecessary work caused solely by an exaggerated count. They are not general resource-exhaustion protection.

### 11.3 Computational and input limits

The 18-mirror cap bounds the number of assignments examined for one layout to:

```text
2^18 = 262144
```

Verification cost still depends on the number of records and the length of individual beam traces.

Format version 1 does not define explicit maximums for pack byte size, level count, board dimensions, or individual JSON object size. The reference reader collects records in memory before exhaustive verification.

Applications processing untrusted packs should consider separate limits on input size, dimensions, record count, memory consumption, and verification time. Such operational limits are additional application policies, not v0.3.0 format rules.

## 12. Compatibility and versioning

`format_version` identifies the pack schema. It is independent of the software version recorded in `created_by`.

The v0.3.0 reader accepts only integer format version `1`. For example, an otherwise valid manifest declaring version `2` produces:

```text
ValueError: Unsupported pack format version 2; expected 1
```

The manifest's exact field set is checked before the version comparison. A future manifest containing additional fields may consequently fail the field-set check before reaching the unsupported-version diagnostic.

There is no automatic migration or best-effort interpretation of unknown fields.

Adding an extra field to an existing record produces an error such as:

```text
ValueError: levels[0]: record has unexpected field(s): 'extra'
```

This strictness applies to every defined object, including the logical pack, manifest, generator parameters, record, layout, proof, and difficulty objects.

### 12.1 Producer recommendations

A compatible producer should:

- Emit exactly the version-1 field sets and preserve all required nullable fields.
- Record all effective generation parameters explicitly.
- Preserve record order and mirror order.
- Use canonical encoding when byte-level reproducibility matters.
- Recompute claims before publication rather than relying on structural validation alone.
- Introduce a new format version for schema extensions instead of adding unrecognized version-1 fields.

### 12.2 Consumer recommendations

A compatible consumer should:

- Reject unsupported versions rather than silently assuming version-1 semantics.
- Preserve integer, floating-point, and boolean distinctions during parsing.
- Reject duplicate keys before constructing ordinary maps.
- Validate the complete structure before accepting verification results.
- Recompute every reproducible claim using the stored layout.
- Avoid treating the creator, seed, or attempt history as authenticated provenance.

A consumer that needs private metadata should store it outside the version-1 objects. Extra fields inserted into the pack itself are incompatible with the reference reader.

---

## Related documentation

- [Guide](guide.md) — generating, storing, and verifying packs.
- [API reference](api.md) — library signatures, return values, and exceptions.
- [Algorithms](algorithms.md) — beam traversal, exhaustive enumeration, generation, and difficulty analysis.
- [Verification](verification.md) — interpretation of verification results and evidence boundaries.

**Author:** Felix Fortuna, independent developer  
**Website:** [felixjohn.top](https://felixjohn.top)  
**Contact:** [founder@felixjohn.top](mailto:founder@felixjohn.top)

## Resource limits

Structural validation also enforces size caps, so a hostile or accidental pack cannot force unbounded memory or verification time. Violations raise `ValueError` naming the limit:

- At most 1,000 levels per pack (`count` in `0..1000`); record filenames run `level-001.json` to `level-1000.json`.
- Manifest at most 64 KiB serialized; each record at most 1 MiB; whole pack at most 32 MiB. A pack directory may contain at most 1,064 entries.
- `seed` must fit in a signed 64-bit integer; `created_by` at most 200 characters.
- Generator parameters: board at most 128 cells per dimension and 16,384 cells total; `min_bends` at most 72; `max_attempts` in `1..1000000`.
- Stored claims: solution, state, and near-miss counts at most 262,144; `attempts` at most 1,000,000; non-null bends at most 72; difficulty mirror count at most 18; non-null solution path length at most 65,536. Claims beyond these bounds are malformed (`ValueError`), not merely incorrect.
- Verification budget: `verify_pack` rejects, before analyzing any level, a pack requiring more than 2^23 assignments in total or more than 2^33 estimated beam steps (`sum(2**n * (1 + (4*n + 1) * max(width, height)))`).
