# Moving to --!strict

1. Order files by dependency: leaf modules (no requires) first, entry scripts last.
2. For each file: add `--!strict`, fix the type errors without changing runtime behavior. Common fixes:
   - Annotate function parameters and returns; export types from modules (`export type`).
   - Cast instances once at the boundary: `local remote = folder:WaitForChild("Attack") :: RemoteEvent`.
   - Replace `any` with real types; use `unknown` for untrusted input and refine it.
   - Handle nil explicitly where the checker shows an optional (`FindFirstChild` returns `Instance?`).
3. A file too tangled to type now: mark it `--!nonstrict` with a note and move on; never leave strict files depending on untyped `any` shortcuts silently.
4. Run Studio's Script Analysis or luau-lsp with strict mode in CI so files do not regress.

Type errors often reveal real bugs (a nil that is never checked). Report those as findings and fix them in their own step.
