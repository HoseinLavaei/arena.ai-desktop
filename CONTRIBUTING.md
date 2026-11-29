# Contributing to Arena Desktop

Thanks for helping. A few rules keep pull requests from colliding.

## 1. Pick or open an issue first
- Look at [open issues](https://github.com/PlayzAe/arena.ai-desktop/issues). Issues labelled `good first issue` are a good start.
- Comment **"I'm working on this"**. Wait until a maintainer assigns it to you. An assigned issue is taken: pick another one.
- No issue for your idea? Open one (Bug report or Feature request) before writing code.

## 2. One PR per issue
- Branch from `main`, keep the change focused, and write `Closes #<number>` in the PR description.
- Don't mix refactors, formatting or unrelated fixes into the same PR.

## 3. Tests must pass
- Every PR runs **Unit tests (required)** on Windows and Linux (Python 3.11 and 3.13) plus a JS bundle check. A red check cannot be merged.
- Run them locally first:
  ```
  pip install --require-hashes -r requirements-dev.lock
  python -m pytest tests/
  python scripts/build-js.py   # if you changed arena/web/static/js/
  ```
- New behaviour needs a test that fails without your change.

## 4. Never commit secrets
No API keys, cookies, tokens or personal paths. Keys belong in the app's settings, not in code or tests.
