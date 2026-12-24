# 648 levels, zero trust: verifying long-horizon agent output

*By Felix Fortuna (Felix John), independent developer · [founder@felixjohn.top](mailto:founder@felixjohn.top)*

One of my verification stages reported success on an artifact that failed to load. The check was counting things. It wasn't checking whether they were in the right positions, whether the syntax was valid, or whether the filenames were correct.

That distinction matters when a model can spend several days generating code and content autonomously. A weak check can give every subsequent change a false premise to build on.

I've been running multi-day engineering loops with frontier models on a suite of eight offline HTML5 games. Each game is a single file, with no network dependency or external assets. Four of the games are puzzles, with 648 levels between them. Every change goes through a verification harness before I ship it.

Games make a useful testbed for long-horizon agent work because many of the questions I care about have objective answers. Does the file load? Can the puzzle be solved? Does it have exactly one solution when the design requires one? I can score those properties independently of how convincing the model's account of its work sounds.

The harder question is whether the harness is measuring the properties I think it is.

## How I designed the harness

I separate the evidence into three categories. Each catches failures the others can miss.

| Layer | What I check | Result |
|---|---|---|
| Static validation | Checks on the generated artifacts | 57/57 passed |
| Puzzle verification | Machine-verified solvability across all four puzzle titles | 648/648 solvable |
| Runtime verification | Zero-error gates at 390 × 844 and 360 × 780 | Passed at both viewports |

I keep those results separate because they support different claims. A solvable puzzle can be packaged in a file that won't load. A game can load without a runtime error and still be unusable on a phone. And proving that every level has a solution says little about how well the difficulty is balanced across the collection.

The scope of a check matters as much as its implementation. After each content batch, I run global invariant checks and re-verify **all levels**, including the ones the batch wasn't supposed to affect. The unit of acceptance is the resulting collection, not the list of changes.

### What an exhaustive check costs

