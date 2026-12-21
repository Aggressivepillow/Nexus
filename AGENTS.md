# AGENTS.md

Entry point for any coding assistant working in this repository (Grok, Codex, Copilot, Claude and others).

1. Read [`CLAUDE.md`](CLAUDE.md) first. Despite the name, it is the project's rulebook for every contributor: layout,
   commands, CI, code style, and the **non-negotiable security and privacy rules**. Those rules apply to you too.
2. Read [`docs/HANDOFF.md`](docs/HANDOFF.md) for where the project stands, what is still open, and the gotchas that
   are not obvious from the code.
3. Record in-game play-test results in [`docs/PLAYTEST-RESULTS.md`](docs/PLAYTEST-RESULTS.md).

The owner switches between Claude Code and Codex, so leave the repo ready for the other one:

- Start from an up-to-date `main` (`git status`, `git pull --ff-only`); keep work you did not write.
- One branch and pull request per feature; never commit straight to `main`, never force-push.
- Update `docs/HANDOFF.md` in the same PR: "Where things stand", an "Open work" entry for anything unfinished or
  not live-tested, a row in "Pull request history", and any new owner decision. Replace outdated text rather than
  appending history.
- Bump `VERSION` in `sc_copilot/release.py` (and the installer, README status, `docs/PLAYTEST.md`) for each build the
  owner will test, and append a one-line test note to `.github/build-request.txt` to get a Windows build.

Before every commit, run:

```bash
python -m compileall -q sc_copilot tests scripts launch.py
python scripts/source_security.py                  # must report 0 findings
python -m unittest discover -s tests               # from the repo root
```
