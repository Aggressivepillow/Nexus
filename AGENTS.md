# AGENTS.md

Entry point for any coding assistant working in this repository (Grok, Codex, Copilot, Claude and others).

1. Read [`CLAUDE.md`](CLAUDE.md) first. Despite the name, it is the project's rulebook for every contributor: layout,
   commands, CI, code style, and the **non-negotiable security and privacy rules**. Those rules apply to you too.
2. Read [`docs/HANDOFF.md`](docs/HANDOFF.md) for where the project stands, what is still open, and the gotchas that
   are not obvious from the code.
3. Record in-game play-test results in [`docs/PLAYTEST-RESULTS.md`](docs/PLAYTEST-RESULTS.md).

Before every commit, run:

```bash
python -m compileall -q sc_copilot tests scripts launch.py
python scripts/source_security.py                  # must report 0 findings
python -m unittest discover -s tests               # from the repo root
```