I open-sourced a companion tool, [puzzle-verifier](https://github.com/felixjohn-labs), that illustrates the trade-off between generation speed and the strength of a verification claim.

The tool uses constructive, seeded generation for laser-mirror puzzles. It then runs an exhaustive solver over the \(2^n\) possible configurations of \(n\) mirrors. Finding one working configuration establishes solvability. To establish uniqueness, the solver also has to rule out every alternative.

I benchmarked 800 levels across four configurations. Each configuration produced 200 unique-solution levels out of 200, and I independently re-verified the results.

Generation throughput ranged from **9,706 levels per second at four mirrors to 174 per second at ten mirrors**. Each additional mirror doubles the search space for the uniqueness proof. At four mirrors there are 16 configurations to consider; at ten there are 1,024.

That cost is worth making explicit when planning an autonomous run. The model can keep producing candidates, but the rate at which I can accept them depends on the proof I require.

The uniqueness result belongs to the 800-level companion-tool benchmark. The claim for the 648 levels in the game suite is solvability.

## Four ways the loop failed

### 1. Local checks passed while the collection broke

Generated content passed its per-level checks, yet hundreds of levels into a run I encountered failures in global solvability, balance, and invariants that crossed system boundaries.

The local checks had too narrow a view. They could tell me whether an individual level met its requirements in isolation. They couldn't tell me whether the accumulated changes had preserved the assumptions shared by the rest of the game.

Over a long run, that state drift caused more trouble than individual generation errors. Checking only the newest levels left me with increasingly stale evidence about everything that came before them.

I now check global invariants after each batch and run the solver again across the full collection. If a previously verified level stops being solvable, I want to know in the batch that broke it, even if the level itself didn't change.

### 2. A self-check passed for the wrong reason

The verification stage I mentioned at the start returned a clean result because the counts matched. The artifact failed on load.

The problem was that several kinds of breakage could leave the count unchanged. An item in the wrong position still counts as an item. A reference to the wrong filename can leave the expected number of references intact. Counting either tells me nothing about whether the game can use it.

I now require the check to exercise the property it claims to verify. If the claim is valid syntax, parse the artifact. If the claim is that the game loads, load it. If the claim is solvability, run the solver.

I also use negative tests. For a filename check, for example, the useful test is whether it rejects a wrong filename while the count stays the same. If I can't make a check fail, I delete it.

### 3. The budget ledger fell behind the bill

Some API calls disconnected without returning usage records. My internal estimate ended up far below the actual billed total, and a run overshot its cap before the ledger showed it.

The local accounting could add up every record it had and still be materially wrong. A missing usage record meant I didn't know the cost of the call. For budget enforcement, leaving that call out of the total had the same effect as assigning it a cost of zero.

Parallelism made the gap harder to manage. More work could be in flight before I had a chance to compare my estimate with the balance.

I now run smaller batches with less parallelism, probe the balance between batches, and reserve headroom for calls whose usage hasn't been recorded. **Missing usage is unknown, never zero.** That uncertainty has to affect the decision to start the next batch.

### 4. Headless-clean didn't mean playable on a phone

The games cleared the headless runtime gates with zero errors. Yet opening a game in a phone's static file preview produced an inert page. The preview didn't execute scripts the same way as the browser environment I had tested.

Both viewport checks had passed. Neither reproduced the path I took to open the file on the phone.

For a single-file offline game, that distinction is especially important. The file itself is the deliverable. Testing it in a browser at phone dimensions answers a different question from testing what happens when someone opens the file on a phone.

I now include the real-device opening path in acceptance. I test the exact way the file will be opened, including whether that path runs the game at all.

## What I'd do differently before starting another long run

I'd spend more time trying to get bad output through the harness before giving a model several days to produce good output. In particular, I'd settle these questions up front:

- **What does each passing result prove?** Write down the narrow claim. Keep solvability, uniqueness, balance, and runtime behavior separate.
- **What bad artifact would still pass?** Try a wrong position or filename that preserves the expected count. Confirm that the relevant check rejects it.
- **Which earlier results can a new batch invalidate?** Identify the global and cross-system invariants, then budget for full re-verification after every batch.
- **How expensive is the strongest required check?** Measure throughput at the largest configuration the run will use. A small puzzle can give a misleading impression of the cost of exhaustive verification.
- **Can I afford another batch if usage records are missing?** Check the balance and leave room for unresolved calls before authorizing more work.
- **How will the delivered file actually be opened?** Reproduce that path on a real device rather than inferring playability from viewport tests.

The result I'm comfortable reporting is specific: all 648 puzzle levels were machine-verified solvable, all 57 static checks passed, and the runtime gates recorded zero errors at both tested viewports. Each number has a boundary. The phone preview failure was a useful reminder of how much can sit just outside one.

For long-horizon work, the question I keep coming back to is: **what could have gone wrong since the last batch while leaving every check green?** That's usually where I need to improve the harness next.

- [puzzle-verifier — GitHub](https://github.com/felixjohn-labs)
- [Verification evidence](https://felixjohn.top/evidence.html)

# Chapter 2: What a puzzle grid leaves out

*By Felix Fortuna, independent developer*

Replacing an ordinary space with a nonbreaking space could change the order of the mirrors in a laser puzzle. The file still parsed. Every mirror was in the right cell.

The space was in a header that told the parser which mirror came first. With the nonbreaking space, the parser treated the entire line as a comment and silently fell back to the order in which it encountered the mirrors on the grid.

An adversarial review caught that after the tests were passing.

I'd been working on a way to edit [puzzle-verifier](https://github.com/felixjohn-labs) levels by hand, get useful feedback on mistakes, and open a pack of edited levels in the single-file demo. Along the way, I had to pin down what it means for a puzzle to survive a trip through a text editor.

## Why I wanted a grid, and what it couldn't tell me

For a laser puzzle, I'd like to look at the source file and see where the beam starts, what's in its way, and where it needs to go. I'd also like to move a wall by editing the cell it occupies.

Here's a small example of the ASCII format I added to `puzzle_verifier/formats.py`:

```text
; puzzle-verifier ascii v1
; mirrors: 2,1 1,0
> / T
. # \
```

Reading across the top row, the first mirror I encounter is the `/` at `(1,0)`. As far as the solver is concerned, the first mirror is the `\` at `(2,1)`.

That's because `Level`, the puzzle representation the solver uses, has an ordered sequence of mirrors. The entries in an orientation tuple follow that order. So do the mirror indices returned by the hint logic. Read in the order given by the header, the assignment above is `("\\", "/")` in Python.

If I export just the grid and read it back in row order, I get the same picture with the two indices reversed. A check that compares the set of mirror coordinates before and after the conversion will pass.

**The round-trip check has to recover the original `Level`, including mirror order.** Canonical ASCII output always carries the ordered coordinates in the `; mirrors:` header. I can ask for a bare grid, but the exporter refuses if doing so would reorder the mirrors.

There's a smaller version of the same problem on a level with no mirrors. I can supply an empty assignment, `()`, or leave the assignment unspecified. Either way, the grid looks identical. The exporter writes `; orientations: empty` in the first case and refuses a headerless export that would lose the distinction.

### What I let the parser throw away

I wanted to be able to paste in the output of `render_level`, including a traced beam. The parser accepts `*` as empty terrain, drops the beam overlay, and issues a warning.

A `?` marks a mirror whose orientation is unspecified. If a grid mixes `?` with `/` or `\`, the parser keeps the mirror positions, warns, and discards the assignment. It doesn't guess how to fill in the rest.

The distinction between the layout and a player's assignment also matters when converting formats. The JSON representation carries the layout only. I can take a `Level` through ASCII, JSON, and back and check it for equality. I can't make the same promise about a player's orientations on that trip.

## What an editor needs from a failed parse

A parser that stops at the first bad cell makes for a tedious editing loop. Fix the cell, parse again, find out what's wrong with the next one.

I added a validation report that collects errors across the input. Diagnostics carry a code and, where available, the physical line, character column, and grid cell. An editor can underline every bad cell in one pass. If the input is invalid, the report doesn't hand back a partially constructed level.

For a pack of ASCII levels, the line numbers refer to the whole file. I want to jump to the offending line without first having to work out where that level starts.

Getting those positions right took some work. The parser accepts a byte order mark at the beginning of a document and removes it before parsing. It still occupies column one in the original text. Review found a separator diagnostic that was off by one column in that case. It also turned up control characters going undiagnosed in reserved comments.

Some errors still have less precise locations than others. A missing emitter or target has no cell to underline. The JSON parser rejects duplicate keys, but the diagnostic doesn't tell me where in the source the duplicate occurred.

### When to run the solver

I'd like to know about a bad character as soon as I type it. I'm less keen to launch an exhaustive search over \(2^n\) mirror configurations on every keystroke.

Structural validation runs separately from solvability and difficulty analysis. The expensive work is opt-in. One review found that a truthy string could turn it on. That's a small type-checking mistake when the search space doubles with every additional mirror.

I fixed that and added regression coverage. I also bounded the JSON indentation setting, which had been unrestricted. One remaining cost is that the parser allocates objects for individual cells. Large inputs can still take considerable memory before the solver gets involved.

## Why the demo ignores a proof in an imported pack

Suppose I edit a level in a pack and leave its old uniqueness result intact. The proof was computed for the layout I just changed. What should the demo tell me about the new one?

The single-file demo now imports JSONL, JSON, and ASCII packs. It ignores stored proof and difficulty metadata and recomputes both from the imported levels. It can also export ASCII and JSON.

One bug review caught was a uniqueness badge that could contradict the solver's result for an imported, unsolvable level. Running the solver again only gets me part of the way there. I also have to check which result the interface displays.

The answer matters for hints. The hint button identifies the first incorrectly oriented mirror on the solution path. If there are multiple solutions, a mirror that looks wrong against one of them may be right for another. The demo refuses to give that hint without a unique solution.

Difficulty has a weaker claim behind it. I added difficulty presets and a rating display to the demo, using the same structural heuristic as Python's `analyze_level`. I can check whether both implementations give a level the same rating. That tells me how consistently I've implemented the formula. It doesn't tell me how hard someone will find the puzzle.

Review also found that the demo had no bounds on import size or diagnostics and was dropping ASCII warnings on import. I added limits, preserved the warnings, and added regression tests. A warning about a discarded assignment is especially useful at the point where someone opens the file and sees that the orientations are gone.

## What 4,618 headless checks established

I extracted the script from the demo and ran it in a Node harness. The run covered **4,618 checks**, including:

- Uniqueness for levels generated with seeds 1 through 40 across all four difficulty presets.
- Agreement with Python fixtures for analysis, hints, beam tracing, and ASCII handling across 28 levels.
- Pack import with tampered metadata and handling of duplicate keys.

The Python fixtures gave me a way to catch the two implementations disagreeing about something as small as which mirror index to return. The tampered pack tested the decision to distrust stored results. A pack whose metadata was already correct could have passed whether the demo ran the solver or simply read the answer.

**I tested the demo logic in Node, not the demo in a real browser.** Those checks don't establish that I can open a pack through the browser interface, use the hint button, or get the feedback I need from the controls with assistive technology. Real-browser and accessibility checks remain open.

## What happened to the model calls

Two calls running in parallel hit the 180-second client timeout. Neither returned a usage record.

I kept a per-call budget ledger for this round, with estimates at the stated unit prices and a margin for disconnects. I counted both timed-out calls at the maximum output bound. That's a conservative estimate for deciding whether to start more work, not a measurement of what either call actually cost.

A review at `xhigh` exhausted its entire output budget on reasoning and returned no findings. The retry timed out. I still needed the review.

Several long generations stopped mid-token. I had to request continuations and join the pieces. One join left `awhole` in a UI string. Review caught it.

Smaller, sequential calls worked. They also gave me a chance to inspect what came back and update the ledger before committing to the next call. For review work in particular, I'd rather have a completed review of a smaller piece of the parser than spend the whole output budget and have no findings to act on.

## Where the numbers stand

When I drafted this chapter, all 128 tests in `tests/test_formats.py` were passing. Adding property tests brought the count to 132. I've also added mutation tests.

| Evidence | What I can claim |
|---|---|
| 132 tests in `tests/test_formats.py` | Formats coverage includes round-trip identities, diagnostic positions, rejection of duplicate JSON keys and non-finite values, and pack-wide line numbers. This is the formats test count, not the project total. |
| 4,618 checks in the Node harness, including parity fixtures for 28 levels | Headless demo logic agreed with Python on the tested cases. Browser behavior and accessibility remain unverified. |
| 648 puzzle levels in the game suite | All 648 are machine-verified solvable. The uniqueness proofs apply to `puzzle-verifier` and demo levels, not the suite as a whole. |

I'm building the suite solo. It hasn't shipped.

The questions I'd like to take into the next round are concrete:

- In a real browser, can I get from an import warning to the part of the file I need to fix? Can I do it with assistive technology?
- How large a pack can the editor handle comfortably with the parser allocating objects per cell?
- Can I give the editor the exact source position of a duplicate JSON key?
- Where does the ordering of the difficulty presets disagree with how hard the puzzles are to solve by hand?

The solver can tell me exactly how many assignments work. I'd like to know how much that leaves out about the work of finding one.
