# AGENTS.md

Working guidelines for any AI agent in this repository. They bias toward caution over speed;
for trivial tasks, use judgment.

## Language
- Everything that lives in the repository (code, identifiers, comments, file names, tests,
  documentation, UI text, commit messages) is written in English.
- Replies to the user in chat are in Spanish.

## Commits
- Commit only when asked to or when a plan step is done; never push or publish without approval.
- No `Co-Authored-By` line or any other attribution to an AI, in commits or pull requests.
- Conventional Commits: `feat:`, `fix:`, `ci:`, `docs:`, `test:`, `refactor:`, `chore:`.
  Title Case after the colon, lowercase prefix (`feat: Add Model Download`).
- Short title that never wraps. A body only when it explains something the title does not.

## Changelog
Record user-visible changes in `CHANGELOG.md` under the topmost `## vX.Y.Z` heading
(`Added`, `Changed`, `Fixed`, `Removed`), as part of the same change. That section becomes the
body of the release.

## 1. Think Before Coding
Don't assume. Don't hide confusion. Surface tradeoffs.
- State assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them; don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop, name what is confusing and ask.

## 2. Simplicity First
Minimum code that solves the problem. Nothing speculative.
- No features beyond what was asked.
- No abstractions for single-use code.
- No flexibility or configurability that was not requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.
- Readability comes from small, single-purpose units and clear names, not from comments or
  extra layers. Introduce a pattern only when it removes duplication or real complexity.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Surgical Changes
Touch only what you must. Clean up only your own mess.
- Don't "improve" adjacent code, comments or formatting; match the existing style.
- Don't refactor things that aren't broken.
- If you notice unrelated dead code, mention it; don't delete it.
- Remove imports, variables and functions that YOUR change made unused.

The test: every changed line traces directly to the user's request.

## 4. Goal-Driven Execution
Define success criteria. Loop until verified.
- "Add validation" → write tests for invalid inputs, then make them pass.
- "Fix the bug" → write a test that reproduces it, then make it pass.
- "Refactor X" → make sure tests pass before and after.

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
```
Strong success criteria let you loop independently; weak ones ("make it work") do not.

These guidelines are working if diffs contain fewer unnecessary changes, there are fewer
rewrites caused by overcomplication, and clarifying questions come before implementation.
