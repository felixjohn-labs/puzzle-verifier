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
