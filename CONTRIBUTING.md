# Contributing

Thanks for looking. This is a small, standard-library-only project;
contributions that keep it that way are the easiest to merge.

## Setup

Requires Python 3.10+. There are no third-party dependencies.

```bash
git clone https://github.com/felixjohn-labs/puzzle-verifier
cd puzzle-verifier
python3 -m unittest discover   # 320 tests, should all pass
```

Optionally `pip install -e .` to get the `puzzle-verifier` command.

## Ground rules

- **No new dependencies.** If a change needs a third-party package,
  open an issue first to discuss it.
- **The uniqueness proof stays exhaustive.** Generation may get faster,
  but a level is only accepted after every one of the `2^n` mirror
  configurations has been checked. Heuristic shortcuts that can miss a
  second solution won't be merged.
- **Determinism is a feature.** The same seed must keep producing the
  same levels. If a change alters generated output for existing seeds,
  call it out explicitly in the pull request and the changelog.
- **Tests with every change.** Bug fixes need a regression test that
  fails before the fix; new behavior needs coverage. The suite runs in
  well under a second — keep it that way.
- **Honest numbers.** Benchmark claims in docs must come from an actual
  run, with the date and environment noted, like `BENCHMARK.md` does.

## Pull requests

1. Fork, branch, and make the change.
2. Run `python3 -m unittest discover` and make sure it is green.
3. Add a line to `CHANGELOG.md` under an "Unreleased" heading.
4. Describe what changed and why; for generator changes, note whether
   existing seeds produce different levels.

## Reporting bugs

Open an issue with the level JSON (or the seed and parameters that
generated it), the command you ran, and the output you got versus what
you expected. A minimal level file that reproduces the problem is the
fastest path to a fix.

## License

By contributing, you agree that your contributions are licensed under
the MIT License, the same as the project.
