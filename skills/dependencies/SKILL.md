---
name: dependencies
description: Use when installing or updating any dependency.
---

# Dependencies

When working with dependencies, core principles MUST be followed:

1. Use only as few dependencies as necessary. If a dependency is not used, remove it from the project, but first verify it is really not used.
2. Run `npm audit` and fix any vulnerabilities regularly.
3. We use `bun` for dependency package management in any JS/TS project, so use `bun add` and `bun remove` to manage dependencies, not `npm`, `pnpm` or `yarn`.
4. We use `uv` for Python dependency management, so use `uv add` and `uv remove` to manage dependencies, not `pip` or `conda`.

**Violating the letter of this process is violating the spirit of efficient and safe package management.**